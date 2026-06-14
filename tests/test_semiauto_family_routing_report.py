# -*- coding: utf-8 -*-
"""Tests for semi-auto sample and family routing."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_family_routing_report import build_family_routing_report


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_family_routing_moves_dog_toy_blocker_to_review_queue(tmp_path):
    acceptance_report_path = tmp_path / "operator_acceptance_report.json"
    gap_report_path = tmp_path / "guarded_dry_run_candidate_gap_report.json"
    output_path = tmp_path / "semiauto_family_routing_report.json"
    _write_json(
        acceptance_report_path,
        {
            "sample_count": 12,
            "global_blockers": ["no_guarded_dry_run_candidate"],
            "candidate_queue": {
                "queues": {
                    "recommend": [{"product_id": 7}, {"product_id": 8}],
                    "needs_repair": [
                        {"product_id": 5},
                        {"product_id": 3},
                        {"product_id": 4},
                        {"product_id": 12},
                        {"product_id": 14},
                        {"product_id": 9},
                        {"product_id": 11},
                        {"product_id": 13},
                        {"product_id": 10},
                    ],
                    "reject": [{"product_id": 6}],
                }
            },
        },
    )
    _write_json(
        gap_report_path,
        {
            "candidates": [
                {
                    "product_id": 7,
                    "description_category_id": "17028968",
                    "type_id": "95238",
                    "gap_classes": ["rejected_category_type_pair"],
                },
                {
                    "product_id": 8,
                    "description_category_id": "17028968",
                    "type_id": "95238",
                    "gap_classes": [
                        "rejected_category_type_pair",
                        "price_fact",
                        "weight_fact",
                        "dimension_facts",
                    ],
                },
            ]
        },
    )

    report = build_family_routing_report(
        acceptance_report_path=acceptance_report_path,
        gap_report_path=gap_report_path,
        output_path=output_path,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "blocked_but_routable"
    assert saved["route_counts"] == {
        "ready_for_guarded_dry_run": 0,
        "category_evidence_review": 2,
        "product_fact_repair": 1,
        "operator_repair": 9,
        "reject": 1,
    }
    assert saved["routes"]["category_evidence_review"] == [7, 8]
    assert saved["routes"]["product_fact_repair"] == [8]
    assert saved["routes"]["operator_repair"] == [5, 3, 4, 12, 14, 9, 11, 13, 10]
    assert saved["routes"]["reject"] == [6]
    assert saved["family_review_queue"] == [
        {
            "family_key": "\u0438\u0433\u0440\u0443\u0448\u043a\u0430_\u0441\u043e\u0431\u0430\u043a",
            "affected_product_ids": [7, 8],
            "blocker": "category_type_pair_rejected_by_ozon_import",
            "rejected_pair": {"description_category_id": "17028968", "type_id": "95238"},
            "can_promote_mapping": False,
            "forbidden_reuse": True,
            "next_action": "collect_official_dog_toy_xls_or_online_table_pair",
        }
    ]
    assert saved["product_fact_repair_queue"] == [
        {
            "product_id": 8,
            "missing_facts": ["price_fact", "weight_fact", "dimension_facts"],
            "next_action": "repair_missing_commercial_or_logistics_facts_locally",
        }
    ]
    assert saved["bad_pairs_not_recommended"] == [
        {"description_category_id": "17028968", "type_id": "95238"}
    ]
    assert all(value is False for value in saved["safety_flags"].values())
