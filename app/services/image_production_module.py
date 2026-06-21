# -*- coding: utf-8 -*-
"""Image Production Module v1 - unified production contract for Ozon image sets."""
from __future__ import annotations

from typing import Any

IMAGE_PRODUCTION_MODULE_VERSION = "image_production_module_v1"
CONTRACT_ONLY_STATUS = "CONTRACT_ONLY"

IMAGE_GROUP_TEMPLATE_V1_ID = "ozon_initial_mvp_image_set_v1"
IMAGE_GROUP_TEMPLATE_V1_NAME = "Ozon Initial MVP Image Set v1"

MAIN_IMAGE_SLOT = {
    "slot_name": "main_image",
    "role": "PRIMARY_CLICK_TEST_IMAGE",
    "production_strategy": "AI_GENERATED_FROM_1688_REFERENCE",
    "ai_allowed": True,
    "localization_allowed": False,
    "is_primary": True,
    "output_requirements": {
        "ratio": "3:4",
        "format": "JPEG_OR_PNG",
        "min_width": 1000,
        "min_height": 1000,
    },
    "quality_gate": "CLICK_TEST_QUALITY_GATE",
    "max_variants": 2,
    "max_regeneration_rounds": 1,
}

DETAIL_IMAGE_LOCALIZATION_STEPS = [
    "source_image_selection",
    "text_detection_planned",
    "chinese_to_russian_translation_planned",
    "text_removal_inpainting_planned",
    "russian_text_relayout_planned",
    "quality_check_planned",
]

DETAIL_IMAGE_SLOTS = [
    {
        "slot_name": "detail_image_1",
        "role": "FUNCTION_OR_BENEFIT_IMAGE",
        "production_strategy": "LOCALIZED_1688_SOURCE",
        "ai_allowed": False,
        "localization_allowed": True,
        "localization_steps": list(DETAIL_IMAGE_LOCALIZATION_STEPS),
        "output_requirements": {
            "ratio": "3:4",
            "format": "JPEG_OR_PNG",
            "min_width": 800,
            "min_height": 800,
        },
        "quality_gate": "LOCALIZATION_QUALITY_GATE",
    },
    {
        "slot_name": "detail_image_2",
        "role": "USAGE_SCENE_IMAGE",
        "production_strategy": "LOCALIZED_1688_SOURCE",
        "ai_allowed": False,
        "localization_allowed": True,
        "localization_steps": list(DETAIL_IMAGE_LOCALIZATION_STEPS),
        "output_requirements": {
            "ratio": "3:4",
            "format": "JPEG_OR_PNG",
            "min_width": 800,
            "min_height": 800,
        },
        "quality_gate": "LOCALIZATION_QUALITY_GATE",
    },
    {
        "slot_name": "detail_image_3",
        "role": "SPEC_OR_DETAIL_IMAGE",
        "production_strategy": "LOCALIZED_1688_SOURCE",
        "ai_allowed": False,
        "localization_allowed": True,
        "localization_steps": list(DETAIL_IMAGE_LOCALIZATION_STEPS),
        "output_requirements": {
            "ratio": "3:4",
            "format": "JPEG_OR_PNG",
            "min_width": 800,
            "min_height": 800,
        },
        "quality_gate": "LOCALIZATION_QUALITY_GATE",
    },
]

PRODUCTION_POLICY_V1 = {
    "main_image_ai_budget": "ONE_PAID_GENERATION",
    "detail_localization_budget": "ZERO_PAID_AI",
    "full_set_ai_generation_allowed": False,
    "max_main_image_variants": 2,
    "max_regeneration_rounds": 1,
    "optimize_full_set_after_traffic": True,
    "paid_generation_requires_authorization": True,
    "hermes_free_generation_disallowed": True,
    "detail_ai_generation_allowed": False,
}

QUALITY_GATE_POLICY_V1 = {
    "main_image_quality_gate": "CLICK_TEST_QUALITY_GATE",
    "detail_image_quality_gate": "LOCALIZATION_QUALITY_GATE",
    "evidence_required_before_reimport": True,
    "simulated_evidence_not_accepted": True,
    "quality_gate_contract_required": True,
    "manual_review_allowed_after_gate": True,
}

INPUT_MANIFEST_SCHEMA = {
    "product_reference": {
        "product_id": "required",
        "offer_id": "required",
        "ozon_product_id": "optional",
    },
    "source_images": {
        "1688_primary_candidate": {
            "url": "required",
            "local_path": "optional",
            "role": "required",
            "width": "optional",
            "height": "optional",
        },
        "1688_detail_candidates": {
            "url": "required",
            "local_path": "optional",
            "role": "required",
            "width": "optional",
            "height": "optional",
            "selected_for_slot": "optional",
        },
    },
    "product_facts": {
        "title_ru": "required",
        "description_ru": "optional",
        "key_benefits_ru": "optional",
        "specs_ru": "optional",
    },
    "template_inputs": {
        "selected_template_id": "optional",
        "badge_text_ru": "optional",
        "usage_context_ru": "optional",
    },
    "required_fields": [
        "product_id",
        "offer_id",
        "source_images.1688_primary_candidate.url",
        "source_images.1688_primary_candidate.role",
        "product_facts.title_ru",
    ],
    "optional_fields": [
        "ozon_product_id",
        "source_images.1688_primary_candidate.local_path",
        "source_images.1688_primary_candidate.width",
        "source_images.1688_primary_candidate.height",
        "product_facts.description_ru",
        "product_facts.key_benefits_ru",
        "product_facts.specs_ru",
        "template_inputs.selected_template_id",
        "template_inputs.badge_text_ru",
        "template_inputs.usage_context_ru",
    ],
}

OUTPUT_MANIFEST_SCHEMA = {
    "produced_images": {
        "main_image": {
            "slot_name": "required",
            "output_path_planned": "planned_only",
            "output_format": "required",
            "is_primary": "required",
            "quality_evidence_status": "required",
            "production_status": "required",
        },
        "detail_images": {
            "slot_name": "required",
            "source_url": "required",
            "output_path_planned": "planned_only",
            "localization_status": "required",
            "quality_evidence_status": "required",
            "production_status": "required",
        },
    },
    "production_status": {
        "overall_status": "required",
        "execution_allowed": "required",
        "provider_calls_allowed": "required",
        "main_image_status": "optional",
        "detail_images_status": "optional",
    },
    "quality_evidence_summary": {
        "main_image_quality_gate_status": "required",
        "detail_images_quality_gate_status": "required",
        "overall_reimport_allowed": "required",
        "evidence_type": "required",
    },
    "reimport_readiness": {
        "ozon_reimport_allowed": "required",
        "requires_quality_evidence": "required",
        "requires_authorization": "required",
    },
}

BLOCKED_ACTIONS = [
    "read_real_images",
    "call_ocr",
    "call_vision",
    "call_image_generation_provider",
    "export_jpeg_png",
    "reimport_ozon_images",
    "write_database",
    "run_external_collection",
    "call_translation_provider",
    "modify_image_pixels",
    "generate_detail_images_with_ai",
]

SAFETY_FLAGS = {
    "read_only": True,
    "execution_allowed": False,
    "real_image_read_allowed": False,
    "provider_calls_allowed": False,
    "ocr_allowed": False,
    "vision_allowed": False,
    "image_generation_allowed": False,
    "image_export_allowed": False,
    "ozon_reimport_allowed": False,
    "db_write_allowed": False,
    "external_collection_allowed": False,
}


def build_image_production_module_v1(
    product_context: dict | None = None,
    image_group_template_id: str = IMAGE_GROUP_TEMPLATE_V1_ID,
) -> dict[str, Any]:
    """Build unified image production module contract v1.

    This function creates a contract-only production module that organizes
    main image AI generation and detail image localization into a unified
    production plan. It does NOT execute any real image operations.

    Args:
        product_context: Optional product context with product_id, offer_id, etc.
        image_group_template_id: Template ID for the image group layout.

    Returns:
        A contract-only production module dictionary.
    """
    product_reference = _build_product_reference(product_context)
    image_group_template = _build_image_group_template(image_group_template_id)
    input_manifest = _build_input_manifest(product_context)
    output_manifest = _build_output_manifest()

    return {
        "version": IMAGE_PRODUCTION_MODULE_VERSION,
        "status": CONTRACT_ONLY_STATUS,
        "execution_allowed": False,
        "product_reference": product_reference,
        "image_group_template": image_group_template,
        "input_manifest_schema": dict(INPUT_MANIFEST_SCHEMA),
        "output_manifest_schema": dict(OUTPUT_MANIFEST_SCHEMA),
        "production_policy": dict(PRODUCTION_POLICY_V1),
        "quality_gate_policy": dict(QUALITY_GATE_POLICY_V1),
        "execution_guard": {
            "execution_allowed": False,
            "real_image_read_allowed": False,
            "provider_calls_allowed": False,
            "ocr_allowed": False,
            "vision_allowed": False,
            "image_generation_allowed": False,
            "image_export_allowed": False,
            "ozon_reimport_allowed": False,
            "db_write_allowed": False,
            "external_collection_allowed": False,
        },
        "blocked_actions": list(BLOCKED_ACTIONS),
        "safety_flags": dict(SAFETY_FLAGS),
        "next_action": _next_action(product_context),
    }


def _build_product_reference(product_context: dict | None) -> dict[str, Any]:
    ctx = product_context or {}
    return {
        "product_id": ctx.get("product_id"),
        "offer_id": ctx.get("offer_id"),
        "ozon_product_id": ctx.get("ozon_product_id"),
        "name": ctx.get("name") or ctx.get("title") or "",
    }


def _build_image_group_template(template_id: str) -> dict[str, Any]:
    if template_id == IMAGE_GROUP_TEMPLATE_V1_ID:
        return {
            "template_id": IMAGE_GROUP_TEMPLATE_V1_ID,
            "template_name": IMAGE_GROUP_TEMPLATE_V1_NAME,
            "description": "Main image + 3 detail images minimum viable image set for Ozon",
            "slots": {
                "main_image": dict(MAIN_IMAGE_SLOT),
                "detail_image_1": dict(DETAIL_IMAGE_SLOTS[0]),
                "detail_image_2": dict(DETAIL_IMAGE_SLOTS[1]),
                "detail_image_3": dict(DETAIL_IMAGE_SLOTS[2]),
            },
            "slot_count": 4,
            "main_image_count": 1,
            "detail_image_count": 3,
            "ai_allowed_for_main": True,
            "ai_allowed_for_detail": False,
            "localization_required_for_detail": True,
        }
    return {
        "template_id": template_id,
        "template_name": "Custom template",
        "slots": {},
        "slot_count": 0,
    }


def _build_input_manifest(product_context: dict | None) -> dict[str, Any]:
    ctx = product_context or {}
    return {
        "product_reference": _build_product_reference(ctx),
        "source_images": {
            "1688_primary_candidate": ctx.get("primary_image_candidate") or {},
            "1688_detail_candidates": ctx.get("detail_image_candidates") or [],
        },
        "product_facts": {
            "title_ru": ctx.get("title_ru") or "",
            "description_ru": ctx.get("description_ru") or "",
            "key_benefits_ru": ctx.get("key_benefits_ru") or [],
            "specs_ru": ctx.get("specs_ru") or {},
        },
        "template_inputs": {
            "selected_template_id": IMAGE_GROUP_TEMPLATE_V1_ID,
            "badge_text_ru": ctx.get("badge_text_ru") or "",
            "usage_context_ru": ctx.get("usage_context_ru") or "",
        },
    }


def _build_output_manifest() -> dict[str, Any]:
    return {
        "produced_images": {
            "main_image": {
                "slot_name": "main_image",
                "output_path_planned": "",
                "output_format": "JPEG_OR_PNG",
                "is_primary": True,
                "quality_evidence_status": "PLANNED_ONLY",
                "production_status": "CONTRACT_ONLY",
            },
            "detail_images": [
                {
                    "slot_name": "detail_image_1",
                    "source_url": "",
                    "output_path_planned": "",
                    "localization_status": "PLANNED_ONLY",
                    "quality_evidence_status": "PLANNED_ONLY",
                    "production_status": "CONTRACT_ONLY",
                },
                {
                    "slot_name": "detail_image_2",
                    "source_url": "",
                    "output_path_planned": "",
                    "localization_status": "PLANNED_ONLY",
                    "quality_evidence_status": "PLANNED_ONLY",
                    "production_status": "CONTRACT_ONLY",
                },
                {
                    "slot_name": "detail_image_3",
                    "source_url": "",
                    "output_path_planned": "",
                    "localization_status": "PLANNED_ONLY",
                    "quality_evidence_status": "PLANNED_ONLY",
                    "production_status": "CONTRACT_ONLY",
                },
            ],
        },
        "production_status": {
            "overall_status": CONTRACT_ONLY_STATUS,
            "execution_allowed": False,
            "provider_calls_allowed": False,
            "main_image_status": "CONTRACT_ONLY",
            "detail_images_status": "CONTRACT_ONLY",
        },
        "quality_evidence_summary": {
            "main_image_quality_gate_status": "EVIDENCE_REQUIRED",
            "detail_images_quality_gate_status": "EVIDENCE_REQUIRED",
            "overall_reimport_allowed": False,
            "evidence_type": "REAL_QUALITY_EVIDENCE_REQUIRED",
        },
        "reimport_readiness": {
            "ozon_reimport_allowed": False,
            "requires_quality_evidence": True,
            "requires_authorization": True,
        },
    }


def _next_action(product_context: dict | None) -> str:
    ctx = product_context or {}
    if not ctx.get("product_id"):
        return "provide_product_context"
    if not ctx.get("primary_image_candidate"):
        return "select_1688_primary_image_candidate"
    if not ctx.get("detail_image_candidates"):
        return "select_1688_detail_image_candidates"
    return "request_production_authorization_package"