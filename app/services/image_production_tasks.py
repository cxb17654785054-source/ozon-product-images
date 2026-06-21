# -*- coding: utf-8 -*-
"""Image Production Tasks v1 - task-level contracts for image production."""
from __future__ import annotations

from typing import Any

MAIN_IMAGE_TASK_VERSION = "main_image_production_task_v1"
DETAIL_IMAGE_TASK_VERSION = "detail_image_localization_task_v1"
TASK_PLAN_VERSION = "image_production_task_plan_v1"
CONTRACT_ONLY_STATUS = "CONTRACT_ONLY"

MAIN_IMAGE_TEMPLATES = {
    "ozon_main_click_test_v1": {
        "template_id": "ozon_main_click_test_v1",
        "template_name": "Ozon Main Click Test v1",
        "description": "Clean product hero with optional Russian benefit badges",
        "output_ratio": "3:4",
        "output_format": "JPEG_OR_PNG",
        "min_width": 1000,
        "min_height": 1000,
        "background_options": ["clean_white", "subtle_gradient", "lifestyle_context"],
        "text_overlay_allowed": True,
        "max_text_density": "LOW",
    },
    "ozon_main_hero_with_badges_v1": {
        "template_id": "ozon_main_hero_with_badges_v1",
        "template_name": "Ozon Main Hero with Badges v1",
        "description": "Product hero with verified benefit badges",
        "output_ratio": "3:4",
        "output_format": "JPEG_OR_PNG",
        "min_width": 1000,
        "min_height": 1000,
        "background_options": ["clean_white"],
        "text_overlay_allowed": True,
        "max_text_density": "MEDIUM",
        "requires_verified_benefits": True,
    },
}

MAIN_IMAGE_PROMPT_CONTRACT = {
    "product_facts_required": True,
    "reference_image_required": True,
    "forbidden_prompt_features": [
        "hallucinated_features",
        "fake_accessories",
        "color_drift",
        "shape_distortion",
        "unverified_claims",
        "competitor_branding",
    ],
    "russian_text_overlay_policy": {
        "allowed": True,
        "max_text_lines": 3,
        "text_must_not_cover_product": True,
        "requires_verified_copy": True,
    },
    "brand_policy": {
        "preserve_brand_identity": True,
        "no_fake_branding": True,
        "no_unauthorized_logos": True,
    },
    "background_policy": {
        "clean_background_required": True,
        "no_busy_backgrounds": True,
        "no_competitor_products": True,
    },
    "no_provider_call_allowed": True,
}

MAIN_IMAGE_OUTPUT_REQUIREMENTS = {
    "ratio": "3:4",
    "format": "JPEG_OR_PNG",
    "min_width": 1000,
    "min_height": 1000,
    "is_primary": True,
    "color_profile": "sRGB",
    "max_file_size_mb": 10,
}

MAIN_IMAGE_QUALITY_EVIDENCE_REQUIREMENTS = {
    "quality_gate": "CLICK_TEST_QUALITY_GATE",
    "evidence_type": "REAL_QUALITY_EVIDENCE",
    "requires_human_review": True,
    "product_fidelity_check": True,
    "no_cjk_text_check": True,
    "background_cleanliness_check": True,
    "russian_text_readability_check": True,
}

MAIN_IMAGE_COST_POLICY = {
    "ai_budget": "ONE_PAID_GENERATION",
    "max_variants": 2,
    "max_regeneration_rounds": 1,
    "paid_generation_requires_authorization": True,
    "hermes_free_generation_disallowed": True,
}

DETAIL_LOCALIZATION_PIPELINE = [
    "source_image_selection",
    "text_detection_planned",
    "chinese_to_russian_translation_planned",
    "text_removal_inpainting_planned",
    "russian_text_relayout_planned",
    "quality_check_planned",
]

DETAIL_IMAGE_OUTPUT_REQUIREMENTS = {
    "ratio": "3:4",
    "format": "JPEG_OR_PNG",
    "min_width": 800,
    "min_height": 800,
    "is_primary": False,
    "color_profile": "sRGB",
    "max_file_size_mb": 5,
}

DETAIL_IMAGE_QUALITY_EVIDENCE_REQUIREMENTS = {
    "quality_gate": "LOCALIZATION_QUALITY_GATE",
    "evidence_type": "REAL_QUALITY_EVIDENCE",
    "requires_human_review": True,
    "no_cjk_text_remaining_check": True,
    "russian_text_fit_check": True,
    "text_readability_check": True,
    "product_visibility_check": True,
}

DETAIL_IMAGE_COST_POLICY = {
    "ai_budget": "ZERO_PAID_AI",
    "localization_allowed": True,
    "ocr_cost_estimated": "ZERO_IF_LOCAL",
    "translation_cost_estimated": "ZERO_IF_LOCAL",
    "inpainting_cost_estimated": "ZERO_IF_LOCAL",
    "requires_authorization_for_paid_services": True,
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

EXECUTION_GUARD = {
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

DETAIL_IMAGE_ROLES = {
    "detail_image_1": "FUNCTION_OR_BENEFIT_IMAGE",
    "detail_image_2": "USAGE_SCENE_IMAGE",
    "detail_image_3": "SPEC_OR_DETAIL_IMAGE",
}


def build_main_image_production_task_v1(
    product_context: dict | None = None,
    source_candidate: dict | None = None,
    template_id: str = "ozon_main_click_test_v1",
) -> dict[str, Any]:
    """Build a contract-only main image production task.

    This defines the task for AI-generated main image but does NOT execute
    any real image operations or provider calls.
    """
    template = MAIN_IMAGE_TEMPLATES.get(template_id, MAIN_IMAGE_TEMPLATES["ozon_main_click_test_v1"])

    return {
        "version": MAIN_IMAGE_TASK_VERSION,
        "status": CONTRACT_ONLY_STATUS,
        "execution_allowed": False,
        "slot_name": "main_image",
        "role": "PRIMARY_CLICK_TEST_IMAGE",
        "production_strategy": "AI_GENERATED_FROM_1688_REFERENCE",
        "ai_allowed": True,
        "localization_allowed": False,
        "source_candidate": dict(source_candidate or {}),
        "template_id": template_id,
        "template": dict(template),
        "prompt_contract": dict(MAIN_IMAGE_PROMPT_CONTRACT),
        "output_requirements": dict(MAIN_IMAGE_OUTPUT_REQUIREMENTS),
        "quality_evidence_requirements": dict(MAIN_IMAGE_QUALITY_EVIDENCE_REQUIREMENTS),
        "cost_policy": dict(MAIN_IMAGE_COST_POLICY),
        "execution_guard": dict(EXECUTION_GUARD),
        "blocked_actions": list(BLOCKED_ACTIONS),
        "safety_flags": dict(SAFETY_FLAGS),
        "product_reference": _build_product_reference(product_context),
    }


def build_detail_image_localization_task_v1(
    slot_name: str,
    source_candidate: dict | None = None,
    product_context: dict | None = None,
) -> dict[str, Any]:
    """Build a contract-only detail image localization task.

    This defines the task for localizing a 1688 detail image but does NOT
    execute any real OCR, translation, inpainting, or export operations.
    """
    role = DETAIL_IMAGE_ROLES.get(slot_name, "DETAIL_IMAGE")

    return {
        "version": DETAIL_IMAGE_TASK_VERSION,
        "status": CONTRACT_ONLY_STATUS,
        "execution_allowed": False,
        "slot_name": slot_name,
        "role": role,
        "production_strategy": "LOCALIZED_1688_SOURCE",
        "ai_allowed": False,
        "localization_allowed": True,
        "source_candidate": dict(source_candidate or {}),
        "localization_pipeline": list(DETAIL_LOCALIZATION_PIPELINE),
        "output_requirements": dict(DETAIL_IMAGE_OUTPUT_REQUIREMENTS),
        "quality_evidence_requirements": dict(DETAIL_IMAGE_QUALITY_EVIDENCE_REQUIREMENTS),
        "cost_policy": dict(DETAIL_IMAGE_COST_POLICY),
        "execution_guard": dict(EXECUTION_GUARD),
        "blocked_actions": list(BLOCKED_ACTIONS),
        "safety_flags": dict(SAFETY_FLAGS),
        "product_reference": _build_product_reference(product_context),
    }


def build_image_production_task_plan_v1(
    product_context: dict | None = None,
    source_manifest: dict | None = None,
) -> dict[str, Any]:
    """Build a contract-only image production task plan.

    This organizes all image production tasks (main + detail) into a unified
    plan but does NOT execute any real operations.
    """
    manifest = source_manifest or {}
    candidates = manifest.get("candidates") or []
    primary_candidate = None
    detail_candidates = []

    for candidate in candidates:
        if isinstance(candidate, dict):
            role = candidate.get("role", "")
            if role == "main" or role == "primary":
                primary_candidate = candidate
            elif role == "detail":
                detail_candidates.append(candidate)

    main_task = build_main_image_production_task_v1(
        product_context=product_context,
        source_candidate=primary_candidate,
    )

    detail_tasks = []
    for i, slot_name in enumerate(["detail_image_1", "detail_image_2", "detail_image_3"]):
        source = detail_candidates[i] if i < len(detail_candidates) else None
        detail_tasks.append(
            build_detail_image_localization_task_v1(
                slot_name=slot_name,
                source_candidate=source,
                product_context=product_context,
            )
        )

    return {
        "version": TASK_PLAN_VERSION,
        "status": CONTRACT_ONLY_STATUS,
        "execution_allowed": False,
        "product_reference": _build_product_reference(product_context),
        "tasks": {
            "main_image": main_task,
            "detail_image_1": detail_tasks[0],
            "detail_image_2": detail_tasks[1],
            "detail_image_3": detail_tasks[2],
        },
        "summary": {
            "total_tasks": 4,
            "ai_tasks_count": 1,
            "localization_tasks_count": 3,
            "provider_calls_allowed": False,
            "ozon_reimport_allowed": False,
            "full_set_ai_generation_allowed": False,
            "main_image_ai_budget": "ONE_PAID_GENERATION",
            "detail_localization_budget": "ZERO_PAID_AI",
        },
        "execution_guard": dict(EXECUTION_GUARD),
        "blocked_actions": list(BLOCKED_ACTIONS),
        "safety_flags": dict(SAFETY_FLAGS),
        "next_action": _next_action_for_plan(product_context, source_manifest),
    }


def _build_product_reference(product_context: dict | None) -> dict[str, Any]:
    ctx = product_context or {}
    return {
        "product_id": ctx.get("product_id"),
        "offer_id": ctx.get("offer_id"),
        "ozon_product_id": ctx.get("ozon_product_id"),
        "name": ctx.get("name") or ctx.get("title") or "",
    }


def _next_action_for_plan(product_context: dict | None, source_manifest: dict | None) -> str:
    if not product_context or not product_context.get("product_id"):
        return "provide_product_context"
    if not source_manifest or not source_manifest.get("candidates"):
        return "provide_source_image_manifest"
    return "request_authorization_for_production_tasks"