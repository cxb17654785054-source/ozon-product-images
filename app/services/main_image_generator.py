"""Pure planning service for future Ozon main image generation."""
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
