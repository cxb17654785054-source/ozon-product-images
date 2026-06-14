# -*- coding: utf-8 -*-
"""Tests for semi-auto candidate refill planning."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_candidate_refill_plan import build_semiauto_candidate_refill_plan


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_candidate_refill_plan_marks_exhausted_pool_and_preserves_blocked_family_queue(tmp_path):
    acceptance_report_path = tmp_path / "operator_acceptance_report.json"
    family_report_path = tmp_path / "semiauto_family_routing_report.json"
    reject_remap_report_path = tmp_path / "reject_remap_recommendation_report.json"
    broad_remap_report_path = tmp_path / "fm004_pet_supplies_broad_remap_report_read_only.json"
    output_path = tmp_path / "semiauto_candidate_refill_plan.json"

    _write_json(
        acceptance_report_path,
        {
            "candidate_queue": {
                "queues": {
                    "recommend": [
                        {"product_id": 7, "keyword": "игрушка для собак"},
                        {"product_id": 8, "keyword": "игрушка для собак"},
                    ],
                    "needs_repair": [
                        {"product_id": 10, "keyword": "игрушка кормушка для кошек"},
                        {"product_id": 11, "keyword": "игрушка для кошек"},
                        {"product_id": 12, "keyword": "宠物玩具"},
                    ],
                    "reject": [{"product_id": 6, "keyword": "когтеточка"}],
                }
            }
        },
    )
    _write_json(
        family_report_path,
        {
            "route_counts": {"ready_for_guarded_dry_run": 0},
            "routes": {
                "category_evidence_review": [7, 8],
                "reject": [6],
            },
        },
    )
    _write_json(
        reject_remap_report_path,
        {
            "safe_to_auto_promote_count": 0,
            "recommendations": [
                {"product_id": 10, "decision": "keyword_or_family_remap_recheck"},
                {"product_id": 11, "decision": "reject_or_manual_economics_review"},
            ],
        },
    )
    _write_json(
        broad_remap_report_path,
        {
            "bucket_counts": {
                "safe_remap_candidate": 0,
                "needs_template_validation": 0,
                "reject_remap_candidate": 168,
            }
        },
    )

    report = build_semiauto_candidate_refill_plan(
        acceptance_report_path=acceptance_report_path,
        family_routing_report_path=family_report_path,
        reject_remap_report_path=reject_remap_report_path,
        broad_remap_report_path=broad_remap_report_path,
        output_path=output_path,
        refill_batch_size=12,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "refill_required"
    assert saved["old_sample_pool_exhausted"] is True
    assert saved["keep_in_family_evidence_review"] == [7, 8]
    assert saved["keyword_or_family_recheck_product_ids"] == [10]
    assert saved["do_not_locally_repair_product_ids"] == [6, 11]
    assert saved["recommended_keyword_targets"] == [
        {
            "keyword": "игрушка кормушка для кошек",
            "source_product_ids": [10],
            "reason": "source_keyword_from_existing_non_rejected_queue",
        }
    ]
    assert saved["new_candidate_requirements"]["minimum_new_products"] == 12
    assert saved["new_candidate_requirements"]["must_not_use_forbidden_pair"] == {
        "description_category_id": "17028968",
        "type_id": "95238",
    }
    assert all(value is False for value in saved["safety_flags"].values())
