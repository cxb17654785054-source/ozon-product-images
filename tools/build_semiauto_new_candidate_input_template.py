# -*- coding: utf-8 -*-
"""Build a read-only input template for the next semi-auto 1688 candidate batch."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DEFAULT_BRIEF_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_collection_brief.json"
)
DEFAULT_OUTPUT_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_input_template.json"
)

SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "account_write_performed": False,
    "final_upload_performed": False,
    "db_write_performed": False,
    "api_key_or_cookie_read": False,
    "seller_backend_browsed": False,
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _build_candidate_slot(index: int, keyword: str) -> dict[str, Any]:
    return {
        "slot": index,
        "target_keyword_ru": keyword,
        "name": "",
        "category": "",
        "price_cny": None,
        "weight_g": None,
        "length_cm": None,
        "width_cm": None,
        "height_cm": None,
        "supplier": "",
        "url_1688": "",
        "main_image": "",
        "images": [],
        "description": "",
        "sales_count": None,
        "sku_options": [],
        "sku_prices": [],
        "sku_weights": [],
        "source_notes": "",
    }


def build_semiauto_new_candidate_input_template(
    brief_path: Path = DEFAULT_BRIEF_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Create empty 1688 candidate slots from the collection brief without writing product data."""
    brief = _read_json(brief_path)
    minimum_new_products = int(brief.get("minimum_new_products") or 12)
    keyword_targets = brief.get("keyword_targets") or []
    keywords = [item["keyword"] for item in keyword_targets if item.get("keyword")]
    if not keywords:
        keywords = ["pet supplies non-FM004 candidate"]

    candidates = [
        _build_candidate_slot(index=idx + 1, keyword=keywords[idx % len(keywords)])
        for idx in range(minimum_new_products)
    ]
    template = {
        "generated_at": _utc_now(),
        "status": "awaiting_real_1688_candidate_facts",
        "read_only": True,
        "source_collection_brief": str(brief_path),
        "candidate_count": len(candidates),
        "excluded_old_product_ids": brief.get("excluded_old_product_ids") or [],
        "required_product_facts": brief.get("required_product_facts") or [],
        "must_not_use_forbidden_pair": brief.get("must_not_use_forbidden_pair") or {},
        "candidates": candidates,
        "next_validation_step": (
            "fill candidates with real 1688 facts, then validate before any database import or operator acceptance"
        ),
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(output_path, template)
    return template


def main() -> int:
    parser = argparse.ArgumentParser(description="Build read-only semi-auto 1688 candidate input template.")
    parser.add_argument("--brief", type=Path, default=DEFAULT_BRIEF_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    template = build_semiauto_new_candidate_input_template(brief_path=args.brief, output_path=args.output)
    print(
        json.dumps(
            {
                "status": template["status"],
                "candidate_count": template["candidate_count"],
                "read_only": template["read_only"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
