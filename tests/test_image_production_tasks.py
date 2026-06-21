# -*- coding: utf-8 -*-
"""Tests for image production tasks v1 contracts."""
from __future__ import annotations

from app.services.image_production_tasks import (
    BLOCKED_ACTIONS,
    DETAIL_IMAGE_ROLES,
    DETAIL_LOCALIZATION_PIPELINE,
    EXECUTION_GUARD,
    MAIN_IMAGE_COST_POLICY,
    MAIN_IMAGE_PROMPT_CONTRACT,
    MAIN_IMAGE_QUALITY_EVIDENCE_REQUIREMENTS,
    MAIN_IMAGE_TEMPLATES,
    SAFETY_FLAGS,
    build_detail_image_localization_task_v1,
    build_image_production_task_plan_v1,
    build_main_image_production_task_v1,
)


def test_main_image_task_is_contract_only():
    task = build_main_image_production_task_v1()

    assert task["version"] == "main_image_production_task_v1"
    assert task["status"] == "CONTRACT_ONLY"
    assert task["execution_allowed"] is False


def test_main_image_task_allows_ai_but_blocks_execution():
    task = build_main_image_production_task_v1()

    assert task["ai_allowed"] is True
    assert task["execution_allowed"] is False
    assert task["execution_guard"]["execution_allowed"] is False


def test_main_image_task_disallows_provider_call():
    task = build_main_image_production_task_v1()

    assert task["prompt_contract"]["no_provider_call_allowed"] is True
    assert task["execution_guard"]["provider_calls_allowed"] is False


def test_main_image_task_has_correct_slot_and_role():
    task = build_main_image_production_task_v1()

    assert task["slot_name"] == "main_image"
    assert task["role"] == "PRIMARY_CLICK_TEST_IMAGE"
    assert task["production_strategy"] == "AI_GENERATED_FROM_1688_REFERENCE"


def test_main_image_task_disallows_localization():
    task = build_main_image_production_task_v1()

    assert task["localization_allowed"] is False


def test_main_image_task_has_prompt_contract():
    task = build_main_image_production_task_v1()

    prompt_contract = task["prompt_contract"]
    assert prompt_contract["product_facts_required"] is True
    assert prompt_contract["reference_image_required"] is True
    assert "hallucinated_features" in prompt_contract["forbidden_prompt_features"]
    assert prompt_contract["no_provider_call_allowed"] is True


def test_main_image_task_has_quality_evidence_requirements():
    task = build_main_image_production_task_v1()

    quality = task["quality_evidence_requirements"]
    assert quality["quality_gate"] == "CLICK_TEST_QUALITY_GATE"
    assert quality["evidence_type"] == "REAL_QUALITY_EVIDENCE"
    assert quality["requires_human_review"] is True


def test_main_image_task_cost_policy():
    task = build_main_image_production_task_v1()

    cost = task["cost_policy"]
    assert cost["ai_budget"] == "ONE_PAID_GENERATION"
    assert cost["max_variants"] == 2
    assert cost["hermes_free_generation_disallowed"] is True


def test_main_image_task_with_source_candidate():
    task = build_main_image_production_task_v1(
        source_candidate={
            "url": "https://example.com/main.jpg",
            "role": "main",
            "width": 800,
            "height": 800,
        }
    )

    assert task["source_candidate"]["url"] == "https://example.com/main.jpg"
    assert task["source_candidate"]["role"] == "main"


def test_detail_image_task_is_contract_only():
    task = build_detail_image_localization_task_v1(slot_name="detail_image_1")

    assert task["version"] == "detail_image_localization_task_v1"
    assert task["status"] == "CONTRACT_ONLY"
    assert task["execution_allowed"] is False


def test_detail_image_task_disallows_ai():
    task = build_detail_image_localization_task_v1(slot_name="detail_image_1")

    assert task["ai_allowed"] is False
    assert task["localization_allowed"] is True


def test_detail_image_task_localization_pipeline_complete():
    task = build_detail_image_localization_task_v1(slot_name="detail_image_1")

    pipeline = task["localization_pipeline"]
    assert "source_image_selection" in pipeline
    assert "text_detection_planned" in pipeline
    assert "chinese_to_russian_translation_planned" in pipeline
    assert "text_removal_inpainting_planned" in pipeline
    assert "russian_text_relayout_planned" in pipeline
    assert "quality_check_planned" in pipeline


def test_detail_image_task_has_correct_production_strategy():
    task = build_detail_image_localization_task_v1(slot_name="detail_image_1")

    assert task["production_strategy"] == "LOCALIZED_1688_SOURCE"


def test_detail_image_task_roles_are_distinct():
    task_1 = build_detail_image_localization_task_v1(slot_name="detail_image_1")
    task_2 = build_detail_image_localization_task_v1(slot_name="detail_image_2")
    task_3 = build_detail_image_localization_task_v1(slot_name="detail_image_3")

    assert task_1["role"] == "FUNCTION_OR_BENEFIT_IMAGE"
    assert task_2["role"] == "USAGE_SCENE_IMAGE"
    assert task_3["role"] == "SPEC_OR_DETAIL_IMAGE"


def test_detail_image_task_cost_policy():
    task = build_detail_image_localization_task_v1(slot_name="detail_image_1")

    cost = task["cost_policy"]
    assert cost["ai_budget"] == "ZERO_PAID_AI"
    assert cost["localization_allowed"] is True


def test_detail_image_task_quality_evidence_requirements():
    task = build_detail_image_localization_task_v1(slot_name="detail_image_1")

    quality = task["quality_evidence_requirements"]
    assert quality["quality_gate"] == "LOCALIZATION_QUALITY_GATE"
    assert quality["no_cjk_text_remaining_check"] is True


def test_task_plan_is_contract_only():
    plan = build_image_production_task_plan_v1()

    assert plan["version"] == "image_production_task_plan_v1"
    assert plan["status"] == "CONTRACT_ONLY"
    assert plan["execution_allowed"] is False


def test_task_plan_has_four_tasks():
    plan = build_image_production_task_plan_v1()

    assert "main_image" in plan["tasks"]
    assert "detail_image_1" in plan["tasks"]
    assert "detail_image_2" in plan["tasks"]
    assert "detail_image_3" in plan["tasks"]


def test_task_plan_summary_counts():
    plan = build_image_production_task_plan_v1()

    summary = plan["summary"]
    assert summary["total_tasks"] == 4
    assert summary["ai_tasks_count"] == 1
    assert summary["localization_tasks_count"] == 3
    assert summary["provider_calls_allowed"] is False
    assert summary["ozon_reimport_allowed"] is False


def test_task_plan_full_set_ai_generation_not_allowed():
    plan = build_image_production_task_plan_v1()

    assert plan["summary"]["full_set_ai_generation_allowed"] is False
    assert plan["summary"]["main_image_ai_budget"] == "ONE_PAID_GENERATION"
    assert plan["summary"]["detail_localization_budget"] == "ZERO_PAID_AI"


def test_task_plan_execution_guard_locked():
    plan = build_image_production_task_plan_v1()

    guard = plan["execution_guard"]
    assert guard["execution_allowed"] is False
    assert guard["provider_calls_allowed"] is False
    assert guard["ozon_reimport_allowed"] is False
    assert guard["real_image_read_allowed"] is False


def test_all_execution_guards_locked():
    task_main = build_main_image_production_task_v1()
    task_detail = build_detail_image_localization_task_v1(slot_name="detail_image_1")
    plan = build_image_production_task_plan_v1()

    for guard in [task_main["execution_guard"], task_detail["execution_guard"], plan["execution_guard"]]:
        assert guard["execution_allowed"] is False
        assert guard["real_image_read_allowed"] is False
        assert guard["provider_calls_allowed"] is False
        assert guard["ocr_allowed"] is False
        assert guard["vision_allowed"] is False
        assert guard["image_generation_allowed"] is False
        assert guard["image_export_allowed"] is False
        assert guard["ozon_reimport_allowed"] is False
        assert guard["db_write_allowed"] is False
        assert guard["external_collection_allowed"] is False


def test_blocked_actions_contains_key_prohibitions():
    task = build_main_image_production_task_v1()

    blocked = task["blocked_actions"]
    assert "read_real_images" in blocked
    assert "call_ocr" in blocked
    assert "call_vision" in blocked
    assert "call_image_generation_provider" in blocked
    assert "export_jpeg_png" in blocked
    assert "reimport_ozon_images" in blocked
    assert "write_database" in blocked
    assert "run_external_collection" in blocked


def test_empty_product_context_does_not_crash():
    task = build_main_image_production_task_v1(product_context=None)
    plan = build_image_production_task_plan_v1(product_context=None, source_manifest=None)

    assert task["version"] == "main_image_production_task_v1"
    assert plan["version"] == "image_production_task_plan_v1"


def test_empty_source_manifest_does_not_crash():
    plan = build_image_production_task_plan_v1(source_manifest=None)

    assert plan["version"] == "image_production_task_plan_v1"


def test_product_context_flows_to_product_reference():
    task = build_main_image_production_task_v1(
        product_context={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 123456789,
            "name": "Test Product",
        }
    )

    ref = task["product_reference"]
    assert ref["product_id"] == 38
    assert ref["offer_id"] == "PLATFORM-38"
    assert ref["ozon_product_id"] == 123456789
    assert ref["name"] == "Test Product"


def test_task_plan_next_action_without_context():
    plan = build_image_production_task_plan_v1()

    assert plan["next_action"] == "provide_product_context"


def test_task_plan_next_action_with_context_but_no_manifest():
    plan = build_image_production_task_plan_v1(
        product_context={"product_id": 38},
        source_manifest=None,
    )

    assert plan["next_action"] == "provide_source_image_manifest"


def test_task_plan_next_action_with_full_context():
    plan = build_image_production_task_plan_v1(
        product_context={"product_id": 38},
        source_manifest={"candidates": [{"role": "main", "url": "https://example.com/main.jpg"}]},
    )

    assert plan["next_action"] == "request_authorization_for_production_tasks"


def test_task_plan_uses_source_manifest_candidates():
    plan = build_image_production_task_plan_v1(
        product_context={"product_id": 38},
        source_manifest={
            "candidates": [
                {"role": "main", "url": "https://example.com/main.jpg"},
                {"role": "detail", "url": "https://example.com/detail1.jpg"},
                {"role": "detail", "url": "https://example.com/detail2.jpg"},
            ]
        },
    )

    main_task = plan["tasks"]["main_image"]
    detail_task_1 = plan["tasks"]["detail_image_1"]
    detail_task_2 = plan["tasks"]["detail_image_2"]

    assert main_task["source_candidate"]["url"] == "https://example.com/main.jpg"
    assert detail_task_1["source_candidate"]["url"] == "https://example.com/detail1.jpg"
    assert detail_task_2["source_candidate"]["url"] == "https://example.com/detail2.jpg"


def test_safety_flags_all_locked():
    task = build_main_image_production_task_v1()

    flags = task["safety_flags"]
    assert flags["read_only"] is True
    assert flags["execution_allowed"] is False
    assert flags["real_image_read_allowed"] is False
    assert flags["provider_calls_allowed"] is False
    assert flags["ocr_allowed"] is False
    assert flags["vision_allowed"] is False
    assert flags["image_generation_allowed"] is False
    assert flags["image_export_allowed"] is False
    assert flags["ozon_reimport_allowed"] is False
    assert flags["db_write_allowed"] is False
    assert flags["external_collection_allowed"] is False
