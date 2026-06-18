"""Pure planning service for future image localization work."""
from __future__ import annotations

from app.services.image_tool_adapters import build_image_tool_adapter_contracts

IMAGE_ROLE_CLASSIFICATION_RULES = [
    "first_selected_image_defaults_to_primary_image_candidate",
    "size_keywords_route_to_size_chart_image",
    "spec_keywords_route_to_specification_image",
    "package_keywords_route_to_packaging_image",
    "other_selected_images_route_to_detail_or_benefit_image",
    "missing_identifier_routes_to_unknown",
]

CJK_TEXT_BLOCK_SCHEMA_FIELDS = [
    "image_id",
    "text",
    "language_hint",
    "bbox",
    "confidence",
    "contains_cjk",
    "text_density",
    "needs_translation",
    "needs_inpainting",
]

CJK_TEXT_DETECTION_STEPS = [
    "accept_selected_image_metadata",
    "plan_ocr_text_block_detection",
    "flag_cjk_text_blocks",
    "estimate_translation_and_inpainting_needs",
    "prepare_detection_report_schema",
]

TRANSLATION_REPLACEMENT_STEPS = [
    "translate_cjk_text_blocks_to_russian",
    "rewrite_marketing_copy_for_ozon_ru",
    "remove_original_cjk_text_regions",
    "render_russian_text_overlay",
    "validate_text_fit_and_readability",
]

TRANSLATED_BLOCK_SCHEMA_FIELDS = [
    "source_text",
    "translated_text_ru",
    "rewrite_required",
    "target_bbox",
    "font_size_policy",
    "render_status",
    "needs_inpainting",
    "needs_manual_review",
]

LOCALIZED_IMAGE_QUALITY_CHECK_STEPS = [
    "check_no_cjk_text_remaining",
    "check_russian_text_fit",
    "check_text_readability",
    "check_product_visibility",
    "check_ozon_image_rule_alignment",
]

LOCALIZED_IMAGE_QUALITY_RESULT_SCHEMA_FIELDS = [
    "image_id",
    "contains_cjk_after",
    "russian_text_overflow",
    "readability_score",
    "product_visibility_ok",
    "ozon_rule_alignment_status",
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


def _selected_images(product_context: dict) -> list:
    selected_images = product_context.get("selected_images")
    if isinstance(selected_images, list):
        return selected_images

    for key in ("images_summary", "manual_image_selection"):
        image_summary = product_context.get(key)
        if isinstance(image_summary, dict):
            selected_images = image_summary.get("selected_images") or image_summary.get("images")
            if isinstance(selected_images, list):
                return selected_images

    images_summary = product_context.get("images_summary")
    if not isinstance(images_summary, dict):
        images_summary = product_context.get("manual_image_selection")
    if isinstance(images_summary, dict):
        selected_count = int(images_summary.get("selected_count") or 0)
        return [{} for _ in range(selected_count)]

    return []


def _image_identifier(image_item: object) -> str:
    if isinstance(image_item, str):
        return image_item
    if not isinstance(image_item, dict):
        return ""
    for key in ("path", "filename", "file_name", "source_path", "local_path", "url"):
        value = image_item.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _role_for_image(identifier: str, index: int) -> str:
    normalized = identifier.lower()
    if index == 0:
        return "primary_image_candidate"
    if not normalized:
        return "unknown"
    if any(keyword in normalized for keyword in ("size", "尺寸", "размер")):
        return "size_chart_image"
    if any(keyword in normalized for keyword in ("spec", "参数", "характерист")):
        return "specification_image"
    if any(keyword in normalized for keyword in ("package", "包装", "упаков")):
        return "packaging_image"
    return "detail_or_benefit_image"


def classify_image_roles(product_context: dict) -> dict:
    """Classify selected image roles from in-memory metadata only."""
    role_counts = {
        "primary_image_candidate": 0,
        "detail_or_benefit_image": 0,
        "size_chart_image": 0,
        "specification_image": 0,
        "packaging_image": 0,
        "unknown": 0,
    }
    image_roles = []
    for index, image_item in enumerate(_selected_images(product_context)):
        identifier = _image_identifier(image_item)
        role = _role_for_image(identifier, index)
        role_counts[role] += 1
        image_roles.append(
            {
                "index": index,
                "identifier": identifier,
                "role": role,
                "status": "PLANNED_CLASSIFICATION_ONLY",
                "execution_allowed": False,
            }
        )

    return {
        "version": "image_role_classifier_v1",
        "status": "PLANNED_CLASSIFICATION_ONLY",
        "execution_allowed": False,
        "image_roles": image_roles,
        "role_counts": role_counts,
        "classification_rules": list(IMAGE_ROLE_CLASSIFICATION_RULES),
        "safety_guards": {
            "image_file_read_blocked": True,
            "ocr_blocked": True,
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "artifact_write_blocked": True,
        },
    }


def build_cjk_text_detection_plan(product_context: dict) -> dict:
    """Return the planned CJK text-block detection schema without OCR execution."""
    return {
        "version": "cjk_text_detection_plan_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "ocr_adapter": "PaddleOCR",
        "selected_image_count": len(_selected_images(product_context)),
        "text_block_schema": list(CJK_TEXT_BLOCK_SCHEMA_FIELDS),
        "planned_detection_steps": list(CJK_TEXT_DETECTION_STEPS),
        "planned_inputs": [
            "selected_image_metadata",
            "image_role_classification",
            "future_local_image_paths",
        ],
        "planned_outputs": [
            "detected_text_blocks",
            "cjk_text_block_candidates",
            "text_detection_report",
        ],
        "safety_guards": {
            "image_file_read_blocked": True,
            "ocr_execution_blocked": True,
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "artifact_write_blocked": True,
        },
        "forbidden_actions": [
            "read_image_binary",
            "run_ocr",
            "call_vision_provider",
            "call_ai_provider",
            "call_external_api",
            "process_image_pixels",
            "write_artifact",
        ],
    }


def build_translation_replacement_plan(product_context: dict) -> dict:
    """Return the planned translation/replacement schema without executing providers."""
    return {
        "version": "translation_replacement_plan_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "translation_adapter": "DeepL_or_glossary_translator",
        "selected_image_count": len(_selected_images(product_context)),
        "replacement_strategy": {
            "translation_execution": "blocked",
            "rewrite_execution": "blocked",
            "inpainting_execution": "blocked",
            "render_execution": "blocked",
            "quality_validation_execution": "planned_schema_only",
        },
        "planned_steps": list(TRANSLATION_REPLACEMENT_STEPS),
        "translated_block_schema": list(TRANSLATED_BLOCK_SCHEMA_FIELDS),
        "planned_inputs": [
            "cjk_text_block_candidates",
            "image_role_classification",
            "russian_title",
            "russian_benefits",
            "russian_attributes",
        ],
        "planned_outputs": [
            "translated_text_blocks",
            "localized_image_layout_plan",
            "manual_review_flags",
        ],
        "safety_guards": {
            "translation_api_blocked": True,
            "image_file_read_blocked": True,
            "ocr_execution_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "artifact_write_blocked": True,
        },
        "forbidden_actions": [
            "call_translation_api",
            "call_ai_provider",
            "read_image_binary",
            "remove_image_text",
            "inpaint_image_pixels",
            "render_image_overlay",
            "write_artifact",
        ],
    }


def build_localized_image_quality_check_plan(product_context: dict) -> dict:
    """Return the planned localized-image quality schema without inspecting images."""
    return {
        "version": "localized_image_quality_check_plan_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "selected_image_count": len(_selected_images(product_context)),
        "quality_check_steps": list(LOCALIZED_IMAGE_QUALITY_CHECK_STEPS),
        "quality_result_schema": list(LOCALIZED_IMAGE_QUALITY_RESULT_SCHEMA_FIELDS),
        "planned_inputs": [
            "localized_image_layout_plan",
            "translated_text_blocks",
            "image_role_classification",
            "future_localized_image_metadata",
        ],
        "planned_outputs": [
            "image_localization_report.json",
            "localized_image_review_flags",
        ],
        "safety_guards": {
            "image_file_read_blocked": True,
            "ocr_execution_blocked": True,
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_processing_blocked": True,
            "artifact_write_blocked": True,
        },
        "forbidden_actions": [
            "read_image_binary",
            "run_ocr",
            "call_vision_provider",
            "call_ai_provider",
            "call_external_api",
            "process_image_pixels",
            "write_artifact",
        ],
    }


def build_image_localization_plan(product_context: dict) -> dict:
    """Return an Image Localization v1 plan without executing image work."""
    contracts = build_image_tool_adapter_contracts()
    image_role_classification = classify_image_roles(product_context)
    cjk_text_detection_plan = build_cjk_text_detection_plan(product_context)
    translation_replacement_plan = build_translation_replacement_plan(product_context)
    localized_image_quality_check_plan = build_localized_image_quality_check_plan(
        product_context
    )
    return {
        "version": "image_localization_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "source_image_summary": _source_image_summary(product_context),
        "image_role_classification": image_role_classification,
        "cjk_text_detection_plan": cjk_text_detection_plan,
        "translation_replacement_plan": translation_replacement_plan,
        "localized_image_quality_check_plan": localized_image_quality_check_plan,
        "future_inputs": [
            "manual_selection.json",
            "local_image_paths",
            "russian_title",
            "russian_benefits",
            "russian_attributes",
        ],
        "future_outputs": [
            "localized_images/",
            "image_localization_report.json",
        ],
        "steps": [
            {
                "step": "classify_image_roles",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "planned_inputs": ["manual_selection.json", "local_image_paths"],
                "planned_outputs": ["image_role_classification"],
            },
            {
                "step": "detect_cjk_text_blocks",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "adapter_contract": "ocr",
                "planned_inputs": contracts["ocr"]["planned_inputs"],
                "planned_outputs": contracts["ocr"]["planned_outputs"],
            },
            {
                "step": "translate_and_replace_text",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "adapter_contracts": ["translation", "inpainting", "template_renderer"],
                "planned_inputs": [
                    "detected_text_blocks",
                    "russian_title",
                    "russian_benefits",
                    "russian_attributes",
                ],
                "planned_outputs": ["localized_image_layout_plan"],
            },
            {
                "step": "quality_check_localized_image",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "planned_inputs": ["localized_image_layout_plan"],
                "planned_outputs": ["image_localization_report.json"],
            },
        ],
        "localization_tasks": [
            {
                "task": "detect_cjk_text",
                "status": "PLANNED_ONLY",
                "requires_ocr": True,
                "execution_allowed": False,
            },
            {
                "task": "translate_text_to_russian",
                "status": "PLANNED_ONLY",
                "requires_translation_api": True,
                "execution_allowed": False,
            },
            {
                "task": "remove_or_repaint_source_text",
                "status": "PLANNED_ONLY",
                "requires_image_editing": True,
                "execution_allowed": False,
            },
            {
                "task": "render_russian_text_overlay",
                "status": "PLANNED_ONLY",
                "requires_design_generation": True,
                "execution_allowed": False,
            },
            {
                "task": "quality_check_ozon_image_rules",
                "status": "PLANNED_ONLY",
                "requires_vision_review": True,
                "execution_allowed": False,
            },
        ],
        "tool_contracts": {
            "ocr": contracts["ocr"],
            "translation": contracts["translation"],
            "inpainting": contracts["inpainting"],
            "template_renderer": contracts["template_renderer"],
        },
        "forbidden_actions": [
            "run_ocr",
            "call_translation_api",
            "call_ai_provider",
            "process_image_pixels",
            "write_artifact",
        ],
        "safety_guards": {
            "ocr_blocked": True,
            "vision_blocked": True,
            "ai_provider_blocked": True,
            "external_api_blocked": True,
            "image_generation_blocked": True,
            "artifact_write_blocked": True,
        },
    }
