# -*- coding: utf-8 -*-
"""Build a read-only reject/remap recommendation report for semi-auto repair items."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DEFAULT_PRIORITY_REPORT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/operator_repair_prioritization_report.json"
)
DEFAULT_OUTPUT = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/reject_remap_recommendation_report.json"
)

EXTERNAL_MARKET_CODES = {
    "risk_score_ozon_search_volume_failed",
    "blue_ocean_ozon_search_volume_failed",
    "ozon_search_volume_below_configured_minimum",
}
HARD_ECONOMICS_CODES = {
    "profit_model_profit_below_configured_minimum",
    "profit_model_margin_below_configured_minimum",
    "risk_score_profit_model_failed",
    "blue_ocean_profit_model_failed",
    "ozon_price_below_configured_market_band",
    "ozon_price_above_configured_market_band",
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


def _decision(item: dict[str, Any]) -> str:
    blocker_codes = set(item.get("blocker_codes") or [])
    repair_actions = set(item.get("repair_actions") or [])
    priority_band = str(item.get("priority_band") or "")
    local_fix_score = int(float(item.get("local_fix_score") or 0))

    if blocker_codes.intersection(EXTERNAL_MARKET_CODES) or "requires_market_keyword_recheck" in repair_actions:
        return "keyword_or_family_remap_recheck"
    if blocker_codes.intersection(HARD_ECONOMICS_CODES) and local_fix_score < 25:
        return "reject_or_manual_economics_review"
    if priority_band == "low_priority_or_reject_review":
        return "low_priority_reject_review"
    return "manual_review_keep_candidate"


def _next_action(decision: str) -> str:
    return {
        "keyword_or_family_remap_recheck": "recheck_market_keyword_or_non_misleading_family_mapping",
        "reject_or_manual_economics_review": "reject_unless_manual_unit_economics_can_be_proven",
        "low_priority_reject_review": "move_to_low_priority_reject_queue",
        "manual_review_keep_candidate": "manual_review_before_any_local_repair",
    }[decision]


def _build_recommendation(item: dict[str, Any]) -> dict[str, Any]:
    decision = _decision(item)
    return {
        "product_id": item.get("product_id"),
        "keyword": item.get("keyword"),
        "priority_band": item.get("priority_band"),
        "local_fix_score": item.get("local_fix_score") or 0,
        "decision": decision,
        "next_action": _next_action(decision),
        "blocker_codes": item.get("blocker_codes") or [],
        "repair_actions": item.get("repair_actions") or [],
        "write_scope": "local_report_only",
    }


def build_reject_remap_recommendation_report(
    priority_report_path: Path = DEFAULT_PRIORITY_REPORT,
    output_path: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    """Recommend reject/remap routing without promoting any item to guarded dry-run."""
    priority_report = _read_json(priority_report_path)
    recommendations = [_build_recommendation(item) for item in priority_report.get("repair_items") or []]
    counts = Counter(item["decision"] for item in recommendations)
    ordered_counts = {
        key: counts.get(key, 0)
        for key in [
            "keyword_or_family_remap_recheck",
            "reject_or_manual_economics_review",
            "low_priority_reject_review",
            "manual_review_keep_candidate",
        ]
        if counts.get(key, 0)
    }
    report = {
        "generated_at": _utc_now(),
        "status": "reject_remap_recommended" if recommendations else "no_repair_items",
        "read_only": True,
        "source_reports": {"operator_repair_prioritization_report": str(priority_report_path)},
        "recommendation_count": len(recommendations),
        "recommendation_counts": ordered_counts,
        "safe_to_auto_promote_count": 0,
        "recommendations": recommendations,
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
        "next_action": "reject_or_remap_low_probability_items_before_attempting_more_local_repairs",
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build read-only semi-auto reject/remap recommendation report.")
    parser.add_argument("--priority-report", type=Path, default=DEFAULT_PRIORITY_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = build_reject_remap_recommendation_report(
        priority_report_path=args.priority_report,
        output_path=args.output,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "recommendation_count": report["recommendation_count"],
                "recommendation_counts": report["recommendation_counts"],
                "safe_to_auto_promote_count": report["safe_to_auto_promote_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
