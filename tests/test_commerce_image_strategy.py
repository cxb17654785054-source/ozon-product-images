from app.services.commerce_image_strategy import (
    build_creative_variation_profile,
    build_image_cost_gate,
    build_image_execution_readiness_router,
    build_image_production_plan,
    build_image_quality_evidence_validation,
    build_image_quality_gate_contract,
    build_image_source_router,
    build_image_strategy,
    build_image_strategy_v2_bundle,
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
