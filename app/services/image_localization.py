"""Pure planning service for future image localization work."""
from __future__ import annotations

from app.services.image_tool_adapters import build_image_tool_adapter_contracts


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


def build_image_localization_plan(product_context: dict) -> dict:
    """Return an Image Localization v1 plan without executing image work."""
    contracts = build_image_tool_adapter_contracts()
    return {
        "version": "image_localization_v1",
        "status": "PLANNED_ONLY",
        "execution_allowed": False,
        "product_id": product_context.get("product_id"),
        "source_image_summary": _source_image_summary(product_context),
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
