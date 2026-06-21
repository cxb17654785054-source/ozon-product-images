from app.services.commerce_image_strategy import (
    build_creative_variation_profile,
    build_image_adapter_contracts_v1,
    build_image_adapter_dry_run_simulation_v1,
    build_image_cost_gate,
    build_image_execution_readiness_router,
    build_image_pipeline_contracts_v2_bundle,
    build_image_production_plan,
    build_image_quality_evidence_validation,
    build_image_quality_gate_contract,
    build_image_real_execution_authorization_gate_v1,
    build_image_real_execution_authorization_request_package_v1,
    build_image_source_router,
    build_image_strategy,
    build_image_strategy_v2_bundle,
    build_localized_detail_image_pipeline_v2_contract,
    build_main_image_generator_v2_contract,
    build_performance_upgrade_gate,
    build_product_38_image_strategy_archive,
)


def make_product_38_context() -> dict:
    return {
        "product_id": 38,
        "offer_id": "PLATFORM-38",
        "ozon_product_id": 5178756010,
        "import_status": "imported",
        "card_exists": True,
        "price": "735.00",
        "description_category_id": 17028673,
        "type_id": 95189,
        "stock_quantity_set": 0,
        "category_token": "pet_feeding",
    }


def test_product_38_default_strategy_is_initial_mvp_and_blocks_execution():
    strategy = build_image_strategy(make_product_38_context())

    assert strategy["version"] == "commerce_image_strategy_v2"
    assert strategy["status"] == "INITIAL_MVP"
    assert strategy["product_stage"] == "IMPORTED_CARD_EXISTS"
    assert strategy["traffic_stage"] == "NO_TRAFFIC_YET"
    assert strategy["primary_goal"] == "CLICK_TEST"
    assert strategy["full_set_generation_allowed"] is False
    assert strategy["main_image_ai_allowed"] is True
    assert strategy["detail_image_ai_allowed"] is False
    assert strategy["detail_image_localization_allowed"] is True
    assert strategy["execution_allowed"] is False
    assert strategy["real_image_generation_allowed"] is False
    assert strategy["ozon_reimport_allowed"] is False
    assert strategy["strategy_summary"] == {
        "main_image": "AI_OR_REBUILT_MAIN_IMAGE_ONLY",
        "detail_images": "LOCALIZE_1688_SOURCE_IMAGES",
        "upgrade": "WAIT_FOR_PERFORMANCE_DATA",
    }


def test_product_38_source_router_uses_ai_rebuilt_main_and_1688_detail_sources():
    context = make_product_38_context()
    strategy = build_image_strategy(context)

    router = build_image_source_router(context, strategy)

    assert router["version"] == "image_source_router_v1"
    assert router["routing_mode"] == "STRATEGY_ONLY"
    assert router["full_set_generation_allowed"] is False
    assert router["execution_allowed"] is False
    assert router["ozon_reimport_allowed"] is False
    assert (
        router["slots"]["main_image"]["preferred_source"]
        == "AI_REBUILT_FROM_REAL_PRODUCT_REFERENCE"
    )
    assert (
        router["slots"]["main_image"]["fallback_source"]
        == "CLEANED_ORIGINAL_PRODUCT_IMAGE"
    )
    assert router["slots"]["main_image"]["ai_allowed"] is True
    assert router["slots"]["main_image"]["requires_product_fidelity"] is True
    assert (
        router["slots"]["detail_image_1"]["preferred_source"]
        == "LOCALIZED_1688_IMAGE"
    )
    assert (
        router["slots"]["detail_image_2"]["preferred_source"]
        == "LOCALIZED_1688_IMAGE"
    )
    assert router["slots"]["detail_image_1"]["ai_allowed"] is False
    assert router["slots"]["detail_image_2"]["ai_allowed"] is False
    assert router["slots"]["detail_image_3"]["preferred_source"] in {
        "LOCALIZED_1688_IMAGE",
        "PURE_LAYOUT_RENDER",
    }
    assert router["slots"]["detail_image_3"]["ai_allowed"] is False


def test_product_38_cost_gate_limits_initial_paid_generation_scope():
    context = make_product_38_context()
    strategy = build_image_strategy(context)

    gate = build_image_cost_gate(context, strategy)

    assert gate["version"] == "image_cost_gate_v1"
    assert gate["cost_tier"] == "LOW_COST_INITIAL_MVP"
    assert gate["paid_generation_allowed"] is True
    assert gate["full_set_generation_allowed"] is False
    assert gate["main_image_generation_allowed"] is True
    assert gate["detail_image_generation_allowed"] is False
    assert gate["max_main_image_variants"] <= 2
    assert gate["max_regeneration_rounds"] == 1
    assert gate["requires_upgrade_gate_for_more_spend"] is True
    assert gate["execution_allowed"] is False
    assert gate["ozon_reimport_allowed"] is False


def test_performance_upgrade_gate_waits_for_metrics_by_default():
    strategy = build_image_strategy(make_product_38_context())

    gate = build_performance_upgrade_gate(None, strategy)

    assert gate["version"] == "performance_upgrade_gate_v1"
    assert gate["status"] == "WAIT_FOR_DATA"
    assert gate["recommended_action"] == "NO_UPGRADE"
    assert gate["main_image_upgrade_allowed"] is False
    assert gate["detail_image_upgrade_allowed"] is False
    assert gate["premium_pack_allowed"] is False
    assert gate["execution_allowed"] is False
    assert gate["ozon_reimport_allowed"] is False


def test_performance_upgrade_gate_recommends_expected_upgrade_levels():
    strategy = build_image_strategy(make_product_38_context())

    assert (
        build_performance_upgrade_gate({"impressions": 30}, strategy)["status"]
        == "NO_UPGRADE"
    )
    assert (
        build_performance_upgrade_gate(
            {"impressions": 1000, "clicks": 5},
            strategy,
        )["status"]
        == "MAIN_IMAGE_UPGRADE_RECOMMENDED"
    )
    assert (
        build_performance_upgrade_gate(
            {"impressions": 1000, "clicks": 60, "orders": 0},
            strategy,
        )["status"]
        == "DETAIL_IMAGE_UPGRADE_RECOMMENDED"
    )
    assert (
        build_performance_upgrade_gate(
            {
                "impressions": 1000,
                "clicks": 80,
                "orders": 3,
                "profit_rub": 500,
                "advertising_plan": True,
            },
            strategy,
        )["status"]
        == "PREMIUM_PACK_RECOMMENDED"
    )


def test_product_38_creative_variation_profile_uses_controlled_variation():
    context = make_product_38_context()
    strategy = build_image_strategy(context)

    profile = build_creative_variation_profile(context, strategy)

    assert profile["version"] == "creative_variation_profile_v1"
    assert profile["category_token"] == "pet_feeding"
    assert profile["visual_family"] == "pet_clean_blue"
    assert profile["allowed_visual_families"] == [
        "pet_clean_blue",
        "pet_warm_home",
        "pet_playful_soft",
    ]
    assert profile["visual_family"] in profile["allowed_visual_families"]
    assert profile["layout_token"] == "large_product_hero"
    assert profile["copy_density"] == "short"
    assert profile["style_variation_mode"] == "CONTROLLED_VARIATION"
    assert profile["variation_seed_source"] == "offer_id"
    assert profile["fixed_template"] is False
    assert profile["execution_allowed"] is False
    assert profile["ozon_reimport_allowed"] is False


def test_product_38_image_strategy_archive_records_api_success_asset_failure():
    archive = build_product_38_image_strategy_archive(make_product_38_context())

    assert archive["version"] == "product_38_image_strategy_archive_v1"
    assert archive["product_id"] == 38
    assert archive["offer_id"] == "PLATFORM-38"
    assert archive["ozon_product_id"] == 5178756010
    assert archive["image_api_pipeline_status"] == "SUCCESS"
    assert (
        archive["official_picture_import_endpoint"]
        == "v1/product/pictures/import"
    )
    assert archive["image_import_result"] == "SUCCESS"
    assert archive["image_asset_quality_status"] == "FAILED"
    assert archive["failure_reason"] == "LOW_COMMERCIAL_IMAGE_QUALITY"
    assert archive["failure_scope"] == "ASSET_STRATEGY_NOT_API"
    assert archive["current_image_strategy"] == "TO_BE_REDESIGNED"
    assert archive["next_image_action"] == "WAIT_FOR_IMAGE_STRATEGY_V2"
    assert archive["do_not_reimport_until_v2_strategy_ready"] is True
    assert archive["execution_allowed"] is False
    assert archive["ozon_reimport_allowed"] is False


def test_all_strategy_outputs_keep_execution_and_reimport_blocked():
    context = make_product_38_context()
    strategy = build_image_strategy(context)
    outputs = [
        strategy,
        build_image_source_router(context, strategy),
        build_image_cost_gate(context, strategy),
        build_performance_upgrade_gate(None, strategy),
        build_creative_variation_profile(context, strategy),
        build_product_38_image_strategy_archive(context),
    ]

    for output in outputs:
        assert output["execution_allowed"] is False
        assert output.get("ozon_reimport_allowed", False) is False


def test_product_38_image_production_plan_is_record_only_and_auditable():
    plan = build_image_production_plan(make_product_38_context())

    assert plan["version"] == "product_image_production_plan_v1"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["provider_calls_allowed"] is False
    assert plan["ozon_reimport_allowed"] is False
    assert plan["real_image_read_allowed"] is False
    assert plan["strategy_snapshot"]["full_set_generation_allowed"] is False

    main_task = plan["main_image_task"]
    assert main_task["task_type"] == "MAIN_IMAGE_REBUILD_PLAN"
    assert main_task["output_ratio"] == "3:4"
    assert main_task["provider_call_allowed"] is False
    assert main_task["max_variants"] <= 2

    detail_tasks = plan["detail_image_tasks"]
    assert len(detail_tasks) >= 3
    assert all(task["ai_allowed"] is False for task in detail_tasks)
    assert all(task["provider_call_allowed"] is False for task in detail_tasks)
    assert all(
        "TRANSLATE_CHINESE_TO_RUSSIAN" in task["required_steps"]
        for task in detail_tasks
    )

    assert "CALL_OZON_API" in plan["blocked_actions"]
    assert "CALL_IMAGE_GENERATION_PROVIDER" in plan["blocked_actions"]
    assert "READ_REAL_IMAGE_BYTES" in plan["blocked_actions"]
    assert plan["cost_controls"]["full_set_generation_allowed"] is False
    assert plan["upgrade_gate"]["status"] == "WAIT_FOR_DATA"
    assert plan["creative_profile"]["fixed_template"] is False
    assert plan["product_38_archive"]["image_api_pipeline_status"] == "SUCCESS"
    assert plan["product_38_archive"]["image_asset_quality_status"] == "FAILED"
    assert plan["product_38_archive"]["failure_scope"] == "ASSET_STRATEGY_NOT_API"


def test_product_38_image_quality_gate_contract_blocks_reimport_until_evidence():
    contract = build_image_quality_gate_contract(make_product_38_context())

    assert contract["version"] == "image_quality_gate_contract_v1"
    assert contract["status"] == "CONTRACT_ONLY"
    assert contract["execution_allowed"] is False
    assert contract["provider_calls_allowed"] is False
    assert contract["real_image_read_allowed"] is False
    assert contract["ozon_reimport_allowed"] is False
    assert contract["current_quality_status"] == "FAILED"
    assert (
        contract["reimport_readiness_status"]
        == "BLOCKED_UNTIL_QUALITY_EVIDENCE"
    )

    main_gate = contract["main_image_quality_gate"]
    assert main_gate["status"] == "AWAITING_EVIDENCE"
    assert main_gate["required_output_ratio"] == "3:4"
    assert main_gate["product_fidelity_required"] is True
    assert main_gate["ai_hallucination_allowed"] is False
    assert "OUTPUT_RATIO_IS_3_4" in main_gate["required_checks"]
    assert "NO_LOW_QUALITY_POSTER_STYLE" in main_gate["required_checks"]

    detail_gate = contract["detail_image_quality_gate"]
    assert detail_gate["status"] == "AWAITING_EVIDENCE"
    assert detail_gate["chinese_text_allowed"] is False
    assert detail_gate["russian_text_required"] is True
    assert detail_gate["detail_ai_generation_allowed"] is False
    assert "CHINESE_TEXT_REMOVED_OR_COVERED" in detail_gate["required_checks"]
    assert "RUSSIAN_TEXT_READABLE" in detail_gate["required_checks"]

    image_set_gate = contract["image_set_quality_gate"]
    assert image_set_gate["status"] == "AWAITING_EVIDENCE"
    assert image_set_gate["minimum_image_count"] >= 4
    assert image_set_gate["fixed_template_required"] is False
    assert "VISUAL_STYLE_NOT_OVER_UNIFORM" in image_set_gate["required_checks"]

    assert "main_image_evidence_fields" in contract["evidence_schema"]
    assert "detail_image_evidence_fields" in contract["evidence_schema"]

    blocked_actions = contract["blocked_actions"]
    assert "CALL_OZON_API" in blocked_actions
    assert "CALL_IMAGE_GENERATION_PROVIDER" in blocked_actions
    assert "CALL_OCR_PROVIDER" in blocked_actions
    assert "READ_REAL_IMAGE_BYTES" in blocked_actions
    assert "MARK_QUALITY_AS_PASSED_WITHOUT_EVIDENCE" in blocked_actions

    quality_archive = contract["product_38_quality_archive"]
    assert quality_archive["image_api_pipeline_status"] == "SUCCESS"
    assert quality_archive["image_asset_quality_status"] == "FAILED"
    assert quality_archive["failure_scope"] == "ASSET_STRATEGY_NOT_API"

    assert contract["final_decision"]["quality_gate_status"] == "BLOCKED"
    assert contract["final_decision"]["reimport_allowed"] is False

    gates = [
        contract["main_image_quality_gate"],
        contract["detail_image_quality_gate"],
        contract["image_set_quality_gate"],
    ]
    assert all(gate["status"] != "PASSED" for gate in gates)


def make_passing_quality_evidence() -> dict:
    return {
        "main_image_evidence": {
            "output_ratio": "3:4",
            "file_format": "JPEG",
            "product_fidelity_review": "PASSED",
            "hallucination_check": "PASSED",
            "ozon_ui_ratio_warning": False,
            "primary_image_flag": True,
        },
        "detail_image_evidence": [
            {
                "source_role": "usage",
                "chinese_text_detection_result": "NO_CHINESE_TEXT",
                "russian_translation_status": "PASSED",
                "layout_readability_status": "PASSED",
                "unsupported_claims_check": "PASSED",
                "export_format": "JPEG",
            },
            {
                "source_role": "benefit",
                "chinese_text_detection_result": "REMOVED_OR_COVERED",
                "russian_translation_status": "PASSED",
                "layout_readability_status": "PASSED",
                "unsupported_claims_check": "PASSED",
                "export_format": "PNG",
            },
            {
                "source_role": "spec",
                "chinese_text_detection_result": "NO_CHINESE_TEXT",
                "russian_translation_status": "PASSED",
                "layout_readability_status": "PASSED",
                "unsupported_claims_check": "PASSED",
                "export_format": "JPEG",
            },
        ],
        "image_set_evidence": {
            "image_count": 4,
            "primary_image_present": True,
            "final_language_check": "PASSED",
            "style_consistency_check": "PASSED",
            "over_uniformity_check": "PASSED",
            "reimport_readiness_decision": "READY_AFTER_ALL_GATES_PASS",
        },
    }


def test_image_quality_evidence_validation_blocks_when_evidence_missing():
    validation = build_image_quality_evidence_validation(
        make_product_38_context()
    )

    assert validation["version"] == "image_quality_evidence_validation_v1"
    assert validation["status"] == "BLOCKED"
    assert validation["evidence_present"] is False
    assert validation["quality_gate_status"] == "BLOCKED"
    assert (
        validation["reimport_readiness_status"]
        == "BLOCKED_MISSING_EVIDENCE"
    )
    assert validation["ozon_reimport_allowed"] is False
    assert validation["real_image_read_allowed"] is False
    assert validation["provider_calls_allowed"] is False
    assert validation["missing_evidence"]["main_image_evidence_missing"] is True
    assert validation["missing_evidence"]["detail_image_evidence_missing"] is True
    assert validation["missing_evidence"]["image_set_evidence_missing"] is True
    assert (
        "MISSING_MAIN_IMAGE_EVIDENCE"
        in validation["main_image_validation"]["failed_checks"]
    )
    assert (
        "MISSING_DETAIL_IMAGE_EVIDENCE"
        in validation["detail_image_validation"]["failed_checks"]
    )
    assert (
        "MISSING_IMAGE_SET_EVIDENCE"
        in validation["image_set_validation"]["failed_checks"]
    )
    assert "CALL_OZON_API" in validation["blocked_actions"]
    assert "REIMPORT_PRODUCT_IMAGES" in validation["blocked_actions"]
    assert "READ_REAL_IMAGE_BYTES" in validation["blocked_actions"]
    assert (
        "MARK_QUALITY_AS_PASSED_WITHOUT_EVIDENCE"
        in validation["blocked_actions"]
    )
    assert validation["final_decision"]["reimport_allowed"] is False
    assert (
        validation["final_decision"]["reason"]
        == "MISSING_IMAGE_QUALITY_EVIDENCE"
    )


def test_image_quality_evidence_validation_can_pass_quality_but_not_reimport():
    validation = build_image_quality_evidence_validation(
        make_product_38_context(),
        make_passing_quality_evidence(),
    )

    assert validation["evidence_present"] is True
    assert validation["main_image_validation"]["passed"] is True
    assert validation["detail_image_validation"]["passed"] is True
    assert validation["image_set_validation"]["passed"] is True
    assert validation["quality_gate_status"] == "PASSED"
    assert (
        validation["final_decision"]["reason"]
        == "QUALITY_EVIDENCE_PASSED_BUT_REIMPORT_REQUIRES_SEPARATE_AUTHORIZATION"
    )
    assert validation["final_decision"]["reimport_allowed"] is False
    assert validation["ozon_reimport_allowed"] is False
    assert validation["next_machine_action"] == "WAIT_FOR_REIMPORT_AUTHORIZATION"


def test_image_quality_evidence_validation_blocks_failing_fake_evidence():
    evidence = make_passing_quality_evidence()
    evidence["main_image_evidence"]["output_ratio"] = "1:1"
    evidence["detail_image_evidence"] = evidence["detail_image_evidence"][:2]

    validation = build_image_quality_evidence_validation(
        make_product_38_context(),
        evidence,
    )

    assert validation["status"] == "BLOCKED"
    assert validation["quality_gate_status"] == "BLOCKED"
    assert (
        validation["final_decision"]["reason"]
        == "IMAGE_QUALITY_EVIDENCE_FAILED"
    )
    assert validation["final_decision"]["reimport_allowed"] is False


def test_image_strategy_v2_bundle_blocks_without_quality_evidence():
    bundle = build_image_strategy_v2_bundle(make_product_38_context())

    assert bundle["version"] == "image_strategy_v2_bundle_v1"
    assert bundle["status"] == "BLOCKED_WAITING_FOR_QUALITY_EVIDENCE"
    assert bundle["execution_allowed"] is False
    assert bundle["provider_calls_allowed"] is False
    assert bundle["real_image_read_allowed"] is False
    assert bundle["ozon_reimport_allowed"] is False
    assert bundle["strategy_layer"]["strategy_status"] == "INITIAL_MVP"
    assert bundle["strategy_layer"]["full_set_generation_allowed"] is False
    assert (
        bundle["routing_layer"]["main_image_preferred_source"]
        == "AI_REBUILT_FROM_REAL_PRODUCT_REFERENCE"
    )
    assert (
        bundle["routing_layer"]["detail_image_preferred_source"]
        == "LOCALIZED_1688_IMAGE"
    )
    assert bundle["production_layer"]["production_status"] == "PLANNED_ONLY"
    assert (
        bundle["production_layer"]["main_image_task_type"]
        == "MAIN_IMAGE_REBUILD_PLAN"
    )
    assert bundle["production_layer"]["detail_image_tasks_count"] == 3
    assert "CALL_OZON_API" in bundle["production_layer"]["blocked_actions"]
    assert (
        "CALL_IMAGE_GENERATION_PROVIDER"
        in bundle["production_layer"]["blocked_actions"]
    )
    assert "READ_REAL_IMAGE_BYTES" in bundle["production_layer"]["blocked_actions"]
    assert bundle["quality_layer"]["current_quality_status"] == "FAILED"
    assert bundle["quality_layer"]["quality_gate_final_status"] == "BLOCKED"
    assert bundle["evidence_layer"]["evidence_present"] is False
    assert bundle["evidence_layer"]["quality_gate_status"] == "BLOCKED"
    assert bundle["cost_layer"]["detail_image_generation_allowed"] is False
    assert bundle["creative_layer"]["fixed_template"] is False
    assert bundle["archive_layer"]["image_api_pipeline_status"] == "SUCCESS"
    assert bundle["archive_layer"]["image_asset_quality_status"] == "FAILED"
    assert bundle["final_decision"]["reimport_allowed"] is False
    assert (
        bundle["final_decision"]["reason"]
        == "IMAGE_ASSET_FAILED_AND_QUALITY_EVIDENCE_MISSING"
    )


def test_image_strategy_v2_bundle_accepts_fake_evidence_but_blocks_reimport():
    bundle = build_image_strategy_v2_bundle(
        make_product_38_context(),
        evidence=make_passing_quality_evidence(),
    )

    assert bundle["evidence_layer"]["evidence_present"] is True
    assert bundle["evidence_layer"]["quality_gate_status"] == "PASSED"
    assert (
        bundle["final_decision"]["bundle_status"]
        == "QUALITY_EVIDENCE_PASSED_AUTH_REQUIRED"
    )
    assert bundle["final_decision"]["reimport_allowed"] is False
    assert (
        bundle["final_decision"]["reason"]
        == "QUALITY_EVIDENCE_PASSED_BUT_REIMPORT_REQUIRES_SEPARATE_AUTHORIZATION"
    )
    assert bundle["ozon_reimport_allowed"] is False


def test_image_execution_readiness_router_allows_only_contract_routes():
    router = build_image_execution_readiness_router(make_product_38_context())

    assert router["version"] == "image_execution_readiness_router_v1"
    assert router["status"] == "CONTRACT_ONLY_READY"
    assert router["execution_allowed"] is False
    assert router["provider_calls_allowed"] is False
    assert router["real_image_read_allowed"] is False
    assert router["ozon_reimport_allowed"] is False
    assert router["current_state"]["image_api_pipeline_status"] == "SUCCESS"
    assert router["current_state"]["image_asset_quality_status"] == "FAILED"
    assert router["current_state"]["quality_gate_status"] == "BLOCKED"
    assert (
        router["readiness_decision"]["router_status"]
        == "READY_FOR_CONTRACT_PIPELINE_PLANNING"
    )
    assert router["readiness_decision"]["real_execution_status"] == "BLOCKED"
    assert router["readiness_decision"]["human_intervention_required"] is False

    allowed_routes = {
        route["route_name"]: route for route in router["allowed_contract_routes"]
    }
    assert "MAIN_IMAGE_GENERATOR_CONTRACT" in allowed_routes
    assert "LOCALIZED_DETAIL_IMAGE_PIPELINE_CONTRACT" in allowed_routes
    assert all(
        route["execution_allowed"] is False
        for route in router["allowed_contract_routes"]
    )

    blocked_routes = {
        route["route_name"]: route for route in router["blocked_real_routes"]
    }
    assert "REAL_MAIN_IMAGE_GENERATION" in blocked_routes
    assert "REAL_OZON_REIMPORT" in blocked_routes
    assert "main_image_quality_evidence" in router["missing_inputs"]
    assert "reimport_authorization" in router["missing_inputs"]
    assert "main_image_generator_v2_contract" in router["next_contract_tasks"]
    assert (
        "localized_detail_image_pipeline_v2_contract"
        in router["next_contract_tasks"]
    )
    assert "CALL_OZON_API" in router["blocked_actions"]
    assert "RUN_REAL_IMAGE_PIPELINE" in router["blocked_actions"]
    assert (
        "REQUEST_REIMPORT_AUTHORIZATION_BEFORE_QUALITY_EVIDENCE"
        in router["blocked_actions"]
    )
    assert (
        router["final_decision"]["execution_readiness_status"]
        == "CONTRACT_ONLY_READY"
    )
    assert router["final_decision"]["real_execution_allowed"] is False
    assert router["final_decision"]["reimport_allowed"] is False


def test_main_image_generator_v2_contract_is_contract_only():
    contract = build_main_image_generator_v2_contract(make_product_38_context())

    assert contract["version"] == "main_image_generator_v2_contract_v1"
    assert contract["status"] == "CONTRACT_ONLY"
    assert contract["execution_allowed"] is False
    assert contract["provider_calls_allowed"] is False
    assert contract["real_image_read_allowed"] is False
    assert contract["real_image_generation_allowed"] is False
    assert contract["ozon_reimport_allowed"] is False

    scope = contract["contract_scope"]
    assert scope["pipeline_name"] == "main_image_generator_v2"
    assert scope["pipeline_type"] == "MAIN_IMAGE_REBUILD_CONTRACT"
    assert scope["target_slot"] == "main_image"
    assert scope["output_ratio"] == "3:4"
    assert scope["max_variants"] <= 2
    assert scope["max_regeneration_rounds"] == 1
    assert scope["full_set_generation_allowed"] is False
    assert scope["detail_image_generation_allowed"] is False

    generation_policy = contract["generation_policy"]
    assert generation_policy["ai_allowed_by_strategy"] is True
    assert generation_policy["provider_call_allowed_now"] is False
    assert generation_policy["product_fidelity_required"] is True
    assert generation_policy["ai_hallucination_allowed"] is False
    assert generation_policy["fake_accessories_allowed"] is False
    assert generation_policy["fake_features_allowed"] is False
    assert generation_policy["color_drift_allowed"] is False
    assert generation_policy["text_overlay_allowed"] is True
    assert generation_policy["max_text_density"] == "LOW"
    assert generation_policy["commercial_style_required"] is True
    assert generation_policy["low_quality_poster_allowed"] is False

    style_policy = contract["style_policy"]
    assert style_policy["category_token"] == "pet_feeding"
    assert style_policy["visual_family"] == "pet_clean_blue"
    assert style_policy["fixed_template"] is False
    assert "pet_clean_blue" in style_policy["allowed_visual_families"]
    assert style_policy["style_variation_mode"] == "CONTROLLED_VARIATION"
    assert style_policy["variation_seed_source"] == "offer_id"

    planned_steps = contract["planned_steps"]
    assert "RUN_MAIN_IMAGE_QUALITY_GATE" in planned_steps
    assert "EMIT_MAIN_IMAGE_QUALITY_EVIDENCE" in planned_steps
    assert any(
        "FUTURE_AUTH_ONLY" in step for step in planned_steps
    )

    evidence_schema = contract["evidence_output_schema"]
    assert "product_fidelity_review" in evidence_schema
    assert "hallucination_check" in evidence_schema
    assert "output_ratio" in evidence_schema
    assert "primary_image_flag" in evidence_schema
    assert "commercial_style_review" in evidence_schema
    assert "text_density_review" in evidence_schema

    blocked_actions = contract["blocked_actions"]
    assert "CALL_IMAGE_GENERATION_PROVIDER" in blocked_actions
    assert "READ_REAL_IMAGE_BYTES" in blocked_actions
    assert "EXPORT_REAL_IMAGE_FILE" in blocked_actions
    assert "GENERATE_UNBOUNDED_VARIANTS" in blocked_actions
    assert "GENERATE_FULL_IMAGE_SET" in blocked_actions
    assert "ALLOW_PRODUCT_HALLUCINATION" in blocked_actions
    assert "CALL_OZON_API" in blocked_actions
    assert "REIMPORT_PRODUCT_IMAGES" in blocked_actions

    final_decision = contract["final_decision"]
    assert final_decision["contract_status"] == "READY_TO_USE_AS_FUTURE_PIPELINE_SPEC"
    assert final_decision["real_execution_allowed"] is False
    assert final_decision["provider_call_allowed"] is False
    assert final_decision["reimport_allowed"] is False
    assert final_decision["reason"] == "CONTRACT_ONLY_MAIN_IMAGE_PIPELINE_DEFINED"


def test_localized_detail_image_pipeline_v2_contract_is_contract_only():
    contract = build_localized_detail_image_pipeline_v2_contract(
        make_product_38_context()
    )

    assert contract["version"] == "localized_detail_image_pipeline_v2_contract_v1"
    assert contract["status"] == "CONTRACT_ONLY"
    assert contract["execution_allowed"] is False
    assert contract["provider_calls_allowed"] is False
    assert contract["ocr_provider_allowed"] is False
    assert contract["translation_provider_allowed"] is False
    assert contract["vision_provider_allowed"] is False
    assert contract["real_image_read_allowed"] is False
    assert contract["ozon_reimport_allowed"] is False

    scope = contract["contract_scope"]
    assert scope["pipeline_name"] == "localized_detail_image_pipeline_v2"
    assert scope["pipeline_type"] == "LOCALIZED_1688_DETAIL_IMAGE_CONTRACT"
    assert scope["minimum_detail_images"] >= 3
    assert scope["preferred_output_ratio"] == "3:4"
    assert scope["detail_ai_generation_allowed"] is False

    input_requirements = contract["input_requirements"]
    assert input_requirements["requires_1688_source_images"] is True
    assert input_requirements["requires_source_role_classification"] is True
    assert input_requirements["requires_text_detection"] is True
    assert input_requirements["requires_chinese_to_russian_translation"] is True
    assert input_requirements["requires_text_removal_or_covering"] is True
    assert input_requirements["requires_russian_relayout"] is True
    assert input_requirements["real_image_read_allowed_now"] is False

    localization_policy = contract["localization_policy"]
    assert localization_policy["source_fact_preservation_required"] is True
    assert localization_policy["chinese_text_allowed_in_final"] is False
    assert localization_policy["russian_text_required"] is True
    assert localization_policy["machine_translation_must_be_reviewable"] is True
    assert localization_policy["layout_readability_required"] is True
    assert localization_policy["unsupported_claims_allowed"] is False
    assert localization_policy["text_must_not_overlap_product"] is True
    assert localization_policy["detail_ai_generation_allowed"] is False
    assert localization_policy["full_redesign_allowed"] is False

    planned_steps = contract["planned_steps"]
    assert "CLASSIFY_1688_SOURCE_IMAGE_ROLE" in planned_steps
    assert any(
        "TRANSLATE_CHINESE_TO_RUSSIAN" in step for step in planned_steps
    )
    assert "RUN_DETAIL_IMAGE_QUALITY_GATE" in planned_steps
    assert "EMIT_DETAIL_IMAGE_QUALITY_EVIDENCE" in planned_steps

    detail_roles = contract["detail_image_roles"]
    assert "detail_image_1" in detail_roles
    assert "detail_image_2" in detail_roles
    assert "detail_image_3" in detail_roles

    evidence_schema = contract["evidence_output_schema"]
    assert "source_role" in evidence_schema
    assert "chinese_text_detection_result" in evidence_schema
    assert "russian_translation_status" in evidence_schema
    assert "layout_readability_status" in evidence_schema
    assert "unsupported_claims_check" in evidence_schema
    assert "export_format" in evidence_schema
    assert "text_overlap_check" in evidence_schema
    assert "source_fact_preservation_check" in evidence_schema

    blocked_actions = contract["blocked_actions"]
    assert "CALL_OCR_PROVIDER" in blocked_actions
    assert "CALL_TRANSLATION_PROVIDER" in blocked_actions
    assert "CALL_VISION_PROVIDER" in blocked_actions
    assert "READ_REAL_IMAGE_BYTES" in blocked_actions
    assert "ERASE_REAL_IMAGE_TEXT" in blocked_actions
    assert "EXPORT_REAL_IMAGE_FILE" in blocked_actions
    assert "GENERATE_DETAIL_IMAGES_WITH_AI" in blocked_actions
    assert "FULL_DETAIL_SET_REDESIGN" in blocked_actions
    assert "CALL_OZON_API" in blocked_actions
    assert "REIMPORT_PRODUCT_IMAGES" in blocked_actions

    final_decision = contract["final_decision"]
    assert final_decision["contract_status"] == "READY_TO_USE_AS_FUTURE_PIPELINE_SPEC"
    assert final_decision["real_execution_allowed"] is False
    assert final_decision["ocr_allowed"] is False
    assert final_decision["translation_allowed"] is False
    assert final_decision["export_allowed"] is False
    assert final_decision["reimport_allowed"] is False
    assert final_decision["reason"] == "CONTRACT_ONLY_LOCALIZED_DETAIL_PIPELINE_DEFINED"


def test_image_pipeline_contracts_v2_bundle_aggregates_both_contracts():
    bundle = build_image_pipeline_contracts_v2_bundle(make_product_38_context())

    assert bundle["version"] == "image_pipeline_contracts_v2_bundle_v1"
    assert bundle["status"] == "CONTRACTS_DEFINED"
    assert bundle["execution_allowed"] is False
    assert bundle["provider_calls_allowed"] is False
    assert bundle["real_image_read_allowed"] is False
    assert bundle["export_allowed"] is False
    assert bundle["ozon_reimport_allowed"] is False

    main_contract = bundle["main_image_generator_v2_contract"]
    assert main_contract["version"] == "main_image_generator_v2_contract_v1"
    assert main_contract["status"] == "CONTRACT_ONLY"
    assert main_contract["execution_allowed"] is False

    detail_contract = bundle["localized_detail_image_pipeline_v2_contract"]
    assert detail_contract["version"] == "localized_detail_image_pipeline_v2_contract_v1"
    assert detail_contract["status"] == "CONTRACT_ONLY"
    assert detail_contract["execution_allowed"] is False

    router_snapshot = bundle["readiness_router_snapshot"]
    assert router_snapshot["version"] == "image_execution_readiness_router_v1"
    assert router_snapshot["status"] == "CONTRACT_ONLY_READY"
    assert router_snapshot["execution_allowed"] is False

    blocked_union = bundle["blocked_actions_union"]
    assert "CALL_IMAGE_GENERATION_PROVIDER" in blocked_union
    assert "CALL_OCR_PROVIDER" in blocked_union
    assert "CALL_TRANSLATION_PROVIDER" in blocked_union
    assert "READ_REAL_IMAGE_BYTES" in blocked_union
    assert "CALL_OZON_API" in blocked_union
    assert "REIMPORT_PRODUCT_IMAGES" in blocked_union

    final_decision = bundle["final_decision"]
    assert final_decision["contracts_status"] == "READY_FOR_ADAPTER_CONTRACT_PLANNING"
    assert final_decision["real_execution_allowed"] is False
    assert final_decision["reimport_allowed"] is False
    assert (
        final_decision["reason"]
        == "MAIN_AND_DETAIL_IMAGE_PIPELINE_CONTRACTS_DEFINED_ONLY"
    )


def test_main_image_contract_uses_router_if_provided():
    router = build_image_execution_readiness_router(make_product_38_context())
    contract = build_main_image_generator_v2_contract(
        make_product_38_context(),
        readiness_router=router,
    )

    assert contract["version"] == "main_image_generator_v2_contract_v1"
    assert contract["execution_allowed"] is False


def test_detail_image_contract_uses_router_if_provided():
    router = build_image_execution_readiness_router(make_product_38_context())
    contract = build_localized_detail_image_pipeline_v2_contract(
        make_product_38_context(),
        readiness_router=router,
    )

    assert contract["version"] == "localized_detail_image_pipeline_v2_contract_v1"
    assert contract["execution_allowed"] is False


def test_bundle_uses_router_if_provided():
    router = build_image_execution_readiness_router(make_product_38_context())
    bundle = build_image_pipeline_contracts_v2_bundle(
        make_product_38_context(),
        readiness_router=router,
    )

    assert bundle["version"] == "image_pipeline_contracts_v2_bundle_v1"
    assert bundle["readiness_router_snapshot"]["version"] == router["version"]


def test_image_adapter_contracts_v1_is_contract_only():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())

    assert contracts["version"] == "image_adapter_contracts_v1"
    assert contracts["status"] == "ADAPTER_CONTRACTS_DEFINED"
    assert contracts["execution_allowed"] is False
    assert contracts["provider_calls_allowed"] is False
    assert contracts["real_image_read_allowed"] is False
    assert contracts["export_allowed"] is False
    assert contracts["ozon_reimport_allowed"] is False

    adapter_scope = contracts["adapter_scope"]
    assert adapter_scope["contract_layer"] == "IMAGE_ADAPTER_CONTRACTS"
    assert adapter_scope["depends_on"] == "image_pipeline_contracts_v2_bundle_v1"
    assert "main_image_generator_v2" in adapter_scope["target_pipelines"]
    assert "localized_detail_image_pipeline_v2" in adapter_scope["target_pipelines"]
    assert adapter_scope["real_execution_allowed"] is False
    assert adapter_scope["provider_calls_allowed"] is False


def test_ocr_text_detection_adapter_contract_blocks_provider_call():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())
    ocr_contract = contracts["ocr_text_detection_adapter_contract"]

    assert ocr_contract["adapter_name"] == "ocr_text_detection_adapter"
    assert ocr_contract["adapter_type"] == "OCR_TEXT_DETECTION"
    assert ocr_contract["status"] == "CONTRACT_ONLY"
    assert ocr_contract["provider_call_allowed"] is False
    assert ocr_contract["real_image_read_allowed"] is False
    assert ocr_contract["execution_allowed"] is False
    assert "image_reference" in ocr_contract["input_schema"]
    assert "detected_text_blocks" in ocr_contract["output_schema"]
    assert "CALL_OCR_PROVIDER" in ocr_contract["blocked_actions"]
    assert "READ_REAL_IMAGE_BYTES" in ocr_contract["blocked_actions"]


def test_translation_adapter_contract_blocks_provider_call():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())
    translation_contract = contracts["translation_adapter_contract"]

    assert translation_contract["adapter_name"] == "chinese_to_russian_translation_adapter"
    assert translation_contract["adapter_type"] == "TEXT_TRANSLATION"
    assert translation_contract["status"] == "CONTRACT_ONLY"
    assert translation_contract["provider_call_allowed"] is False
    assert translation_contract["execution_allowed"] is False
    assert translation_contract["source_language"] == "zh"
    assert translation_contract["target_language"] == "ru"
    assert "CALL_TRANSLATION_PROVIDER" in translation_contract["blocked_actions"]
    assert "PRESERVE_PRODUCT_FACTS" in translation_contract["required_safety_guards"]


def test_text_removal_inpainting_adapter_contract_blocks_inpaint():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())
    inpaint_contract = contracts["text_removal_inpainting_adapter_contract"]

    assert inpaint_contract["adapter_name"] == "text_removal_inpainting_adapter"
    assert inpaint_contract["adapter_type"] == "TEXT_REMOVAL_OR_INPAINTING"
    assert inpaint_contract["status"] == "CONTRACT_ONLY"
    assert inpaint_contract["provider_call_allowed"] is False
    assert inpaint_contract["real_image_read_allowed"] is False
    assert inpaint_contract["execution_allowed"] is False
    assert "CALL_VISION_PROVIDER" in inpaint_contract["blocked_actions"]
    assert "READ_REAL_IMAGE_BYTES" in inpaint_contract["blocked_actions"]
    assert "ERASE_REAL_IMAGE_TEXT" in inpaint_contract["blocked_actions"]


def test_russian_relayout_render_adapter_contract_blocks_export():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())
    render_contract = contracts["russian_relayout_render_adapter_contract"]

    assert render_contract["adapter_name"] == "russian_relayout_render_adapter"
    assert render_contract["adapter_type"] == "TEXT_RELAYOUT_AND_RENDER"
    assert render_contract["status"] == "CONTRACT_ONLY"
    assert render_contract["execution_allowed"] is False
    assert render_contract["real_image_read_allowed"] is False
    assert render_contract["export_allowed"] is False
    assert "EXPORT_REAL_IMAGE_FILE" in render_contract["blocked_actions"]
    assert "NO_EXPORT_WITHOUT_AUTHORIZATION" in render_contract["required_safety_guards"]


def test_export_file_validation_adapter_contract_blocks_export():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())
    export_contract = contracts["export_file_validation_adapter_contract"]

    assert export_contract["adapter_name"] == "export_file_validation_adapter"
    assert export_contract["adapter_type"] == "EXPORT_AND_FILE_VALIDATION"
    assert export_contract["status"] == "CONTRACT_ONLY"
    assert export_contract["execution_allowed"] is False
    assert export_contract["real_file_read_allowed"] is False
    assert export_contract["export_allowed"] is False
    assert "EXPORT_REAL_IMAGE_FILE" in export_contract["blocked_actions"]
    assert "MARK_READY_FOR_OZON_WITHOUT_VALIDATION" in export_contract["blocked_actions"]
    assert "JPEG_OR_PNG_REQUIRED" in export_contract["required_safety_guards"]


def test_main_image_generation_provider_adapter_contract_limits_generation():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())
    generation_contract = contracts["main_image_generation_provider_adapter_contract"]

    assert generation_contract["adapter_name"] == "main_image_generation_provider_adapter"
    assert generation_contract["adapter_type"] == "IMAGE_GENERATION_PROVIDER"
    assert generation_contract["status"] == "CONTRACT_ONLY"
    assert generation_contract["provider_call_allowed"] is False
    assert generation_contract["execution_allowed"] is False
    assert generation_contract["paid_generation_allowed_by_strategy"] is True
    assert generation_contract["full_set_generation_allowed"] is False
    assert generation_contract["max_variants"] <= 2
    assert generation_contract["max_regeneration_rounds"] == 1
    assert "CALL_IMAGE_GENERATION_PROVIDER" in generation_contract["blocked_actions"]
    assert "GENERATE_FULL_IMAGE_SET" in generation_contract["blocked_actions"]
    assert "GENERATE_UNBOUNDED_VARIANTS" in generation_contract["blocked_actions"]
    assert "PRESERVE_PRODUCT_FIDELITY" in generation_contract["required_safety_guards"]


def test_adapter_route_map_defines_pipeline_adapter_mapping():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())
    route_map = contracts["adapter_route_map"]

    assert "main_image_generator_v2" in route_map
    assert "localized_detail_image_pipeline_v2" in route_map
    assert "main_image_generation_provider_adapter" in route_map["main_image_generator_v2"]
    assert "export_file_validation_adapter" in route_map["main_image_generator_v2"]
    assert "ocr_text_detection_adapter" in route_map["localized_detail_image_pipeline_v2"]
    assert "chinese_to_russian_translation_adapter" in route_map["localized_detail_image_pipeline_v2"]
    assert "text_removal_inpainting_adapter" in route_map["localized_detail_image_pipeline_v2"]
    assert "russian_relayout_render_adapter" in route_map["localized_detail_image_pipeline_v2"]
    assert "export_file_validation_adapter" in route_map["localized_detail_image_pipeline_v2"]


def test_adapter_contracts_blocked_actions_union():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())
    blocked_union = contracts["blocked_actions_union"]

    assert "CALL_OCR_PROVIDER" in blocked_union
    assert "CALL_TRANSLATION_PROVIDER" in blocked_union
    assert "CALL_IMAGE_GENERATION_PROVIDER" in blocked_union
    assert "READ_REAL_IMAGE_BYTES" in blocked_union
    assert "EXPORT_REAL_IMAGE_FILE" in blocked_union
    assert "ERASE_REAL_IMAGE_TEXT" in blocked_union
    assert "GENERATE_FULL_IMAGE_SET" in blocked_union
    assert "CALL_OZON_API" in blocked_union
    assert "REIMPORT_PRODUCT_IMAGES" in blocked_union


def test_adapter_contracts_final_decision_blocks_execution():
    contracts = build_image_adapter_contracts_v1(make_product_38_context())
    final_decision = contracts["final_decision"]

    assert final_decision["adapter_contracts_status"] == "READY_FOR_FUTURE_AUTHORIZATION_PLANNING"
    assert final_decision["real_execution_allowed"] is False
    assert final_decision["provider_calls_allowed"] is False
    assert final_decision["real_image_read_allowed"] is False
    assert final_decision["export_allowed"] is False
    assert final_decision["reimport_allowed"] is False
    assert final_decision["reason"] == "ADAPTER_CONTRACTS_DEFINED_ONLY"


def test_adapter_contracts_uses_pipeline_bundle_if_provided():
    pipeline_bundle = build_image_pipeline_contracts_v2_bundle(make_product_38_context())
    contracts = build_image_adapter_contracts_v1(
        make_product_38_context(),
        pipeline_contracts_bundle=pipeline_bundle,
    )

    assert contracts["version"] == "image_adapter_contracts_v1"
    assert contracts["adapter_scope"]["depends_on"] == "image_pipeline_contracts_v2_bundle_v1"
    assert contracts["execution_allowed"] is False


def test_image_adapter_dry_run_simulation_v1_is_simulation_only():
    simulation = build_image_adapter_dry_run_simulation_v1(make_product_38_context())

    assert simulation["version"] == "image_adapter_dry_run_simulation_v1"
    assert simulation["status"] == "SIMULATION_ONLY"
    assert simulation["execution_allowed"] is False
    assert simulation["provider_calls_allowed"] is False
    assert simulation["real_image_read_allowed"] is False
    assert simulation["export_allowed"] is False
    assert simulation["ozon_reimport_allowed"] is False
    assert simulation["simulation_evidence_is_real"] is False
    assert simulation["simulation_can_satisfy_quality_gate"] is False


def test_dry_run_simulation_scope_is_pure_simulation():
    simulation = build_image_adapter_dry_run_simulation_v1(make_product_38_context())
    scope = simulation["simulation_scope"]

    assert scope["simulation_layer"] == "IMAGE_ADAPTER_DRY_RUN"
    assert scope["depends_on"] == "image_adapter_contracts_v1"
    assert "main_image_generator_v2" in scope["target_pipelines"]
    assert "localized_detail_image_pipeline_v2" in scope["target_pipelines"]
    assert scope["uses_real_images"] is False
    assert scope["uses_providers"] is False
    assert scope["writes_files"] is False
    assert scope["calls_ozon"] is False


def test_dry_run_main_image_pipeline_simulation_status():
    simulation = build_image_adapter_dry_run_simulation_v1(make_product_38_context())
    main_pipeline = simulation["simulated_main_image_pipeline"]

    assert main_pipeline["pipeline_name"] == "main_image_generator_v2"
    assert main_pipeline["simulation_status"] == "PASSED_STRUCTURE_ONLY"
    assert main_pipeline["real_execution_allowed"] is False
    assert main_pipeline["provider_call_allowed"] is False
    assert "MAIN_IMAGE_PROVIDER_CALL_SKIPPED" in main_pipeline["simulated_steps"]
    assert "EXPORT_SKIPPED" in main_pipeline["simulated_steps"]

    adapter_trace = main_pipeline["adapter_trace"]
    assert adapter_trace["main_image_generation_provider_adapter"]["provider_call_allowed"] is False
    assert adapter_trace["export_file_validation_adapter"]["export_allowed"] is False

    evidence_draft = main_pipeline["simulated_evidence_draft"]
    assert evidence_draft["evidence_type"] == "SIMULATED_NOT_REAL"
    assert evidence_draft["output_ratio"] == "3:4"
    assert evidence_draft["can_be_used_for_real_reimport"] is False
    assert evidence_draft["product_fidelity_review"] == "SIMULATED_PENDING_REAL_REVIEW"
    assert evidence_draft["hallucination_check"] == "SIMULATED_PENDING_REAL_REVIEW"


def test_dry_run_detail_image_pipeline_simulation_status():
    simulation = build_image_adapter_dry_run_simulation_v1(make_product_38_context())
    detail_pipeline = simulation["simulated_detail_image_pipeline"]

    assert detail_pipeline["pipeline_name"] == "localized_detail_image_pipeline_v2"
    assert detail_pipeline["simulation_status"] == "PASSED_STRUCTURE_ONLY"
    assert detail_pipeline["real_execution_allowed"] is False
    assert detail_pipeline["provider_call_allowed"] is False
    assert detail_pipeline["simulated_detail_count"] == 3

    assert "OCR_PROVIDER_CALL_SKIPPED" in detail_pipeline["simulated_steps"]
    assert "TRANSLATION_PROVIDER_CALL_SKIPPED" in detail_pipeline["simulated_steps"]
    assert "INPAINTING_PROVIDER_CALL_SKIPPED" in detail_pipeline["simulated_steps"]
    assert "EXPORT_SKIPPED" in detail_pipeline["simulated_steps"]

    adapter_trace = detail_pipeline["adapter_trace"]
    assert adapter_trace["ocr_text_detection_adapter"]["provider_call_allowed"] is False
    assert adapter_trace["chinese_to_russian_translation_adapter"]["provider_call_allowed"] is False
    assert adapter_trace["text_removal_inpainting_adapter"]["real_image_read_allowed"] is False
    assert adapter_trace["russian_relayout_render_adapter"]["export_allowed"] is False
    assert adapter_trace["export_file_validation_adapter"]["export_allowed"] is False

    evidence_drafts = detail_pipeline["simulated_evidence_drafts"]
    assert len(evidence_drafts) == 3
    for draft in evidence_drafts:
        assert draft["evidence_type"] == "SIMULATED_NOT_REAL"
        assert draft["can_be_used_for_real_reimport"] is False
        assert draft["chinese_text_detection_result"] == "SIMULATED_PENDING_REAL_OCR"
        assert draft["russian_translation_status"] == "SIMULATED_PENDING_REAL_TRANSLATION"


def test_dry_run_image_set_evidence_draft_not_ready():
    simulation = build_image_adapter_dry_run_simulation_v1(make_product_38_context())
    image_set_draft = simulation["simulated_image_set_evidence_draft"]

    assert image_set_draft["evidence_type"] == "SIMULATED_NOT_REAL"
    assert image_set_draft["image_count"] == 4
    assert image_set_draft["primary_image_present"] == "SIMULATED_TRUE"
    assert image_set_draft["reimport_readiness_decision"] == "NOT_READY_SIMULATION_ONLY"
    assert image_set_draft["can_be_used_for_real_reimport"] is False


def test_dry_run_validation_policy_blocks_simulated_evidence():
    simulation = build_image_adapter_dry_run_simulation_v1(make_product_38_context())
    validation_policy = simulation["validation_policy"]

    assert validation_policy["simulated_evidence_must_not_pass_real_quality_gate"] is True
    assert validation_policy["real_quality_evidence_required"] is True
    assert validation_policy["reimport_requires_real_evidence_and_user_authorization"] is True
    assert validation_policy["simulation_only_allowed"] is True


def test_dry_run_blocked_actions_prevent_misuse():
    simulation = build_image_adapter_dry_run_simulation_v1(make_product_38_context())
    blocked_actions = simulation["blocked_actions"]

    assert "USE_SIMULATED_EVIDENCE_FOR_REIMPORT" in blocked_actions
    assert "MARK_REAL_QUALITY_PASSED_FROM_SIMULATION" in blocked_actions
    assert "CALL_OCR_PROVIDER" in blocked_actions
    assert "CALL_TRANSLATION_PROVIDER" in blocked_actions
    assert "CALL_IMAGE_GENERATION_PROVIDER" in blocked_actions
    assert "READ_REAL_IMAGE_BYTES" in blocked_actions
    assert "EXPORT_REAL_IMAGE_FILE" in blocked_actions
    assert "CALL_OZON_API" in blocked_actions
    assert "REIMPORT_PRODUCT_IMAGES" in blocked_actions


def test_dry_run_final_decision_blocks_real_execution():
    simulation = build_image_adapter_dry_run_simulation_v1(make_product_38_context())
    final_decision = simulation["final_decision"]

    assert final_decision["simulation_status"] == "PASSED_STRUCTURE_ONLY"
    assert final_decision["real_execution_allowed"] is False
    assert final_decision["provider_calls_allowed"] is False
    assert final_decision["real_image_read_allowed"] is False
    assert final_decision["export_allowed"] is False
    assert final_decision["reimport_allowed"] is False
    assert final_decision["quality_gate_status"] == "SIMULATION_ONLY_NOT_REAL_PASS"
    assert (
        final_decision["reason"]
        == "ADAPTER_CHAIN_STRUCTURE_VALIDATED_WITH_SIMULATED_EVIDENCE_ONLY"
    )


def test_dry_run_simulation_uses_adapter_contracts_if_provided():
    adapter_contracts = build_image_adapter_contracts_v1(make_product_38_context())
    simulation = build_image_adapter_dry_run_simulation_v1(
        make_product_38_context(),
        adapter_contracts=adapter_contracts,
    )

    assert simulation["version"] == "image_adapter_dry_run_simulation_v1"
    assert simulation["simulation_scope"]["depends_on"] == "image_adapter_contracts_v1"
    assert simulation["execution_allowed"] is False
    assert simulation["simulation_evidence_is_real"] is False


def test_authorization_gate_default_blocks_all_real_execution():
    gate = build_image_real_execution_authorization_gate_v1(make_product_38_context())

    assert gate["version"] == "image_real_execution_authorization_gate_v1"
    assert gate["status"] == "AUTHORIZATION_REQUIRED"
    assert gate["execution_allowed"] is False
    assert gate["provider_calls_allowed"] is False
    assert gate["real_image_read_allowed"] is False
    assert gate["export_allowed"] is False
    assert gate["ozon_reimport_allowed"] is False

    gate_scope = gate["gate_scope"]
    assert gate_scope["depends_on"] == "image_adapter_dry_run_simulation_v1"
    assert gate_scope["simulation_evidence_is_real"] is False
    assert gate_scope["real_execution_requires_explicit_authorization"] is True
    assert gate_scope["reimport_requires_separate_authorization"] is True

    auth_matrix = gate["authorization_matrix"]
    assert auth_matrix["real_image_read"]["status"] == "BLOCKED"
    assert auth_matrix["real_image_read"]["granted"] is False
    assert auth_matrix["ocr_text_detection"]["status"] == "BLOCKED"
    assert auth_matrix["translation_provider"]["status"] == "BLOCKED"
    assert auth_matrix["main_image_generation_provider"]["status"] == "BLOCKED"
    assert auth_matrix["ozon_image_reimport"]["status"] == "BLOCKED"

    auth_policy = gate["authorization_policy"]
    assert auth_policy["separate_authorization_required_per_action"] is True
    assert auth_policy["blanket_authorization_allowed"] is False
    assert auth_policy["quality_evidence_required_before_reimport"] is True
    assert auth_policy["stock_price_attributes_must_not_be_touched"] is True

    readiness = gate["readiness_result"]
    assert readiness["real_image_pipeline_readiness"] == "BLOCKED"
    assert readiness["main_image_generation_readiness"] == "BLOCKED"
    assert readiness["detail_localization_readiness"] == "BLOCKED"
    assert readiness["ozon_reimport_readiness"] == "BLOCKED"

    blocked = gate["blocked_actions"]
    assert "GRANT_BLANKET_IMAGE_AUTHORIZATION" in blocked
    assert "TOUCH_PRICE_STOCK_ATTRIBUTES" in blocked
    assert "USE_SIMULATED_EVIDENCE_FOR_REIMPORT" in blocked

    final = gate["final_decision"]
    assert final["authorization_gate_status"] == "BLOCKED"
    assert final["real_execution_allowed"] is False
    assert final["reimport_allowed"] is False
    assert final["reason"] == "NO_REAL_EXECUTION_AUTHORIZATION_GRANTED"


def test_authorization_gate_partial_authorization_real_image_read_only():
    gate = build_image_real_execution_authorization_gate_v1(
        make_product_38_context(),
        authorization_decisions={"authorized_actions": ["real_image_read"]},
    )

    assert gate["status"] == "PARTIALLY_AUTHORIZED"
    assert gate["execution_allowed"] is False
    assert gate["real_image_read_allowed"] is True
    assert gate["provider_calls_allowed"] is False
    assert gate["export_allowed"] is False
    assert gate["ozon_reimport_allowed"] is False

    auth_matrix = gate["authorization_matrix"]
    assert auth_matrix["real_image_read"]["status"] == "AUTHORIZED"
    assert auth_matrix["real_image_read"]["granted"] is True
    assert auth_matrix["ocr_text_detection"]["status"] == "BLOCKED"
    assert auth_matrix["translation_provider"]["status"] == "BLOCKED"
    assert auth_matrix["main_image_generation_provider"]["status"] == "BLOCKED"
    assert auth_matrix["ozon_image_reimport"]["status"] == "BLOCKED"

    readiness = gate["readiness_result"]
    assert readiness["real_image_pipeline_readiness"] == "READY"
    assert readiness["main_image_generation_readiness"] == "BLOCKED"
    assert readiness["detail_localization_readiness"] == "BLOCKED"
    assert readiness["ozon_reimport_readiness"] == "BLOCKED"

    final = gate["final_decision"]
    assert final["authorization_gate_status"] == "PARTIALLY_AUTHORIZED"
    assert final["real_image_read_allowed"] is True
    assert final["reimport_allowed"] is False


def test_authorization_gate_reimport_always_blocked_without_real_evidence():
    gate = build_image_real_execution_authorization_gate_v1(
        make_product_38_context(),
        authorization_decisions={
            "authorized_actions": [
                "real_image_read",
                "ocr_text_detection",
                "translation_provider",
                "export_real_files",
                "ozon_image_reimport",
            ]
        },
    )

    assert gate["ozon_reimport_allowed"] is False
    assert gate["authorization_matrix"]["ozon_image_reimport"]["status"] == "BLOCKED"
    assert gate["final_decision"]["reimport_allowed"] is False


def test_authorization_gate_uses_dry_run_simulation_if_provided():
    simulation = build_image_adapter_dry_run_simulation_v1(make_product_38_context())
    gate = build_image_real_execution_authorization_gate_v1(
        make_product_38_context(),
        dry_run_simulation=simulation,
    )

    assert gate["version"] == "image_real_execution_authorization_gate_v1"
    assert gate["gate_scope"]["depends_on"] == "image_adapter_dry_run_simulation_v1"
    assert gate["execution_allowed"] is False


def test_authorization_gate_token_requirements_defined():
    gate = build_image_real_execution_authorization_gate_v1(make_product_38_context())
    tokens = gate["authorization_token_requirements"]

    assert tokens["real_image_read_token"] == "AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ"
    assert tokens["ocr_token"] == "AUTHORIZE_PRODUCT_38_OCR_TEXT_DETECTION"
    assert tokens["translation_token"] == "AUTHORIZE_PRODUCT_38_TRANSLATION_PROVIDER"
    assert tokens["ozon_reimport_token"] == "AUTHORIZE_PRODUCT_38_OZON_IMAGE_REIMPORT"


def test_authorization_request_package_default_blocks_all():
    package = build_image_real_execution_authorization_request_package_v1(
        make_product_38_context()
    )

    assert package["version"] == "image_real_execution_authorization_request_package_v1"
    assert package["status"] == "REQUEST_PACKAGE_ONLY"
    assert package["execution_allowed"] is False
    assert package["provider_calls_allowed"] is False
    assert package["real_image_read_allowed"] is False
    assert package["export_allowed"] is False
    assert package["ozon_reimport_allowed"] is False
    assert package["authorization_granted"] is False


def test_request_package_scope_does_not_grant_authorization():
    package = build_image_real_execution_authorization_request_package_v1(
        make_product_38_context()
    )
    scope = package["request_scope"]

    assert scope["depends_on"] == "image_real_execution_authorization_gate_v1"
    assert scope["request_package_does_not_grant_authorization"] is True
    assert scope["blanket_authorization_allowed"] is False
    assert scope["separate_authorization_required_per_action"] is True


def test_request_package_recommended_sequence_stages():
    package = build_image_real_execution_authorization_request_package_v1(
        make_product_38_context()
    )
    sequence = package["recommended_authorization_sequence"]

    stage1 = sequence["stage_1_real_image_read"]
    assert stage1["stage_status"] == "RECOMMENDED_FIRST_REQUEST"
    assert "real_image_read" in stage1["requested_actions"]
    assert stage1["grants_reimport"] is False

    stage2 = sequence["stage_2_detail_localization_processing"]
    assert stage2["grants_reimport"] is False
    assert "ocr_text_detection" in stage2["requested_actions"]

    stage3 = sequence["stage_3_main_image_generation"]
    assert stage3["full_set_generation_allowed"] is False
    assert stage3["max_variants"] <= 2
    assert stage3["grants_reimport"] is False

    stage4 = sequence["stage_4_mark_real_quality_evidence"]
    assert stage4["grants_reimport"] is False

    stage5 = sequence["stage_5_ozon_image_reimport"]
    assert stage5["requires_passed_real_quality_evidence"] is True
    assert stage5["grants_price_stock_attribute_changes"] is False


def test_request_package_next_recommended_request():
    package = build_image_real_execution_authorization_request_package_v1(
        make_product_38_context()
    )
    next_req = package["next_recommended_request"]

    assert next_req["recommended_action"] == "REQUEST_REAL_IMAGE_READ_ONLY"
    assert next_req["recommended_token"] == "AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ"
    assert next_req["do_not_request_provider_or_reimport_yet"] is True


def test_request_package_token_catalog():
    package = build_image_real_execution_authorization_request_package_v1(
        make_product_38_context()
    )
    catalog = package["token_catalog"]

    assert "AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ" in catalog
    assert "AUTHORIZE_PRODUCT_38_OCR_TEXT_DETECTION" in catalog
    assert "AUTHORIZE_PRODUCT_38_TRANSLATION_PROVIDER" in catalog
    assert "AUTHORIZE_PRODUCT_38_OZON_IMAGE_REIMPORT" in catalog

    real_read = catalog["AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ"]
    assert real_read["action"] == "real_image_read"
    assert real_read["grants_reimport"] is False

    reimport = catalog["AUTHORIZE_PRODUCT_38_OZON_IMAGE_REIMPORT"]
    assert reimport["grants_reimport"] is True


def test_request_package_approval_input_schema():
    package = build_image_real_execution_authorization_request_package_v1(
        make_product_38_context()
    )
    schema = package["approval_input_schema"]

    assert "product_id" in schema["required_fields"]
    assert "approved_actions" in schema["required_fields"]
    assert "approval_tokens" in schema["required_fields"]
    assert "explicit_user_confirmation" in schema["required_fields"]

    example = schema["example_minimal_stage_1_approval"]
    assert example["product_id"] == 38
    assert "real_image_read" in example["approved_actions"]


def test_request_package_blocked_actions():
    package = build_image_real_execution_authorization_request_package_v1(
        make_product_38_context()
    )
    blocked = package["blocked_actions"]

    assert "GRANT_AUTHORIZATION_FROM_REQUEST_PACKAGE" in blocked
    assert "GRANT_BLANKET_IMAGE_AUTHORIZATION" in blocked
    assert "REQUEST_REIMPORT_BEFORE_REAL_QUALITY_EVIDENCE" in blocked
    assert "CALL_OZON_API" in blocked
    assert "REIMPORT_PRODUCT_IMAGES" in blocked


def test_request_package_final_decision():
    package = build_image_real_execution_authorization_request_package_v1(
        make_product_38_context()
    )
    final = package["final_decision"]

    assert final["request_package_status"] == "READY_FOR_USER_REVIEW"
    assert final["authorization_granted"] is False
    assert final["real_execution_allowed"] is False
    assert final["reimport_allowed"] is False
    assert final["reason"] == "AUTHORIZATION_REQUEST_PACKAGE_CREATED_BUT_NOT_APPROVED"


def test_request_package_uses_authorization_gate_if_provided():
    gate = build_image_real_execution_authorization_gate_v1(make_product_38_context())
    package = build_image_real_execution_authorization_request_package_v1(
        make_product_38_context(),
        authorization_gate=gate,
    )

    assert package["version"] == "image_real_execution_authorization_request_package_v1"
    assert package["request_scope"]["depends_on"] == "image_real_execution_authorization_gate_v1"
    assert package["authorization_granted"] is False
