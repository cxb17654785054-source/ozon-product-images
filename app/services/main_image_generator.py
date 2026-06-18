"""Pure planning service for future Ozon main image generation."""
from __future__ import annotations

from app.services.image_tool_adapters import build_image_tool_adapter_contracts


MAIN_IMAGE_CANDIDATE_SELECTION_RULES = [
    "prefer_primary_image_candidate",
    "prefer_product_clear_visible",
    "prefer_no_heavy_text_overlay",
    "prefer_clean_background_or_removable_background",
    "reject_size_chart_as_main_image",
    "reject_packaging_only_as_main_image",
    "reject_low_confidence_or_unknown_role",
]

MAIN_IMAGE_CANDIDATE_SCHEMA_FIELDS = [
    "image_id",
    "source_url",
    "local_asset_path",
    "role",
    "candidate_rank",
    "main_image_suitability_score",
    "selection_reasons",
    "template_compatibility",
    "needs_background_removal",
    "needs_text_cleanup",
]

MAIN_IMAGE_REJECTED_CANDIDATE_SCHEMA_FIELDS = [
    "image_id",
    "role",
    "rejection_reasons",
]

MAIN_IMAGE_TEMPLATE_SELECTION_RULES = [
    "prefer_clean_product_hero_for_primary_main_image",
    "use_benefit_badges_only_when_factual",
    "use_size_or_usage_context_only_when_verified",
    "do_not_cover_product_subject",
    "do_not_change_real_product_appearance",
    "keep_russian_text_secondary_to_product",
]

MAIN_IMAGE_TEMPLATE_SCHEMA_FIELDS = [
    "selected_template_id",
    "candidate_image_id",
    "layout_slots",
    "badge_text_ru",
    "size_or_usage_context_ru",
    "background_strategy",
    "subject_positioning",
    "text_priority",
    "template_rejection_reasons",
]

MAIN_IMAGE_TEMPLATE_OPTIONS = [
    {
        "template_id": "template_a_clean_product_hero",
        "template_name": "Template A clean product hero",
        "intended_use": "Primary Ozon main image with product as the clear subject.",
        "layout_slots": ["product_subject", "clean_background"],
        "required_inputs": ["candidate_image_id", "local_asset_path_reference"],
        "optional_inputs": ["background_strategy"],
        "not_allowed_elements": [
            "unverified_badges",
            "size_chart_overlay",
            "product_shape_changes",
        ],
    },
    {
        "template_id": "template_b_product_with_benefit_badges",
        "template_name": "Template B product with benefit badges",
        "intended_use": "Main image variant with factual Russian benefit badges.",
        "layout_slots": ["product_subject", "benefit_badge_slots", "clean_background"],
        "required_inputs": ["candidate_image_id", "verified_benefit_text_ru"],
        "optional_inputs": ["badge_count", "background_strategy"],
        "not_allowed_elements": [
            "unverified_claims",
            "badge_overlap_on_product",
            "heavy_text_overlay",
        ],
    },
    {
        "template_id": "template_c_product_with_size_or_usage_context",
        "template_name": "Template C product with size or usage context",
        "intended_use": "Main image variant with verified size or usage context.",
        "layout_slots": ["product_subject", "context_text_slot", "clean_background"],
        "required_inputs": ["candidate_image_id", "verified_size_or_usage_context_ru"],
        "optional_inputs": ["context_icon_reference", "background_strategy"],
        "not_allowed_elements": [
            "unverified_dimensions",
            "packaging_only_subject",
            "product_appearance_changes",
        ],
    },
]

MAIN_IMAGE_META_SCHEMA_FIELDS = [
    "product_id",
    "source_candidate_image_id",
    "selected_template_id",
    "generated_asset_id",
    "generated_asset_path",
    "generation_status",
    "background_strategy",
    "subject_positioning",
    "text_overlay_ru",
    "badge_text_ru",
    "size_or_usage_context_ru",
    "template_version",
    "created_at",
]

MAIN_IMAGE_GENERATION_TRACE_SCHEMA_FIELDS = [
    "candidate_selection_version",
    "template_plan_version",
    "adapters_required",
    "external_execution_allowed",
    "image_processing_performed",
    "generation_steps_planned",
    "generation_steps_completed",
]

MAIN_IMAGE_REVIEW_SCHEMA_FIELDS = [
    "needs_human_review",
    "review_status",
    "review_reasons",
    "approved_for_ozon_upload",
    "rejection_reasons",
]

OZON_MAIN_IMAGE_RULE_CHECK_STEPS = [
    "check_product_subject_clear",
    "check_background_clean_or_acceptable",
    "check_no_misleading_elements",
    "check_text_does_not_cover_product",
    "check_russian_text_is_secondary",
    "check_no_unverified_claim_badges",
    "check_template_keeps_real_product_appearance",
    "check_main_image_ready_for_human_review",
]

OZON_MAIN_IMAGE_RULE_RESULT_SCHEMA_FIELDS = [
    "image_id",
    "generated_asset_id",
    "product_subject_clear",
    "background_status",
    "misleading_elements_detected",
    "text_covers_product",
    "russian_text_priority_ok",
    "unverified_claim_badges_detected",
    "real_product_appearance_preserved",
    "ready_for_human_review",
    "approved_for_ozon_upload",
    "needs_rework",
    "review_reasons",
]


def _source_image_summary(product_context: dict) -> dict:
    images_summary = product_context.get("images_summary")
    if not isinstance(images_summary, dict):
        images_summary = product_context.get("manual_image_selection")
    if not isinstance(images_summary, dict):
        images_summary = {}
    selected_count = int(images_summary.get("selected_count") or 0)
    return {
        "selected_count": selected_count,
        "has_manual_selection": selected_count > 0,
    }


def select_main_image_candidates(product_context: dict) -> dict:
    """Return a non-executable candidate selection schema for future main images."""
    return {
        "version": "main_image_candidate_selection_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "source_image_summary": _source_image_summary(product_context),
        "candidate_selection_rules": MAIN_IMAGE_CANDIDATE_SELECTION_RULES,
        "candidate_schema": MAIN_IMAGE_CANDIDATE_SCHEMA_FIELDS,
        "rejected_candidate_schema": MAIN_IMAGE_REJECTED_CANDIDATE_SCHEMA_FIELDS,
        "planned_inputs": [
            "selected_image_role_metadata",
            "manual_selection.json",
            "local_asset_path_references",
        ],
        "planned_outputs": [
            "ranked_main_image_candidates",
            "rejected_main_image_candidates",
        ],
        "safety_guards": {
            "image_file_read_blocked": True,
            "ocr_execution_blocked": True,
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "image_generation_blocked": True,
            "artifact_write_blocked": True,
        },
    }


def build_main_image_template_plan(product_context: dict) -> dict:
    """Return a non-executable A/B/C template schema for future main images."""
    return {
        "version": "main_image_template_plan_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "source_image_summary": _source_image_summary(product_context),
        "template_options": MAIN_IMAGE_TEMPLATE_OPTIONS,
        "template_selection_rules": MAIN_IMAGE_TEMPLATE_SELECTION_RULES,
        "template_schema": MAIN_IMAGE_TEMPLATE_SCHEMA_FIELDS,
        "planned_inputs": [
            "main_image_candidate_selection",
            "russian_title",
            "verified_russian_benefits",
            "verified_size_or_usage_context",
        ],
        "planned_outputs": [
            "selected_template_plan",
            "template_rejection_reasons",
        ],
        "safety_guards": {
            "image_file_read_blocked": True,
            "ocr_execution_blocked": True,
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "image_generation_blocked": True,
            "artifact_write_blocked": True,
        },
    }


def build_main_image_meta_schema(product_context: dict) -> dict:
    """Return a non-executable metadata schema for future main image artifacts."""
    return {
        "version": "main_image_meta_schema_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "source_image_summary": _source_image_summary(product_context),
        "main_image_meta_schema": MAIN_IMAGE_META_SCHEMA_FIELDS,
        "generation_trace_schema": MAIN_IMAGE_GENERATION_TRACE_SCHEMA_FIELDS,
        "review_schema": MAIN_IMAGE_REVIEW_SCHEMA_FIELDS,
        "planned_inputs": [
            "main_image_candidate_selection",
            "main_image_template_plan",
            "planned_generation_steps",
            "human_review_decision",
        ],
        "planned_outputs": [
            "main_image_meta.json",
            "generation_trace",
            "review_status",
        ],
        "safety_guards": {
            "image_file_read_blocked": True,
            "ocr_execution_blocked": True,
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "image_generation_blocked": True,
            "artifact_write_blocked": True,
        },
    }


def build_ozon_main_image_rule_check_plan(product_context: dict) -> dict:
    """Return a non-executable Ozon main image rule check schema."""
    return {
        "version": "ozon_main_image_rule_check_plan_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "source_image_summary": _source_image_summary(product_context),
        "rule_check_steps": OZON_MAIN_IMAGE_RULE_CHECK_STEPS,
        "rule_result_schema": OZON_MAIN_IMAGE_RULE_RESULT_SCHEMA_FIELDS,
        "planned_inputs": [
            "main_image_candidate_selection",
            "main_image_template_plan",
            "main_image_meta_schema",
            "human_review_policy",
        ],
        "planned_outputs": [
            "ozon_main_image_rule_check_result",
            "human_review_readiness",
        ],
        "safety_guards": {
            "real_product_appearance_change_blocked": True,
            "unverified_benefit_claims_blocked": True,
            "text_over_product_subject_blocked": True,
            "human_review_bypass_blocked": True,
            "ozon_auto_upload_blocked": True,
            "image_file_read_blocked": True,
            "ocr_execution_blocked": True,
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "image_generation_blocked": True,
            "artifact_write_blocked": True,
        },
    }


def build_template_main_image_generation_plan(product_context: dict) -> dict:
    """Return a Template Main Image Generator v1 plan without rendering."""
    contracts = build_image_tool_adapter_contracts()
    return {
        "version": "template_main_image_generator_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "source_image_summary": _source_image_summary(product_context),
        "future_inputs": [
            "manual_selection.json",
            "local_image_paths",
            "russian_title",
            "russian_benefits",
        ],
        "future_outputs": ["main_image_v1.png", "main_image_meta.json"],
        "main_image_candidate_selection": select_main_image_candidates(product_context),
        "main_image_template_plan": build_main_image_template_plan(product_context),
        "main_image_meta_schema": build_main_image_meta_schema(product_context),
        "ozon_main_image_rule_check_plan": build_ozon_main_image_rule_check_plan(
            product_context
        ),
        "templates": [
            {
                "template_id": "template_a_white_background",
                "label": "Template A white background",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
            },
            {
                "template_id": "template_b_benefit_labels",
                "label": "Template B benefit labels",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
            },
            {
                "template_id": "template_c_light_scene",
                "label": "Template C light scene",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
            },
        ],
        "steps": [
            {
                "step": "select_primary_image_candidate",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "planned_inputs": ["manual_selection.json", "local_image_paths"],
                "planned_outputs": ["primary_image_candidate"],
            },
            {
                "step": "remove_background",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "adapter_contract": "background_removal",
                "planned_inputs": contracts["background_removal"]["planned_inputs"],
                "planned_outputs": contracts["background_removal"]["planned_outputs"],
            },
            {
                "step": "apply_template",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "adapter_contract": "template_renderer",
                "planned_inputs": ["template_id", "primary_image_candidate"],
                "planned_outputs": ["main_image_layout_plan"],
            },
            {
                "step": "render_russian_benefit_labels",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "adapter_contract": "template_renderer",
                "planned_inputs": ["russian_benefits", "main_image_layout_plan"],
                "planned_outputs": ["label_layout_plan"],
            },
            {
                "step": "export_main_image_metadata",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "planned_inputs": ["label_layout_plan"],
                "planned_outputs": ["main_image_meta.json"],
            },
        ],
        "generation_tasks": [
            {
                "task": "select_best_primary_image_candidate",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
            },
            {
                "task": "remove_or_clean_background",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
            },
            {
                "task": "crop_and_center_product",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
            },
            {
                "task": "optional_russian_benefit_label_overlay",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
            },
            {
                "task": "export_ozon_ready_main_image_metadata",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
            },
        ],
        "tool_contracts": {
            "background_removal": contracts["background_removal"],
            "template_renderer": contracts["template_renderer"],
        },
        "forbidden_actions": [
            "import_rembg",
            "remove_background",
            "render_image",
            "process_image_pixels",
            "write_artifact",
        ],
        "safety_guards": {
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "image_generation_blocked": True,
            "artifact_write_blocked": True,
        },
    }
