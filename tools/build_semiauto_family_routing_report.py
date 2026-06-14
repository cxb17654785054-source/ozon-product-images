# -*- coding: utf-8 -*-
"""Build a read-only routing report for semi-auto sample and family blockers."""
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
DEFAULT_GAP_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/guarded_dry_run_candidate_gap_report.json"
)
DEFAULT_OUTPUT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_family_routing_report.json"
)
REJECTED_CATEGORY_TYPE_PAIRS = {("17028968", "95238")}
PRODUCT_FACT_GAP_CLASSES = {"price_fact", "weight_fact", "dimension_facts", "logistics_facts"}
FAMILY_KEY_BY_REJECTED_PAIR = {
    ("17028968", "95238"): "\u0438\u0433\u0440\u0443\u0448\u043a\u0430_\u0441\u043e\u0431\u0430\u043a",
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


def _queue_product_ids(acceptance_report: dict[str, Any], queue_name: str) -> list[int]:
    queues = ((acceptance_report.get("candidate_queue") or {}).get("queues") or {})
    product_ids: list[int] = []
    for item in queues.get(queue_name) or []:
        product_id = item.get("product_id")
        if product_id is None:
            continue
        product_ids.append(int(product_id))
    return product_ids


def _gap_by_product(gap_report: dict[str, Any]) -> dict[int, dict[str, Any]]:
    indexed: dict[int, dict[str, Any]] = {}
    for item in gap_report.get("candidates") or []:
        product_id = item.get("product_id")
        if product_id is None:
            continue
        indexed[int(product_id)] = item
    return indexed


def _pair_from_gap(item: dict[str, Any]) -> tuple[str | None, str | None]:
    category_id = item.get("description_category_id")
    type_id = item.get("type_id")
    return (
        str(category_id) if category_id not in (None, "") else None,
        str(type_id) if type_id not in (None, "") else None,
    )


def _missing_product_facts(gap_item: dict[str, Any]) -> list[str]:
    gap_classes = [str(item) for item in gap_item.get("gap_classes") or []]
    return [item for item in gap_classes if item in PRODUCT_FACT_GAP_CLASSES]


def _build_family_review_queue(gap_items: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[int]] = {}
    for product_id, item in gap_items.items():
        pair = _pair_from_gap(item)
        gap_classes = [str(value) for value in item.get("gap_classes") or []]
        if pair not in REJECTED_CATEGORY_TYPE_PAIRS or "rejected_category_type_pair" not in gap_classes:
            continue
        grouped.setdefault((pair[0] or "", pair[1] or ""), []).append(product_id)

    queue: list[dict[str, Any]] = []
    for pair, product_ids in sorted(grouped.items(), key=lambda value: value[0]):
        queue.append(
            {
                "family_key": FAMILY_KEY_BY_REJECTED_PAIR.get(pair, "unknown_family"),
                "affected_product_ids": sorted(set(product_ids)),
                "blocker": "category_type_pair_rejected_by_ozon_import",
                "rejected_pair": {
                    "description_category_id": pair[0],
                    "type_id": pair[1],
                },
                "can_promote_mapping": False,
                "forbidden_reuse": True,
                "next_action": "collect_official_dog_toy_xls_or_online_table_pair",
            }
        )
    return queue


def _build_product_fact_repair_queue(gap_items: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    queue = []
    for product_id, item in sorted(gap_items.items()):
        missing_facts = _missing_product_facts(item)
        if not missing_facts:
            continue
        queue.append(
            {
                "product_id": product_id,
                "missing_facts": missing_facts,
                "next_action": "repair_missing_commercial_or_logistics_facts_locally",
            }
        )
    return queue


def build_family_routing_report(
    acceptance_report_path: Path = DEFAULT_ACCEPTANCE_REPORT,
    gap_report_path: Path = DEFAULT_GAP_REPORT,
    output_path: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    """Route the current 12-sample semi-auto batch without weakening any gate."""
    acceptance_report = _read_json(acceptance_report_path)
    gap_report = _read_json(gap_report_path)
    gap_items = _gap_by_product(gap_report)

    recommend_ids = _queue_product_ids(acceptance_report, "recommend")
    operator_repair_ids = _queue_product_ids(acceptance_report, "needs_repair")
    reject_ids = _queue_product_ids(acceptance_report, "reject")
    family_review_queue = _build_family_review_queue(gap_items)
    product_fact_repair_queue = _build_product_fact_repair_queue(gap_items)

    category_review_ids = sorted(
        {
            product_id
            for family in family_review_queue
            for product_id in family["affected_product_ids"]
        }
    )
    product_fact_repair_ids = [item["product_id"] for item in product_fact_repair_queue]
    ready_for_guarded_dry_run_ids = [
        product_id
        for product_id in recommend_ids
        if product_id not in category_review_ids and product_id not in product_fact_repair_ids
    ]

    route_counts = Counter(
        {
            "ready_for_guarded_dry_run": len(ready_for_guarded_dry_run_ids),
            "category_evidence_review": len(category_review_ids),
            "product_fact_repair": len(product_fact_repair_ids),
            "operator_repair": len(operator_repair_ids),
            "reject": len(reject_ids),
        }
    )
    status = "routable" if ready_for_guarded_dry_run_ids else "blocked_but_routable"
    report = {
        "generated_at": _utc_now(),
        "status": status,
        "read_only": True,
        "source_reports": {
            "operator_acceptance_report": str(acceptance_report_path),
            "guarded_dry_run_gap_report": str(gap_report_path),
        },
        "sample_count": acceptance_report.get("sample_count"),
        "global_blockers": acceptance_report.get("global_blockers") or [],
        "route_counts": dict(route_counts),
        "routes": {
            "ready_for_guarded_dry_run": ready_for_guarded_dry_run_ids,
            "category_evidence_review": category_review_ids,
            "product_fact_repair": product_fact_repair_ids,
            "operator_repair": operator_repair_ids,
            "reject": reject_ids,
        },
        "family_review_queue": family_review_queue,
        "product_fact_repair_queue": product_fact_repair_queue,
        "bad_pairs_not_recommended": [
            {"description_category_id": category_id, "type_id": type_id}
            for category_id, type_id in sorted(REJECTED_CATEGORY_TYPE_PAIRS)
        ],
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "final_upload_performed": False,
            "api_key_or_cookie_read": False,
            "seller_backend_browsed": False,
        },
        "next_action": "work_non_blocked_operator_repair_queue_and_keep_dog_toy_family_in_review_until_positive_pair_exists",
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build read-only semi-auto family routing report.")
    parser.add_argument("--acceptance-report", type=Path, default=DEFAULT_ACCEPTANCE_REPORT)
    parser.add_argument("--gap-report", type=Path, default=DEFAULT_GAP_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = build_family_routing_report(
        acceptance_report_path=args.acceptance_report,
        gap_report_path=args.gap_report,
        output_path=args.output,
    )
    print(json.dumps({"status": report["status"], "route_counts": report["route_counts"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
