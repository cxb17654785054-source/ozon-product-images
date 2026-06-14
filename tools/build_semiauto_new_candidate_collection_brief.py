# -*- coding: utf-8 -*-
"""Build a read-only collection brief for the next semi-auto candidate batch."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DEFAULT_REFILL_PLAN = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_candidate_refill_plan.json"
)
DEFAULT_DB = Path("data/ozon.db")
DEFAULT_JSON_OUTPUT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_collection_brief.json"
)
DEFAULT_MARKDOWN_OUTPUT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_collection_brief.md"
)

SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "account_write_performed": False,
    "final_upload_performed": False,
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
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _db_product_count(db_path: Path) -> int:
    if not db_path.exists():
        return 0
    with sqlite3.connect(db_path) as con:
        return int(con.execute("select count(*) from collected_products").fetchone()[0])


def _build_markdown(brief: dict[str, Any]) -> str:
    lines = [
        "# Semi-auto New Candidate Collection Brief",
        "",
        f"Status: {brief['status']}",
        f"Minimum new products: {brief['minimum_new_products']}",
        "",
        "Hard rules:",
        "- Collect new 1688 products only; do not recycle excluded old product IDs.",
        "- Every new product must have price, weight, dimensions, supplier identity, 1688 URL, and images.",
        "- Do not use forbidden pair 17028968/95238.",
        "- Do not publish, upload final tables, change price, stock, warehouse, or account settings.",
        "",
        "Keyword targets:",
        "",
    ]
    for item in brief["keyword_targets"]:
        lines.append(f"- {item['keyword']} | target_new_products: {item['target_new_products']}")
    lines.extend(
        [
            "",
            "Excluded old product IDs:",
            ", ".join(str(item) for item in brief["excluded_old_product_ids"]) or "none",
            "",
            "Validation command:",
            brief["validation_command"],
            "",
        ]
    )
    return "\n".join(lines)


def build_semiauto_new_candidate_collection_brief(
    refill_plan_path: Path = DEFAULT_REFILL_PLAN,
    db_path: Path = DEFAULT_DB,
    json_output_path: Path = DEFAULT_JSON_OUTPUT,
    markdown_output_path: Path = DEFAULT_MARKDOWN_OUTPUT,
) -> dict[str, Any]:
    """Create the local collection brief for refilling the exhausted candidate pool."""
    refill_plan = _read_json(refill_plan_path)
    minimum_new_products = int(refill_plan.get("new_candidate_requirements", {}).get("minimum_new_products") or 12)
    old_product_count = _db_product_count(db_path)
    keyword_targets = refill_plan.get("recommended_keyword_targets") or []
    per_keyword_target = max(1, minimum_new_products // max(1, len(keyword_targets)))
    targets = [
        {
            "keyword": item.get("keyword"),
            "source_product_ids": item.get("source_product_ids") or [],
            "target_new_products": per_keyword_target,
            "collection_source": "1688_local_collection",
        }
        for item in keyword_targets
        if item.get("keyword")
    ]
    if not targets:
        targets = [
            {
                "keyword": "pet supplies non-FM004 candidate",
                "source_product_ids": [],
                "target_new_products": minimum_new_products,
                "collection_source": "1688_local_collection",
            }
        ]

    excluded_ids = sorted(
        set(refill_plan.get("keep_in_family_evidence_review") or [])
        | set(refill_plan.get("keyword_or_family_recheck_product_ids") or [])
        | set(refill_plan.get("do_not_locally_repair_product_ids") or [])
    )
    brief = {
        "generated_at": _utc_now(),
        "status": "needs_external_collection" if old_product_count <= len(excluded_ids) else "local_inventory_may_exist",
        "read_only": True,
        "source_refill_plan": str(refill_plan_path),
        "db_path": str(db_path),
        "existing_collected_product_count": old_product_count,
        "excluded_old_product_ids": excluded_ids,
        "minimum_new_products": minimum_new_products,
        "keyword_targets": targets,
        "required_product_facts": [
            "price_fact",
            "weight_fact",
            "dimension_facts",
            "supplier_identity",
            "url_1688",
            "main_image_or_images",
        ],
        "must_not_use_forbidden_pair": {"description_category_id": "17028968", "type_id": "95238"},
        "acceptance_goal": {
            "target_ready_for_guarded_dry_run_count": refill_plan.get("target_ready_for_guarded_dry_run_count") or 1,
            "current_ready_for_guarded_dry_run_count": refill_plan.get("current_ready_for_guarded_dry_run_count") or 0,
        },
        "next_action": "collect_new_1688_products_then_run_operator_acceptance",
        "validation_command": refill_plan.get("validation_command"),
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(json_output_path, brief)
    markdown_output_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_output_path.write_text(_build_markdown(brief), encoding="utf-8")
    return brief


def main() -> int:
    parser = argparse.ArgumentParser(description="Build read-only semi-auto new candidate collection brief.")
    parser.add_argument("--refill-plan", type=Path, default=DEFAULT_REFILL_PLAN)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON_OUTPUT)
    parser.add_argument("--markdown-output", type=Path, default=DEFAULT_MARKDOWN_OUTPUT)
    args = parser.parse_args()
    brief = build_semiauto_new_candidate_collection_brief(
        refill_plan_path=args.refill_plan,
        db_path=args.db,
        json_output_path=args.json_output,
        markdown_output_path=args.markdown_output,
    )
    print(
        json.dumps(
            {
                "status": brief["status"],
                "existing_collected_product_count": brief["existing_collected_product_count"],
                "minimum_new_products": brief["minimum_new_products"],
                "keyword_target_count": len(brief["keyword_targets"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
