# -*- coding: utf-8 -*-
"""Tests for candidate queue repair planning."""
from __future__ import annotations

import json

from app.services.candidate_queue_repair_planner import (
    build_candidate_repair_plan,
    read_latest_candidate_repair_plan,
)
from app.services.low_review_moat_replacement_planner import build_low_review_moat_replacement_plan


def test_candidate_repair_plan_keeps_batch_read_only_and_maps_evidence_requirements():
    queue_response = {
        "source_run": "LATEST",
        "source_report_path": "data/operator_acceptance/LATEST/operator_acceptance_report.json",
        "global_blockers": ["no_operator_accepted_product"],
        "candidate_queue": {
            "next_batch_product_ids": [5, 7],
            "top_repair_tasks": [
                {"action": "collect_review_rating_evidence", "count": 2, "product_ids": [5, 7]},
            ],
            "queues": {
                "recommend": [],
                "needs_repair": [
                    {
                        "product_id": 5,
                        "name": "sample",
                        "recommendation": "needs_repair",
                        "confidence_score": 89.6,
                        "risk_score": 28,
                        "failed_gates": ["ozon_price_band", "profit_model"],
                        "blocker_codes": [
                            "ozon_review_count_missing",
                            "ozon_rating_missing",
                            "profit_model_profit_below_configured_minimum",
                            "ozon_price_below_configured_market_band",
                        ],
                        "repair_suggestions": [
                            {"action": "collect_review_rating_evidence", "reason": "missing review evidence"},
                        ],
                    },
                    {
                        "product_id": 7,
                        "name": "sample 2",
                        "recommendation": "needs_repair",
                        "failed_gates": ["content_keyword_alignment"],
                        "blocker_codes": ["content_difficulty_keyword_alignment_failed"],
                        "repair_suggestions": [],
                    },
                ],
                "reject": [],
            },
        },
    }

    plan = build_candidate_repair_plan(queue_response)

    assert plan["read_only"] is True
    assert plan["ozon_write_performed"] is False
    assert plan["price_write_performed"] is False
    assert plan["stock_write_performed"] is False
    assert plan["repair_item_count"] == 2
    first_actions = [item["action"] for item in plan["repair_items"][0]["repair_actions"]]
    assert first_actions == [
        "collect_review_rating_evidence",
        "repair_profit_model",
        "repair_price_band",
    ]
    assert "至少 3 个唯一商品样本" in plan["repair_items"][0]["repair_actions"][0]["required_evidence"]
    assert plan["repair_items"][1]["repair_actions"][0]["action"] == "repair_content_keyword_alignment"
    assert plan["repair_items"][0]["status"] == "blocked_until_real_evidence_is_imported"


def test_latest_candidate_repair_plan_reads_newest_acceptance_artifact(tmp_path):
    older = tmp_path / "OLDER"
    latest = tmp_path / "LATEST"
    older.mkdir()
    latest.mkdir()
    report = {
        "generated_at": "2026-06-01T09:00:00Z",
        "candidate_queue": {
            "next_batch_product_ids": [3],
            "top_repair_tasks": [],
            "queues": {
                "recommend": [],
                "needs_repair": [
                    {
                        "product_id": 3,
                        "recommendation": "needs_repair",
                        "failed_gates": ["logistics"],
                        "blocker_codes": ["risk_score_logistics_risk"],
                        "repair_suggestions": [],
                    },
                ],
                "reject": [],
            },
        },
    }
    (older / "operator_acceptance_report.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-06-01T08:00:00Z",
                "candidate_queue": {"next_batch_product_ids": [], "queues": {}},
            }
        ),
        encoding="utf-8",
    )
    (latest / "operator_acceptance_report.json").write_text(json.dumps(report), encoding="utf-8")

    plan = read_latest_candidate_repair_plan(tmp_path)

    assert plan["source_run"] == "LATEST"
    assert plan["repair_items"][0]["repair_actions"][0]["action"] == "repair_logistics_facts"


def test_low_review_moat_replacement_plan_rejects_high_moat_and_outputs_refill_requirements():
    queue_response = {
        "source_run": "LATEST",
        "source_report_path": "data/operator_acceptance/LATEST/operator_acceptance_report.json",
        "global_blockers": ["no_operator_accepted_product"],
        "candidate_queue": {
            "next_batch_product_ids": [5, 7],
            "top_repair_tasks": [
                {"action": "collect_review_rating_evidence", "count": 2, "product_ids": [5, 7]},
            ],
            "queues": {
                "recommend": [],
                "needs_repair": [
                    {
                        "product_id": 5,
                        "name": "宠物玩具候选",
                        "keyword": "игрушка для кошек",
                        "recommendation": "needs_repair",
                        "failed_gates": ["ozon_review_risk"],
                        "blocker_codes": ["ozon_review_count_missing", "ozon_rating_missing"],
                        "repair_suggestions": [
                            {"action": "collect_review_rating_evidence", "reason": "missing review evidence"},
                        ],
                    },
                    {
                        "product_id": 7,
                        "name": "宠物饮水器候选",
                        "keyword": "поилка для собак",
                        "recommendation": "needs_repair",
                        "failed_gates": ["ozon_review_risk"],
                        "blocker_codes": ["ozon_review_count_missing", "ozon_rating_missing"],
                        "repair_suggestions": [
                            {"action": "collect_review_rating_evidence", "reason": "missing review evidence"},
                        ],
                    },
                ],
                "reject": [
                    {
                        "product_id": 6,
                        "name": "高评论护城河样本",
                        "recommendation": "reject",
                        "failed_gates": ["ozon_review_risk"],
                        "blocker_codes": ["ozon_review_count_above_configured_maximum"],
                        "repair_suggestions": [],
                    },
                ],
            },
        },
    }

    plan = build_low_review_moat_replacement_plan(queue_response)

    assert plan["read_only"] is True
    assert plan["ozon_write_performed"] is False
    assert plan["price_write_performed"] is False
    assert plan["stock_write_performed"] is False
    assert plan["replacement_item_count"] == 1
    assert plan["replacement_items"][0]["product_id"] == 6
    assert plan["replacement_items"][0]["action"] == "replace_candidate"
    assert plan["replacement_items"][0]["replacement_reason"] == "high_review_moat"
    assert 6 not in plan["refill_collection_plan"]["source_product_ids"]
    assert plan["refill_collection_plan"]["source_product_ids"] == [5, 7]
    assert plan["refill_collection_plan"]["target_review_count_max"] == 1000
    assert plan["refill_collection_plan"]["target_rating_min"] == 4.0
    assert plan["refill_collection_plan"]["required_public_review_sample_size"] == 3
    assert "py tools\\run_operator_acceptance.py" in plan["refill_collection_plan"]["validation_command"]
    assert plan["refill_collection_plan"]["keyword_requirements"][0]["keyword"] == "игрушка для кошек"
    assert plan["refill_collection_plan"]["keyword_requirements"][1]["keyword"] == "поилка для собак"


def test_low_review_moat_replacement_plan_blocks_missing_or_invalid_keywords_from_collection():
    queue_response = {
        "source_run": "LATEST",
        "source_report_path": "data/operator_acceptance/LATEST/operator_acceptance_report.json",
        "global_blockers": ["no_operator_accepted_product"],
        "candidate_queue": {
            "next_batch_product_ids": [5, 7],
            "top_repair_tasks": [
                {"action": "collect_review_rating_evidence", "count": 2, "product_ids": [5, 7]},
            ],
            "queues": {
                "recommend": [],
                "needs_repair": [
                    {
                        "product_id": 5,
                        "name": "valid",
                        "keyword": "игрушка для кошек",
                        "blocker_codes": ["ozon_review_count_missing", "ozon_rating_missing"],
                    },
                    {
                        "product_id": 7,
                        "name": "invalid",
                        "keyword": "宠物玩具",
                        "blocker_codes": ["ozon_review_count_missing", "ozon_rating_missing"],
                    },
                ],
                "reject": [],
            },
        },
    }

    plan = build_low_review_moat_replacement_plan(queue_response)

    assert plan["refill_collection_plan"]["source_product_ids"] == [5]
    assert [item["product_id"] for item in plan["refill_collection_plan"]["keyword_requirements"]] == [5]
    blocked = plan["refill_collection_plan"]["blocked_keyword_requirements"]
    assert blocked[0]["product_id"] == 7
    assert blocked[0]["blocker_code"] == "keyword_missing_or_invalid"
