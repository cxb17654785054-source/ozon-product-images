import json

from app.services.image_localization import build_image_localization_plan
from app.services.image_tool_adapters import (
    BackgroundRemovalAdapterContract,
    InpaintingAdapterContract,
    OCRAdapterContract,
    TemplateRendererContract,
    TranslationAdapterContract,
    build_image_tool_adapter_contracts,
)
from app.services.main_image_generator import build_template_main_image_generation_plan


def test_image_tool_adapter_contracts_are_contract_only_and_non_executable():
    contracts = build_image_tool_adapter_contracts()

    assert set(contracts) == {
        "ocr",
        "translation",
        "inpainting",
        "background_removal",
        "template_renderer",
    }
    for contract in contracts.values():
        assert contract["status"] == "CONTRACT_ONLY"
        assert contract["execution_allowed"] is False
        assert contract["planned_inputs"]
        assert contract["planned_outputs"]
        assert set(contract["forbidden_actions"]) >= {
            "import_real_tool",
            "call_real_tool",
            "external_api_call",
            "read_image_binary",
            "write_artifact",
        }

    assert contracts["ocr"]["borrowed_direction"] == "PaddleOCR"
    assert contracts["translation"]["borrowed_direction"] == "DeepL/translation API"
    assert contracts["inpainting"]["borrowed_direction"] == "IOPaint/lama-cleaner"
    assert contracts["background_removal"]["borrowed_direction"] == "rembg"
    assert contracts["template_renderer"]["borrowed_direction"] == "Canva/Adobe Express design workflow"


def test_contract_classes_are_independently_callable():
    for contract_cls in (
        OCRAdapterContract,
        TranslationAdapterContract,
        InpaintingAdapterContract,
        BackgroundRemovalAdapterContract,
        TemplateRendererContract,
    ):
        contract = contract_cls().describe()
        assert contract["status"] == "CONTRACT_ONLY"
        assert contract["execution_allowed"] is False
        assert contract["planned_inputs"]
        assert contract["planned_outputs"]


def test_image_localization_plan_is_pure_planning_schema():
    product_context = {
        "product_id": 38,
        "images_summary": {"selected_count": 2},
        "title_ru": "slow feeder bowl",
        "benefits_ru": ["slow feeding", "non-slip base"],
        "attributes_ru": {"brand": "no brand"},
    }

    plan = build_image_localization_plan(product_context)
    serialized_plan = json.dumps(plan, ensure_ascii=False)

    assert plan["version"] == "image_localization_v1"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert [step["step"] for step in plan["steps"]] == [
        "classify_image_roles",
        "detect_cjk_text_blocks",
        "translate_and_replace_text",
        "quality_check_localized_image",
    ]
    assert plan["future_inputs"] == [
        "manual_selection.json",
        "local_image_paths",
        "russian_title",
        "russian_benefits",
        "russian_attributes",
    ]
    assert plan["future_outputs"] == [
        "localized_images/",
        "image_localization_report.json",
    ]
    assert plan["source_image_summary"]["selected_count"] == 2
    assert plan["tool_contracts"]["ocr"]["execution_allowed"] is False
    assert plan["tool_contracts"]["translation"]["execution_allowed"] is False
    assert "write_artifact" in serialized_plan
    assert '"execution_allowed": true' not in serialized_plan


def test_template_main_image_generation_plan_is_pure_planning_schema():
    product_context = {
        "product_id": 38,
        "images_summary": {"selected_count": 3},
        "title_ru": "slow feeder bowl",
        "benefits_ru": ["safe plastic", "easy to wash"],
    }

    plan = build_template_main_image_generation_plan(product_context)
    serialized_plan = json.dumps(plan, ensure_ascii=False)

    assert plan["version"] == "template_main_image_generator_v1"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert [step["step"] for step in plan["steps"]] == [
        "select_primary_image_candidate",
        "remove_background",
        "apply_template",
        "render_russian_benefit_labels",
        "export_main_image_metadata",
    ]
    assert [template["template_id"] for template in plan["templates"]] == [
        "template_a_white_background",
        "template_b_benefit_labels",
        "template_c_light_scene",
    ]
    assert plan["future_outputs"] == ["main_image_v1.png", "main_image_meta.json"]
    assert plan["source_image_summary"]["selected_count"] == 3
    assert plan["tool_contracts"]["background_removal"]["execution_allowed"] is False
    assert plan["tool_contracts"]["template_renderer"]["execution_allowed"] is False
    assert "write_artifact" in serialized_plan
    assert '"execution_allowed": true' not in serialized_plan
