# -*- coding: utf-8 -*-
"""Tests for guarded dry-run candidate gap reporting."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_operator_acceptance_guarded_dry_run_gap_report import build_guarded_dry_run_gap_report


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_gap_report_keeps_acceptance_read_only_and_identifies_rejected_pair(tmp_path):
    report_path = tmp_path / "SEMIAUTO" / "operator_acceptance_report.json"
    _write_json(
        report_path,
        {
            "global_blockers": ["no_guarded_dry_run_candidate"],
            "sample_count": 12,
            "ready_for_preflight_count": 2,
            "ready_for_guarded_dry_run_count": 0,
            "candidate_queue": {
                "queues": {
                    "recommend": [
                        {"product_id": 7, "next_operator_action": "run_guarded_preflight"},
                        {"product_id": 8, "next_operator_action": "run_guarded_preflight"},
                    ]
                }
            },
            "items": [
                {
                    "product_id": 7,
                    "confidence_score": 92.7,
                    "ready_for_preflight": True,
                    "ready_for_guarded_dry_run": False,
                    "recommendation_evidence": {
                        "recommendation": "recommend",
                        "next_operator_action": "run_guarded_preflight",
                    },
                    "payload_preview": {
                        "offer_id": "LP-7",
                        "description_category_id": 17028968,
                        "type_id": 95238,
                    },
                    "preflight_report": {
                        "score": 98,
                        "quality_level": "MEDIUM",
                        "blockers": ["Rejected Ozon category/type pair 17028968/95238."],
                    },
                },
                {
                    "product_id": 8,
                    "confidence_score": 92.2,
                    "ready_for_preflight": True,
                    "ready_for_guarded_dry_run": False,
                    "recommendation_evidence": {
                        "recommendation": "recommend",
                        "next_operator_action": "run_guarded_preflight",
                    },
                    "payload_preview": {
                        "offer_id": "LP-8",
                        "description_category_id": 17028968,
                        "type_id": 95238,
                    },
                    "preflight_report": {
                        "score": 88,
                        "quality_level": "MEDIUM",
                        "blockers": [
                            "Rejected Ozon category/type pair 17028968/95238.",
                            "缺少价格、重量或尺寸",
                        ],
                    },
                },
            ],
        },
    )

    report = build_guarded_dry_run_gap_report(acceptance_report_path=report_path)

    saved = json.loads((report_path.parent / "guarded_dry_run_candidate_gap_report.json").read_text(encoding="utf-8"))
    assert saved["read_only"] is True
    assert saved["summary"]["ready_for_guarded_dry_run_count"] == 0
    assert saved["summary"]["closest_candidate_product_id"] == 7
    assert saved["gap_class_counts"]["rejected_category_type_pair"] == 2
    assert saved["gap_class_counts"]["price_fact"] == 1
    assert saved["gap_class_counts"]["weight_fact"] == 1
    assert saved["gap_class_counts"]["dimension_facts"] == 1
    assert saved["candidates"][0]["product_id"] == 7
    assert saved["candidates"][0]["next_action"] == "collect_safe_category_type_pair_before_guarded_dry_run"
    assert saved["candidates"][1]["next_action"] == (
        "collect_safe_category_type_pair_then_repair_missing_commercial_or_logistics_facts"
    )
    assert report["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
        "seller_backend_browsed": False,
        "api_key_or_cookie_read": False,
    }
