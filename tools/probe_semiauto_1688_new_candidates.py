# -*- coding: utf-8 -*-
"""Probe 1688 search results for semi-auto candidate refill facts without importing."""
from __future__ import annotations

import argparse
import html
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen


DEFAULT_TEMPLATE_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_input_template.json"
)
DEFAULT_OUTPUT_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_1688_collection_probe_report.json"
)
DEFAULT_TIMEOUT_SECONDS = 20
REQUIRED_FACTS = (
    "price_cny",
    "weight_g",
    "length_cm",
    "width_cm",
    "height_cm",
    "supplier",
    "url_1688",
    "main_image",
)
QUERY_PLAN = [
    {
        "query": "猫咪漏食玩具",
        "reason": "1688 Chinese sourcing query for cat treat-dispensing toys",
    },
    {
        "query": "猫咪益智喂食器",
        "reason": "1688 Chinese sourcing query for cat puzzle feeders",
    },
    {
        "query": "宠物漏食玩具",
        "reason": "1688 Chinese sourcing query for pet treat-dispensing toys",
    },
]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _is_positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _is_non_empty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _normalize_1688_url(value: str) -> str:
    value = html.unescape(value or "").strip()
    if value.startswith("//"):
        value = f"https:{value}"
    if value.startswith("http://") or value.startswith("https://"):
        return value
    return ""


def _valid_1688_url(value: str) -> bool:
    if not value:
        return False
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and "1688.com" in parsed.netloc.lower()


def _fetch_search_html(query: str, timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS) -> str:
    url = f"https://s.1688.com/joffer/search.htm?keywords={quote(query)}"
    request = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://www.1688.com/",
        },
    )
    with urlopen(request, timeout=timeout_seconds) as response:
        return response.read().decode("utf-8", errors="replace")


def _parse_price_near(text: str, start: int, end: int) -> float | None:
    window = text[max(0, start - 800) : min(len(text), end + 800)]
    matches = re.findall(r"(?:¥|￥|price[^0-9]{0,12})(\d+(?:\.\d+)?)", window, flags=re.IGNORECASE)
    for match in matches:
        price = float(match)
        if 0 < price < 10000:
            return price
    return None


def _parse_image_near(text: str, start: int, end: int) -> str:
    window = text[max(0, start - 1200) : min(len(text), end + 1200)]
    for match in re.findall(r'(?:src|imageUrl|imgUrl)["\']?\s*[:=]\s*["\']([^"\']+)', window):
        image_url = _normalize_1688_url(match)
        if image_url and any(ext in image_url.lower() for ext in (".jpg", ".jpeg", ".png", ".webp")):
            return image_url
    return ""


def _parse_search_results(query: str, text: str, limit: int) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    link_pattern = re.compile(
        r'<a[^>]+href=["\'](?P<url>[^"\']*detail\.1688\.com/offer/[^"\']+)["\'][^>]*'
        r'(?:title=["\'](?P<title_attr>[^"\']+)["\'])?[^>]*>(?P<body>.*?)</a>',
        flags=re.IGNORECASE | re.DOTALL,
    )
    for match in link_pattern.finditer(text):
        url = _normalize_1688_url(match.group("url"))
        if not _valid_1688_url(url) or url in seen_urls:
            continue
        seen_urls.add(url)
        raw_title = match.group("title_attr") or re.sub(r"<[^>]+>", " ", match.group("body"))
        title = re.sub(r"\s+", " ", html.unescape(raw_title)).strip()
        if len(title) < 4:
            title = ""
        price = _parse_price_near(text, match.start(), match.end())
        image_url = _parse_image_near(text, match.start(), match.end())
        candidates.append(
            {
                "source_query": query,
                "name": title,
                "price_cny": price,
                "weight_g": None,
                "length_cm": None,
                "width_cm": None,
                "height_cm": None,
                "supplier": "",
                "url_1688": url,
                "main_image": image_url,
                "images": [image_url] if image_url else [],
                "source_notes": "1688 search page probe; missing logistics facts require product page/manual verification",
            }
        )
        if len(candidates) >= limit:
            break
    return candidates


def _candidate_blockers(candidate: dict[str, Any]) -> list[str]:
    blockers: list[str] = []
    for field in REQUIRED_FACTS:
        value = candidate.get(field)
        if field in {"price_cny", "weight_g", "length_cm", "width_cm", "height_cm"}:
            if not _is_positive_number(value):
                blockers.append(f"{field}_missing")
        elif field == "url_1688":
            if not _valid_1688_url(str(value or "")):
                blockers.append("url_1688_invalid")
        elif not _is_non_empty_text(value):
            blockers.append(f"{field}_missing")
    return blockers


def probe_semiauto_1688_new_candidates(
    template_path: Path = DEFAULT_TEMPLATE_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    fetcher: Callable[[str], str] | None = None,
    per_query_limit: int = 12,
) -> dict[str, Any]:
    """Search 1688 and report whether found candidates are complete enough for template fill."""
    template = _read_json(template_path)
    target_keyword_ru = ""
    for candidate in template.get("candidates", []):
        if isinstance(candidate, dict) and candidate.get("target_keyword_ru"):
            target_keyword_ru = str(candidate["target_keyword_ru"])
            break

    fetch = fetcher or _fetch_search_html
    found: list[dict[str, Any]] = []
    query_reports: list[dict[str, Any]] = []
    fetch_errors: list[str] = []
    for item in QUERY_PLAN:
        query = item["query"]
        try:
            text = fetch(query)
            parsed = _parse_search_results(query, text, per_query_limit)
            found.extend(parsed)
            query_reports.append(
                {
                    "query": query,
                    "reason": item["reason"],
                    "http_or_fetch_status": "ok",
                    "parsed_candidate_count": len(parsed),
                }
            )
        except Exception as exc:  # noqa: BLE001 - report external probe failures, do not crash workflow.
            fetch_errors.append(f"{query}:{type(exc).__name__}:{exc}")
            query_reports.append(
                {
                    "query": query,
                    "reason": item["reason"],
                    "http_or_fetch_status": "failed",
                    "parsed_candidate_count": 0,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    unique: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for candidate in found:
        url = candidate.get("url_1688") or ""
        if url in seen_urls:
            continue
        seen_urls.add(url)
        blockers = _candidate_blockers(candidate)
        candidate["ready_for_template_fill"] = not blockers
        candidate["blockers"] = blockers
        unique.append(candidate)

    ready_count = sum(1 for candidate in unique if candidate["ready_for_template_fill"])
    status = "ready_for_template_fill" if ready_count >= 12 else "blocked"
    blockers = sorted({blocker for candidate in unique for blocker in candidate["blockers"]})
    if not unique:
        blockers.append("no_1688_candidates_parsed")
    report = {
        "generated_at": _utc_now(),
        "status": status,
        "read_only": True,
        "source_template": str(template_path),
        "target_keyword_ru": target_keyword_ru,
        "query_plan": QUERY_PLAN,
        "query_reports": query_reports,
        "candidate_count": len(unique),
        "ready_for_template_fill_count": ready_count,
        "blocked_count": len(unique) - ready_count,
        "fetch_errors": fetch_errors,
        "candidates": unique[:36],
        "blockers": blockers,
        "next_step": (
            "copy ready candidates into the semiauto template and run validation"
            if status == "ready_for_template_fill"
            else "open candidate product pages or use a manual intake to collect real supplier, weight, and dimensions"
        ),
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "final_upload_performed": False,
            "db_write_performed": False,
            "api_key_or_cookie_read": False,
        },
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe 1688 candidates for semi-auto refill.")
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--per-query-limit", type=int, default=12)
    args = parser.parse_args()
    report = probe_semiauto_1688_new_candidates(
        template_path=args.template,
        output_path=args.output,
        per_query_limit=args.per_query_limit,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "candidate_count": report["candidate_count"],
                "ready_for_template_fill_count": report["ready_for_template_fill_count"],
                "blocked_count": report["blocked_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
