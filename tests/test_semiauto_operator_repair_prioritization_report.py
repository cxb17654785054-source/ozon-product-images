# -*- coding: utf-8 -*-
"""Tests for semi-auto operator repair prioritization."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_operator_repair_prioritization_report import (
    build_operator_repair_prioritization_report,
)


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_operator_repair_priority_filters_family_review_and_reject_items(tmp_path):
    acceptance_report_path = tmp_path / "operator_acceptance_report.json"
    routing_report_path = tmp_path / "semiauto_family_routing_report.json"
    output_path = tmp_path / "operator_repair_prioritization_report.json"

    _write_json(
        acceptance_report_path,
        {
            "candidate_queue": {
                "queues": {
                    "recommend": [{"product_id": 7}, {"product_id": 8}],
                    "needs_repair": [
                        {
                            "product_id": 5,
                            "name": "local first",
                            "keyword": "когтеточка",
                            "recommendation": "needs_repair",
                            "confidence_score": 89.6,
                            "risk_score": 21,
                            "failed_gates": ["ozon_price_band", "profit_model"],
                            "blocker_codes": [
                                "risk_score_ozon_price_band_failed",
                                "profit_model_profit_below_configured_minimum",
                                "ozon_price_below_configured_market_band",
                            ],
                        },
                        {
                            "product_id": 10,
                            "name": "external keyword recheck",
                            "keyword": "игрушка кормушка для кошек",
                            "recommendation": "needs_repair",
                            "confidence_score": 31.96,
                            "risk_score": 0,
                            "failed_gates": ["ozon_search_volume", "ozon_price_band"],
                            "blocker_codes": [
                                "risk_score_ozon_search_volume_failed",
                                "ozon_search_volume_below_configured_minimum",
                                "ozon_sell_price_missing",
                            ],
                        },
                    ],
                    "reject": [{"product_id": 6}],
                }
            }
        },
    )
    _write_json(
        routing_report_path,
        {
            "routes": {
                "category_evidence_review": [7, 8],
                "operator_repair": [5, 10],
                "reject": [6],
            }
        },
    )

    report = build_operator_repair_prioritization_report(
        acceptance_report_path=acceptance_report_path,
        routing_report_path=routing_report_path,
        output_path=output_path,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "operator_repair_prioritized"
    assert saved["operator_repair_product_ids"] == [5, 10]
    assert saved["excluded_product_ids"]["category_evidence_review"] == [7, 8]
    assert saved["excluded_product_ids"]["reject"] == [6]
    assert saved["repair_item_count"] == 2
    assert [item["product_id"] for item in saved["repair_items"]] == [5, 10]
    assert saved["repair_items"][0]["priority_band"] == "local_repair_first"
    assert "review_price_against_existing_market_benchmark" in saved["repair_items"][0]["repair_actions"]
    assert saved["repair_items"][1]["priority_band"] == "defer_external_market_recheck"
    assert "requires_market_keyword_recheck" in saved["repair_items"][1]["repair_actions"]
    assert all(value is False for value in saved["safety_flags"].values())
