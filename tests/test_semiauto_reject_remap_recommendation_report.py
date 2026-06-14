# -*- coding: utf-8 -*-
"""Tests for semi-auto reject/remap recommendation report."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_reject_remap_recommendation_report import (
    build_reject_remap_recommendation_report,
)


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_reject_remap_report_splits_keyword_recheck_and_reject_candidates(tmp_path):
    priority_report_path = tmp_path / "operator_repair_prioritization_report.json"
    output_path = tmp_path / "reject_remap_recommendation_report.json"
    _write_json(
        priority_report_path,
        {
            "repair_items": [
                {
                    "product_id": 10,
                    "keyword": "игрушка кормушка для кошек",
                    "local_fix_score": 0,
                    "priority_band": "defer_external_market_recheck",
                    "blocker_codes": [
                        "risk_score_ozon_search_volume_failed",
                        "ozon_search_volume_below_configured_minimum",
                    ],
                    "repair_actions": ["requires_market_keyword_recheck"],
                },
                {
                    "product_id": 5,
                    "keyword": "когтеточка",
                    "local_fix_score": 0,
                    "priority_band": "low_priority_or_reject_review",
                    "blocker_codes": [
                        "profit_model_profit_below_configured_minimum",
                        "ozon_price_below_configured_market_band",
                    ],
                    "repair_actions": [
                        "review_price_against_existing_market_benchmark",
                        "recalculate_or_reject_unit_economics",
                    ],
                },
                {
                    "product_id": 9,
                    "keyword": "игрушка для кошек",
                    "local_fix_score": 7,
                    "priority_band": "low_priority_or_reject_review",
                    "blocker_codes": ["supplier_identity_missing"],
                    "repair_actions": ["repair_supplier_facts"],
                },
            ],
            "safety_flags": {
                "ozon_write_performed": False,
                "price_write_performed": False,
                "stock_write_performed": False,
                "warehouse_write_performed": False,
            },
        },
    )

    report = build_reject_remap_recommendation_report(
        priority_report_path=priority_report_path,
        output_path=output_path,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "reject_remap_recommended"
    assert saved["recommendation_counts"] == {
        "keyword_or_family_remap_recheck": 1,
        "reject_or_manual_economics_review": 1,
        "low_priority_reject_review": 1,
    }
    assert saved["recommendations"][0]["product_id"] == 10
    assert saved["recommendations"][0]["decision"] == "keyword_or_family_remap_recheck"
    assert saved["recommendations"][1]["decision"] == "reject_or_manual_economics_review"
    assert saved["recommendations"][2]["decision"] == "low_priority_reject_review"
    assert saved["safe_to_auto_promote_count"] == 0
    assert all(value is False for value in saved["safety_flags"].values())
