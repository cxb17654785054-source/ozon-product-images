"""Probe Ozon Seller category search from an authenticated CDP page."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

from app.services.ozon_category_metadata import DEFAULT_CACHE_DIR, OzonCategoryMetadataCache


DEFAULT_QUERIES = [
    "игрушка",
    "игрушка для собак",
    "для собак",
    "собаки",
    "товары для собак",
    "мяч для собак",
    "жевательная игрушка",
    "宠物用品",
    "宠物玩具",
    "狗玩具",
]


def _safety_flags() -> dict[str, bool]:
    return {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
        "clicked_finish_create": False,
    }


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _positive_int(value: Any) -> int | None:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _extract_candidate_ids(value: Any, path: str = "") -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            next_path = f"{path}.{key}" if path else str(key)
            normalized = str(key).lower().replace("_", "")
            if normalized in {"descriptioncategoryid", "descriptiontypeid", "typeid"}:
                hits.append({"path": next_path, "key": key, "value": child})
            hits.extend(_extract_candidate_ids(child, next_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            hits.extend(_extract_candidate_ids(child, f"{path}[{index}]"))
    return hits


def _candidate_pairs_from_result(result: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    grouped_items: dict[int, dict[str, Any]] = {}
    for hit in result.get("id_hits") or []:
        if not isinstance(hit, dict):
            continue
        path = str(hit.get("path") or "")
        match = re.match(r"\[(\d+)\]", path)
        if not match:
            continue
        item_index = int(match.group(1))
        normalized = str(hit.get("key") or "").lower().replace("_", "")
        item = grouped_items.setdefault(item_index, {})
        if normalized == "descriptioncategoryid":
            item["description_category_id"] = _positive_int(hit.get("value"))
        elif normalized in {"descriptiontypeid", "typeid"}:
            item["type_id"] = _positive_int(hit.get("value"))

    pairs: list[dict[str, Any]] = []
    missing_type_count = 0
    query = str(result.get("query") or "")
    for item_index, item in sorted(grouped_items.items()):
        category_id = item.get("description_category_id")
        type_id = item.get("type_id")
        if category_id and type_id:
            pairs.append(
                {
                    "description_category_id": category_id,
                    "type_id": type_id,
                    "query": query,
                    "item_index": item_index,
                }
            )
        elif category_id and not type_id:
            missing_type_count += 1
    return pairs, missing_type_count


def _block_reason(validation: dict[str, Any]) -> str:
    if validation.get("error_code"):
        return str(validation["error_code"])
    if validation.get("import_safety_error_code"):
        return str(validation["import_safety_error_code"])
    return "category_type_pair_not_import_safe"


def validate_seller_tree_search_candidate_pairs(
    search_report: dict[str, Any],
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    output_path: Path | str | None = None,
) -> dict[str, Any]:
    """Validate Seller search-returned pairs against local official import-safety metadata."""
    cache = OzonCategoryMetadataCache(cache_dir=cache_dir)
    pairs_by_key: dict[tuple[int, int], dict[str, Any]] = {}
    missing_type_item_count = 0

    for result in search_report.get("results") or []:
        if not isinstance(result, dict):
            continue
        pairs, missing_count = _candidate_pairs_from_result(result)
        missing_type_item_count += missing_count
        for pair in pairs:
            key = (pair["description_category_id"], pair["type_id"])
            candidate = pairs_by_key.setdefault(
                key,
                {
                    "description_category_id": pair["description_category_id"],
                    "type_id": pair["type_id"],
                    "queries": [],
                },
            )
            if pair["query"] and pair["query"] not in candidate["queries"]:
                candidate["queries"].append(pair["query"])

    safe_pairs: list[dict[str, Any]] = []
    blocked_pairs: list[dict[str, Any]] = []
    for key in sorted(pairs_by_key):
        candidate = pairs_by_key[key]
        validation = cache.validate_category_type_pair(
            candidate["description_category_id"],
            candidate["type_id"],
        )
        validated = {
            **candidate,
            "validation": validation,
        }
        if validation.get("valid") and validation.get("pair_safe_for_import") is not False:
            safe_pairs.append(validated)
        else:
            blocked_pairs.append(
                {
                    **validated,
                    "block_reason": _block_reason(validation),
                }
            )

    summary = {
        "candidate_pair_count": len(pairs_by_key),
        "safe_pair_count": len(safe_pairs),
        "blocked_pair_count": len(blocked_pairs),
        "missing_type_item_count": missing_type_item_count,
        "validation_status": "safe_candidate_pair_found" if safe_pairs else "no_safe_candidate_pair",
    }
    report = {
        "success": True,
        "read_only": True,
        "source": "seller_tree_search_pair_validation_read_only",
        "generated_at": _utc_now(),
        "run_id": search_report.get("run_id"),
        "offer_id": search_report.get("offer_id"),
        "summary": summary,
        "safe_pairs": safe_pairs,
        "blocked_pairs": blocked_pairs,
        "safety_flags": _safety_flags(),
    }
    if output_path is not None:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_path.replace(path)
    return report


def summarize_search_payload(query: str, payload: Any) -> dict[str, Any]:
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        items = []
    return {
        "query": query,
        "item_count": len(items),
        "id_hits": _extract_candidate_ids(items),
        "items_preview": items[:20],
    }


async def probe(args: argparse.Namespace) -> dict[str, Any]:
    run_dir = Path(args.run_dir)
    payload = json.loads((run_dir / "payload.json").read_text(encoding="utf-8"))
    queries = args.queries or DEFAULT_QUERIES

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(args.cdp_url)
        page = None
        for context in browser.contexts:
            for candidate_page in context.pages:
                if args.page_url_fragment in candidate_page.url:
                    page = candidate_page
                    break
            if page is not None:
                break
        if page is None:
            await browser.close()
            return {
                "success": False,
                "error": "seller_page_not_found",
                "safety_flags": _safety_flags(),
            }

        results: list[dict[str, Any]] = []
        for query in queries:
            response = await page.evaluate(
                """async ({query, companyId}) => {
                    const res = await fetch('/api/v1/seller-tree/search?__rr=1', {
                        method: 'POST',
                        credentials: 'include',
                        headers: {'content-type': 'application/json'},
                        body: JSON.stringify({
                            company_id: companyId,
                            filters: {search_in_aliases: true},
                            query
                        })
                    });
                    const text = await res.text();
                    let parsed = null;
                    try { parsed = JSON.parse(text); } catch (_) {}
                    return {status: res.status, ok: res.ok, text, json: parsed};
                }""",
                {"query": query, "companyId": args.company_id},
            )
            summary = summarize_search_payload(query, response.get("json"))
            summary.update(
                {
                    "status": response.get("status"),
                    "ok": response.get("ok"),
                    "body_snippet": str(response.get("text") or "")[: args.body_snippet_chars],
                }
            )
            results.append(summary)
            await page.wait_for_timeout(args.query_wait_ms)

        report = {
            "success": True,
            "source": "ozon_seller_tree_search_cdp_read_only",
            "run_id": run_dir.name,
            "offer_id": payload.get("offer_id"),
            "product_name": payload.get("name"),
            "page_url": page.url,
            "company_id": args.company_id,
            "query_count": len(queries),
            "queries_with_items": [item["query"] for item in results if item.get("item_count", 0) > 0],
            "results": results,
            "safety_flags": _safety_flags(),
            "captured_at_epoch": time.time(),
        }
        output = run_dir / "seller_tree_search_probe_read_only.json"
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        validation_output = run_dir / "seller_tree_search_pair_validation_read_only.json"
        validation_report = validate_seller_tree_search_candidate_pairs(
            report,
            cache_dir=args.cache_dir,
            output_path=validation_output,
        )
        await browser.close()
        return {
            "success": True,
            "artifact": str(output),
            "validation_artifact": str(validation_output),
            "query_count": report["query_count"],
            "queries_with_items": report["queries_with_items"],
            "candidate_pair_count": validation_report["summary"]["candidate_pair_count"],
            "safe_pair_count": validation_report["summary"]["safe_pair_count"],
            "safety_flags": report["safety_flags"],
        }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cdp-url", default="http://localhost:9333")
    parser.add_argument("--run-dir", default="data/listing_preflight/LP-7-20260603121221")
    parser.add_argument("--page-url-fragment", default="seller.ozon.ru/app/products")
    parser.add_argument("--company-id", default="4269285")
    parser.add_argument("--query", dest="queries", action="append", default=None)
    parser.add_argument("--query-wait-ms", type=int, default=250)
    parser.add_argument("--body-snippet-chars", type=int, default=4000)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    return parser.parse_args()


def main() -> None:
    print(json.dumps(asyncio.run(probe(parse_args())), ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
