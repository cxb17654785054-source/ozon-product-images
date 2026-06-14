# -*- coding: utf-8 -*-
"""Build a read-only candidate refill plan after the current semi-auto sample pool stalls."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DEFAULT_ACCEPTANCE_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/operator_acceptance_report.json"
)
DEFAULT_FAMILY_ROUTING_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_family_routing_report.json"
)
DEFAULT_REJECT_REMAP_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/reject_remap_recommendation_report.json"
)
DEFAULT_BROAD_REMAP_REPORT = Path("data/research/fm004_pet_supplies_broad_remap_report_read_only.json")
DEFAULT_OUTPUT = Path("data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_candidate_refill_plan.json")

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


def _queue_items(acceptance_report: dict[str, Any], queue_name: str) -> list[dict[str, Any]]:
    queues = acceptance_report.get("candidate_queue", {}).get("queues", {})
    return list(queues.get(queue_name) or [])


def _recommend_keyword_targets(acceptance_report: dict[str, Any], excluded_ids: set[int]) -> list[dict[str, Any]]:
    items = _queue_items(acceptance_report, "recommend") + _queue_items(acceptance_report, "needs_repair")
    keyword_counts: Counter[str] = Counter()
    product_ids_by_keyword: dict[str, list[int]] = {}
    for item in items:
        product_id = int(item.get("product_id") or 0)
        keyword = str(item.get("keyword") or "").strip()
        if not product_id or product_id in excluded_ids or not keyword:
            continue
        if any("\u4e00" <= char <= "\u9fff" for char in keyword):
            continue
        keyword_counts[keyword] += 1
        product_ids_by_keyword.setdefault(keyword, []).append(product_id)

    return [
        {
            "keyword": keyword,
            "source_product_ids": product_ids_by_keyword[keyword],
            "reason": "source_keyword_from_existing_non_rejected_queue",
        }
        for keyword, _count in keyword_counts.most_common()
    ]


def build_semiauto_candidate_refill_plan(
    acceptance_report_path: Path = DEFAULT_ACCEPTANCE_REPORT,
    family_routing_report_path: Path = DEFAULT_FAMILY_ROUTING_REPORT,
    reject_remap_report_path: Path = DEFAULT_REJECT_REMAP_REPORT,
    broad_remap_report_path: Path = DEFAULT_BROAD_REMAP_REPORT,
    output_path: Path = DEFAULT_OUTPUT,
    target_ready_count: int = 1,
    refill_batch_size: int = 12,
) -> dict[str, Any]:
    """Plan the next local-only refill batch without promoting blocked items."""
    acceptance_report = _read_json(acceptance_report_path)
    family_report = _read_json(family_routing_report_path)
    reject_remap_report = _read_json(reject_remap_report_path)
    broad_remap_report = _read_json(broad_remap_report_path)

    ready_count = int(family_report.get("route_counts", {}).get("ready_for_guarded_dry_run") or 0)
    family_review_ids = {int(item) for item in family_report.get("routes", {}).get("category_evidence_review") or []}
    reject_ids = {int(item) for item in family_report.get("routes", {}).get("reject") or []}
    economic_reject_ids = {
        int(item.get("product_id"))
        for item in reject_remap_report.get("recommendations") or []
        if item.get("decision") == "reject_or_manual_economics_review" and item.get("product_id") is not None
    }
    keyword_recheck_ids = {
        int(item.get("product_id"))
        for item in reject_remap_report.get("recommendations") or []
        if item.get("decision") == "keyword_or_family_remap_recheck" and item.get("product_id") is not None
    }
    exhausted_ids = sorted(reject_ids | economic_reject_ids)
    excluded_for_refill = set(exhausted_ids) | family_review_ids

    broad_counts = broad_remap_report.get("bucket_counts") or {}
    old_pool_exhausted = (
        ready_count < target_ready_count
        and int(broad_counts.get("safe_remap_candidate") or 0) == 0
        and int(broad_counts.get("needs_template_validation") or 0) == 0
        and int(reject_remap_report.get("safe_to_auto_promote_count") or 0) == 0
    )

    keyword_targets = _recommend_keyword_targets(acceptance_report, excluded_for_refill)
    plan = {
        "generated_at": _utc_now(),
        "status": "refill_required" if old_pool_exhausted else "local_repairs_remain",
        "read_only": True,
        "source_reports": {
            "operator_acceptance_report": str(acceptance_report_path),
            "semiauto_family_routing_report": str(family_routing_report_path),
            "reject_remap_recommendation_report": str(reject_remap_report_path),
            "fm004_pet_supplies_broad_remap_report": str(broad_remap_report_path),
        },
        "target_ready_for_guarded_dry_run_count": target_ready_count,
        "current_ready_for_guarded_dry_run_count": ready_count,
        "old_sample_pool_exhausted": old_pool_exhausted,
        "refill_batch_size": refill_batch_size,
        "keep_in_family_evidence_review": sorted(family_review_ids),
        "keyword_or_family_recheck_product_ids": sorted(keyword_recheck_ids),
        "do_not_locally_repair_product_ids": exhausted_ids,
        "recommended_keyword_targets": keyword_targets,
        "new_candidate_requirements": {
            "minimum_new_products": refill_batch_size,
            "must_have_price_fact": True,
            "must_have_weight_fact": True,
            "must_have_dimension_facts": True,
            "must_have_supplier_identity": True,
            "must_have_non_misleading_family_mapping_or_review_queue": True,
            "must_not_use_forbidden_pair": {"description_category_id": "17028968", "type_id": "95238"},
            "must_not_write_inventory_or_warehouse": True,
        },
        "next_action": "collect_new_candidates_and_run_local_operator_acceptance_dry_run",
        "validation_command": (
            "C:\\Users\\cxb17\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe "
            "tools\\run_operator_acceptance.py --output-dir data\\operator_acceptance\\<NEW_RUN_ID>"
        ),
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(output_path, plan)
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description="Build read-only semi-auto candidate refill plan.")
    parser.add_argument("--acceptance-report", type=Path, default=DEFAULT_ACCEPTANCE_REPORT)
    parser.add_argument("--family-routing-report", type=Path, default=DEFAULT_FAMILY_ROUTING_REPORT)
    parser.add_argument("--reject-remap-report", type=Path, default=DEFAULT_REJECT_REMAP_REPORT)
    parser.add_argument("--broad-remap-report", type=Path, default=DEFAULT_BROAD_REMAP_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--target-ready-count", type=int, default=1)
    parser.add_argument("--refill-batch-size", type=int, default=12)
    args = parser.parse_args()
    report = build_semiauto_candidate_refill_plan(
        acceptance_report_path=args.acceptance_report,
        family_routing_report_path=args.family_routing_report,
        reject_remap_report_path=args.reject_remap_report,
        broad_remap_report_path=args.broad_remap_report,
        output_path=args.output,
        target_ready_count=args.target_ready_count,
        refill_batch_size=args.refill_batch_size,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "old_sample_pool_exhausted": report["old_sample_pool_exhausted"],
                "current_ready_for_guarded_dry_run_count": report["current_ready_for_guarded_dry_run_count"],
                "minimum_new_products": report["new_candidate_requirements"]["minimum_new_products"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
