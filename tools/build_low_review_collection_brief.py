# -*- coding: utf-8 -*-
"""Build a human sampling brief for low-review-moat refill evidence."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_PACKAGE_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "low_review_moat_refill_package.json"
)
DEFAULT_GAP_REPORT_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "landing_gap_report.json"
)
DEFAULT_MARKDOWN_OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "low_review_collection_brief.md"
)
DEFAULT_JSON_OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "operator_acceptance"
    / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    / "low_review_collection_brief.json"
)


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def _build_search_url(keyword: str) -> str:
    return f"https://www.ozon.ru/search/?text={quote(keyword)}"


def _build_items(package: dict[str, Any], gap_report: dict[str, Any]) -> list[dict[str, Any]]:
    missing_ids = {
        int(product_id)
        for product_id in gap_report.get("missing_real_evidence_product_ids") or []
        if isinstance(product_id, int)
    }
    items = []
    for item in package.get("collection_list") or []:
        if not isinstance(item, dict) or not isinstance(item.get("product_id"), int):
            continue
        product_id = int(item["product_id"])
        if missing_ids and product_id not in missing_ids:
            continue
        keyword = str(item.get("keyword") or "")
        items.append(
            {
                "product_id": product_id,
                "keyword": keyword,
                "ozon_search_url": _build_search_url(keyword),
                "sample_file": item.get("sample_template_path"),
                "required_samples": int(item.get("required_public_review_sample_size") or 3),
                "target_rating_min": float(item.get("target_rating_min") or 4.0),
                "target_review_count_max": int(item.get("target_review_count_max") or 1000),
                "status": "needs_real_public_ozon_product_samples",
            }
        )
    return items


def build_collection_brief(package: dict[str, Any], gap_report: dict[str, Any]) -> dict[str, Any]:
    items = _build_items(package, gap_report)
    return {
        "success": True,
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "collection_item_count": len(items),
        "can_proceed_to_import": False,
        "can_proceed_to_guarded_dry_run": False,
        "items": items,
        "input_contract": {
            "required_unique_ozon_product_urls_per_product": int(
                gap_report.get("required_samples_per_product") or 3
            ),
            "minimum_rating": float(gap_report.get("target_rating_min") or 4.0),
            "maximum_review_count": int(gap_report.get("target_review_count_max") or 1000),
            "real_publish_allowed": False,
            "price_write_allowed": False,
            "stock_write_allowed": False,
            "warehouse_write_allowed": False,
        },
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
    }


def _render_markdown(brief: dict[str, Any]) -> str:
    lines = [
        "# Low Review Collection Brief",
        "",
        "Purpose: collect real Ozon /product/ evidence for the current guarded dry-run blocker.",
        "",
        "Hard rules:",
        "- Use only real Ozon /product/ URLs.",
        "- Each product_id needs at least 3 unique product URLs.",
        "- Every sample must have rating >= 4.0 and review_count <= 1000.",
        "- Do not publish, change price, write stock, or change warehouse.",
        "",
        "## Items",
        "",
    ]
    for item in brief["items"]:
        lines.extend(
            [
                f"- product_id: {item['product_id']}",
                f"  keyword: {item['keyword']}",
                f"  search_url: {item['ozon_search_url']}",
                f"  sample_file: {item['sample_file']}",
                f"  required_samples: {item['required_samples']}",
                f"  rating_min: {item['target_rating_min']}",
                f"  review_count_max: {item['target_review_count_max']}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a human sampling brief for low-review refill evidence.")
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE_PATH)
    parser.add_argument("--gap-report", type=Path, default=DEFAULT_GAP_REPORT_PATH)
    parser.add_argument("--markdown-output", type=Path, default=DEFAULT_MARKDOWN_OUTPUT_PATH)
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON_OUTPUT_PATH)
    args = parser.parse_args(argv)

    try:
        package = _load_json(args.package)
        gap_report = _load_json(args.gap_report)
        brief = build_collection_brief(package, gap_report)
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_output.parent.mkdir(parents=True, exist_ok=True)
        args.json_output.write_text(json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        args.markdown_output.write_text(_render_markdown(brief), encoding="utf-8")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        result = {
            "success": False,
            "errors": [{"code": "LOW_REVIEW_COLLECTION_BRIEF_INPUT_INVALID", "message": str(exc)}],
            "read_only": True,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    print(json.dumps(brief, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
