# -*- coding: utf-8 -*-
"""Export Ozon Seller keyword evidence for acceptance overrides.

Requires an already opened and logged-in Ozon Seller page in Chrome CDP.
No credentials are read, printed, or persisted.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.ozon_api import OzonSellerInternalAPI  # noqa: E402
from app.services.ozon_session_manager import OzonSessionManager  # noqa: E402
from app.services.ozon_search_query import OzonSearchQueryClient, get_cookies_from_browser_cdp  # noqa: E402
from app.services.product_search_keyword_planner import (
    ProductSearchKeyword,
    plan_product_search_keywords,
    russian_keyword_candidates_for_title,
)  # noqa: E402
from tools.run_operator_acceptance import DEFAULT_JSON_INPUTS, load_acceptance_products  # noqa: E402


REVIEW_COUNT_ALIASES = (
    "avg_review_count",
    "avg_reviews",
    "review_count",
    "reviews_count",
    "avgReviews",
    "avgReviewCount",
    "reviewCount",
    "reviewsCount",
)
RATING_ALIASES = ("avg_rating", "rating", "avgRating")
REQUIRED_MARKET_EVIDENCE_FIELDS = ("search_count", "seller_count", "conversion_rate", "market_avg_price")
REQUIRED_REVIEW_RISK_FIELDS = ("avg_review_count", "avg_rating")
DEFAULT_PRODUCT_TIMEOUT_SECONDS = 30.0
SELLER_QUERY_TRANSPORT = "python_http_cookie_api"
SELLER_API_ENDPOINT_DOMAIN = "seller.ozon.ru"
FALLBACK_TRANSPORT = "cdp_page_table"


def _keyword_items_from_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    stripped = text.strip()
    if stripped.startswith("["):
        payload = json.loads(stripped)
        if not isinstance(payload, list):
            raise ValueError(f"--keywords-file must contain a JSON list or newline-delimited text: {path}")
        return [str(item) for item in payload]
    return text.splitlines()


def parse_forced_keywords(
    values: list[list[str]] | None,
    keyword_files: list[Path] | None = None,
) -> list[str]:
    keywords: list[str] = []
    seen: set[str] = set()
    groups: list[list[str]] = list(values or [])
    for path in keyword_files or []:
        groups.append(_keyword_items_from_file(path))
    for group in groups:
        for raw in group:
            for item in str(raw or "").replace("\n", ",").replace(";", ",").split(","):
                keyword = item.strip()
                key = keyword.lower()
                if keyword and key not in seen:
                    seen.add(key)
                    keywords.append(keyword)
    return keywords


def _forced_keyword_candidates(keywords: list[str]) -> list[ProductSearchKeyword]:
    return [
        ProductSearchKeyword("", keyword, "forced_cli_keyword")
        for keyword in keywords
    ]


def _empty_seller_query_diagnostics() -> dict:
    return {
        "seller_api_forbidden": False,
        "seller_api_status_code": None,
        "seller_api_endpoint_domain": SELLER_API_ENDPOINT_DOMAIN,
        "seller_query_transport": SELLER_QUERY_TRANSPORT,
        "fallback_attempted": False,
        "fallback_transport": FALLBACK_TRANSPORT,
        "fallback_rows_count": 0,
        "invalid_for_pricing": False,
        "invalid_reason": "",
    }


def _normalize_seller_query_result(result) -> tuple[list, dict]:
    if isinstance(result, dict):
        rows = list(result.get("rows") or [])
        diagnostics = dict(result.get("diagnostics") or {})
        return rows, diagnostics
    return list(result or []), {}


def _query_diagnostics_with_validity(diagnostics: dict) -> dict:
    merged = _empty_seller_query_diagnostics()
    merged.update({key: value for key, value in diagnostics.items() if key in merged})
    if (
        merged["seller_api_forbidden"]
        and merged["fallback_attempted"]
        and int(merged["fallback_rows_count"] or 0) == 0
    ):
        merged["invalid_for_pricing"] = True
        merged["invalid_reason"] = "seller_api_forbidden_and_no_fallback_rows"
    return merged


def _merge_query_diagnostics(current: dict, latest: dict) -> dict:
    merged = _empty_seller_query_diagnostics()
    merged.update(current or {})
    latest = _query_diagnostics_with_validity(latest or {})
    merged["seller_api_forbidden"] = bool(merged["seller_api_forbidden"] or latest["seller_api_forbidden"])
    if latest["seller_api_status_code"] is not None:
        merged["seller_api_status_code"] = latest["seller_api_status_code"]
    merged["seller_api_endpoint_domain"] = latest["seller_api_endpoint_domain"] or merged["seller_api_endpoint_domain"]
    merged["seller_query_transport"] = latest["seller_query_transport"] or merged["seller_query_transport"]
    merged["fallback_attempted"] = bool(merged["fallback_attempted"] or latest["fallback_attempted"])
    merged["fallback_transport"] = latest["fallback_transport"] or merged["fallback_transport"]
    merged["fallback_rows_count"] = int(merged["fallback_rows_count"] or 0) + int(latest["fallback_rows_count"] or 0)
    return _query_diagnostics_with_validity(merged)


def _row_value(row, key: str):
    if isinstance(row, dict):
        return row.get(key)
    return getattr(row, key, None)


def _optional_positive_number(row, aliases: tuple[str, ...]) -> float | None:
    for alias in aliases:
        value = _row_value(row, alias)
        if value in (None, ""):
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if number > 0:
            return number
    return None


def _review_risk_fields_from_row(row) -> dict:
    fields = {}
    avg_review_count = _optional_positive_number(row, REVIEW_COUNT_ALIASES)
    avg_rating = _optional_positive_number(row, RATING_ALIASES)
    if avg_review_count is not None:
        fields["avg_review_count"] = avg_review_count
    if avg_rating is not None:
        fields["avg_rating"] = avg_rating
    return fields


def _review_risk_evidence_gaps(market_evidence: dict) -> list[str]:
    return [
        field
        for field in REQUIRED_REVIEW_RISK_FIELDS
        if not _optional_positive_number(market_evidence, (field,))
    ]


def _record_failed_product(
    result: dict,
    product,
    note: str,
    *,
    error_code: str | None = None,
    candidate_queries: list[dict] | None = None,
    seller_query_diagnostics: dict | None = None,
) -> None:
    item = {
        "market_evidence_gaps": list(REQUIRED_MARKET_EVIDENCE_FIELDS),
        "review_risk_evidence_gaps": list(REQUIRED_REVIEW_RISK_FIELDS),
        "note": note,
    }
    if error_code:
        item["error_code"] = error_code
    if candidate_queries is not None:
        item["candidate_queries"] = candidate_queries
    if seller_query_diagnostics is not None:
        item["seller_query_diagnostics"] = _query_diagnostics_with_validity(seller_query_diagnostics)
    result["products"][str(product.id)] = item
    result["failed_product_ids"].append(product.id)


async def _topvisor_volume_lookup(keywords: list[str]) -> dict[str, int]:
    from app.services.product_search_keyword_planner import _configured_topvisor_lookup

    return await _configured_topvisor_lookup(keywords)


async def _seller_page_ws_url(cdp_url: str) -> str:
    import httpx

    async with httpx.AsyncClient(timeout=5) as client:
        resp = await client.get(f"{cdp_url.rstrip('/')}/json")
        resp.raise_for_status()
        for page in resp.json():
            if "seller.ozon.ru" in str(page.get("url", "")) and page.get("webSocketDebuggerUrl"):
                return page["webSocketDebuggerUrl"]
    return ""


async def _query_market_via_cookie_api(ws_url: str, keyword: str):
    cookies = await get_cookies_from_browser_cdp(ws_url)
    if not cookies:
        return {"rows": [], "diagnostics": _empty_seller_query_diagnostics()}
    client = OzonSearchQueryClient()
    client.set_cookies_from_dict(cookies)
    try:
        rows = await client.search_by_keyword(keyword, limit=5, period="days_7")
        return {"rows": rows, "diagnostics": dict(client.last_query_diagnostics)}
    finally:
        await client.close()


async def export_market_evidence(
    products,
    output_path: Path,
    cdp_url: str = "http://localhost:9222",
    product_timeout_seconds: float = DEFAULT_PRODUCT_TIMEOUT_SECONDS,
    offline_no_network: bool = False,
    local_candidates_only: bool = False,
    forced_keywords: list[str] | None = None,
) -> dict:
    forced_candidates = _forced_keyword_candidates(forced_keywords or [])
    if offline_no_network:
        result = {
            "source": "ozon_seller_cdp_export",
            "session": {
                "has_page": False,
                "is_logged_in": False,
                "needs_login": False,
                "message": "offline_no_network mode; skipped Ozon Seller session checks and network evidence lookup.",
            },
            "products": {},
            "failed_product_ids": [],
        }
        for product in products:
            candidate_queries = (
                [candidate.as_dict() for candidate in forced_candidates]
                if forced_candidates
                else russian_keyword_candidates_for_title(str(getattr(product, "name", "") or ""))
            )
            _record_failed_product(
                result,
                product,
                "offline_no_network mode only emits evidence shape and gaps; no Ozon Seller market evidence was queried.",
                error_code="offline_no_network",
                candidate_queries=candidate_queries,
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    session_manager = OzonSessionManager()
    session_manager.cdp_url = cdp_url.rstrip("/")
    session = await session_manager.check_session()
    result = {
        "source": "ozon_seller_cdp_export",
        "session": {
            "has_page": bool(session.get("has_page")),
            "is_logged_in": bool(session.get("is_logged_in")),
            "needs_login": bool(session.get("needs_login")),
            "message": session.get("message", ""),
        },
        "products": {},
        "failed_product_ids": [],
    }
    if not result["session"]["has_page"] or not result["session"]["is_logged_in"]:
        for product in products:
            _record_failed_product(result, product, "Ozon Seller CDP session is not logged in.")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    ws_url = await _seller_page_ws_url(cdp_url)
    api = OzonSellerInternalAPI()
    api.cdp_url = cdp_url.rstrip("/")
    try:
        for product in products:
            try:
                async with asyncio.timeout(product_timeout_seconds):
                    if forced_candidates:
                        candidates = forced_candidates
                    elif local_candidates_only:
                        # Use pure local keyword candidates without Topvisor/AI calls
                        local_queries = russian_keyword_candidates_for_title(
                            str(getattr(product, "name", "") or "")
                        )
                        candidates = [
                            ProductSearchKeyword("", q, "local_candidate")
                            for q in local_queries
                        ]
                    else:
                        candidates = await plan_product_search_keywords(
                            product,
                            topvisor_volume_lookup=_topvisor_volume_lookup,
                        )
                    if not candidates:
                        _record_failed_product(
                            result,
                            product,
                            "No short searchable keyword candidates after Chinese title cleaning.",
                            candidate_queries=[],
                        )
                        continue

                    chosen = None
                    requested_keyword = ""
                    requested_candidate = None
                    seller_query_diagnostics = _empty_seller_query_diagnostics()
                    for candidate in candidates:
                        keyword = candidate.query_ru
                        query_result = await _query_market_via_cookie_api(ws_url, keyword) if ws_url else []
                        rows, query_diagnostics = _normalize_seller_query_result(query_result)
                        query_diagnostics = _query_diagnostics_with_validity(query_diagnostics)
                        if not rows:
                            fallback_rows = await api.get_search_queries(text=keyword, limit=5)
                            query_diagnostics["fallback_attempted"] = True
                            query_diagnostics["fallback_transport"] = FALLBACK_TRANSPORT
                            query_diagnostics["fallback_rows_count"] = len(fallback_rows)
                            rows = fallback_rows
                        seller_query_diagnostics = _merge_query_diagnostics(
                            seller_query_diagnostics,
                            query_diagnostics,
                        )
                        exact = next((row for row in rows if row.query.lower() == keyword.lower()), None)
                        chosen = exact or (rows[0] if rows else None)
                        if chosen:
                            requested_keyword = keyword
                            requested_candidate = candidate
                            break

                    if not chosen:
                        _record_failed_product(
                            result,
                            product,
                            "No Ozon Seller search-query rows returned for cleaned keyword candidates.",
                            candidate_queries=[candidate.as_dict() for candidate in candidates],
                            seller_query_diagnostics=seller_query_diagnostics,
                        )
                        continue
                    market_evidence = {
                        "keyword": chosen.query,
                        "search_count": int(chosen.search_count or 0),
                        "seller_count": int(chosen.seller_count or 0),
                        "conversion_rate": float(chosen.conversion_rate or 0),
                        "market_avg_price": int(chosen.avg_price_rub or 0),
                        "data_source": "ozon_seller_cdp",
                    }
                    market_evidence.update(_review_risk_fields_from_row(chosen))
                    result["products"][str(product.id)] = {
                        "market_evidence": market_evidence,
                        "review_risk_evidence_gaps": _review_risk_evidence_gaps(market_evidence),
                        "matched_query": chosen.query,
                        "requested_keyword": requested_keyword,
                        "core_keyword_cn": requested_candidate.core_keyword_cn if requested_candidate else "",
                        "keyword_source": requested_candidate.source if requested_candidate else "",
                        "topvisor_search_volume": requested_candidate.topvisor_search_volume if requested_candidate else 0,
                        "candidate_queries": [candidate.as_dict() for candidate in candidates],
                        "seller_query_diagnostics": seller_query_diagnostics,
                    }
            except TimeoutError:
                _record_failed_product(
                    result,
                    product,
                    "Timed out while querying Ozon Seller search-query evidence for cleaned keyword candidates.",
                    error_code="seller_query_timeout",
                )
                continue
    finally:
        await api.close()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


async def async_main() -> int:
    parser = argparse.ArgumentParser(description="Export Ozon Seller market evidence overrides.")
    parser.add_argument("--products-db", type=Path, default=PROJECT_ROOT / "data" / "ozon.db")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "data" / "operator_acceptance" / "ozon-seller-market-evidence.json")
    parser.add_argument("--cdp-url", default="http://localhost:9222")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--product-id", type=int, default=None)
    parser.add_argument("--product-timeout-seconds", type=float, default=DEFAULT_PRODUCT_TIMEOUT_SECONDS)
    parser.add_argument(
        "--keywords",
        nargs="+",
        action="append",
        default=[],
        help=(
            "Force one or more search keywords and skip the default keyword planner. "
            "May be repeated; comma, semicolon, or newline separated values are also accepted."
        ),
    )
    parser.add_argument(
        "--keywords-file",
        type=Path,
        action="append",
        default=[],
        help="Read forced search keywords from a UTF-8 text file, one keyword per line. May be repeated.",
    )
    parser.add_argument(
        "--include-json-fallback",
        action="store_true",
        help="Include legacy JSON samples when DB rows are insufficient. These samples cannot be persisted.",
    )
    parser.add_argument(
        "--offline-no-network",
        action="store_true",
        help="Emit offline evidence shape/gaps only, without Ozon Seller, CDP, Topvisor, or AI lookups.",
    )
    parser.add_argument(
        "--local-candidates-only",
        action="store_true",
        help="Use local russian_keyword_candidates_for_title only, skip Topvisor and AI keyword planning. "
        "Still requires CDP and Ozon Seller session for market evidence queries.",
    )
    args = parser.parse_args()
    forced_keywords = parse_forced_keywords(args.keywords, args.keywords_file)

    products = load_acceptance_products(
        args.products_db,
        DEFAULT_JSON_INPUTS,
        args.limit,
        include_json_fallback=args.include_json_fallback,
        product_ids=[args.product_id] if args.product_id is not None else None,
    )
    result = await export_market_evidence(
        products,
        args.output,
        cdp_url=args.cdp_url,
        product_timeout_seconds=args.product_timeout_seconds,
        offline_no_network=args.offline_no_network,
        local_candidates_only=args.local_candidates_only,
        **({"forced_keywords": forced_keywords} if forced_keywords else {}),
    )
    diagnostics_by_product = [
        item.get("seller_query_diagnostics", {})
        for item in result["products"].values()
        if isinstance(item, dict)
    ]
    summary = {
        "output": str(args.output),
        "cdp_url": args.cdp_url,
        "has_page": result["session"]["has_page"],
        "is_logged_in": result["session"]["is_logged_in"],
        "product_count": len(result["products"]),
        "failed_product_count": len(result["failed_product_ids"]),
        "include_json_fallback": args.include_json_fallback,
        "offline_no_network": args.offline_no_network,
        "local_candidates_only": args.local_candidates_only,
        "forced_keywords": forced_keywords,
        "product_timeout_seconds": args.product_timeout_seconds,
        "product_id": args.product_id,
        "seller_api_forbidden_count": sum(
            1 for diagnostics in diagnostics_by_product if diagnostics.get("seller_api_forbidden")
        ),
        "invalid_for_pricing_count": sum(
            1 for diagnostics in diagnostics_by_product if diagnostics.get("invalid_for_pricing")
        ),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.offline_no_network:
        return 0
    return 0 if result["session"]["has_page"] and result["session"]["is_logged_in"] else 2


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
