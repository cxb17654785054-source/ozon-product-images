# -*- coding: utf-8 -*-
"""Tests for image production module v1 contract."""
from __future__ import annotations

from app.services.image_production_module import (
    BLOCKED_ACTIONS,
    IMAGE_GROUP_TEMPLATE_V1_ID,
    INPUT_MANIFEST_SCHEMA,
    OUTPUT_MANIFEST_SCHEMA,
    PRODUCTION_POLICY_V1,
    QUALITY_GATE_POLICY_V1,
    SAFETY_FLAGS,
    build_image_production_module_v1,
)


def test_empty_product_context_returns_stable_contract():
    module = build_image_production_module_v1()

    assert module["version"] == "image_production_module_v1"
    assert module["status"] == "CONTRACT_ONLY"
    assert module["execution_allowed"] is False


def test_top_level_status_is_contract_only():
    module = build_image_production_module_v1(product_context={"product_id": 38})

    assert module["status"] == "CONTRACT_ONLY"
    assert module["execution_allowed"] is False


def test_image_group_template_has_four_slots():
    module = build_image_production_module_v1()
    template = module["image_group_template"]

    assert template["template_id"] == IMAGE_GROUP_TEMPLATE_V1_ID
    assert template["slot_count"] == 4
    assert "main_image" in template["slots"]
    assert "detail_image_1" in template["slots"]
    assert "detail_image_2" in template["slots"]
    assert "detail_image_3" in template["slots"]


def test_main_image_allows_ai_disallows_localization():
    module = build_image_production_module_v1()
    main_slot = module["image_group_template"]["slots"]["main_image"]

    assert main_slot["role"] == "PRIMARY_CLICK_TEST_IMAGE"
    assert main_slot["production_strategy"] == "AI_GENERATED_FROM_1688_REFERENCE"
    assert main_slot["ai_allowed"] is True
    assert main_slot["localization_allowed"] is False
    assert main_slot["is_primary"] is True


def test_detail_images_disallow_ai_allow_localization():
    module = build_image_production_module_v1()
    slots = module["image_group_template"]["slots"]

    for slot_name in ("detail_image_1", "detail_image_2", "detail_image_3"):
        slot = slots[slot_name]
        assert slot["production_strategy"] == "LOCALIZED_1688_SOURCE"
        assert slot["ai_allowed"] is False
        assert slot["localization_allowed"] is True


def test_detail_image_localization_steps_are_complete():
    module = build_image_production_module_v1()
    slot = module["image_group_template"]["slots"]["detail_image_1"]

    steps = slot["localization_steps"]
    assert "source_image_selection" in steps
    assert "text_detection_planned" in steps
    assert "chinese_to_russian_translation_planned" in steps
    assert "text_removal_inpainting_planned" in steps
    assert "russian_text_relayout_planned" in steps
    assert "quality_check_planned" in steps


def test_production_policy_cost_controls():
    module = build_image_production_module_v1()
    policy = module["production_policy"]

    assert policy["main_image_ai_budget"] == "ONE_PAID_GENERATION"
    assert policy["detail_localization_budget"] == "ZERO_PAID_AI"
    assert policy["full_set_ai_generation_allowed"] is False
    assert policy["max_main_image_variants"] == 2
    assert policy["max_regeneration_rounds"] == 1
    assert policy["optimize_full_set_after_traffic"] is True
    assert policy["hermes_free_generation_disallowed"] is True
    assert policy["detail_ai_generation_allowed"] is False


def test_input_manifest_schema_structure():
    module = build_image_production_module_v1()
    schema = module["input_manifest_schema"]

    assert "product_reference" in schema
    assert "source_images" in schema
    assert "product_facts" in schema
    assert "template_inputs" in schema
    assert "required_fields" in schema
    assert "optional_fields" in schema


def test_output_manifest_schema_structure():
    module = build_image_production_module_v1()
    schema = module["output_manifest_schema"]

    assert "produced_images" in schema
    assert "production_status" in schema
    assert "quality_evidence_summary" in schema
    assert "reimport_readiness" in schema


def test_execution_guard_locks_all_operations():
    module = build_image_production_module_v1()
    guard = module["execution_guard"]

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
    module = build_image_production_module_v1()
    blocked = module["blocked_actions"]

    assert "read_real_images" in blocked
    assert "call_ocr" in blocked
    assert "call_vision" in blocked
    assert "call_image_generation_provider" in blocked
    assert "export_jpeg_png" in blocked
    assert "reimport_ozon_images" in blocked
    assert "write_database" in blocked
    assert "run_external_collection" in blocked


def test_safety_flags_all_locked():
    module = build_image_production_module_v1()
    flags = module["safety_flags"]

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


def test_product_context_fields_flow_to_product_reference():
    module = build_image_production_module_v1(
        product_context={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 123456789,
            "name": "Test Product",
        }
    )

    ref = module["product_reference"]
    assert ref["product_id"] == 38
    assert ref["offer_id"] == "PLATFORM-38"
    assert ref["ozon_product_id"] == 123456789
    assert ref["name"] == "Test Product"


def test_output_manifest_production_status_is_contract_only():
    module = build_image_production_module_v1()
    output_manifest = module["output_manifest_schema"]

    # The schema defines field requirements, not actual values
    assert "overall_status" in output_manifest["production_status"]
    assert "execution_allowed" in output_manifest["production_status"]
    assert "provider_calls_allowed" in output_manifest["production_status"]


def test_quality_evidence_summary_requires_real_evidence():
    module = build_image_production_module_v1()
    summary_schema = module["output_manifest_schema"]["quality_evidence_summary"]

    # The schema defines field requirements
    assert "overall_reimport_allowed" in summary_schema
    assert "evidence_type" in summary_schema


def test_reimport_readiness_requires_evidence_and_authorization():
    module = build_image_production_module_v1()
    readiness_schema = module["output_manifest_schema"]["reimport_readiness"]

    # The schema defines field requirements
    assert "ozon_reimport_allowed" in readiness_schema
    assert "requires_quality_evidence" in readiness_schema
    assert "requires_authorization" in readiness_schema


def test_next_action_without_product_context():
    module = build_image_production_module_v1()

    assert module["next_action"] == "provide_product_context"


def test_next_action_with_partial_context():
    module = build_image_production_module_v1(
        product_context={
            "product_id": 38,
            "primary_image_candidate": {"url": "https://example.com/main.jpg"},
        }
    )

    assert module["next_action"] == "select_1688_detail_image_candidates"


def test_next_action_with_full_context():
    module = build_image_production_module_v1(
        product_context={
            "product_id": 38,
            "primary_image_candidate": {"url": "https://example.com/main.jpg"},
            "detail_image_candidates": [
                {"url": "https://example.com/detail1.jpg"},
                {"url": "https://example.com/detail2.jpg"},
            ],
        }
    )

    assert module["next_action"] == "request_production_authorization_package"


def test_detail_image_roles_are_distinct():
    module = build_image_production_module_v1()
    slots = module["image_group_template"]["slots"]

    roles = {slots[name]["role"] for name in ("detail_image_1", "detail_image_2", "detail_image_3")}
    assert "FUNCTION_OR_BENEFIT_IMAGE" in roles
    assert "USAGE_SCENE_IMAGE" in roles
    assert "SPEC_OR_DETAIL_IMAGE" in roles
