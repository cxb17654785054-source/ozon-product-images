import json

from app.services.image_localization import (
    build_cjk_text_detection_plan,
    build_image_localization_plan,
    build_localized_image_quality_check_plan,
    build_translation_replacement_plan,
    classify_image_roles,
)
from app.services.image_tool_adapters import (
    BackgroundRemovalAdapterContract,
    InpaintingAdapterContract,
    OCRAdapterContract,
    TemplateRendererContract,
    TranslationAdapterContract,
    build_autonomous_image_exception_gate,
    build_autonomous_image_execution_manifest,
    build_autonomous_image_execution_simulation,
    build_goal_image_mvp_phase_boundary_report,
    build_image_adapter_readiness_check,
    build_mock_image_adapter_boundary_contracts,
    build_mock_image_adapter_contract_bundle,
    build_mock_image_adapter_validation_report,
    build_mock_image_adapter_output_sample_contracts,
    build_image_adapter_readiness_manifest,
    build_image_autonomous_execution_policy,
    build_image_execution_plan_v2,
    build_image_mvp_completion_report,
    build_image_output_artifact_contracts,
    build_image_output_manifest_schema,
    build_image_mvp_autonomous_readiness_summary,
    build_image_preflight_compatibility_summary,
    build_image_preflight_integration_check,
    build_image_payload_to_preflight_bridge,
    build_image_payload_preflight_check,
    build_image_real_execution_dry_run_package,
    build_image_tool_adapter_contracts,
    build_guarded_listing_image_payload_preview,
    build_listing_image_payload_schema,
    build_real_adapter_implementation_authorization_gate,
)
from app.services.main_image_generator import (
    build_main_image_meta_schema,
    build_main_image_template_plan,
    build_ozon_main_image_rule_check_plan,
    build_template_main_image_generation_plan,
    select_main_image_candidates,
)


def make_product_38_image_mvp_context() -> dict:
    image_assets = [
        {
            "image_id": "product-38-hero",
            "source_url": "https://example.invalid/product-38/hero",
            "local_asset_path": "memory://product_38/hero_clean",
            "role_hint": "primary_image_candidate",
            "has_cjk_text_hint": False,
            "product_visible_hint": True,
            "background_hint": "clean_white",
            "text_overlay_hint": "none",
        },
        {
            "image_id": "product-38-benefit-cjk",
            "source_url": "https://example.invalid/product-38/detail-benefit",
            "local_asset_path": "memory://product_38/detail_benefit_cjk",
            "role_hint": "detail_or_benefit_image",
            "has_cjk_text_hint": True,
            "product_visible_hint": True,
            "background_hint": "lifestyle_light",
            "text_overlay_hint": "cjk_marketing_copy",
        },
        {
            "image_id": "product-38-size-chart",
            "source_url": "https://example.invalid/product-38/size",
            "local_asset_path": "memory://product_38/size_chart",
            "role_hint": "size_chart_image",
            "has_cjk_text_hint": True,
            "product_visible_hint": False,
            "background_hint": "chart",
            "text_overlay_hint": "size_table",
        },
        {
            "image_id": "product-38-package",
            "source_url": "https://example.invalid/product-38/package",
            "local_asset_path": "memory://product_38/package_box",
            "role_hint": "packaging_image",
            "has_cjk_text_hint": False,
            "product_visible_hint": True,
            "background_hint": "packaging",
            "text_overlay_hint": "package_label",
        },
    ]
    selected_images = [
        {
            "image_id": item["image_id"],
            "source_url": item["source_url"],
            "local_asset_path": item["local_asset_path"],
            "path": item["local_asset_path"],
            "filename": item["local_asset_path"].rsplit("/", 1)[-1],
            "role_hint": item["role_hint"],
        }
        for item in image_assets
    ]

    return {
        "product_id": 38,
        "title_ru": "slow feeder bowl",
        "benefits_ru": ["slow feeding", "easy to wash", "stable base"],
        "attributes_ru": {"brand": "no brand", "material": "plastic"},
        "image_assets": image_assets,
        "selected_images": selected_images,
        "images_summary": {
            "selected_count": len(selected_images),
            "selected_images": selected_images,
        },
    }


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


def test_build_mock_image_adapter_output_sample_contracts_are_contract_only():
    contracts = build_mock_image_adapter_output_sample_contracts()

    assert contracts["version"] == "mock_image_adapter_output_sample_contracts_v1"
    assert contracts["status"] == "MOCK_OUTPUT_CONTRACT_ONLY"
    assert contracts["execution_allowed"] is False
    assert contracts["real_execution_allowed"] is False
    assert contracts["provider_execution_allowed"] is False
    assert contracts["image_file_read_allowed"] is False
    assert contracts["human_intervention_required"] is False
    assert set(contracts["adapter_output_samples"]) == {
        "ocr_adapter",
        "translation_adapter",
        "background_removal_adapter",
        "template_renderer_adapter",
        "inpainting_adapter",
        "artifact_writer_adapter",
    }

    for adapter_sample in contracts["adapter_output_samples"].values():
        assert adapter_sample["mode"] == "mock_output_contract_only"
        assert adapter_sample["sample_output"] is not None
        assert adapter_sample["execution_allowed"] is False
        assert adapter_sample["real_execution_allowed"] is False
        assert adapter_sample["provider_execution_allowed"] is False
        assert adapter_sample["image_file_read_allowed"] is False

    assert contracts["feeds_contracts"] == [
        "image_output_artifact_contracts",
        "image_output_manifest_schema",
        "listing_image_payload_schema",
        "autonomous_image_exception_gate",
    ]
    assert set(contracts["blocked_capabilities"]) == {
        "real_image_file_read",
        "real_image_processing",
        "real_ocr",
        "real_vision",
        "real_provider_call",
        "external_api_call",
        "db_write",
        "ozon_api_write",
    }

    serialized = json.dumps(contracts, ensure_ascii=False)
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"provider_execution_allowed": true' not in serialized
    assert '"image_file_read_allowed": true' not in serialized


def test_build_mock_image_adapter_output_sample_contracts_use_non_real_samples():
    contracts = build_mock_image_adapter_output_sample_contracts()
    samples = contracts["adapter_output_samples"]

    assert samples["ocr_adapter"]["sample_output"] == {
        "detected_text_blocks": [],
        "confidence": 0.0,
        "requires_real_ocr": False,
    }
    assert samples["translation_adapter"]["sample_output"] == {
        "translated_text_blocks": [],
        "source_language": "zh",
        "target_language": "ru",
        "requires_real_translation_provider": False,
    }
    assert samples["background_removal_adapter"]["sample_output"] == {
        "background_removed_artifact_ref": None,
        "artifact_status": "mock_not_generated",
        "requires_real_image_processing": False,
    }
    assert samples["template_renderer_adapter"]["sample_output"] == {
        "rendered_artifact_ref": None,
        "artifact_status": "mock_not_generated",
        "requires_real_rendering": False,
    }
    assert samples["inpainting_adapter"]["sample_output"] == {
        "inpainted_artifact_ref": None,
        "artifact_status": "mock_not_generated",
        "requires_real_inpainting": False,
    }
    assert samples["artifact_writer_adapter"]["sample_output"] == {
        "manifest_entry": {},
        "write_status": "mock_not_written",
        "requires_real_file_write": False,
    }

    serialized = json.dumps(contracts, ensure_ascii=False).lower()
    assert "data/collection_images" not in serialized
    assert "collection_images" not in serialized
    assert "http://" not in serialized
    assert "https://" not in serialized
    assert "provider_result" not in serialized
    assert "real_provider_result" not in serialized
    assert "generated_artifact_path" not in serialized
    assert "image_path" not in serialized


def test_build_mock_image_adapter_contract_bundle_closure():
    bundle = build_mock_image_adapter_contract_bundle()

    assert bundle["version"] == "mock_image_adapter_contract_bundle_v1"
    assert bundle["status"] == "MOCK_CONTRACT_BUNDLE_READY"
    assert bundle["execution_allowed"] is False
    assert bundle["real_execution_allowed"] is False
    assert bundle["provider_execution_allowed"] is False
    assert bundle["image_file_read_allowed"] is False
    assert bundle["human_intervention_required"] is False
    assert bundle["boundary_contracts"] is not None
    assert bundle["output_sample_contracts"] is not None
    assert set(bundle["adapter_contract_matrix"]) == {
        "ocr_adapter",
        "translation_adapter",
        "background_removal_adapter",
        "template_renderer_adapter",
        "inpainting_adapter",
        "artifact_writer_adapter",
    }
    assert bundle["contract_closure"]["all_adapters_have_boundary_contracts"] is True
    assert bundle["contract_closure"]["all_adapters_have_output_sample_contracts"] is True
    assert bundle["contract_closure"]["ready_for_mock_adapter_validation"] is True
    assert bundle["contract_closure"]["ready_for_real_execution"] is False

    for adapter_entry in bundle["adapter_contract_matrix"].values():
        assert adapter_entry["has_boundary_contract"] is True
        assert adapter_entry["has_output_sample_contract"] is True
        assert adapter_entry["mode"] == "mock_contract_only"
        assert adapter_entry["ready_for_mock_validation"] is True
        assert adapter_entry["real_execution_allowed"] is False

    serialized = json.dumps(bundle, ensure_ascii=False)
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"provider_execution_allowed": true' not in serialized
    assert '"image_file_read_allowed": true' not in serialized


def test_build_mock_image_adapter_contract_bundle_all_adapters_have_contracts():
    bundle = build_mock_image_adapter_contract_bundle()
    boundary_names = list(bundle["boundary_contracts"]["adapters"].keys())
    sample_names = list(bundle["output_sample_contracts"]["adapter_output_samples"].keys())
    matrix_names = list(bundle["adapter_contract_matrix"].keys())

    assert sorted(boundary_names) == sorted(matrix_names)
    assert sorted(sample_names) == sorted(matrix_names)
    assert len(matrix_names) == 6


def test_build_mock_image_adapter_validation_report_validates_all_contracts():
    report = build_mock_image_adapter_validation_report()

    assert report["version"] == "mock_image_adapter_validation_report_v1"
    assert report["status"] == "MOCK_ADAPTER_CONTRACTS_VALIDATED"
    assert report["execution_allowed"] is False
    assert report["real_execution_allowed"] is False
    assert report["provider_execution_allowed"] is False
    assert report["image_file_read_allowed"] is False
    assert report["human_intervention_required"] is False
    assert report["validated_adapter_count"] == 6
    assert report["failed_adapter_count"] == 0
    assert set(report["validated_adapters"]) == {
        "ocr_adapter",
        "translation_adapter",
        "background_removal_adapter",
        "template_renderer_adapter",
        "inpainting_adapter",
        "artifact_writer_adapter",
    }
    assert report["failed_adapters"] == []
    assert report["validation_summary"]["all_adapters_have_boundary_contracts"] is True
    assert report["validation_summary"]["all_adapters_have_output_sample_contracts"] is True
    assert report["validation_summary"]["ready_for_mock_adapter_validation"] is True
    assert report["validation_summary"]["ready_for_real_execution"] is False
    assert set(report["real_execution_blockers"]) == {
        "mock_contract_only",
        "real_adapter_implementation_missing",
        "explicit_authorization_required",
        "second_gate_required_before_provider_execution",
    }
    assert set(report["blocked_capabilities"]) == {
        "real_image_file_read",
        "real_image_processing",
        "real_ocr",
        "real_vision",
        "real_provider_call",
        "external_api_call",
        "db_write",
        "ozon_api_write",
    }

    serialized = json.dumps(report, ensure_ascii=False)
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"provider_execution_allowed": true' not in serialized
    assert '"image_file_read_allowed": true' not in serialized


def test_build_mock_image_adapter_validation_report_counts_match_matrix():
    report = build_mock_image_adapter_validation_report()
    bundle = build_mock_image_adapter_contract_bundle()
    matrix_names = list(bundle["adapter_contract_matrix"].keys())

    assert report["validated_adapter_count"] == len(matrix_names)
    assert sorted(report["validated_adapters"]) == sorted(matrix_names)


def test_build_mock_adapter_contract_readiness_closure_report():
    from app.services.image_tool_adapters import (
        build_mock_adapter_contract_readiness_closure_report,
    )

    artifacts = {
        "goal_image_mvp_phase_boundary_report": {
            "version": "goal_image_mvp_phase_boundary_report_v1",
            "status": "SCHEMA_READY_EXECUTION_BLOCKED",
        },
        "mock_image_adapter_contract_bundle": {
            "version": "mock_image_adapter_contract_bundle_v1",
            "contract_closure": {
                "ready_for_mock_adapter_validation": True,
            },
        },
        "mock_image_adapter_validation_report": {
            "version": "mock_image_adapter_validation_report_v1",
            "failed_adapter_count": 0,
            "failed_adapters": [],
            "validated_adapter_count": 6,
            "validation_summary": {
                "ready_for_mock_adapter_validation": True,
            },
        },
        "real_adapter_implementation_authorization_gate": {
            "execution_allowed": False,
        },
    }

    closure = build_mock_adapter_contract_readiness_closure_report(artifacts)

    assert closure["version"] == "mock_adapter_contract_readiness_closure_report_v1"
    assert closure["status"] == "MOCK_CONTRACT_CHAIN_CLOSED_REAL_EXECUTION_BLOCKED"
    assert closure["contract_chain_complete"] is True
    assert closure["mock_validation_complete"] is True
    assert closure["daily_passthrough_complete"] is True
    assert closure["ready_for_mock_adapter_validation"] is True
    assert closure["ready_for_real_adapter_implementation"] is False
    assert closure["ready_for_real_execution"] is False
    assert closure["execution_allowed"] is False
    assert closure["real_execution_allowed"] is False
    assert closure["provider_execution_allowed"] is False
    assert closure["image_file_read_allowed"] is False
    assert closure["human_intervention_required"] is False
    assert closure["validated_adapter_count"] == 6
    assert closure["failed_adapter_count"] == 0
    assert closure["failed_adapters"] == []
    assert closure["next_required_authorization"] == "real_adapter_implementation"
    assert closure["real_adapter_implementation_allowed"] is False
    assert closure["closure_checks"]["phase_boundary_report_present"] is True
    assert closure["closure_checks"]["contract_bundle_present"] is True
    assert closure["closure_checks"]["validation_report_present"] is True
    assert closure["closure_checks"]["validation_failed_adapter_count_zero"] is True
    assert closure["closure_checks"]["real_adapter_gate_blocks_execution"] is True
    assert closure["missing_artifacts"] == []
    assert "real_adapter_implementation_not_authorized" in closure["blockers"]
    assert "real_image_execution_not_authorized" in closure["blockers"]


def test_build_mock_adapter_contract_readiness_closure_report_missing_artifacts():
    from app.services.image_tool_adapters import (
        build_mock_adapter_contract_readiness_closure_report,
    )

    closure = build_mock_adapter_contract_readiness_closure_report({})

    assert closure["version"] == "mock_adapter_contract_readiness_closure_report_v1"
    assert closure["contract_chain_complete"] is False
    assert closure["closure_checks"]["phase_boundary_report_present"] is False
    assert closure["closure_checks"]["contract_bundle_present"] is False
    assert closure["closure_checks"]["validation_report_present"] is False
    assert "goal_image_mvp_phase_boundary_report" in closure["missing_artifacts"]
    assert "mock_image_adapter_contract_bundle" in closure["missing_artifacts"]
    assert "mock_image_adapter_validation_report" in closure["missing_artifacts"]
    assert "mock_contract_chain_not_complete" in closure["blockers"]


def test_build_mock_adapter_contract_readiness_closure_report_all_false():
    from app.services.image_tool_adapters import (
        build_mock_adapter_contract_readiness_closure_report,
    )

    closure = build_mock_adapter_contract_readiness_closure_report()

    assert closure["execution_allowed"] is False
    assert closure["real_execution_allowed"] is False
    assert closure["provider_execution_allowed"] is False
    assert closure["image_file_read_allowed"] is False
    assert closure["human_intervention_required"] is False
    assert closure["ready_for_real_adapter_implementation"] is False
    assert closure["ready_for_real_execution"] is False
    assert closure["real_adapter_implementation_allowed"] is False


def test_build_real_adapter_implementation_authorization_plan():
    from app.services.image_tool_adapters import (
        build_real_adapter_implementation_authorization_plan,
        build_mock_adapter_contract_readiness_closure_report,
        build_mock_image_adapter_validation_report,
        build_mock_image_adapter_contract_bundle,
        build_real_adapter_implementation_authorization_gate,
        build_goal_image_mvp_phase_boundary_report,
    )

    gate = build_real_adapter_implementation_authorization_gate()
    validation = build_mock_image_adapter_validation_report()
    bundle = build_mock_image_adapter_contract_bundle()
    phase_boundary = build_goal_image_mvp_phase_boundary_report(
        None, gate
    )
    closure = build_mock_adapter_contract_readiness_closure_report(
        {
            "goal_image_mvp_phase_boundary_report": phase_boundary,
            "real_adapter_implementation_authorization_gate": gate,
            "mock_image_adapter_validation_report": validation,
            "mock_image_adapter_contract_bundle": bundle,
        }
    )

    plan = build_real_adapter_implementation_authorization_plan(
        {
            "real_adapter_implementation_authorization_gate": gate,
            "mock_adapter_contract_readiness_closure_report": closure,
            "mock_image_adapter_validation_report": validation,
            "mock_image_adapter_contract_bundle": bundle,
        }
    )

    assert plan["version"] == "real_adapter_implementation_authorization_plan_v1"
    assert plan["status"] == "REAL_ADAPTER_IMPLEMENTATION_NOT_AUTHORIZED"
    assert plan["mock_contract_chain_closed"] is True
    assert plan["mock_validation_passed"] is True
    assert plan["ready_for_real_adapter_implementation_planning"] is True
    assert plan["ready_for_real_adapter_implementation"] is False
    assert plan["ready_for_real_execution"] is False
    assert plan["real_adapter_implementation_allowed"] is False
    assert plan["execution_allowed"] is False
    assert plan["real_execution_allowed"] is False
    assert plan["provider_execution_allowed"] is False
    assert plan["image_file_read_allowed"] is False
    assert plan["human_intervention_required"] is False
    assert plan["planning_only"] is True
    assert plan["implementation_started"] is False
    assert plan["real_adapter_code_created"] is False
    assert "real_adapter_implementation" in plan["authorization_required_before_implementation"]
    assert "image_file_read" in plan["authorization_required_before_implementation"]
    assert "provider_or_local_tool_selection" in plan["authorization_required_before_implementation"]
    assert plan["adapter_implementation_candidates"]
    for candidate in plan["adapter_implementation_candidates"]:
        assert candidate["implementation_status"] == "NOT_STARTED"
        assert candidate["implementation_allowed"] is False
        assert candidate["execution_allowed"] is False
    assert "real_image_file_read" in plan["blocked_until_authorized"]
    assert "ocr_execution" in plan["blocked_until_authorized"]
    assert "provider_execution" in plan["blocked_until_authorized"]
    assert plan["next_required_authorization"] == "real_adapter_implementation"
    serialized = json.dumps(plan, ensure_ascii=False)
    assert '"ready_for_real_adapter_implementation": true' not in serialized
    assert '"ready_for_real_execution": true' not in serialized
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"provider_execution_allowed": true' not in serialized
    assert '"image_file_read_allowed": true' not in serialized
    assert '"implementation_started": true' not in serialized
    assert '"real_adapter_code_created": true' not in serialized


def test_build_real_adapter_implementation_authorization_plan_missing_artifacts():
    from app.services.image_tool_adapters import (
        build_real_adapter_implementation_authorization_plan,
    )

    plan = build_real_adapter_implementation_authorization_plan()

    assert plan["mock_contract_chain_closed"] is False
    assert plan["mock_validation_passed"] is False
    assert plan["ready_for_real_adapter_implementation_planning"] is False
    assert plan["ready_for_real_adapter_implementation"] is False
    assert plan["ready_for_real_execution"] is False


def test_build_real_adapter_implementation_authorization_plan_all_false():
    from app.services.image_tool_adapters import (
        build_real_adapter_implementation_authorization_plan,
    )

    plan = build_real_adapter_implementation_authorization_plan()

    assert plan["execution_allowed"] is False
    assert plan["real_execution_allowed"] is False
    assert plan["provider_execution_allowed"] is False
    assert plan["image_file_read_allowed"] is False
    assert plan["human_intervention_required"] is False
    assert plan["ready_for_real_adapter_implementation"] is False
    assert plan["ready_for_real_execution"] is False
    assert plan["real_adapter_implementation_allowed"] is False
    assert plan["implementation_started"] is False
    assert plan["real_adapter_code_created"] is False


def test_build_goal_image_mvp_final_planning_state_report():
    from app.services.image_tool_adapters import (
        build_goal_image_mvp_final_planning_state_report,
        build_goal_image_mvp_phase_boundary_report,
        build_image_mvp_completion_report,
        build_mock_adapter_contract_readiness_closure_report,
        build_mock_image_adapter_contract_bundle,
        build_mock_image_adapter_validation_report,
        build_real_adapter_implementation_authorization_gate,
        build_real_adapter_implementation_authorization_plan,
    )

    completion = build_image_mvp_completion_report(
        {
            "schema_ready": True,
            "planning_ready": True,
            "preflight_compatibility_ready": True,
            "component_statuses": {
                "schema": {"component_ready": True},
                "planning": {"component_ready": True},
                "preflight": {"component_ready": True},
            },
            "blocked_reasons": [],
        }
    )
    gate = build_real_adapter_implementation_authorization_gate()
    phase_boundary = build_goal_image_mvp_phase_boundary_report(completion, gate)
    validation = build_mock_image_adapter_validation_report()
    bundle = build_mock_image_adapter_contract_bundle()
    closure = build_mock_adapter_contract_readiness_closure_report(
        {
            "goal_image_mvp_phase_boundary_report": phase_boundary,
            "mock_image_adapter_contract_bundle": bundle,
            "mock_image_adapter_validation_report": validation,
            "real_adapter_implementation_authorization_gate": gate,
        }
    )
    plan = build_real_adapter_implementation_authorization_plan(
        {
            "real_adapter_implementation_authorization_gate": gate,
            "mock_adapter_contract_readiness_closure_report": closure,
            "mock_image_adapter_validation_report": validation,
            "mock_image_adapter_contract_bundle": bundle,
        }
    )

    report = build_goal_image_mvp_final_planning_state_report(
        {
            "image_mvp_completion_report": completion,
            "goal_image_mvp_phase_boundary_report": phase_boundary,
            "mock_image_adapter_contract_bundle": bundle,
            "mock_image_adapter_validation_report": validation,
            "mock_adapter_contract_readiness_closure_report": closure,
            "real_adapter_implementation_authorization_plan": plan,
            "real_adapter_implementation_authorization_gate": gate,
        }
    )

    assert report["version"] == "goal_image_mvp_final_planning_state_report_v1"
    assert report["status"] == "FINAL_PLANNING_STATE_COMPLETE_REAL_EXECUTION_BLOCKED"
    assert report["planning_complete"] is True
    assert report["phase_boundary_complete"] is True
    assert report["mock_contract_chain_closed"] is True
    assert report["mock_validation_complete"] is True
    assert report["daily_visibility_complete"] is True
    assert report["real_adapter_implementation_planning_visible"] is True
    assert report["ready_for_mock_adapter_validation"] is True
    assert report["ready_for_real_adapter_implementation_planning"] is True
    assert report["ready_for_real_adapter_implementation"] is False
    assert report["ready_for_real_execution"] is False
    assert report["real_adapter_implementation_allowed"] is False
    assert report["execution_allowed"] is False
    assert report["real_execution_allowed"] is False
    assert report["provider_execution_allowed"] is False
    assert report["image_file_read_allowed"] is False
    assert report["human_intervention_required"] is False
    assert report["final_state"]["goal_image_mvp_planning"] == "COMPLETE"
    assert report["final_state"]["mock_adapter_contract_chain"] == "CLOSED"
    assert report["final_state"]["daily_visibility"] == "COMPLETE"
    assert report["final_state"]["real_adapter_implementation"] == "NOT_AUTHORIZED"
    assert report["final_state"]["real_image_execution"] == "BLOCKED"
    assert "real_adapter_implementation_authorization_plan" in report["completed_artifacts"]
    assert "real_image_file_read" in report["blocked_until_authorized"]
    assert "vision_execution" in report["blocked_until_authorized"]
    assert "provider_execution" in report["blocked_until_authorized"]
    assert report["next_required_authorization"] == "real_adapter_implementation"
    assert report["final_planning_state_locked"] is True
    assert report["implementation_started"] is False
    assert report["real_adapter_code_created"] is False
    assert report["planning_only"] is True

    serialized = json.dumps(report, ensure_ascii=False)
    assert '"ready_for_real_adapter_implementation": true' not in serialized
    assert '"ready_for_real_execution": true' not in serialized
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"provider_execution_allowed": true' not in serialized
    assert '"image_file_read_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert '"implementation_started": true' not in serialized
    assert '"real_adapter_code_created": true' not in serialized


def test_build_mock_image_adapter_boundary_contracts_are_contract_only():
    contracts = build_mock_image_adapter_boundary_contracts()

    assert contracts["version"] == "mock_image_adapter_boundary_contracts_v1"
    assert contracts["status"] == "MOCK_CONTRACT_ONLY"
    assert contracts["execution_allowed"] is False
    assert contracts["real_execution_allowed"] is False
    assert contracts["provider_execution_allowed"] is False
    assert contracts["image_file_read_allowed"] is False
    assert contracts["human_intervention_required"] is False
    assert set(contracts["adapters"]) == {
        "ocr_adapter",
        "translation_adapter",
        "background_removal_adapter",
        "template_renderer_adapter",
        "inpainting_adapter",
        "artifact_writer_adapter",
    }

    for adapter in contracts["adapters"].values():
        assert adapter["mode"] == "mock_contract_only"
        assert adapter["input_contract"]
        assert adapter["output_contract"]
        assert adapter["execution_allowed"] is False
        assert adapter["real_execution_allowed"] is False
        assert adapter["provider_execution_allowed"] is False
        assert adapter["image_file_read_allowed"] is False

    assert contracts["artifact_flow_contract"] == {
        "adapter_outputs_feed": [
            "image_output_artifact_contracts",
            "image_output_manifest_schema",
            "listing_image_payload_schema",
        ],
        "failure_outputs_feed": [
            "autonomous_image_exception_gate",
        ],
    }
    assert set(contracts["blocked_capabilities"]) == {
        "real_image_file_read",
        "real_image_processing",
        "real_ocr",
        "real_vision",
        "real_provider_call",
        "external_api_call",
        "db_write",
        "ozon_api_write",
    }

    serialized = json.dumps(contracts, ensure_ascii=False)
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"provider_execution_allowed": true' not in serialized
    assert '"image_file_read_allowed": true' not in serialized


def test_build_mock_image_adapter_boundary_contracts_define_adapter_schemas():
    contracts = build_mock_image_adapter_boundary_contracts()
    adapters = contracts["adapters"]

    assert adapters["ocr_adapter"]["input_contract"]["required_fields"] == [
        "image_ref",
        "language_hints",
        "role_hint",
    ]
    assert adapters["ocr_adapter"]["output_contract"]["required_fields"] == [
        "text_blocks",
        "confidence_summary",
        "adapter_status",
    ]
    assert adapters["translation_adapter"]["input_contract"]["required_fields"] == [
        "source_text_blocks",
        "source_language",
        "target_language",
    ]
    assert adapters["background_removal_adapter"]["output_contract"]["required_fields"] == [
        "subject_mask_ref",
        "background_status",
        "quality_notes",
    ]
    assert adapters["template_renderer_adapter"]["input_contract"]["required_fields"] == [
        "template_id",
        "subject_ref",
        "russian_labels",
    ]
    assert adapters["inpainting_adapter"]["output_contract"]["required_fields"] == [
        "repainted_region_refs",
        "inpainting_status",
        "quality_notes",
    ]
    assert adapters["artifact_writer_adapter"]["output_contract"]["required_fields"] == [
        "artifact_manifest_preview",
        "write_status",
        "blocked_reason",
    ]

    manifest = build_image_adapter_readiness_manifest()

    assert manifest["version"] == "image_adapter_readiness_manifest_v1"
    assert manifest["status"] == "CONTRACT_ONLY"
    assert manifest["execution_allowed"] is False
    assert manifest["real_execution_allowed"] is False
    assert manifest["safe_to_proceed_with_planning"] is True
    assert manifest["missing_contracts"] == []
    assert manifest["ready_contract_count"] == 5
    assert manifest["blocked_contract_count"] == 0
    assert "forbidden_actions" not in manifest

    adapters = manifest["adapters"]
    assert [adapter["adapter_name"] for adapter in adapters] == [
        "ocr",
        "translation",
        "inpainting",
        "background_removal",
        "template_renderer",
    ]
    for adapter in adapters:
        assert adapter["contract_present"] is True
        assert adapter["status"] == "CONTRACT_ONLY"
        assert adapter["planned_inputs_present"] is True
        assert adapter["planned_outputs_present"] is True
        assert adapter["forbidden_actions_present"] is True
        assert adapter["execution_allowed"] is False
        assert adapter["readiness_status"] == "ready_for_planning"
        assert "forbidden_actions" not in adapter


def make_image_adapter_preparation_task_map() -> dict:
    return {
        "image_input_missing": "prepare_image_input_adapter",
        "ocr_adapter_missing": "prepare_ocr_adapter_contract",
        "image_asset_path_resolver_missing": "prepare_image_asset_path_resolver",
        "translation_adapter_missing": "prepare_translation_adapter_contract",
        "replacement_adapter_missing": "prepare_inpainting_or_overlay_adapter_contract",
        "quality_check_adapter_missing": "prepare_localized_image_quality_check_contract",
        "main_image_generation_adapter_missing": "prepare_main_image_generation_contract",
        "localized_image_output_contract_missing": "prepare_localized_image_output_contract",
        "main_image_output_contract_missing": "prepare_main_image_output_contract",
        "ozon_rule_check_adapter_missing": "prepare_ozon_image_rule_check_contract",
        "real_execution_still_forbidden": "keep_real_execution_blocked",
    }


def assert_image_adapter_readiness_check_core_fields(check: dict, task_map: dict) -> None:
    assert check["version"] == "image_adapter_readiness_check_v1"
    assert check["status"] == "CONTRACT_ONLY"
    assert check["execution_allowed"] is False
    assert check["real_execution_allowed"] is False
    assert check["checked_task_count"] == len(task_map)
    assert check["supported_task_count"] <= check["checked_task_count"]
    assert len(check["unsupported_tasks"]) + check["supported_task_count"] == check["checked_task_count"]


def test_build_image_adapter_readiness_check_supports_current_task_map():
    task_map = make_image_adapter_preparation_task_map()

    check = build_image_adapter_readiness_check(task_map)

    assert_image_adapter_readiness_check_core_fields(check, task_map)
    assert check["supported_task_count"] == len(task_map)
    assert check["unsupported_tasks"] == []
    assert check["safe_to_proceed_with_planning"] is True
    assert check["task_to_adapter_mapping"]["prepare_ocr_adapter_contract"] == ["ocr"]
    assert check["task_to_adapter_mapping"]["prepare_translation_adapter_contract"] == ["translation"]
    assert check["task_to_adapter_mapping"]["prepare_inpainting_or_overlay_adapter_contract"] == ["inpainting"]
    assert check["task_to_adapter_mapping"]["prepare_main_image_generation_contract"] == [
        "background_removal",
        "template_renderer",
    ]
    for adapter_name in (
        "ocr",
        "translation",
        "inpainting",
        "background_removal",
        "template_renderer",
    ):
        assert check["adapter_contract_status"][adapter_name] == "ready_for_planning"


def test_build_image_adapter_readiness_check_reports_unknown_task_as_unsupported():
    task_map = {
        "ocr_adapter_missing": "prepare_ocr_adapter_contract",
        "unknown_gap": "execute_real_image_generation",
    }

    check = build_image_adapter_readiness_check(task_map)

    assert_image_adapter_readiness_check_core_fields(check, task_map)
    assert check["supported_task_count"] == 1
    assert check["unsupported_tasks"] == ["execute_real_image_generation"]
    assert check["safe_to_proceed_with_planning"] is False
    assert check["adapter_contract_status"]["ocr"] == "ready_for_planning"


def test_build_image_adapter_readiness_check_allows_empty_task_map():
    task_map = {}

    check = build_image_adapter_readiness_check(task_map)

    assert_image_adapter_readiness_check_core_fields(check, task_map)
    assert check["supported_task_count"] == 0
    assert check["unsupported_tasks"] == []
    assert check["task_to_adapter_mapping"] == {}
    assert check["safe_to_proceed_with_planning"] is True
    assert check["adapter_contract_status"]["template_renderer"] == "ready_for_planning"


def test_build_image_adapter_readiness_check_uses_custom_manifest():
    task_map = {
        "ocr_adapter_missing": "prepare_ocr_adapter_contract",
        "translation_adapter_missing": "prepare_translation_adapter_contract",
    }
    manifest = build_image_adapter_readiness_manifest()
    for adapter in manifest["adapters"]:
        if adapter["adapter_name"] == "translation":
            adapter["readiness_status"] = "blocked"

    check = build_image_adapter_readiness_check(task_map, manifest=manifest)

    assert_image_adapter_readiness_check_core_fields(check, task_map)
    assert check["supported_task_count"] == 1
    assert check["unsupported_tasks"] == ["prepare_translation_adapter_contract"]
    assert check["adapter_contract_status"]["ocr"] == "ready_for_planning"
    assert check["adapter_contract_status"]["translation"] == "blocked"
    assert check["safe_to_proceed_with_planning"] is False


def test_build_image_execution_plan_v2_reports_planned_only_sequence():
    task_map = make_image_adapter_preparation_task_map()
    readiness_check = build_image_adapter_readiness_check(task_map)
    gate = {
        "status": "BLOCKED",
        "execution_allowed": False,
        "blocking_reasons": ["image_execution_not_authorized"],
        "missing_authorizations": [
            "ocr_authorization",
            "vision_authorization",
            "ai_provider_authorization",
            "image_processing_authorization",
            "artifact_write_authorization",
        ],
    }

    plan = build_image_execution_plan_v2(
        image_localization_plan={"status": "PLANNED_ONLY", "execution_allowed": False},
        ozon_main_image_generation_plan={"status": "PLANNED_ONLY", "execution_allowed": False},
        image_execution_readiness_gate=gate,
        image_adapter_readiness_check=readiness_check,
        automation_gap_routing={"version": "image_mvp_automation_gap_routing_v1", "execution_allowed": False},
    )

    assert plan["version"] == "image_execution_plan_v2"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["real_execution_allowed"] is False
    assert plan["safe_to_execute"] is False
    assert plan["safe_to_proceed_with_planning"] is True
    assert [stage["stage"] for stage in plan["execution_sequence"]] == [
        "resolve_image_assets",
        "detect_cjk_text",
        "translate_text_blocks",
        "replace_or_overlay_text",
        "check_localized_image_quality",
        "generate_main_image",
        "check_ozon_main_image_rules",
    ]
    assert all(stage["execution_allowed"] is False for stage in plan["execution_sequence"])
    assert all(stage["real_execution_allowed"] is False for stage in plan["execution_sequence"])
    assert "image_execution_not_authorized" in plan["blocked_execution_reasons"]
    assert "ocr_authorization" in plan["required_authorizations_before_real_execution"]


def test_build_image_execution_plan_v2_handles_missing_inputs_safely():
    plan = build_image_execution_plan_v2()

    assert plan["version"] == "image_execution_plan_v2"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["real_execution_allowed"] is False
    assert plan["safe_to_execute"] is False
    assert plan["safe_to_proceed_with_planning"] is True
    assert plan["execution_sequence"]
    assert plan["blocked_execution_reasons"]
    assert plan["required_authorizations_before_real_execution"]


def test_build_image_execution_plan_v2_keeps_all_stages_blocked():
    plan = build_image_execution_plan_v2(
        image_adapter_readiness_check={
            "status": "CONTRACT_ONLY",
            "safe_to_proceed_with_planning": False,
            "unsupported_tasks": ["execute_real_image_generation"],
        }
    )

    assert plan["safe_to_proceed_with_planning"] is False
    assert "unsupported_image_adapter_tasks" in plan["blocked_execution_reasons"]
    assert all(stage["status"] == "PLANNED_ONLY" for stage in plan["execution_sequence"])
    assert all(stage["execution_allowed"] is False for stage in plan["execution_sequence"])
    serialized_plan = json.dumps(plan, ensure_ascii=False)
    assert '"execution_allowed": true' not in serialized_plan
    assert '"real_execution_allowed": true' not in serialized_plan
    assert '"safe_to_execute": true' not in serialized_plan


def test_build_image_real_execution_dry_run_package_reports_blocked_steps():
    plan = build_image_execution_plan_v2()

    package = build_image_real_execution_dry_run_package(plan)

    assert package["version"] == "image_real_execution_dry_run_package_v1"
    assert package["status"] == "DRY_RUN_ONLY"
    assert package["execution_allowed"] is False
    assert package["real_execution_allowed"] is False
    assert package["safe_to_execute"] is False
    assert package["source_plan_version"] == "image_execution_plan_v2"
    assert [step["stage"] for step in package["planned_execution_steps"]] == [
        stage["stage"] for stage in plan["execution_sequence"]
    ]
    assert all(step["execution_allowed"] is False for step in package["planned_execution_steps"])
    assert all(step["real_execution_allowed"] is False for step in package["planned_execution_steps"])
    assert all(step["safe_to_execute"] is False for step in package["planned_execution_steps"])
    assert package["required_operator_authorizations"]
    assert package["blocked_execution_reasons"]
    assert package["expected_artifact_contracts"]
    assert all(
        artifact["execution_allowed"] is False
        for artifact in package["expected_artifact_contracts"]
    )
    assert package["next_machine_action"] == "await_operator_authorization_for_real_image_execution"


def test_build_image_real_execution_dry_run_package_handles_missing_plan_safely():
    package = build_image_real_execution_dry_run_package()

    assert package["version"] == "image_real_execution_dry_run_package_v1"
    assert package["status"] == "DRY_RUN_ONLY"
    assert package["execution_allowed"] is False
    assert package["real_execution_allowed"] is False
    assert package["safe_to_execute"] is False
    assert package["source_plan_version"] is None
    assert package["planned_execution_steps"] == []
    assert package["required_operator_authorizations"]
    assert package["blocked_execution_reasons"]


def test_build_image_real_execution_dry_run_package_keeps_all_steps_blocked():
    package = build_image_real_execution_dry_run_package(build_image_execution_plan_v2())
    serialized_package = json.dumps(package)

    assert '"execution_allowed": true' not in serialized_package
    assert '"real_execution_allowed": true' not in serialized_package
    assert '"safe_to_execute": true' not in serialized_package


def test_build_image_autonomous_execution_policy_reports_exception_only_autonomy():
    task_map = {
        "image_input_missing": "prepare_image_input_adapter",
        "ocr_adapter_missing": "prepare_ocr_adapter_contract",
        "translation_adapter_missing": "prepare_translation_adapter_contract",
        "replacement_adapter_missing": "prepare_inpainting_or_overlay_adapter_contract",
        "main_image_generation_adapter_missing": "prepare_main_image_generation_contract",
        "real_execution_still_forbidden": "keep_real_execution_blocked",
    }
    readiness_check = build_image_adapter_readiness_check(task_map)
    execution_plan = build_image_execution_plan_v2(
        image_adapter_readiness_check=readiness_check,
    )
    dry_run_package = build_image_real_execution_dry_run_package(execution_plan)

    policy = build_image_autonomous_execution_policy(
        dry_run_package=dry_run_package,
        execution_plan_v2=execution_plan,
        adapter_readiness_check=readiness_check,
    )

    assert policy["version"] == "image_autonomous_execution_policy_v1"
    assert policy["status"] == "AUTONOMOUS_PLANNING_ONLY"
    assert policy["execution_allowed"] is False
    assert policy["real_execution_allowed"] is False
    assert policy["human_intervention_required"] is False
    assert policy["human_intervention_mode"] == "exception_only"
    assert policy["autonomous_mode"] is True
    assert policy["machine_can_continue_planning"] is True
    assert policy["blocked_execution_reasons"]
    assert set(policy["exception_triggers"]) >= {
        "unsupported_adapter_task",
        "missing_contract",
        "missing_output_contract",
        "provider_not_configured",
        "image_rule_check_failed",
        "unsafe_or_ambiguous_image_content",
        "real_execution_attempted_without_machine_gate",
    }
    assert policy["next_machine_action"] == "prepare_autonomous_image_execution_simulation"
    assert "operator_authorization_required" not in policy
    assert "operator_review_required" not in policy
    assert "requires_human_review" not in policy


def test_build_image_autonomous_execution_policy_blocks_planning_on_unsupported_adapter_task():
    policy = build_image_autonomous_execution_policy(
        adapter_readiness_check={
            "safe_to_proceed_with_planning": False,
            "unsupported_tasks": ["execute_real_image_provider"],
        }
    )

    assert policy["execution_allowed"] is False
    assert policy["real_execution_allowed"] is False
    assert policy["human_intervention_required"] is False
    assert policy["human_intervention_mode"] == "exception_only"
    assert policy["machine_can_continue_planning"] is False
    assert "unsupported_adapter_task" in policy["blocked_execution_reasons"]


def test_build_image_autonomous_execution_policy_has_no_true_execution_or_routine_human_flags():
    policy = build_image_autonomous_execution_policy()
    serialized_policy = json.dumps(policy)

    assert '"execution_allowed": true' not in serialized_policy
    assert '"real_execution_allowed": true' not in serialized_policy
    assert "operator_authorization_required" not in serialized_policy
    assert "operator_review_required" not in serialized_policy
    assert "requires_human_review" not in serialized_policy


def test_build_autonomous_image_execution_simulation_reports_simulated_only_steps():
    execution_plan = build_image_execution_plan_v2()
    dry_run_package = build_image_real_execution_dry_run_package(execution_plan)
    policy = build_image_autonomous_execution_policy(
        dry_run_package=dry_run_package,
        execution_plan_v2=execution_plan,
    )

    simulation = build_autonomous_image_execution_simulation(
        image_execution_plan_v2=execution_plan,
        dry_run_package=dry_run_package,
        autonomous_execution_policy=policy,
    )

    assert simulation["version"] == "autonomous_image_execution_simulation_v1"
    assert simulation["status"] == "SIMULATED_ONLY"
    assert simulation["execution_allowed"] is False
    assert simulation["real_execution_allowed"] is False
    assert simulation["safe_to_execute"] is False
    assert simulation["autonomous_mode"] is True
    assert simulation["human_intervention_required"] is False
    assert simulation["human_intervention_mode"] == "exception_only"
    assert [step["stage"] for step in simulation["simulated_steps"]] == [
        stage["stage"] for stage in execution_plan["execution_sequence"]
    ]
    assert all(step["execution_allowed"] is False for step in simulation["simulated_steps"])
    assert all(step["real_execution_allowed"] is False for step in simulation["simulated_steps"])
    assert all(step["safe_to_execute"] is False for step in simulation["simulated_steps"])
    assert all(step["simulated_only"] is True for step in simulation["simulated_steps"])
    assert simulation["simulation_blockers"]
    assert simulation["next_machine_action"] == "prepare_exception_only_execution_gate"
    assert "operator_authorization_required" not in simulation
    assert "operator_review_required" not in simulation
    assert "requires_human_review" not in simulation


def test_build_autonomous_image_execution_simulation_handles_missing_inputs_safely():
    simulation = build_autonomous_image_execution_simulation()

    assert simulation["version"] == "autonomous_image_execution_simulation_v1"
    assert simulation["status"] == "SIMULATED_ONLY"
    assert simulation["execution_allowed"] is False
    assert simulation["real_execution_allowed"] is False
    assert simulation["safe_to_execute"] is False
    assert simulation["human_intervention_required"] is False
    assert simulation["human_intervention_mode"] == "exception_only"
    assert simulation["simulated_steps"] == []
    assert "image_execution_plan_v2_missing_or_incomplete" in simulation["simulation_blockers"]


def test_build_autonomous_image_execution_simulation_keeps_all_steps_blocked():
    simulation = build_autonomous_image_execution_simulation(
        image_execution_plan_v2=build_image_execution_plan_v2()
    )
    serialized_simulation = json.dumps(simulation)

    assert '"execution_allowed": true' not in serialized_simulation
    assert '"real_execution_allowed": true' not in serialized_simulation
    assert '"safe_to_execute": true' not in serialized_simulation
    assert '"simulated_only": false' not in serialized_simulation
    assert "operator_authorization_required" not in serialized_simulation
    assert "operator_review_required" not in serialized_simulation
    assert "requires_human_review" not in serialized_simulation


def test_build_autonomous_image_exception_gate_passes_without_exceptions():
    gate = build_autonomous_image_exception_gate(
        {
            "version": "autonomous_image_execution_simulation_v1",
            "status": "SIMULATED_ONLY",
            "execution_allowed": False,
            "real_execution_allowed": False,
            "safe_to_execute": False,
            "autonomous_mode": True,
            "human_intervention_required": False,
            "human_intervention_mode": "exception_only",
            "simulated_steps": [
                {
                    "stage": "resolve_image_assets",
                    "status": "SIMULATED_ONLY",
                    "execution_allowed": False,
                    "real_execution_allowed": False,
                    "safe_to_execute": False,
                    "simulated_only": True,
                }
            ],
            "simulation_blockers": [],
        }
    )

    assert gate["version"] == "autonomous_image_exception_gate_v1"
    assert gate["status"] == "PASS_FOR_AUTONOMOUS_PLANNING"
    assert gate["execution_allowed"] is False
    assert gate["real_execution_allowed"] is False
    assert gate["safe_to_execute"] is False
    assert gate["autonomous_mode"] is True
    assert gate["machine_can_continue_planning"] is True
    assert gate["human_intervention_required"] is False
    assert gate["human_intervention_mode"] == "exception_only"
    assert gate["exception_count"] == 0
    assert gate["exceptions"] == []
    assert gate["next_machine_action"] == "prepare_autonomous_image_execution_manifest"


def test_build_autonomous_image_exception_gate_blocks_on_simulation_blockers():
    gate = build_autonomous_image_exception_gate(
        {
            "version": "autonomous_image_execution_simulation_v1",
            "status": "SIMULATED_ONLY",
            "execution_allowed": False,
            "real_execution_allowed": False,
            "safe_to_execute": False,
            "simulation_blockers": ["missing_contract"],
        }
    )

    assert gate["status"] == "BLOCKED_BY_IMAGE_EXCEPTION"
    assert gate["execution_allowed"] is False
    assert gate["real_execution_allowed"] is False
    assert gate["safe_to_execute"] is False
    assert gate["machine_can_continue_planning"] is False
    assert gate["human_intervention_required"] is True
    assert gate["exception_count"] == 1
    assert gate["exceptions"] == [{"code": "missing_contract", "source": "simulation_blockers"}]


def test_build_autonomous_image_exception_gate_has_no_true_execution_or_routine_human_flags():
    gate = build_autonomous_image_exception_gate()
    serialized_gate = json.dumps(gate)

    assert gate["status"] == "BLOCKED_BY_IMAGE_EXCEPTION"
    assert gate["execution_allowed"] is False
    assert gate["real_execution_allowed"] is False
    assert gate["safe_to_execute"] is False
    assert gate["human_intervention_required"] is True
    assert '"execution_allowed": true' not in serialized_gate
    assert '"real_execution_allowed": true' not in serialized_gate
    assert '"safe_to_execute": true' not in serialized_gate
    assert "operator_authorization_required" not in serialized_gate
    assert "operator_review_required" not in serialized_gate
    assert "requires_human_review" not in serialized_gate


def test_build_autonomous_image_execution_manifest_aggregates_ready_components():
    gate = build_autonomous_image_exception_gate(
        {
            "version": "autonomous_image_execution_simulation_v1",
            "status": "SIMULATED_ONLY",
            "simulation_blockers": [],
            "simulated_steps": [
                {
                    "stage": "resolve_image_assets",
                    "status": "SIMULATED_ONLY",
                    "execution_allowed": False,
                    "real_execution_allowed": False,
                    "safe_to_execute": False,
                    "simulated_only": True,
                }
            ],
        }
    )
    manifest = build_autonomous_image_execution_manifest(
        image_execution_plan_v2={"version": "image_execution_plan_v2", "status": "PLANNED_ONLY"},
        image_real_execution_dry_run_package={
            "version": "image_real_execution_dry_run_package_v1",
            "status": "DRY_RUN_ONLY",
        },
        image_autonomous_execution_policy={
            "version": "image_autonomous_execution_policy_v1",
            "status": "AUTONOMOUS_PLANNING_ONLY",
        },
        autonomous_image_execution_simulation={
            "version": "autonomous_image_execution_simulation_v1",
            "status": "SIMULATED_ONLY",
        },
        autonomous_image_exception_gate=gate,
    )

    assert manifest["version"] == "autonomous_image_execution_manifest_v1"
    assert manifest["status"] == "READY_FOR_AUTONOMOUS_PLANNING"
    assert manifest["execution_allowed"] is False
    assert manifest["real_execution_allowed"] is False
    assert manifest["safe_to_execute"] is False
    assert manifest["autonomous_mode"] is True
    assert manifest["human_intervention_required"] is False
    assert manifest["human_intervention_mode"] == "exception_only"
    assert manifest["machine_can_continue_planning"] is True
    assert manifest["missing_components"] == []
    assert manifest["included_components"] == [
        "image_execution_plan_v2",
        "image_real_execution_dry_run_package",
        "image_autonomous_execution_policy",
        "autonomous_image_execution_simulation",
        "autonomous_image_exception_gate",
    ]
    assert manifest["component_statuses"]["autonomous_image_exception_gate"] == "PASS_FOR_AUTONOMOUS_PLANNING"
    assert manifest["next_machine_action"] == "prepare_image_execution_artifact_contracts"


def test_build_autonomous_image_execution_manifest_handles_missing_components_safely():
    manifest = build_autonomous_image_execution_manifest(
        image_execution_plan_v2={"version": "image_execution_plan_v2", "status": "PLANNED_ONLY"}
    )

    assert manifest["status"] == "BLOCKED_BY_INCOMPLETE_IMAGE_MANIFEST"
    assert manifest["execution_allowed"] is False
    assert manifest["real_execution_allowed"] is False
    assert manifest["safe_to_execute"] is False
    assert manifest["machine_can_continue_planning"] is False
    assert manifest["human_intervention_required"] is True
    assert "autonomous_image_exception_gate" in manifest["missing_components"]
    assert manifest["next_machine_action"] == "complete_image_execution_manifest_components"


def test_build_autonomous_image_execution_manifest_blocks_on_exception_gate():
    manifest = build_autonomous_image_execution_manifest(
        image_execution_plan_v2={"version": "image_execution_plan_v2", "status": "PLANNED_ONLY"},
        image_real_execution_dry_run_package={
            "version": "image_real_execution_dry_run_package_v1",
            "status": "DRY_RUN_ONLY",
        },
        image_autonomous_execution_policy={
            "version": "image_autonomous_execution_policy_v1",
            "status": "AUTONOMOUS_PLANNING_ONLY",
        },
        autonomous_image_execution_simulation={
            "version": "autonomous_image_execution_simulation_v1",
            "status": "SIMULATED_ONLY",
        },
        autonomous_image_exception_gate={
            "version": "autonomous_image_exception_gate_v1",
            "status": "BLOCKED_BY_IMAGE_EXCEPTION",
            "machine_can_continue_planning": False,
            "exceptions": [{"code": "missing_contract", "source": "simulation_blockers"}],
        },
    )
    serialized_manifest = json.dumps(manifest)

    assert manifest["status"] == "BLOCKED_BY_IMAGE_EXCEPTION"
    assert manifest["execution_allowed"] is False
    assert manifest["real_execution_allowed"] is False
    assert manifest["safe_to_execute"] is False
    assert manifest["machine_can_continue_planning"] is False
    assert manifest["human_intervention_required"] is True
    assert manifest["exception_count"] == 1
    assert manifest["exceptions"][0]["code"] == "missing_contract"
    assert '"execution_allowed": true' not in serialized_manifest
    assert '"real_execution_allowed": true' not in serialized_manifest
    assert '"safe_to_execute": true' not in serialized_manifest
    assert "operator_authorization_required" not in serialized_manifest
    assert "operator_review_required" not in serialized_manifest
    assert "requires_human_review" not in serialized_manifest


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
    assert plan["image_role_classification"]["status"] == "PLANNED_CLASSIFICATION_ONLY"
    assert plan["cjk_text_detection_plan"]["status"] == "PLANNED_ONLY"
    assert plan["cjk_text_detection_plan"]["execution_allowed"] is False
    assert plan["translation_replacement_plan"]["status"] == "PLANNED_ONLY"
    assert plan["translation_replacement_plan"]["execution_allowed"] is False
    assert plan["localized_image_quality_check_plan"]["status"] == "PLANNED_ONLY"
    assert plan["localized_image_quality_check_plan"]["execution_allowed"] is False
    assert plan["tool_contracts"]["ocr"]["execution_allowed"] is False
    assert plan["tool_contracts"]["translation"]["execution_allowed"] is False
    assert "write_artifact" in serialized_plan
    assert '"execution_allowed": true' not in serialized_plan


def test_cjk_text_detection_plan_is_non_executable_ocr_schema():
    product_context = {
        "product_id": 38,
        "selected_images": [
            {"path": "images/hero.jpg"},
            {"path": "images/detail-with-text.jpg"},
        ],
    }

    plan = build_cjk_text_detection_plan(product_context)

    assert plan["version"] == "cjk_text_detection_plan_v1"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["ocr_adapter"] == "PaddleOCR"
    assert set(plan["text_block_schema"]) >= {
        "image_id",
        "text",
        "language_hint",
        "bbox",
        "confidence",
        "contains_cjk",
        "text_density",
        "needs_translation",
        "needs_inpainting",
    }
    assert plan["planned_detection_steps"] == [
        "accept_selected_image_metadata",
        "plan_ocr_text_block_detection",
        "flag_cjk_text_blocks",
        "estimate_translation_and_inpainting_needs",
        "prepare_detection_report_schema",
    ]
    assert plan["safety_guards"]["image_file_read_blocked"] is True
    assert plan["safety_guards"]["ocr_execution_blocked"] is True
    assert plan["safety_guards"]["external_api_blocked"] is True
    assert plan["safety_guards"]["artifact_write_blocked"] is True


def test_translation_replacement_plan_is_non_executable_schema():
    product_context = {
        "product_id": 38,
        "selected_images": [
            {"path": "images/hero.jpg"},
            {"path": "images/detail-with-cjk-text.jpg"},
        ],
    }

    plan = build_translation_replacement_plan(product_context)

    assert plan["version"] == "translation_replacement_plan_v1"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["translation_adapter"] == "DeepL_or_glossary_translator"
    assert plan["planned_steps"] == [
        "translate_cjk_text_blocks_to_russian",
        "rewrite_marketing_copy_for_ozon_ru",
        "remove_original_cjk_text_regions",
        "render_russian_text_overlay",
        "validate_text_fit_and_readability",
    ]
    assert set(plan["translated_block_schema"]) >= {
        "source_text",
        "translated_text_ru",
        "rewrite_required",
        "target_bbox",
        "font_size_policy",
        "render_status",
        "needs_inpainting",
        "needs_manual_review",
    }
    assert plan["replacement_strategy"]["translation_execution"] == "blocked"
    assert plan["replacement_strategy"]["inpainting_execution"] == "blocked"
    assert plan["replacement_strategy"]["render_execution"] == "blocked"
    assert plan["safety_guards"]["translation_api_blocked"] is True
    assert plan["safety_guards"]["image_file_read_blocked"] is True
    assert plan["safety_guards"]["image_processing_blocked"] is True
    assert plan["safety_guards"]["artifact_write_blocked"] is True


def test_localized_image_quality_check_plan_is_non_executable_schema():
    product_context = {
        "product_id": 38,
        "selected_images": [
            {"path": "images/hero.jpg"},
            {"path": "images/localized-detail-plan.jpg"},
        ],
    }

    plan = build_localized_image_quality_check_plan(product_context)

    assert plan["version"] == "localized_image_quality_check_plan_v1"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["quality_check_steps"] == [
        "check_no_cjk_text_remaining",
        "check_russian_text_fit",
        "check_text_readability",
        "check_product_visibility",
        "check_ozon_image_rule_alignment",
    ]
    assert set(plan["quality_result_schema"]) >= {
        "image_id",
        "contains_cjk_after",
        "russian_text_overflow",
        "readability_score",
        "product_visibility_ok",
        "ozon_rule_alignment_status",
        "needs_rework",
        "review_reasons",
    }
    assert plan["safety_guards"]["image_file_read_blocked"] is True
    assert plan["safety_guards"]["ocr_execution_blocked"] is True
    assert plan["safety_guards"]["vision_blocked"] is True
    assert plan["safety_guards"]["external_api_blocked"] is True
    assert plan["safety_guards"]["artifact_write_blocked"] is True


def test_classify_image_roles_uses_selected_order_and_filename_rules():
    product_context = {
        "selected_images": [
            {"path": "images/detail-benefit.jpg"},
            {"path": "images/product-size-chart.jpg"},
            {"filename": "spec-sheet.png"},
            {"path": "images/package-box.webp"},
            {"path": "images/lifestyle-2.jpg"},
        ],
    }

    classification = classify_image_roles(product_context)

    assert classification["version"] == "image_role_classifier_v1"
    assert classification["status"] == "PLANNED_CLASSIFICATION_ONLY"
    assert classification["execution_allowed"] is False
    assert [item["role"] for item in classification["image_roles"]] == [
        "primary_image_candidate",
        "size_chart_image",
        "specification_image",
        "packaging_image",
        "detail_or_benefit_image",
    ]
    assert classification["role_counts"]["primary_image_candidate"] == 1
    assert classification["role_counts"]["detail_or_benefit_image"] == 1
    assert classification["role_counts"]["size_chart_image"] == 1
    assert classification["role_counts"]["specification_image"] == 1
    assert classification["role_counts"]["packaging_image"] == 1
    assert classification["safety_guards"]["image_file_read_blocked"] is True
    assert classification["safety_guards"]["ocr_blocked"] is True
    assert classification["safety_guards"]["artifact_write_blocked"] is True


def test_classify_image_roles_supports_cyrillic_and_cjk_keywords_without_io():
    product_context = {
        "images_summary": {
            "selected_images": [
                {"path": "gallery/hero.png"},
                {"path": "gallery/размер-table.png"},
                {"path": "gallery/参数-list.png"},
                {"path": "gallery/упаков-front.png"},
                {},
            ],
        },
    }

    classification = classify_image_roles(product_context)

    assert [item["role"] for item in classification["image_roles"]] == [
        "primary_image_candidate",
        "size_chart_image",
        "specification_image",
        "packaging_image",
        "unknown",
    ]
    assert classification["role_counts"]["unknown"] == 1
    assert set(classification["classification_rules"]) >= {
        "first_selected_image_defaults_to_primary_image_candidate",
        "size_keywords_route_to_size_chart_image",
        "spec_keywords_route_to_specification_image",
        "package_keywords_route_to_packaging_image",
        "other_selected_images_route_to_detail_or_benefit_image",
        "missing_identifier_routes_to_unknown",
    }


def test_select_main_image_candidates_is_non_executable_schema():
    product_context = {
        "product_id": 38,
        "selected_images": [
            {"image_id": "hero", "role": "primary_image_candidate"},
            {"image_id": "size", "role": "size_chart_image"},
        ],
    }

    selection = select_main_image_candidates(product_context)

    assert selection["version"] == "main_image_candidate_selection_v1"
    assert selection["status"] == "PLANNED_ONLY"
    assert selection["execution_allowed"] is False
    assert set(selection["candidate_selection_rules"]) >= {
        "prefer_primary_image_candidate",
        "prefer_product_clear_visible",
        "prefer_no_heavy_text_overlay",
        "prefer_clean_background_or_removable_background",
        "reject_size_chart_as_main_image",
        "reject_packaging_only_as_main_image",
        "reject_low_confidence_or_unknown_role",
    }
    assert set(selection["candidate_schema"]) >= {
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
    }
    assert set(selection["rejected_candidate_schema"]) >= {
        "image_id",
        "role",
        "rejection_reasons",
    }
    assert selection["safety_guards"]["image_file_read_blocked"] is True
    assert selection["safety_guards"]["ocr_execution_blocked"] is True
    assert selection["safety_guards"]["vision_blocked"] is True
    assert selection["safety_guards"]["external_api_blocked"] is True
    assert selection["safety_guards"]["image_processing_blocked"] is True
    assert selection["safety_guards"]["artifact_write_blocked"] is True


def test_build_main_image_template_plan_is_non_executable_schema():
    product_context = {
        "product_id": 38,
        "title_ru": "slow feeder bowl",
        "benefits_ru": ["easy to wash"],
    }

    template_plan = build_main_image_template_plan(product_context)

    assert template_plan["version"] == "main_image_template_plan_v1"
    assert template_plan["status"] == "PLANNED_ONLY"
    assert template_plan["execution_allowed"] is False
    assert {template["template_id"] for template in template_plan["template_options"]} >= {
        "template_a_clean_product_hero",
        "template_b_product_with_benefit_badges",
        "template_c_product_with_size_or_usage_context",
    }
    for template in template_plan["template_options"]:
        assert set(template) >= {
            "template_id",
            "template_name",
            "intended_use",
            "layout_slots",
            "required_inputs",
            "optional_inputs",
            "not_allowed_elements",
        }
    assert set(template_plan["template_selection_rules"]) >= {
        "prefer_clean_product_hero_for_primary_main_image",
        "use_benefit_badges_only_when_factual",
        "use_size_or_usage_context_only_when_verified",
        "do_not_cover_product_subject",
        "do_not_change_real_product_appearance",
        "keep_russian_text_secondary_to_product",
    }
    assert set(template_plan["template_schema"]) >= {
        "selected_template_id",
        "candidate_image_id",
        "layout_slots",
        "badge_text_ru",
        "size_or_usage_context_ru",
        "background_strategy",
        "subject_positioning",
        "text_priority",
        "template_rejection_reasons",
    }
    assert template_plan["safety_guards"]["image_file_read_blocked"] is True
    assert template_plan["safety_guards"]["ocr_execution_blocked"] is True
    assert template_plan["safety_guards"]["vision_blocked"] is True
    assert template_plan["safety_guards"]["external_api_blocked"] is True
    assert template_plan["safety_guards"]["image_processing_blocked"] is True
    assert template_plan["safety_guards"]["artifact_write_blocked"] is True


def test_build_main_image_meta_schema_is_non_executable_schema():
    product_context = {
        "product_id": 38,
        "title_ru": "slow feeder bowl",
    }

    meta_plan = build_main_image_meta_schema(product_context)

    assert meta_plan["version"] == "main_image_meta_schema_v1"
    assert meta_plan["status"] == "PLANNED_ONLY"
    assert meta_plan["execution_allowed"] is False
    assert set(meta_plan["main_image_meta_schema"]) >= {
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
    }
    assert set(meta_plan["generation_trace_schema"]) >= {
        "candidate_selection_version",
        "template_plan_version",
        "adapters_required",
        "external_execution_allowed",
        "image_processing_performed",
        "generation_steps_planned",
        "generation_steps_completed",
    }
    assert set(meta_plan["review_schema"]) >= {
        "needs_human_review",
        "review_status",
        "review_reasons",
        "approved_for_ozon_upload",
        "rejection_reasons",
    }
    assert meta_plan["safety_guards"]["image_file_read_blocked"] is True
    assert meta_plan["safety_guards"]["ocr_execution_blocked"] is True
    assert meta_plan["safety_guards"]["vision_blocked"] is True
    assert meta_plan["safety_guards"]["external_api_blocked"] is True
    assert meta_plan["safety_guards"]["image_processing_blocked"] is True
    assert meta_plan["safety_guards"]["image_generation_blocked"] is True
    assert meta_plan["safety_guards"]["artifact_write_blocked"] is True


def test_build_ozon_main_image_rule_check_plan_is_non_executable_schema():
    product_context = {
        "product_id": 38,
        "title_ru": "slow feeder bowl",
    }

    rule_plan = build_ozon_main_image_rule_check_plan(product_context)

    assert rule_plan["version"] == "ozon_main_image_rule_check_plan_v1"
    assert rule_plan["status"] == "PLANNED_ONLY"
    assert rule_plan["execution_allowed"] is False
    assert set(rule_plan["rule_check_steps"]) >= {
        "check_product_subject_clear",
        "check_background_clean_or_acceptable",
        "check_no_misleading_elements",
        "check_text_does_not_cover_product",
        "check_russian_text_is_secondary",
        "check_no_unverified_claim_badges",
        "check_template_keeps_real_product_appearance",
        "check_main_image_ready_for_human_review",
    }
    assert set(rule_plan["rule_result_schema"]) >= {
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
    }
    assert rule_plan["safety_guards"]["real_product_appearance_change_blocked"] is True
    assert rule_plan["safety_guards"]["unverified_benefit_claims_blocked"] is True
    assert rule_plan["safety_guards"]["text_over_product_subject_blocked"] is True
    assert rule_plan["safety_guards"]["human_review_bypass_blocked"] is True
    assert rule_plan["safety_guards"]["ozon_auto_upload_blocked"] is True
    assert rule_plan["safety_guards"]["image_file_read_blocked"] is True
    assert rule_plan["safety_guards"]["ocr_execution_blocked"] is True
    assert rule_plan["safety_guards"]["vision_blocked"] is True
    assert rule_plan["safety_guards"]["external_api_blocked"] is True
    assert rule_plan["safety_guards"]["image_processing_blocked"] is True
    assert rule_plan["safety_guards"]["artifact_write_blocked"] is True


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
    assert plan["main_image_candidate_selection"]["status"] == "PLANNED_ONLY"
    assert plan["main_image_candidate_selection"]["execution_allowed"] is False
    assert plan["main_image_template_plan"]["status"] == "PLANNED_ONLY"
    assert plan["main_image_template_plan"]["execution_allowed"] is False
    assert plan["main_image_meta_schema"]["status"] == "PLANNED_ONLY"
    assert plan["main_image_meta_schema"]["execution_allowed"] is False
    assert plan["ozon_main_image_rule_check_plan"]["status"] == "PLANNED_ONLY"
    assert plan["ozon_main_image_rule_check_plan"]["execution_allowed"] is False
    assert plan["tool_contracts"]["background_removal"]["execution_allowed"] is False
    assert plan["tool_contracts"]["template_renderer"]["execution_allowed"] is False
    assert "write_artifact" in serialized_plan
    assert '"execution_allowed": true' not in serialized_plan


def test_product_38_image_mvp_fixture_drives_read_only_operator_review_plans():
    product_context = make_product_38_image_mvp_context()

    localization_plan = build_image_localization_plan(product_context)
    main_image_plan = build_template_main_image_generation_plan(product_context)
    serialized_plans = json.dumps(
        {"localization": localization_plan, "main_image": main_image_plan},
        ensure_ascii=False,
    )

    assert product_context["product_id"] == 38
    assert len(product_context["image_assets"]) == 4
    assert set(product_context["image_assets"][0]) >= {
        "image_id",
        "source_url",
        "local_asset_path",
        "role_hint",
        "has_cjk_text_hint",
        "product_visible_hint",
        "background_hint",
        "text_overlay_hint",
    }

    assert set(localization_plan) >= {
        "image_role_classification",
        "cjk_text_detection_plan",
        "translation_replacement_plan",
        "localized_image_quality_check_plan",
    }
    assert localization_plan["product_id"] == 38
    assert localization_plan["status"] == "PLANNED_ONLY"
    assert localization_plan["execution_allowed"] is False
    assert localization_plan["image_role_classification"]["execution_allowed"] is False
    assert localization_plan["cjk_text_detection_plan"]["execution_allowed"] is False
    assert localization_plan["translation_replacement_plan"]["execution_allowed"] is False
    assert localization_plan["localized_image_quality_check_plan"]["execution_allowed"] is False
    assert localization_plan["tool_contracts"]["ocr"]["status"] == "CONTRACT_ONLY"
    assert localization_plan["tool_contracts"]["translation"]["status"] == "CONTRACT_ONLY"

    assert set(main_image_plan) >= {
        "main_image_candidate_selection",
        "main_image_template_plan",
        "main_image_meta_schema",
        "ozon_main_image_rule_check_plan",
    }
    assert main_image_plan["product_id"] == 38
    assert main_image_plan["status"] == "PLANNED_ONLY"
    assert main_image_plan["execution_allowed"] is False
    assert main_image_plan["main_image_candidate_selection"]["execution_allowed"] is False
    assert main_image_plan["main_image_template_plan"]["execution_allowed"] is False
    assert main_image_plan["main_image_meta_schema"]["execution_allowed"] is False
    assert main_image_plan["ozon_main_image_rule_check_plan"]["execution_allowed"] is False
    assert main_image_plan["tool_contracts"]["background_removal"]["status"] == "CONTRACT_ONLY"
    assert main_image_plan["tool_contracts"]["template_renderer"]["status"] == "CONTRACT_ONLY"

    assert '"execution_allowed": true' not in serialized_plans
    assert "read_image_binary" in serialized_plans
    assert "write_artifact" in serialized_plans


def test_build_image_output_artifact_contracts_defines_contract_only_outputs():
    contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "READY_FOR_AUTONOMOUS_PLANNING",
        }
    )

    assert contracts["version"] == "image_output_artifact_contracts_v1"
    assert contracts["status"] == "CONTRACT_ONLY"
    assert contracts["execution_allowed"] is False
    assert contracts["real_execution_allowed"] is False
    assert contracts["write_allowed"] is False
    assert contracts["source_manifest_version"] == "autonomous_image_execution_manifest_v1"
    assert contracts["source_manifest_status"] == "READY_FOR_AUTONOMOUS_PLANNING"
    assert contracts["contract_count"] >= 5
    assert contracts["contract_count"] == len(contracts["artifact_contracts"])
    assert contracts["next_machine_action"] == "prepare_image_output_manifest_schema"
    assert {
        contract["artifact_name"] for contract in contracts["artifact_contracts"]
    } >= {
        "localized_images_manifest",
        "main_image_generation_result",
        "localized_image_quality_report",
        "ozon_main_image_rule_check_result",
        "final_upload_ready_images_manifest",
    }
    for contract in contracts["artifact_contracts"]:
        assert contract["status"] == "CONTRACT_ONLY"
        assert contract["write_allowed"] is False
        assert contract["expected_path_pattern"]
        assert contract["required_fields"]
        assert contract["downstream_consumers"]


def test_build_image_output_artifact_contracts_handles_missing_input_safely():
    contracts = build_image_output_artifact_contracts()
    serialized_contracts = json.dumps(contracts, ensure_ascii=False)

    assert contracts["version"] == "image_output_artifact_contracts_v1"
    assert contracts["status"] == "CONTRACT_ONLY"
    assert contracts["execution_allowed"] is False
    assert contracts["real_execution_allowed"] is False
    assert contracts["write_allowed"] is False
    assert contracts["source_manifest_version"] is None
    assert contracts["source_manifest_status"] is None
    assert contracts["contract_count"] >= 5
    assert all(
        contract["write_allowed"] is False
        for contract in contracts["artifact_contracts"]
    )
    assert '"execution_allowed": true' not in serialized_contracts
    assert '"real_execution_allowed": true' not in serialized_contracts
    assert '"write_allowed": true' not in serialized_contracts
    assert "operator_authorization_required" not in serialized_contracts
    assert "operator_review_required" not in serialized_contracts
    assert "requires_human_review" not in serialized_contracts


def test_build_image_output_manifest_schema_defines_schema_only_manifest():
    artifact_contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "READY_FOR_AUTONOMOUS_PLANNING",
        }
    )

    manifest_schema = build_image_output_manifest_schema(artifact_contracts)
    serialized_schema = json.dumps(manifest_schema, ensure_ascii=False)

    assert manifest_schema["version"] == "image_output_manifest_schema_v1"
    assert manifest_schema["status"] == "SCHEMA_ONLY"
    assert manifest_schema["execution_allowed"] is False
    assert manifest_schema["real_execution_allowed"] is False
    assert manifest_schema["write_allowed"] is False
    assert manifest_schema["source_contract_version"] == "image_output_artifact_contracts_v1"
    assert manifest_schema["required_sections"] == [
        "localized_images",
        "main_images",
        "quality_reports",
        "ozon_rule_check_results",
        "upload_ready_images",
    ]
    assert set(manifest_schema["manifest_schema"]) >= set(manifest_schema["required_sections"])
    assert manifest_schema["manifest_schema"]["localized_images"]["source_contract"] == "localized_images_manifest"
    assert manifest_schema["manifest_schema"]["main_images"]["source_contract"] == "main_image_generation_result"
    assert manifest_schema["manifest_schema"]["quality_reports"]["source_contract"] == "localized_image_quality_report"
    assert (
        manifest_schema["manifest_schema"]["ozon_rule_check_results"]["source_contract"]
        == "ozon_main_image_rule_check_result"
    )
    assert (
        manifest_schema["manifest_schema"]["upload_ready_images"]["source_contract"]
        == "final_upload_ready_images_manifest"
    )
    assert manifest_schema["downstream_consumers"]
    assert manifest_schema["next_machine_action"] == "prepare_listing_image_payload_schema"
    assert '"execution_allowed": true' not in serialized_schema
    assert '"real_execution_allowed": true' not in serialized_schema
    assert '"write_allowed": true' not in serialized_schema
    assert "operator_authorization_required" not in serialized_schema
    assert "operator_review_required" not in serialized_schema
    assert "requires_human_review" not in serialized_schema


def test_build_image_output_manifest_schema_handles_missing_contracts_safely():
    manifest_schema = build_image_output_manifest_schema()

    assert manifest_schema["version"] == "image_output_manifest_schema_v1"
    assert manifest_schema["status"] == "SCHEMA_ONLY"
    assert manifest_schema["execution_allowed"] is False
    assert manifest_schema["real_execution_allowed"] is False
    assert manifest_schema["write_allowed"] is False
    assert manifest_schema["source_contract_version"] is None
    assert manifest_schema["source_contract_status"] is None
    assert manifest_schema["required_sections"] == [
        "localized_images",
        "main_images",
        "quality_reports",
        "ozon_rule_check_results",
        "upload_ready_images",
    ]
    assert all(
        section_schema["write_allowed"] is False
        for section_schema in manifest_schema["manifest_schema"].values()
    )


def test_build_listing_image_payload_schema_defines_schema_only_payload():
    artifact_contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "READY_FOR_AUTONOMOUS_PLANNING",
        }
    )
    manifest_schema = build_image_output_manifest_schema(artifact_contracts)

    listing_payload_schema = build_listing_image_payload_schema(manifest_schema)
    serialized = json.dumps(listing_payload_schema, ensure_ascii=False)

    assert listing_payload_schema["version"] == "listing_image_payload_schema_v1"
    assert listing_payload_schema["status"] == "SCHEMA_ONLY"
    assert listing_payload_schema["execution_allowed"] is False
    assert listing_payload_schema["real_execution_allowed"] is False
    assert listing_payload_schema["payload_write_allowed"] is False
    assert (
        listing_payload_schema["source_manifest_version"]
        == "image_output_manifest_schema_v1"
    )
    assert listing_payload_schema["required_payload_sections"] == [
        "primary_image",
        "gallery_images",
        "localized_images",
        "quality_evidence",
        "ozon_rule_check_evidence",
    ]
    assert set(listing_payload_schema["payload_schema"]) >= set(
        listing_payload_schema["required_payload_sections"]
    )
    assert (
        listing_payload_schema["payload_schema"]["primary_image"]["source_section"]
        == "main_images"
    )
    assert (
        listing_payload_schema["payload_schema"]["gallery_images"]["source_section"]
        == "upload_ready_images"
    )
    assert (
        listing_payload_schema["payload_schema"]["localized_images"]["source_section"]
        == "localized_images"
    )
    assert (
        listing_payload_schema["payload_schema"]["quality_evidence"]["source_section"]
        == "quality_reports"
    )
    assert (
        listing_payload_schema["payload_schema"]["ozon_rule_check_evidence"][
            "source_section"
        ]
        == "ozon_rule_check_results"
    )
    assert all(
        section_schema["payload_write_allowed"] is False
        for section_schema in listing_payload_schema["payload_schema"].values()
    )
    assert listing_payload_schema["downstream_consumers"] == [
        "listing_preflight",
        "guarded_dry_run_package",
        "future_ozon_upload_payload",
    ]
    assert (
        listing_payload_schema["next_machine_action"]
        == "prepare_image_payload_preflight_check"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized


def test_build_listing_image_payload_schema_handles_missing_manifest_safely():
    listing_payload_schema = build_listing_image_payload_schema()

    assert listing_payload_schema["version"] == "listing_image_payload_schema_v1"
    assert listing_payload_schema["status"] == "SCHEMA_ONLY"
    assert listing_payload_schema["execution_allowed"] is False
    assert listing_payload_schema["real_execution_allowed"] is False
    assert listing_payload_schema["payload_write_allowed"] is False
    assert listing_payload_schema["source_manifest_version"] is None
    assert listing_payload_schema["source_manifest_status"] is None
    assert listing_payload_schema["required_payload_sections"] == [
        "primary_image",
        "gallery_images",
        "localized_images",
        "quality_evidence",
        "ozon_rule_check_evidence",
    ]
    assert all(
        section_schema["payload_write_allowed"] is False
        for section_schema in listing_payload_schema["payload_schema"].values()
    )


def test_build_image_payload_preflight_check_passes_complete_schema():
    artifact_contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "READY_FOR_AUTONOMOUS_PLANNING",
        }
    )
    manifest_schema = build_image_output_manifest_schema(artifact_contracts)
    listing_payload_schema = build_listing_image_payload_schema(manifest_schema)

    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    serialized = json.dumps(preflight_check, ensure_ascii=False)

    assert preflight_check["version"] == "image_payload_preflight_check_v1"
    assert preflight_check["status"] == "SCHEMA_CHECK_ONLY"
    assert preflight_check["execution_allowed"] is False
    assert preflight_check["real_execution_allowed"] is False
    assert preflight_check["payload_write_allowed"] is False
    assert preflight_check["preflight_passed"] is True
    assert preflight_check["missing_sections"] == []
    assert preflight_check["blocked_reasons"] == []
    assert set(preflight_check["section_checks"]) == set(
        listing_payload_schema["required_payload_sections"]
    )
    assert all(
        section_check["section_present"] is True
        for section_check in preflight_check["section_checks"].values()
    )
    assert all(
        section_check["payload_write_allowed"] is False
        for section_check in preflight_check["section_checks"].values()
    )
    assert (
        preflight_check["next_machine_action"]
        == "prepare_guarded_listing_image_payload_preview"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_build_image_payload_preflight_check_fails_when_section_missing():
    listing_payload_schema = build_listing_image_payload_schema()
    del listing_payload_schema["payload_schema"]["gallery_images"]

    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    serialized = json.dumps(preflight_check, ensure_ascii=False)

    assert preflight_check["execution_allowed"] is False
    assert preflight_check["real_execution_allowed"] is False
    assert preflight_check["payload_write_allowed"] is False
    assert preflight_check["preflight_passed"] is False
    assert preflight_check["missing_sections"] == ["gallery_images"]
    assert "missing_payload_section:gallery_images" in preflight_check[
        "blocked_reasons"
    ]
    assert preflight_check["section_checks"]["gallery_images"] == {
        "section_present": False,
        "status": "MISSING",
        "payload_write_allowed": False,
        "required_fields_present": False,
        "source_section": None,
        "source_contract": None,
        "expected_path_pattern_present": False,
    }
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_build_guarded_listing_image_payload_preview_builds_preview_only_payload():
    artifact_contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "READY_FOR_AUTONOMOUS_PLANNING",
        }
    )
    manifest_schema = build_image_output_manifest_schema(artifact_contracts)
    listing_payload_schema = build_listing_image_payload_schema(manifest_schema)
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)

    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )
    serialized = json.dumps(preview, ensure_ascii=False)

    assert preview["version"] == "guarded_listing_image_payload_preview_v1"
    assert preview["status"] == "PREVIEW_ONLY"
    assert preview["execution_allowed"] is False
    assert preview["real_execution_allowed"] is False
    assert preview["payload_write_allowed"] is False
    assert preview["upload_allowed"] is False
    assert preview["preflight_passed"] is True
    assert preview["blocked_reasons"] == []
    assert set(preview["payload_preview"]) == set(
        listing_payload_schema["required_payload_sections"]
    )
    assert all(
        section_preview["payload_write_allowed"] is False
        for section_preview in preview["payload_preview"].values()
    )
    assert all(
        section_preview["upload_allowed"] is False
        for section_preview in preview["payload_preview"].values()
    )
    assert (
        preview["next_machine_action"]
        == "prepare_image_payload_to_preflight_bridge"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert '"upload_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_build_guarded_listing_image_payload_preview_blocks_failed_preflight():
    listing_payload_schema = build_listing_image_payload_schema()
    del listing_payload_schema["payload_schema"]["primary_image"]
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)

    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )

    assert preview["execution_allowed"] is False
    assert preview["real_execution_allowed"] is False
    assert preview["payload_write_allowed"] is False
    assert preview["upload_allowed"] is False
    assert preview["preflight_passed"] is False
    assert "missing_payload_section:primary_image" in preview["blocked_reasons"]
    assert preview["payload_preview"]["primary_image"]["status"] == "BLOCKED"
    assert preview["payload_preview"]["primary_image"]["section_present"] is False
    assert preview["payload_preview"]["primary_image"]["payload_write_allowed"] is False
    assert preview["payload_preview"]["primary_image"]["upload_allowed"] is False


def test_build_image_payload_to_preflight_bridge_builds_schema_only_bridge():
    artifact_contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "READY_FOR_AUTONOMOUS_PLANNING",
        }
    )
    manifest_schema = build_image_output_manifest_schema(artifact_contracts)
    listing_payload_schema = build_listing_image_payload_schema(manifest_schema)
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )

    bridge = build_image_payload_to_preflight_bridge(preview)
    serialized = json.dumps(bridge, ensure_ascii=False)

    assert bridge["version"] == "image_payload_to_preflight_bridge_v1"
    assert bridge["status"] == "BRIDGE_SCHEMA_ONLY"
    assert bridge["execution_allowed"] is False
    assert bridge["real_execution_allowed"] is False
    assert bridge["payload_write_allowed"] is False
    assert bridge["preflight_write_allowed"] is False
    assert bridge["bridge_ready"] is True
    assert bridge["blocked_reasons"] == []
    assert set(bridge["preflight_image_section_preview"]) == set(
        listing_payload_schema["required_payload_sections"]
    )
    assert all(
        section_preview["payload_write_allowed"] is False
        for section_preview in bridge["preflight_image_section_preview"].values()
    )
    assert all(
        section_preview["preflight_write_allowed"] is False
        for section_preview in bridge["preflight_image_section_preview"].values()
    )
    assert (
        bridge["next_machine_action"]
        == "prepare_image_preflight_integration_check"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert '"preflight_write_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_build_image_payload_to_preflight_bridge_blocks_failed_preview():
    listing_payload_schema = build_listing_image_payload_schema()
    del listing_payload_schema["payload_schema"]["gallery_images"]
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )

    bridge = build_image_payload_to_preflight_bridge(preview)

    assert bridge["execution_allowed"] is False
    assert bridge["real_execution_allowed"] is False
    assert bridge["payload_write_allowed"] is False
    assert bridge["preflight_write_allowed"] is False
    assert bridge["bridge_ready"] is False
    assert "missing_payload_section:gallery_images" in bridge["blocked_reasons"]
    assert (
        bridge["preflight_image_section_preview"]["gallery_images"]["status"]
        == "BLOCKED"
    )
    assert (
        bridge["preflight_image_section_preview"]["gallery_images"][
            "preflight_write_allowed"
        ]
        is False
    )


def test_build_image_preflight_integration_check_passes_ready_bridge():
    artifact_contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "READY_FOR_AUTONOMOUS_PLANNING",
        }
    )
    manifest_schema = build_image_output_manifest_schema(artifact_contracts)
    listing_payload_schema = build_listing_image_payload_schema(manifest_schema)
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )
    bridge = build_image_payload_to_preflight_bridge(preview)

    integration_check = build_image_preflight_integration_check(bridge)
    serialized = json.dumps(integration_check, ensure_ascii=False)

    assert (
        integration_check["version"]
        == "image_preflight_integration_check_v1"
    )
    assert integration_check["status"] == "INTEGRATION_CHECK_ONLY"
    assert integration_check["execution_allowed"] is False
    assert integration_check["real_execution_allowed"] is False
    assert integration_check["preflight_execution_allowed"] is False
    assert integration_check["integration_ready"] is True
    assert integration_check["blocked_reasons"] == []
    assert set(integration_check["required_preflight_sections"]) == set(
        listing_payload_schema["required_payload_sections"]
    )
    assert set(integration_check["section_checks"]) == set(
        listing_payload_schema["required_payload_sections"]
    )
    assert all(
        section_check["preflight_execution_allowed"] is False
        for section_check in integration_check["section_checks"].values()
    )
    assert (
        integration_check["next_machine_action"]
        == "prepare_image_preflight_compatibility_summary"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"preflight_execution_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_build_image_preflight_integration_check_blocks_failed_bridge():
    listing_payload_schema = build_listing_image_payload_schema()
    del listing_payload_schema["payload_schema"]["ozon_rule_check_evidence"]
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )
    bridge = build_image_payload_to_preflight_bridge(preview)

    integration_check = build_image_preflight_integration_check(bridge)

    assert integration_check["execution_allowed"] is False
    assert integration_check["real_execution_allowed"] is False
    assert integration_check["preflight_execution_allowed"] is False
    assert integration_check["integration_ready"] is False
    assert (
        "missing_payload_section:ozon_rule_check_evidence"
        in integration_check["blocked_reasons"]
    )
    assert (
        integration_check["section_checks"]["ozon_rule_check_evidence"]["status"]
        == "BLOCKED"
    )
    assert (
        integration_check["section_checks"]["ozon_rule_check_evidence"][
            "preflight_execution_allowed"
        ]
        is False
    )


def test_build_image_preflight_compatibility_summary_passes_ready_components():
    artifact_contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "READY_FOR_AUTONOMOUS_PLANNING",
        }
    )
    manifest_schema = build_image_output_manifest_schema(artifact_contracts)
    listing_payload_schema = build_listing_image_payload_schema(manifest_schema)
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )
    bridge = build_image_payload_to_preflight_bridge(preview)
    integration_check = build_image_preflight_integration_check(bridge)

    summary = build_image_preflight_compatibility_summary(
        listing_payload_schema,
        preflight_check,
        preview,
        bridge,
        integration_check,
    )
    serialized = json.dumps(summary, ensure_ascii=False)

    assert summary["version"] == "image_preflight_compatibility_summary_v1"
    assert summary["status"] == "COMPATIBILITY_SUMMARY_ONLY"
    assert summary["execution_allowed"] is False
    assert summary["real_execution_allowed"] is False
    assert summary["preflight_execution_allowed"] is False
    assert summary["payload_write_allowed"] is False
    assert summary["compatibility_ready"] is True
    assert summary["blocked_reasons"] == []
    assert set(summary["component_statuses"]) == {
        "listing_image_payload_schema",
        "image_payload_preflight_check",
        "guarded_listing_image_payload_preview",
        "image_payload_to_preflight_bridge",
        "image_preflight_integration_check",
    }
    assert all(
        component["component_ready"] is True
        for component in summary["component_statuses"].values()
    )
    assert (
        summary["next_machine_action"]
        == "prepare_image_mvp_autonomous_readiness_summary"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"preflight_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_build_image_preflight_compatibility_summary_blocks_missing_component():
    listing_payload_schema = build_listing_image_payload_schema()
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )
    bridge = build_image_payload_to_preflight_bridge(preview)

    summary = build_image_preflight_compatibility_summary(
        listing_payload_schema,
        preflight_check,
        preview,
        bridge,
        None,
    )

    assert summary["execution_allowed"] is False
    assert summary["real_execution_allowed"] is False
    assert summary["preflight_execution_allowed"] is False
    assert summary["payload_write_allowed"] is False
    assert summary["compatibility_ready"] is False
    assert (
        summary["component_statuses"]["image_preflight_integration_check"][
            "component_ready"
        ]
        is False
    )
    assert (
        "missing_component:image_preflight_integration_check"
        in summary["blocked_reasons"]
    )


def test_build_image_mvp_autonomous_readiness_summary_passes_ready_components():
    image_plan = build_image_execution_plan_v2()
    dry_run_package = build_image_real_execution_dry_run_package(image_plan)
    policy = build_image_autonomous_execution_policy(dry_run_package, image_plan)
    simulation = build_autonomous_image_execution_simulation(
        image_plan,
        dry_run_package,
        policy,
    )
    artifact_contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "BLOCKED_BY_IMAGE_EXCEPTION",
        }
    )
    manifest_schema = build_image_output_manifest_schema(artifact_contracts)
    listing_payload_schema = build_listing_image_payload_schema(manifest_schema)
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )
    bridge = build_image_payload_to_preflight_bridge(preview)
    integration_check = build_image_preflight_integration_check(bridge)
    compatibility_summary = build_image_preflight_compatibility_summary(
        listing_payload_schema,
        preflight_check,
        preview,
        bridge,
        integration_check,
    )

    summary = build_image_mvp_autonomous_readiness_summary(
        image_plan,
        dry_run_package,
        policy,
        simulation,
        artifact_contracts,
        manifest_schema,
        listing_payload_schema,
        compatibility_summary,
    )
    serialized = json.dumps(summary, ensure_ascii=False)

    assert summary["version"] == "image_mvp_autonomous_readiness_summary_v1"
    assert summary["status"] == "AUTONOMOUS_SCHEMA_READY"
    assert summary["execution_allowed"] is False
    assert summary["real_execution_allowed"] is False
    assert summary["autonomous_mode"] is True
    assert summary["human_intervention_required"] is False
    assert summary["schema_ready"] is True
    assert summary["planning_ready"] is True
    assert summary["preflight_compatibility_ready"] is True
    assert summary["blocked_reasons"] == []
    assert set(summary["component_statuses"]) == {
        "image_execution_plan_v2",
        "image_real_execution_dry_run_package",
        "image_autonomous_execution_policy",
        "autonomous_image_execution_simulation",
        "image_output_artifact_contracts",
        "image_output_manifest_schema",
        "listing_image_payload_schema",
        "image_preflight_compatibility_summary",
    }
    assert all(
        component["component_ready"] is True
        for component in summary["component_statuses"].values()
    )
    assert summary["next_machine_action"] == "prepare_image_mvp_completion_report"
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_build_image_mvp_autonomous_readiness_summary_blocks_missing_component():
    compatibility_summary = build_image_preflight_compatibility_summary()

    summary = build_image_mvp_autonomous_readiness_summary(
        image_preflight_compatibility_summary=compatibility_summary,
    )

    assert summary["execution_allowed"] is False
    assert summary["real_execution_allowed"] is False
    assert summary["human_intervention_required"] is False
    assert summary["schema_ready"] is False
    assert summary["planning_ready"] is False
    assert summary["preflight_compatibility_ready"] is False
    assert (
        "missing_component:image_execution_plan_v2"
        in summary["blocked_reasons"]
    )
    assert (
        "blocked_component:image_preflight_compatibility_summary"
        in summary["blocked_reasons"]
    )


def test_build_image_mvp_completion_report_summarizes_ready_schema_without_execution():
    image_plan = build_image_execution_plan_v2()
    dry_run_package = build_image_real_execution_dry_run_package(image_plan)
    policy = build_image_autonomous_execution_policy(dry_run_package, image_plan)
    simulation = build_autonomous_image_execution_simulation(
        image_plan,
        dry_run_package,
        policy,
    )
    artifact_contracts = build_image_output_artifact_contracts(
        {
            "version": "autonomous_image_execution_manifest_v1",
            "status": "BLOCKED_BY_IMAGE_EXCEPTION",
        }
    )
    manifest_schema = build_image_output_manifest_schema(artifact_contracts)
    listing_payload_schema = build_listing_image_payload_schema(manifest_schema)
    preflight_check = build_image_payload_preflight_check(listing_payload_schema)
    preview = build_guarded_listing_image_payload_preview(
        listing_payload_schema,
        preflight_check,
    )
    bridge = build_image_payload_to_preflight_bridge(preview)
    integration_check = build_image_preflight_integration_check(bridge)
    compatibility_summary = build_image_preflight_compatibility_summary(
        listing_payload_schema,
        preflight_check,
        preview,
        bridge,
        integration_check,
    )
    readiness_summary = build_image_mvp_autonomous_readiness_summary(
        image_plan,
        dry_run_package,
        policy,
        simulation,
        artifact_contracts,
        manifest_schema,
        listing_payload_schema,
        compatibility_summary,
    )

    report = build_image_mvp_completion_report(readiness_summary)
    serialized = json.dumps(report, ensure_ascii=False)

    assert report["version"] == "image_mvp_completion_report_v1"
    assert report["status"] == "SCHEMA_READY_EXECUTION_BLOCKED"
    assert report["goal"] == "GOAL-IMAGE-MVP"
    assert report["autonomous_schema_ready"] is True
    assert report["preflight_compatible"] is True
    assert report["execution_allowed"] is False
    assert report["real_execution_allowed"] is False
    assert report["human_intervention_required"] is False
    assert set(report["completed_components"]) == set(
        readiness_summary["component_statuses"]
    )
    assert report["execution_blocked_reasons"] == [
        "adapter_implementations_missing",
        "real_image_execution_disabled",
        "safe_artifact_writer_missing_or_contract_only",
        "provider_execution_disabled",
    ]
    assert "safe_artifact_writer" in report["missing_adapter_implementations"]
    assert "provider_execution_adapter" in report["missing_adapter_implementations"]
    assert report["next_phase"] == {
        "name": "real_adapter_implementation_phase",
        "allowed_now": False,
        "requires_explicit_authorization": True,
    }
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_build_real_adapter_implementation_authorization_gate_blocks_real_work():
    gate = build_real_adapter_implementation_authorization_gate()
    serialized = json.dumps(gate, ensure_ascii=False)

    assert gate["version"] == "real_adapter_implementation_authorization_gate_v1"
    assert gate["status"] == "AUTHORIZATION_REQUIRED"
    assert gate["phase"] == "real_adapter_implementation_phase"
    assert gate["authorization_required"] is True
    assert gate["explicit_authorization_present"] is False
    assert gate["implementation_allowed"] is False
    assert gate["execution_allowed"] is False
    assert gate["real_execution_allowed"] is False
    assert gate["human_intervention_required"] is False
    assert gate["blocked_reasons"] == [
        "explicit_authorization_missing",
        "real_adapter_implementation_not_started",
        "provider_execution_disabled",
        "image_processing_disabled",
    ]
    assert gate["allowed_scope_after_authorization"] == [
        "adapter_contract_to_implementation_mapping",
        "mocked_provider_boundary_tests",
        "artifact_writer_dry_run_tests",
        "no_real_provider_execution_without_second_gate",
    ]
    assert set(gate["forbidden_scope"]) == {
        "real_ozon_api",
        "real_image_generation",
        "real_ocr",
        "real_vision",
        "real_provider_call",
        "db_write",
        "image_file_read",
    }
    assert '"implementation_allowed": true' not in serialized
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized


def test_build_goal_image_mvp_phase_boundary_report_schema_and_safety():
    report = build_goal_image_mvp_phase_boundary_report()
    serialized = json.dumps(report, ensure_ascii=False)

    assert report["version"] == "goal_image_mvp_phase_boundary_report_v1"
    assert report["goal"] == "GOAL-IMAGE-MVP"
    assert report["status"] == "SCHEMA_INCOMPLETE_EXECUTION_BLOCKED"
    assert report["schema_phase_complete"] is False
    assert report["planning_phase_complete"] is False
    assert report["preflight_phase_complete"] is False
    assert report["passthrough_phase_complete"] is False
    assert report["autonomous_schema_ready"] is False
    assert report["real_adapter_phase_status"] == "AUTHORIZATION_REQUIRED"
    assert report["execution_allowed"] is False
    assert report["real_execution_allowed"] is False
    assert report["implementation_allowed"] is False
    assert report["human_intervention_required"] is False
    assert report["phase_boundary"]["current_phase"] == "schema_contract_in_progress"
    assert report["phase_boundary"]["next_phase"] == "real_adapter_implementation_phase"
    assert report["phase_boundary"]["next_phase_allowed_now"] is False
    assert report["phase_boundary"]["requires_explicit_authorization"] is True
    assert report["phase_boundary"]["requires_second_gate_before_real_provider_execution"] is True
    assert set(report["blocked_capabilities"]) == {
        "real_image_execution",
        "real_image_generation",
        "real_image_file_read",
        "real_ocr",
        "real_vision",
        "real_provider_call",
        "external_api_call",
        "db_write",
        "ozon_api_write",
    }
    assert report["safety_summary"]["schema_only"] is True
    assert report["safety_summary"]["contract_only"] is True
    assert report["safety_summary"]["daily_passthrough_only"] is True
    assert report["safety_summary"]["real_execution_blocked"] is True
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"implementation_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert '"next_phase_allowed_now": true' not in serialized


def test_build_goal_image_mvp_phase_boundary_report_from_completed_contracts():
    completion = build_image_mvp_completion_report(
        {
            "schema_ready": True,
            "planning_ready": True,
            "preflight_compatibility_ready": True,
            "blocked_reasons": [],
            "component_statuses": {
                "image_localization": {"component_ready": True},
                "main_image_generation": {"component_ready": True},
                "image_output_contracts": {"component_ready": True},
                "image_payload_preflight": {"component_ready": True},
                "preflight_compatibility": {"component_ready": True},
            },
        }
    )
    gate = build_real_adapter_implementation_authorization_gate()
    report = build_goal_image_mvp_phase_boundary_report(
        image_mvp_completion_report=completion,
        real_adapter_authorization_gate=gate,
    )
    serialized = json.dumps(report, ensure_ascii=False)

    assert report["version"] == "goal_image_mvp_phase_boundary_report_v1"
    assert report["goal"] == "GOAL-IMAGE-MVP"
    assert report["status"] == "SCHEMA_READY_EXECUTION_BLOCKED"
    assert report["schema_phase_complete"] is True
    assert report["planning_phase_complete"] is True
    assert report["preflight_phase_complete"] is True
    assert report["passthrough_phase_complete"] is True
    assert report["autonomous_schema_ready"] is True
    assert report["real_adapter_phase_status"] == "AUTHORIZATION_REQUIRED"
    assert report["execution_allowed"] is False
    assert report["real_execution_allowed"] is False
    assert report["implementation_allowed"] is False
    assert report["human_intervention_required"] is False
    assert report["phase_boundary"]["current_phase"] == "schema_contract_preflight_complete"
    assert report["phase_boundary"]["next_phase"] == "real_adapter_implementation_phase"
    assert report["phase_boundary"]["next_phase_allowed_now"] is False
    assert report["phase_boundary"]["requires_explicit_authorization"] is True
    assert report["phase_boundary"]["requires_second_gate_before_real_provider_execution"] is True
    assert report["safety_summary"]["schema_only"] is True
    assert report["safety_summary"]["contract_only"] is True
    assert report["safety_summary"]["daily_passthrough_only"] is True
    assert report["safety_summary"]["real_execution_blocked"] is True
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"implementation_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert '"next_phase_allowed_now": true' not in serialized
    assert "needs_human_decision" not in serialized
