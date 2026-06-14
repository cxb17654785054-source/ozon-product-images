# -*- coding: utf-8 -*-
"""Build a read-only priority report for semi-auto operator repair items."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DEFAULT_ACCEPTANCE_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/operator_acceptance_report.json"
)
DEFAULT_ROUTING_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_family_routing_report.json"
)
DEFAULT_OUTPUT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/operator_repair_prioritization_report.json"
)

LOCAL_REPAIR_ACTIONS = {
    "profit_model_sell_price_missing": "repair_local_sell_price",
    "ozon_sell_price_missing": "repair_local_sell_price",
    "profit_model_logistics_cost_missing": "repair_local_logistics_cost",
    "risk_score_logistics_risk": "repair_local_logistics_facts",
    "content_difficulty_keyword_alignment_failed": "repair_russian_keyword_alignment",
    "content_difficulty_compliance_failed": "repair_content_compliance",
    "risk_score_compliance_blockers": "repair_content_compliance",
    "supplier_identity_missing": "repair_supplier_facts",
    "supplier_1688_detail_url_invalid": "repair_supplier_facts",
}

MARKET_BENCHMARK_ACTIONS = {
    "ozon_price_below_configured_market_band": "review_price_against_existing_market_benchmark",
    "ozon_price_above_configured_market_band": "review_price_against_existing_market_benchmark",
    "risk_score_ozon_price_band_failed": "review_price_against_existing_market_benchmark",
    "blue_ocean_ozon_price_band_failed": "review_price_against_existing_market_benchmark",
}

HARD_ECONOMICS_CODES = {
    "profit_model_profit_below_configured_minimum",
    "profit_model_margin_below_configured_minimum",
    "risk_score_profit_model_failed",
    "blue_ocean_profit_model_failed",
}

EXTERNAL_EVIDENCE_CODES = {
    "risk_score_ozon_search_volume_failed",
    "blue_ocean_ozon_search_volume_failed",
    "ozon_search_volume_below_configured_minimum",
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


def _entries_by_product_id(acceptance_report: dict[str, Any]) -> dict[int, dict[str, Any]]:
    entries: dict[int, dict[str, Any]] = {}
    queues = ((acceptance_report.get("candidate_queue") or {}).get("queues") or {})
    for group in queues.values():
        for item in group or []:
            product_id = item.get("product_id")
            if product_id is not None:
                entries[int(product_id)] = item
    return entries


def _ordered_repair_ids(routing_report: dict[str, Any]) -> list[int]:
    routes = routing_report.get("routes") or {}
    excluded = set(routes.get("category_evidence_review") or [])
    excluded.update(routes.get("reject") or [])
    return [
        int(product_id)
        for product_id in routes.get("operator_repair") or []
        if int(product_id) not in excluded
    ]


def _unique(values: list[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _repair_actions(blocker_codes: list[str]) -> list[str]:
    actions = []
    for code in blocker_codes:
        if code in LOCAL_REPAIR_ACTIONS:
            actions.append(LOCAL_REPAIR_ACTIONS[code])
        if code in MARKET_BENCHMARK_ACTIONS:
            actions.append(MARKET_BENCHMARK_ACTIONS[code])
        if code in HARD_ECONOMICS_CODES:
            actions.append("recalculate_or_reject_unit_economics")
        if code in EXTERNAL_EVIDENCE_CODES:
            actions.append("requires_market_keyword_recheck")
    return _unique(actions) or ["operator_manual_triage"]


def _local_fix_score(entry: dict[str, Any], actions: list[str]) -> int:
    score = int(float(entry.get("confidence_score") or 0))
    blocker_codes = set(entry.get("blocker_codes") or [])
    score += 10 * sum(1 for action in actions if action.startswith("repair_local_"))
    score += 5 if "repair_russian_keyword_alignment" in actions else 0
    score -= 18 * len(blocker_codes.intersection(HARD_ECONOMICS_CODES))
    score -= 25 * len(blocker_codes.intersection(EXTERNAL_EVIDENCE_CODES))
    score -= 4 * len(entry.get("failed_gates") or [])
    return max(score, 0)


def _priority_band(score: int, blocker_codes: list[str]) -> str:
    if set(blocker_codes).intersection(EXTERNAL_EVIDENCE_CODES):
        return "defer_external_market_recheck"
    if score >= 45:
        return "local_repair_first"
    if score >= 25:
        return "manual_economics_review"
    return "low_priority_or_reject_review"


def _build_repair_item(product_id: int, entry: dict[str, Any]) -> dict[str, Any]:
    blocker_codes = [str(code) for code in entry.get("blocker_codes") or []]
    actions = _repair_actions(blocker_codes)
    score = _local_fix_score(entry, actions)
    return {
        "product_id": product_id,
        "name": entry.get("name"),
        "keyword": entry.get("keyword"),
        "recommendation": entry.get("recommendation"),
        "confidence_score": entry.get("confidence_score") or 0,
        "risk_score": entry.get("risk_score") or 0,
        "failed_gates": entry.get("failed_gates") or [],
        "blocker_codes": blocker_codes,
        "repair_actions": actions,
        "local_fix_score": score,
        "priority_band": _priority_band(score, blocker_codes),
        "write_scope": "local_report_only",
    }


def build_operator_repair_prioritization_report(
    acceptance_report_path: Path = DEFAULT_ACCEPTANCE_REPORT,
    routing_report_path: Path = DEFAULT_ROUTING_REPORT,
    output_path: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    """Prioritize non-family operator repairs without weakening dry-run gates."""
    acceptance_report = _read_json(acceptance_report_path)
    routing_report = _read_json(routing_report_path)
    entries = _entries_by_product_id(acceptance_report)
    operator_repair_ids = _ordered_repair_ids(routing_report)
    repair_items = [
        _build_repair_item(product_id, entries[product_id])
        for product_id in operator_repair_ids
        if product_id in entries
    ]
    repair_items.sort(
        key=lambda item: (
            item["priority_band"] != "local_repair_first",
            -int(item["local_fix_score"]),
            item["product_id"],
        )
    )
    report = {
        "generated_at": _utc_now(),
        "status": "operator_repair_prioritized" if repair_items else "no_operator_repair_items",
        "read_only": True,
        "source_reports": {
            "operator_acceptance_report": str(acceptance_report_path),
            "semiauto_family_routing_report": str(routing_report_path),
        },
        "excluded_product_ids": {
            "category_evidence_review": routing_report.get("routes", {}).get("category_evidence_review") or [],
            "reject": routing_report.get("routes", {}).get("reject") or [],
        },
        "operator_repair_product_ids": operator_repair_ids,
        "repair_item_count": len(repair_items),
        "priority_counts": {
            band: sum(1 for item in repair_items if item["priority_band"] == band)
            for band in [
                "local_repair_first",
                "manual_economics_review",
                "defer_external_market_recheck",
                "low_priority_or_reject_review",
            ]
        },
        "repair_items": repair_items,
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
        "next_action": "repair_highest_priority_local_items_then_rerun_operator_acceptance",
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build read-only operator repair prioritization report.")
    parser.add_argument("--acceptance-report", type=Path, default=DEFAULT_ACCEPTANCE_REPORT)
    parser.add_argument("--routing-report", type=Path, default=DEFAULT_ROUTING_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = build_operator_repair_prioritization_report(
        acceptance_report_path=args.acceptance_report,
        routing_report_path=args.routing_report,
        output_path=args.output,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "repair_item_count": report["repair_item_count"],
                "priority_counts": report["priority_counts"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
