"""Pure in-memory commerce image strategy builders.

The functions in this module describe Product 38 image strategy decisions only.
They do not read images, call providers, write artifacts, touch DB state, or
call Ozon APIs.
"""
from __future__ import annotations

LOW_IMPRESSION_THRESHOLD = 100
HIGH_IMPRESSION_THRESHOLD = 500
LOW_CTR_THRESHOLD = 0.02
LOW_CONVERSION_THRESHOLD = 0.02

DEFAULT_VISUAL_FAMILIES = [
    "pet_clean_blue",
    "pet_warm_home",
    "pet_playful_soft",
]

DETAIL_IMAGE_PLAN_STEPS = [
    "CLASSIFY_SOURCE_IMAGE_ROLE",
    "DETECT_SOURCE_TEXT",
    "TRANSLATE_CHINESE_TO_RUSSIAN",
    "ERASE_ORIGINAL_TEXT",
    "RELAYOUT_RUSSIAN_TEXT",
    "EXPORT_JPEG_OR_PNG",
    "RUN_DETAIL_IMAGE_QUALITY_GATE",
]

IMAGE_PRODUCTION_BLOCKED_ACTIONS = [
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
    "CALL_IMAGE_GENERATION_PROVIDER",
    "CALL_OCR_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "FULL_SET_AI_GENERATION",
    "UNBOUNDED_REGENERATION",
    "TOUCH_PRICE_STOCK_ATTRIBUTES",
]

MAIN_IMAGE_QUALITY_REQUIRED_CHECKS = [
    "OUTPUT_RATIO_IS_3_4",
    "JPEG_OR_PNG_EXPORT",
    "PRODUCT_SUBJECT_CLEAR",
    "PRODUCT_FIDELITY_PRESERVED",
    "NO_FAKE_ACCESSORIES_OR_FEATURES",
    "NO_LOW_QUALITY_POSTER_STYLE",
    "NO_EXCESSIVE_TEXT_OVERLAY",
    "NO_OZON_RATIO_WARNING",
    "PRIMARY_IMAGE_MARKED",
]

DETAIL_IMAGE_QUALITY_REQUIRED_CHECKS = [
    "SOURCE_IMAGE_ROLE_CLASSIFIED",
    "SOURCE_FACTS_PRESERVED",
    "CHINESE_TEXT_REMOVED_OR_COVERED",
    "RUSSIAN_TEXT_TRANSLATED",
    "RUSSIAN_TEXT_READABLE",
    "TEXT_DOES_NOT_OVERLAP_PRODUCT",
    "NO_UNSUPPORTED_CLAIMS",
    "JPEG_OR_PNG_EXPORT",
    "DETAIL_IMAGE_PURPOSE_CLEAR",
]

IMAGE_SET_QUALITY_REQUIRED_CHECKS = [
    "HAS_PRIMARY_IMAGE",
    "HAS_MINIMUM_DETAIL_IMAGES",
    "ALL_IMAGES_EXPORTABLE",
    "NO_CHINESE_TEXT_IN_FINAL_SET",
    "VISUAL_STYLE_CONSISTENT",
    "VISUAL_STYLE_NOT_OVER_UNIFORM",
    "PRODUCT_CLAIMS_SAFE",
    "OZON_REIMPORT_NOT_ALLOWED_WITHOUT_PASSING_GATES",
]

IMAGE_QUALITY_BLOCKED_ACTIONS = [
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
    "CALL_IMAGE_GENERATION_PROVIDER",
    "CALL_OCR_PROVIDER",
    "CALL_VISION_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "MARK_QUALITY_AS_PASSED_WITHOUT_EVIDENCE",
    "FULL_SET_AI_GENERATION",
    "SKIP_MAIN_IMAGE_QUALITY_GATE",
    "SKIP_DETAIL_IMAGE_QUALITY_GATE",
]

IMAGE_QUALITY_EVIDENCE_BLOCKED_ACTIONS = [
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
    "CALL_IMAGE_GENERATION_PROVIDER",
    "CALL_OCR_PROVIDER",
    "CALL_VISION_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "MARK_QUALITY_AS_PASSED_WITHOUT_EVIDENCE",
    "SKIP_EVIDENCE_VALIDATION",
    "FORCE_REIMPORT_WITH_BLOCKED_GATE",
]


def _as_bool(value: object) -> bool:
    return value is True


def _is_product_38(product_context: dict) -> bool:
    return product_context.get("product_id") == 38 or (
        product_context.get("offer_id") == "PLATFORM-38"
    )


def _is_imported_card(product_context: dict) -> bool:
    return (
        product_context.get("import_status") == "imported"
        and _as_bool(product_context.get("card_exists"))
    )


def _missing_fields(evidence_section: object, required_fields: list[str]) -> list[str]:
    if not isinstance(evidence_section, dict):
        return list(required_fields)
    return [
        field
        for field in required_fields
        if field not in evidence_section
    ]


def _validation_status(passed: bool) -> str:
    return "PASSED" if passed else "BLOCKED"


def _as_nonnegative_int(value: object) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def build_image_strategy(
    product_context: dict,
    metrics: dict | None = None,
) -> dict:
    """Build the initial commerce image strategy without enabling execution."""
    traffic_stage = "NO_TRAFFIC_YET"
    if isinstance(metrics, dict) and metrics:
        traffic_stage = "HAS_PERFORMANCE_DATA"

    product_stage = (
        "IMPORTED_CARD_EXISTS"
        if _is_imported_card(product_context)
        else "PRE_IMPORT_OR_UNKNOWN"
    )

    return {
        "version": "commerce_image_strategy_v2",
        "status": "INITIAL_MVP",
        "product_stage": product_stage,
        "traffic_stage": traffic_stage,
        "primary_goal": "CLICK_TEST",
        "full_set_generation_allowed": False,
        "main_image_ai_allowed": True,
        "detail_image_ai_allowed": False,
        "detail_image_localization_allowed": True,
        "premium_pack_allowed": False,
        "execution_allowed": False,
        "real_image_generation_allowed": False,
        "ozon_reimport_allowed": False,
        "strategy_summary": {
            "main_image": "AI_OR_REBUILT_MAIN_IMAGE_ONLY",
            "detail_images": "LOCALIZE_1688_SOURCE_IMAGES",
            "upgrade": "WAIT_FOR_PERFORMANCE_DATA",
        },
    }


def build_image_source_router(product_context: dict, strategy: dict) -> dict:
    """Plan image source routing from the strategy without touching images."""
    full_set_generation_allowed = (
        strategy.get("full_set_generation_allowed") is True
    )
    main_ai_allowed = strategy.get("main_image_ai_allowed") is True

    return {
        "version": "image_source_router_v1",
        "routing_mode": "STRATEGY_ONLY",
        "full_set_generation_allowed": full_set_generation_allowed,
        "execution_allowed": False,
        "ozon_reimport_allowed": False,
        "slots": {
            "main_image": {
                "preferred_source": "AI_REBUILT_FROM_REAL_PRODUCT_REFERENCE",
                "fallback_source": "CLEANED_ORIGINAL_PRODUCT_IMAGE",
                "ai_allowed": main_ai_allowed,
                "requires_product_fidelity": True,
            },
            "detail_image_1": {
                "preferred_source": "LOCALIZED_1688_IMAGE",
                "ai_allowed": False,
            },
            "detail_image_2": {
                "preferred_source": "LOCALIZED_1688_IMAGE",
                "ai_allowed": False,
            },
            "detail_image_3": {
                "preferred_source": "LOCALIZED_1688_IMAGE",
                "ai_allowed": False,
            },
        },
    }


def build_image_cost_gate(product_context: dict, strategy: dict) -> dict:
    """Plan generation spend limits while keeping real execution blocked."""
    return {
        "version": "image_cost_gate_v1",
        "cost_tier": "LOW_COST_INITIAL_MVP",
        "paid_generation_allowed": True,
        "full_set_generation_allowed": False,
        "main_image_generation_allowed": strategy.get("main_image_ai_allowed") is True,
        "detail_image_generation_allowed": False,
        "max_main_image_variants": 2,
        "max_regeneration_rounds": 1,
        "requires_upgrade_gate_for_more_spend": True,
        "execution_allowed": False,
        "ozon_reimport_allowed": False,
    }


def build_performance_upgrade_gate(
    metrics: dict | None,
    strategy: dict,
) -> dict:
    """Recommend image upgrades from simple performance thresholds."""
    if not isinstance(metrics, dict) or not metrics:
        status = "WAIT_FOR_DATA"
        recommended_action = "NO_UPGRADE"
        main_upgrade = False
        detail_upgrade = False
        premium_pack = False
    else:
        impressions = int(metrics.get("impressions") or 0)
        clicks = int(metrics.get("clicks") or 0)
        orders = int(metrics.get("orders") or 0)
        profit_rub = float(metrics.get("profit_rub") or 0)
        advertising_plan = metrics.get("advertising_plan") is True

        ctr = clicks / impressions if impressions > 0 else 0.0
        conversion_rate = orders / clicks if clicks > 0 else 0.0

        if (
            orders > 0
            and profit_rub > 0
            and advertising_plan
        ):
            status = "PREMIUM_PACK_RECOMMENDED"
            recommended_action = "PREMIUM_PACK"
            main_upgrade = True
            detail_upgrade = True
            premium_pack = True
        elif impressions < LOW_IMPRESSION_THRESHOLD:
            status = "NO_UPGRADE"
            recommended_action = "NO_UPGRADE"
            main_upgrade = False
            detail_upgrade = False
            premium_pack = False
        elif impressions >= HIGH_IMPRESSION_THRESHOLD and ctr < LOW_CTR_THRESHOLD:
            status = "MAIN_IMAGE_UPGRADE_RECOMMENDED"
            recommended_action = "UPGRADE_MAIN_IMAGE"
            main_upgrade = True
            detail_upgrade = False
            premium_pack = False
        elif ctr >= LOW_CTR_THRESHOLD and conversion_rate < LOW_CONVERSION_THRESHOLD:
            status = "DETAIL_IMAGE_UPGRADE_RECOMMENDED"
            recommended_action = "UPGRADE_DETAIL_IMAGES"
            main_upgrade = False
            detail_upgrade = True
            premium_pack = False
        else:
            status = "NO_UPGRADE"
            recommended_action = "NO_UPGRADE"
            main_upgrade = False
            detail_upgrade = False
            premium_pack = False

    return {
        "version": "performance_upgrade_gate_v1",
        "status": status,
        "recommended_action": recommended_action,
        "main_image_upgrade_allowed": main_upgrade,
        "detail_image_upgrade_allowed": detail_upgrade,
        "premium_pack_allowed": premium_pack,
        "execution_allowed": False,
        "ozon_reimport_allowed": False,
    }


def build_creative_variation_profile(
    product_context: dict,
    strategy: dict,
) -> dict:
    """Build a template-family variation profile instead of a fixed template."""
    category_token = product_context.get("category_token")
    if not category_token and _is_product_38(product_context):
        category_token = "pet_feeding"
    if not category_token:
        category_token = "general_commerce"

    return {
        "version": "creative_variation_profile_v1",
        "category_token": category_token,
        "visual_family": DEFAULT_VISUAL_FAMILIES[0],
        "allowed_visual_families": list(DEFAULT_VISUAL_FAMILIES),
        "layout_token": "large_product_hero",
        "copy_density": "short",
        "style_variation_mode": "CONTROLLED_VARIATION",
        "variation_seed_source": "offer_id",
        "fixed_template": False,
        "execution_allowed": False,
        "ozon_reimport_allowed": False,
    }


def build_product_38_image_strategy_archive(product_context: dict) -> dict:
    """Archive Product 38 image API success and asset strategy failure."""
    return {
        "version": "product_38_image_strategy_archive_v1",
        "product_id": 38,
        "offer_id": "PLATFORM-38",
        "ozon_product_id": 5178756010,
        "image_api_pipeline_status": "SUCCESS",
        "official_picture_import_endpoint": "v1/product/pictures/import",
        "image_import_result": "SUCCESS",
        "image_asset_quality_status": "FAILED",
        "failure_reason": "LOW_COMMERCIAL_IMAGE_QUALITY",
        "failure_scope": "ASSET_STRATEGY_NOT_API",
        "current_image_strategy": "TO_BE_REDESIGNED",
        "next_image_action": "WAIT_FOR_IMAGE_STRATEGY_V2",
        "do_not_reimport_until_v2_strategy_ready": True,
        "execution_allowed": False,
        "ozon_reimport_allowed": False,
    }


def build_image_production_plan(
    product_context: dict,
    metrics: dict | None = None,
) -> dict:
    """Combine image strategy components into an auditable record-only plan."""
    strategy = build_image_strategy(product_context, metrics)
    source_router = build_image_source_router(product_context, strategy)
    cost_gate = build_image_cost_gate(product_context, strategy)
    upgrade_gate = build_performance_upgrade_gate(metrics, strategy)
    creative_profile = build_creative_variation_profile(product_context, strategy)
    product_38_archive = build_product_38_image_strategy_archive(product_context)

    slots = source_router["slots"]
    main_slot = slots["main_image"]
    detail_image_tasks = []
    for slot_name in ("detail_image_1", "detail_image_2", "detail_image_3"):
        slot = slots[slot_name]
        detail_image_tasks.append(
            {
                "slot": slot_name,
                "task_type": "LOCALIZED_1688_DETAIL_IMAGE_PLAN",
                "preferred_source": slot["preferred_source"],
                "ai_allowed": False,
                "provider_call_allowed": False,
                "required_steps": list(DETAIL_IMAGE_PLAN_STEPS),
                "execution_allowed": False,
            }
        )

    cost_controls = {
        "cost_tier": cost_gate["cost_tier"],
        "paid_generation_allowed": cost_gate["paid_generation_allowed"],
        "full_set_generation_allowed": cost_gate["full_set_generation_allowed"],
        "main_image_generation_allowed": cost_gate[
            "main_image_generation_allowed"
        ],
        "detail_image_generation_allowed": cost_gate[
            "detail_image_generation_allowed"
        ],
        "max_main_image_variants": cost_gate["max_main_image_variants"],
        "max_regeneration_rounds": cost_gate["max_regeneration_rounds"],
        "requires_upgrade_gate_for_more_spend": cost_gate[
            "requires_upgrade_gate_for_more_spend"
        ],
    }

    return {
        "version": "product_image_production_plan_v1",
        "status": "PLANNED_ONLY",
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "strategy_status": strategy["status"],
        "production_stage": "INITIAL_MVP_IMAGE_SET",
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "ozon_reimport_allowed": False,
        "real_image_read_allowed": False,
        "strategy_snapshot": {
            "full_set_generation_allowed": strategy[
                "full_set_generation_allowed"
            ],
            "main_image_ai_allowed": strategy["main_image_ai_allowed"],
            "detail_image_ai_allowed": strategy["detail_image_ai_allowed"],
            "detail_image_localization_allowed": strategy[
                "detail_image_localization_allowed"
            ],
            "premium_pack_allowed": strategy["premium_pack_allowed"],
            "primary_goal": strategy["primary_goal"],
        },
        "main_image_task": {
            "slot": "main_image",
            "task_type": "MAIN_IMAGE_REBUILD_PLAN",
            "preferred_source": main_slot["preferred_source"],
            "fallback_source": main_slot["fallback_source"],
            "output_ratio": "3:4",
            "requires_product_fidelity": main_slot[
                "requires_product_fidelity"
            ],
            "ai_allowed_by_strategy": main_slot["ai_allowed"],
            "provider_call_allowed": False,
            "max_variants": cost_gate["max_main_image_variants"],
            "max_regeneration_rounds": cost_gate["max_regeneration_rounds"],
            "quality_gate_required": True,
            "execution_allowed": False,
        },
        "detail_image_tasks": detail_image_tasks,
        "optional_layout_tasks": [
            {
                "slot": "spec_or_usage_image",
                "task_type": "PURE_LAYOUT_RENDER_PLAN",
                "preferred_source": "STRUCTURED_PRODUCT_FACTS",
                "ai_allowed": False,
                "provider_call_allowed": False,
                "execution_allowed": False,
            }
        ],
        "blocked_actions": list(IMAGE_PRODUCTION_BLOCKED_ACTIONS),
        "cost_controls": cost_controls,
        "upgrade_gate": upgrade_gate,
        "creative_profile": creative_profile,
        "product_38_archive": product_38_archive,
        "next_machine_action": "WAIT_FOR_IMAGE_PRODUCTION_PLAN_REVIEW",
    }


def build_image_quality_gate_contract(
    product_context: dict,
    production_plan: dict | None = None,
) -> dict:
    """Define record-only quality gates before any image execution or reimport."""
    if production_plan is None:
        production_plan = build_image_production_plan(product_context)

    archive = production_plan.get("product_38_archive")
    if not isinstance(archive, dict):
        archive = build_product_38_image_strategy_archive(product_context)

    return {
        "version": "image_quality_gate_contract_v1",
        "status": "CONTRACT_ONLY",
        "product_id": production_plan.get(
            "product_id",
            product_context.get("product_id"),
        ),
        "offer_id": production_plan.get(
            "offer_id",
            product_context.get("offer_id"),
        ),
        "ozon_product_id": production_plan.get(
            "ozon_product_id",
            product_context.get("ozon_product_id"),
        ),
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "real_image_read_allowed": False,
        "ozon_reimport_allowed": False,
        "quality_evidence_required": True,
        "current_quality_status": "FAILED",
        "reimport_readiness_status": "BLOCKED_UNTIL_QUALITY_EVIDENCE",
        "next_machine_action": (
            "WAIT_FOR_IMAGE_QUALITY_EVIDENCE_OR_PIPELINE_CONTRACT"
        ),
        "main_image_quality_gate": {
            "gate_name": "main_image_quality_gate_v1",
            "required_output_ratio": "3:4",
            "required_format": "JPEG_OR_PNG",
            "product_fidelity_required": True,
            "ai_hallucination_allowed": False,
            "text_overlay_allowed": True,
            "max_text_density": "LOW",
            "commercial_style_required": True,
            "low_quality_poster_allowed": False,
            "ozon_ratio_warning_allowed": False,
            "primary_image_required": True,
            "status": "AWAITING_EVIDENCE",
            "execution_allowed": False,
            "required_checks": list(MAIN_IMAGE_QUALITY_REQUIRED_CHECKS),
        },
        "detail_image_quality_gate": {
            "gate_name": "detail_image_quality_gate_v1",
            "localized_1688_allowed": True,
            "detail_ai_generation_allowed": False,
            "source_fact_preservation_required": True,
            "chinese_text_allowed": False,
            "russian_text_required": True,
            "layout_readability_required": True,
            "status": "AWAITING_EVIDENCE",
            "execution_allowed": False,
            "required_checks": list(DETAIL_IMAGE_QUALITY_REQUIRED_CHECKS),
        },
        "image_set_quality_gate": {
            "gate_name": "image_set_quality_gate_v1",
            "minimum_image_count": 4,
            "preferred_ratio": "3:4",
            "main_image_required": True,
            "detail_images_required": True,
            "consistent_but_not_identical_style_required": True,
            "fixed_template_required": False,
            "status": "AWAITING_EVIDENCE",
            "execution_allowed": False,
            "required_checks": list(IMAGE_SET_QUALITY_REQUIRED_CHECKS),
        },
        "evidence_schema": {
            "main_image_evidence_fields": [
                "output_ratio",
                "file_format",
                "product_fidelity_review",
                "hallucination_check",
                "ozon_ui_ratio_warning",
                "primary_image_flag",
            ],
            "detail_image_evidence_fields": [
                "source_role",
                "chinese_text_detection_result",
                "russian_translation_status",
                "layout_readability_status",
                "unsupported_claims_check",
                "export_format",
            ],
            "image_set_evidence_fields": [
                "image_count",
                "primary_image_present",
                "final_language_check",
                "style_consistency_check",
                "over_uniformity_check",
                "reimport_readiness_decision",
            ],
        },
        "blocked_actions": list(IMAGE_QUALITY_BLOCKED_ACTIONS),
        "product_38_quality_archive": {
            "image_api_pipeline_status": archive["image_api_pipeline_status"],
            "image_asset_quality_status": archive[
                "image_asset_quality_status"
            ],
            "failure_reason": archive["failure_reason"],
            "failure_scope": archive["failure_scope"],
            "current_image_strategy": archive["current_image_strategy"],
            "next_image_action": archive["next_image_action"],
            "do_not_reimport_until_v2_strategy_ready": archive[
                "do_not_reimport_until_v2_strategy_ready"
            ],
        },
        "final_decision": {
            "quality_gate_status": "BLOCKED",
            "reimport_allowed": False,
            "reason": "QUALITY_EVIDENCE_MISSING_AND_CURRENT_ASSET_FAILED",
        },
    }


def build_image_quality_evidence_validation(
    product_context: dict,
    evidence: dict | None = None,
    quality_gate_contract: dict | None = None,
) -> dict:
    """Validate submitted quality evidence without reading images or providers."""
    if quality_gate_contract is None:
        quality_gate_contract = build_image_quality_gate_contract(product_context)

    evidence_schema = quality_gate_contract["evidence_schema"]
    main_required = evidence_schema["main_image_evidence_fields"]
    detail_required = evidence_schema["detail_image_evidence_fields"]
    image_set_required = evidence_schema["image_set_evidence_fields"]

    evidence_present = isinstance(evidence, dict) and bool(evidence)
    main_evidence = evidence.get("main_image_evidence") if evidence_present else None
    detail_evidence = (
        evidence.get("detail_image_evidence")
        if evidence_present
        else None
    )
    image_set_evidence = (
        evidence.get("image_set_evidence")
        if evidence_present
        else None
    )

    main_validation = _validate_main_image_evidence(
        main_evidence,
        main_required,
    )
    detail_validation = _validate_detail_image_evidence(
        detail_evidence,
        detail_required,
    )
    image_set_validation = _validate_image_set_evidence(
        image_set_evidence,
        image_set_required,
    )

    missing_sections = []
    if not isinstance(main_evidence, dict):
        missing_sections.append("main_image_evidence")
    if not isinstance(detail_evidence, list):
        missing_sections.append("detail_image_evidence")
    if not isinstance(image_set_evidence, dict):
        missing_sections.append("image_set_evidence")

    all_passed = (
        main_validation["passed"]
        and detail_validation["passed"]
        and image_set_validation["passed"]
    )

    if not evidence_present:
        status = "BLOCKED"
        quality_gate_status = "BLOCKED"
        reimport_readiness_status = "BLOCKED_MISSING_EVIDENCE"
        next_machine_action = "WAIT_FOR_IMAGE_QUALITY_EVIDENCE"
        final_reason = "MISSING_IMAGE_QUALITY_EVIDENCE"
    elif all_passed:
        status = "PASSED"
        quality_gate_status = "PASSED"
        reimport_readiness_status = "QUALITY_EVIDENCE_PASSED"
        next_machine_action = "WAIT_FOR_REIMPORT_AUTHORIZATION"
        final_reason = (
            "QUALITY_EVIDENCE_PASSED_BUT_REIMPORT_REQUIRES_SEPARATE_AUTHORIZATION"
        )
    else:
        status = "BLOCKED"
        quality_gate_status = "BLOCKED"
        reimport_readiness_status = "BLOCKED_FAILED_EVIDENCE"
        next_machine_action = "WAIT_FOR_IMAGE_QUALITY_EVIDENCE"
        final_reason = "IMAGE_QUALITY_EVIDENCE_FAILED"

    return {
        "version": "image_quality_evidence_validation_v1",
        "status": status,
        "product_id": quality_gate_contract.get(
            "product_id",
            product_context.get("product_id"),
        ),
        "offer_id": quality_gate_contract.get(
            "offer_id",
            product_context.get("offer_id"),
        ),
        "ozon_product_id": quality_gate_contract.get(
            "ozon_product_id",
            product_context.get("ozon_product_id"),
        ),
        "evidence_present": evidence_present,
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "real_image_read_allowed": False,
        "ozon_reimport_allowed": False,
        "quality_gate_status": quality_gate_status,
        "reimport_readiness_status": reimport_readiness_status,
        "next_machine_action": next_machine_action,
        "required_evidence_summary": {
            "main_image_required_fields": list(main_required),
            "detail_image_required_fields": list(detail_required),
            "image_set_required_fields": list(image_set_required),
        },
        "missing_evidence": {
            "main_image_evidence_missing": not isinstance(main_evidence, dict),
            "detail_image_evidence_missing": not isinstance(detail_evidence, list),
            "image_set_evidence_missing": not isinstance(image_set_evidence, dict),
            "missing_sections": missing_sections,
        },
        "main_image_validation": main_validation,
        "detail_image_validation": detail_validation,
        "image_set_validation": image_set_validation,
        "blocked_actions": list(IMAGE_QUALITY_EVIDENCE_BLOCKED_ACTIONS),
        "final_decision": {
            "quality_gate_status": quality_gate_status,
            "reimport_allowed": False,
            "reason": final_reason,
        },
    }


def build_image_strategy_v2_bundle(
    product_context: dict,
    metrics: dict | None = None,
    evidence: dict | None = None,
) -> dict:
    """Assemble Product 38 image strategy v2 into one record-only bundle."""
    image_strategy = build_image_strategy(product_context, metrics)
    source_router = build_image_source_router(product_context, image_strategy)
    cost_gate = build_image_cost_gate(product_context, image_strategy)
    performance_upgrade_gate = build_performance_upgrade_gate(metrics, image_strategy)
    creative_profile = build_creative_variation_profile(product_context, image_strategy)
    archive = build_product_38_image_strategy_archive(product_context)
    production_plan = build_image_production_plan(product_context, metrics)
    quality_contract = build_image_quality_gate_contract(product_context, production_plan)
    evidence_validation = build_image_quality_evidence_validation(
        product_context,
        evidence,
        quality_contract,
    )

    detail_tasks = production_plan["detail_image_tasks"]
    evidence_final_decision = evidence_validation["final_decision"]
    quality_gate_status = evidence_validation["quality_gate_status"]
    evidence_passed = quality_gate_status == "PASSED"

    if evidence_passed:
        bundle_status = "QUALITY_EVIDENCE_PASSED_AUTH_REQUIRED"
        final_reason = evidence_final_decision["reason"]
        next_machine_action = "WAIT_FOR_REIMPORT_AUTHORIZATION"
    elif evidence_validation["evidence_present"]:
        bundle_status = "BLOCKED"
        final_reason = evidence_final_decision["reason"]
        next_machine_action = "WAIT_FOR_IMAGE_QUALITY_EVIDENCE"
    else:
        bundle_status = "BLOCKED"
        final_reason = "IMAGE_ASSET_FAILED_AND_QUALITY_EVIDENCE_MISSING"
        next_machine_action = "WAIT_FOR_IMAGE_QUALITY_EVIDENCE"

    return {
        "version": "image_strategy_v2_bundle_v1",
        "status": (
            "QUALITY_EVIDENCE_PASSED_AUTH_REQUIRED"
            if evidence_passed
            else "BLOCKED_WAITING_FOR_QUALITY_EVIDENCE"
        ),
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "real_image_read_allowed": False,
        "ozon_reimport_allowed": False,
        "strategy_layer": {
            "strategy_status": image_strategy["status"],
            "full_set_generation_allowed": image_strategy[
                "full_set_generation_allowed"
            ],
            "main_image_ai_allowed": image_strategy["main_image_ai_allowed"],
            "detail_image_ai_allowed": image_strategy["detail_image_ai_allowed"],
            "detail_image_localization_allowed": image_strategy[
                "detail_image_localization_allowed"
            ],
            "primary_goal": image_strategy["primary_goal"],
        },
        "routing_layer": {
            "routing_mode": source_router["routing_mode"],
            "main_image_preferred_source": source_router["slots"]["main_image"][
                "preferred_source"
            ],
            "detail_image_preferred_source": source_router["slots"][
                "detail_image_1"
            ]["preferred_source"],
            "full_set_generation_allowed": source_router[
                "full_set_generation_allowed"
            ],
        },
        "production_layer": {
            "production_plan_version": production_plan["version"],
            "production_status": production_plan["status"],
            "main_image_task_type": production_plan["main_image_task"][
                "task_type"
            ],
            "detail_image_tasks_count": len(detail_tasks),
            "blocked_actions": list(production_plan["blocked_actions"]),
        },
        "quality_layer": {
            "quality_contract_version": quality_contract["version"],
            "current_quality_status": quality_contract["current_quality_status"],
            "reimport_readiness_status": quality_contract[
                "reimport_readiness_status"
            ],
            "main_image_gate_status": quality_contract["main_image_quality_gate"][
                "status"
            ],
            "detail_image_gate_status": quality_contract[
                "detail_image_quality_gate"
            ]["status"],
            "image_set_gate_status": quality_contract["image_set_quality_gate"][
                "status"
            ],
            "quality_gate_final_status": quality_contract["final_decision"][
                "quality_gate_status"
            ],
        },
        "evidence_layer": {
            "evidence_validation_version": evidence_validation["version"],
            "evidence_present": evidence_validation["evidence_present"],
            "quality_gate_status": quality_gate_status,
            "reimport_readiness_status": evidence_validation[
                "reimport_readiness_status"
            ],
            "final_decision_reason": evidence_final_decision["reason"],
        },
        "cost_layer": {
            "cost_tier": cost_gate["cost_tier"],
            "paid_generation_allowed": cost_gate["paid_generation_allowed"],
            "full_set_generation_allowed": cost_gate[
                "full_set_generation_allowed"
            ],
            "main_image_generation_allowed": cost_gate[
                "main_image_generation_allowed"
            ],
            "detail_image_generation_allowed": cost_gate[
                "detail_image_generation_allowed"
            ],
            "max_main_image_variants": cost_gate["max_main_image_variants"],
            "max_regeneration_rounds": cost_gate["max_regeneration_rounds"],
        },
        "creative_layer": {
            "category_token": creative_profile["category_token"],
            "visual_family": creative_profile["visual_family"],
            "fixed_template": creative_profile["fixed_template"],
            "style_variation_mode": creative_profile["style_variation_mode"],
        },
        "archive_layer": {
            "image_api_pipeline_status": archive["image_api_pipeline_status"],
            "image_asset_quality_status": archive["image_asset_quality_status"],
            "failure_scope": archive["failure_scope"],
            "next_image_action": archive["next_image_action"],
            "do_not_reimport_until_v2_strategy_ready": archive[
                "do_not_reimport_until_v2_strategy_ready"
            ],
        },
        "performance_upgrade_gate": performance_upgrade_gate,
        "final_decision": {
            "bundle_status": bundle_status,
            "quality_gate_status": quality_gate_status,
            "reimport_allowed": False,
            "reason": final_reason,
            "next_machine_action": next_machine_action,
        },
    }


def build_image_execution_readiness_router(
    product_context: dict,
    bundle: dict | None = None,
) -> dict:
    """Route Product 38 image work to contract-only next steps."""
    if bundle is None:
        bundle = build_image_strategy_v2_bundle(product_context)

    archive_layer = bundle["archive_layer"]
    strategy_layer = bundle["strategy_layer"]
    production_layer = bundle["production_layer"]
    evidence_layer = bundle["evidence_layer"]
    final_decision = bundle["final_decision"]

    allowed_route_names = [
        "MAIN_IMAGE_GENERATOR_CONTRACT",
        "LOCALIZED_DETAIL_IMAGE_PIPELINE_CONTRACT",
        "IMAGE_QUALITY_EVIDENCE_SCHEMA_CONTRACT",
        "IMAGE_REIMPORT_AUTHORIZATION_GATE_CONTRACT",
    ]
    blocked_route_names = [
        "REAL_MAIN_IMAGE_GENERATION",
        "REAL_1688_IMAGE_LOCALIZATION",
        "REAL_OCR_TEXT_DETECTION",
        "REAL_TRANSLATION_PROVIDER_CALL",
        "REAL_IMAGE_INPAINTING",
        "REAL_IMAGE_RENDER_EXPORT",
        "REAL_OZON_REIMPORT",
    ]

    return {
        "version": "image_execution_readiness_router_v1",
        "status": "CONTRACT_ONLY_READY",
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "real_image_read_allowed": False,
        "ozon_reimport_allowed": False,
        "current_state": {
            "image_api_pipeline_status": archive_layer["image_api_pipeline_status"],
            "image_asset_quality_status": archive_layer[
                "image_asset_quality_status"
            ],
            "strategy_status": strategy_layer["strategy_status"],
            "production_status": production_layer["production_status"],
            "quality_gate_status": evidence_layer["quality_gate_status"],
            "evidence_present": evidence_layer["evidence_present"],
            "reimport_allowed": final_decision["reimport_allowed"],
        },
        "readiness_decision": {
            "router_status": "READY_FOR_CONTRACT_PIPELINE_PLANNING",
            "real_execution_status": "BLOCKED",
            "reason": "IMAGE_ASSET_FAILED_BUT_STRATEGY_AND_CONTRACTS_READY",
            "next_machine_action": (
                "PREPARE_LOCALIZED_DETAIL_AND_MAIN_IMAGE_PIPELINE_CONTRACTS"
            ),
            "human_intervention_required": False,
            "authorization_required": False,
        },
        "allowed_contract_routes": [
            {
                "route_name": route_name,
                "route_status": "CONTRACT_ONLY",
                "execution_allowed": False,
                "provider_calls_allowed": False,
                "real_image_read_allowed": False,
                "ozon_reimport_allowed": False,
            }
            for route_name in allowed_route_names
        ],
        "blocked_real_routes": [
            {
                "route_name": route_name,
                "blocked": True,
                "reason": "REAL_EXECUTION_REQUIRES_SEPARATE_AUTHORIZATION_AND_EVIDENCE",
                "authorization_required_before_execution": True,
            }
            for route_name in blocked_route_names
        ],
        "missing_inputs": [
            "main_image_quality_evidence",
            "detail_image_quality_evidence",
            "image_set_quality_evidence",
            "real_image_assets_review",
            "reimport_authorization",
        ],
        "next_contract_tasks": {
            "main_image_generator_v2_contract": {
                "task_status": "READY_TO_DEFINE",
                "purpose": "主图重建 contract",
                "execution_allowed": False,
            },
            "localized_detail_image_pipeline_v2_contract": {
                "task_status": "READY_TO_DEFINE",
                "purpose": "1688 附图本地化 contract",
                "execution_allowed": False,
            },
            "image_reimport_authorization_gate_contract": {
                "task_status": "WAITING_FOR_QUALITY_EVIDENCE",
                "purpose": "质量证据通过后再请求用户单独授权 reimport",
                "execution_allowed": False,
            },
        },
        "blocked_actions": [
            "CALL_OZON_API",
            "REIMPORT_PRODUCT_IMAGES",
            "CALL_IMAGE_GENERATION_PROVIDER",
            "CALL_OCR_PROVIDER",
            "CALL_VISION_PROVIDER",
            "READ_REAL_IMAGE_BYTES",
            "RUN_REAL_IMAGE_PIPELINE",
            "EXPORT_REAL_IMAGE_FILES",
            "REQUEST_REIMPORT_AUTHORIZATION_BEFORE_QUALITY_EVIDENCE",
            "MARK_READY_FOR_REIMPORT_WITHOUT_EVIDENCE",
        ],
        "final_decision": {
            "execution_readiness_status": "CONTRACT_ONLY_READY",
            "real_execution_allowed": False,
            "reimport_allowed": False,
            "reason": "ONLY_CONTRACT_PIPELINE_PLANNING_IS_READY",
            "next_machine_action": "DEFINE_MAIN_AND_DETAIL_IMAGE_PIPELINE_CONTRACTS",
        },
    }


def _validate_main_image_evidence(
    main_evidence: object,
    required_fields: list[str],
) -> dict:
    if not isinstance(main_evidence, dict):
        return {
            "status": "BLOCKED",
            "passed": False,
            "missing_fields": list(required_fields),
            "failed_checks": ["MISSING_MAIN_IMAGE_EVIDENCE"],
            "reimport_blocking": True,
        }

    failed_checks = []
    if main_evidence.get("output_ratio") != "3:4":
        failed_checks.append("OUTPUT_RATIO_NOT_3_4")
    if main_evidence.get("file_format") not in ("JPEG", "PNG"):
        failed_checks.append("UNSUPPORTED_MAIN_IMAGE_FORMAT")
    if main_evidence.get("product_fidelity_review") != "PASSED":
        failed_checks.append("PRODUCT_FIDELITY_NOT_PASSED")
    if main_evidence.get("hallucination_check") != "PASSED":
        failed_checks.append("HALLUCINATION_CHECK_NOT_PASSED")
    if main_evidence.get("ozon_ui_ratio_warning") is not False:
        failed_checks.append("OZON_UI_RATIO_WARNING_PRESENT")
    if main_evidence.get("primary_image_flag") is not True:
        failed_checks.append("PRIMARY_IMAGE_NOT_MARKED")

    missing_fields = _missing_fields(main_evidence, required_fields)
    failed_checks.extend(
        f"MISSING_FIELD_{field.upper()}"
        for field in missing_fields
    )
    passed = not failed_checks

    return {
        "status": _validation_status(passed),
        "passed": passed,
        "missing_fields": missing_fields,
        "failed_checks": failed_checks,
        "reimport_blocking": not passed,
    }


def _validate_detail_image_evidence(
    detail_evidence: object,
    required_fields: list[str],
) -> dict:
    if not isinstance(detail_evidence, list):
        return {
            "status": "BLOCKED",
            "passed": False,
            "missing_fields": list(required_fields),
            "failed_checks": ["MISSING_DETAIL_IMAGE_EVIDENCE"],
            "reimport_blocking": True,
        }

    failed_checks = []
    missing_fields: list[str] = []
    if len(detail_evidence) < 3:
        failed_checks.append("DETAIL_IMAGE_EVIDENCE_COUNT_LT_3")

    for index, detail_item in enumerate(detail_evidence, start=1):
        item_label = f"DETAIL_{index}"
        if not isinstance(detail_item, dict):
            failed_checks.append(f"{item_label}_EVIDENCE_NOT_OBJECT")
            missing_fields.extend(required_fields)
            continue

        item_missing = _missing_fields(detail_item, required_fields)
        missing_fields.extend(
            f"{item_label}.{field}"
            for field in item_missing
        )
        failed_checks.extend(
            f"{item_label}_MISSING_FIELD_{field.upper()}"
            for field in item_missing
        )
        if not detail_item.get("source_role"):
            failed_checks.append(f"{item_label}_SOURCE_ROLE_MISSING")
        if detail_item.get("chinese_text_detection_result") not in (
            "NO_CHINESE_TEXT",
            "REMOVED_OR_COVERED",
        ):
            failed_checks.append(f"{item_label}_CHINESE_TEXT_NOT_CLEARED")
        if detail_item.get("russian_translation_status") != "PASSED":
            failed_checks.append(f"{item_label}_RUSSIAN_TRANSLATION_NOT_PASSED")
        if detail_item.get("layout_readability_status") != "PASSED":
            failed_checks.append(f"{item_label}_LAYOUT_READABILITY_NOT_PASSED")
        if detail_item.get("unsupported_claims_check") != "PASSED":
            failed_checks.append(f"{item_label}_UNSUPPORTED_CLAIMS_NOT_PASSED")
        if detail_item.get("export_format") not in ("JPEG", "PNG"):
            failed_checks.append(f"{item_label}_UNSUPPORTED_EXPORT_FORMAT")

    passed = not failed_checks
    return {
        "status": _validation_status(passed),
        "passed": passed,
        "missing_fields": missing_fields,
        "failed_checks": failed_checks,
        "detail_image_count": len(detail_evidence),
        "reimport_blocking": not passed,
    }


def _validate_image_set_evidence(
    image_set_evidence: object,
    required_fields: list[str],
) -> dict:
    if not isinstance(image_set_evidence, dict):
        return {
            "status": "BLOCKED",
            "passed": False,
            "missing_fields": list(required_fields),
            "failed_checks": ["MISSING_IMAGE_SET_EVIDENCE"],
            "reimport_blocking": True,
        }

    failed_checks = []
    if _as_nonnegative_int(image_set_evidence.get("image_count")) < 4:
        failed_checks.append("IMAGE_COUNT_LT_4")
    if image_set_evidence.get("primary_image_present") is not True:
        failed_checks.append("PRIMARY_IMAGE_MISSING")
    if image_set_evidence.get("final_language_check") != "PASSED":
        failed_checks.append("FINAL_LANGUAGE_CHECK_NOT_PASSED")
    if image_set_evidence.get("style_consistency_check") != "PASSED":
        failed_checks.append("STYLE_CONSISTENCY_NOT_PASSED")
    if image_set_evidence.get("over_uniformity_check") != "PASSED":
        failed_checks.append("OVER_UNIFORMITY_NOT_PASSED")
    if (
        image_set_evidence.get("reimport_readiness_decision")
        != "READY_AFTER_ALL_GATES_PASS"
    ):
        failed_checks.append("REIMPORT_READINESS_DECISION_NOT_READY")

    missing_fields = _missing_fields(image_set_evidence, required_fields)
    failed_checks.extend(
        f"MISSING_FIELD_{field.upper()}"
        for field in missing_fields
    )
    passed = not failed_checks

    return {
        "status": _validation_status(passed),
        "passed": passed,
        "missing_fields": missing_fields,
        "failed_checks": failed_checks,
        "reimport_blocking": not passed,
    }


MAIN_IMAGE_GENERATOR_V2_BLOCKED_ACTIONS = [
    "CALL_IMAGE_GENERATION_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "EXPORT_REAL_IMAGE_FILE",
    "GENERATE_UNBOUNDED_VARIANTS",
    "GENERATE_FULL_IMAGE_SET",
    "ALLOW_PRODUCT_HALLUCINATION",
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
]

MAIN_IMAGE_GENERATOR_V2_PLANNED_STEPS = [
    "SELECT_REAL_PRODUCT_REFERENCE",
    "PREPARE_PRODUCT_FIDELITY_CONSTRAINTS",
    "CHOOSE_CONTROLLED_VISUAL_FAMILY",
    "PLAN_3_4_COMPOSITION",
    "PLAN_SHORT_RUSSIAN_HEADLINE_OPTIONAL",
    "GENERATE_OR_REBUILD_MAIN_IMAGE_FUTURE_AUTH_ONLY",
    "RUN_MAIN_IMAGE_QUALITY_GATE",
    "EMIT_MAIN_IMAGE_QUALITY_EVIDENCE",
]

MAIN_IMAGE_EVIDENCE_OUTPUT_SCHEMA = [
    "output_ratio",
    "file_format",
    "product_fidelity_review",
    "hallucination_check",
    "ozon_ui_ratio_warning",
    "primary_image_flag",
    "commercial_style_review",
    "text_density_review",
]


def build_main_image_generator_v2_contract(
    product_context: dict,
    readiness_router: dict | None = None,
) -> dict:
    """Define main image generation/rebuild v2 contract-only schema.

    This function does not execute image generation. It only defines the
    machine-readable contract for future authorization and pipeline execution.
    """
    if readiness_router is None:
        readiness_router = build_image_execution_readiness_router(product_context)

    strategy = build_image_strategy(product_context)
    creative_profile = build_creative_variation_profile(product_context, strategy)

    return {
        "version": "main_image_generator_v2_contract_v1",
        "status": "CONTRACT_ONLY",
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "real_image_read_allowed": False,
        "real_image_generation_allowed": False,
        "export_allowed": False,
        "ozon_reimport_allowed": False,
        "contract_scope": {
            "pipeline_name": "main_image_generator_v2",
            "pipeline_type": "MAIN_IMAGE_REBUILD_CONTRACT",
            "target_slot": "main_image",
            "primary_goal": "CLICK_TEST",
            "output_ratio": "3:4",
            "output_format": "JPEG_OR_PNG",
            "max_variants": 2,
            "max_regeneration_rounds": 1,
            "full_set_generation_allowed": False,
            "detail_image_generation_allowed": False,
        },
        "input_requirements": {
            "requires_real_product_reference": True,
            "requires_product_cutout_or_clean_reference": True,
            "requires_product_fidelity_constraints": True,
            "requires_style_profile": True,
            "requires_quality_gate_contract": True,
            "requires_quality_evidence_output": True,
            "real_image_read_allowed_now": False,
        },
        "generation_policy": {
            "ai_allowed_by_strategy": True,
            "provider_call_allowed_now": False,
            "product_fidelity_required": True,
            "ai_hallucination_allowed": False,
            "fake_accessories_allowed": False,
            "fake_features_allowed": False,
            "color_drift_allowed": False,
            "text_overlay_allowed": True,
            "max_text_density": "LOW",
            "commercial_style_required": True,
            "low_quality_poster_allowed": False,
        },
        "style_policy": {
            "category_token": creative_profile["category_token"],
            "visual_family": creative_profile["visual_family"],
            "allowed_visual_families": list(creative_profile["allowed_visual_families"]),
            "fixed_template": creative_profile["fixed_template"],
            "style_variation_mode": creative_profile["style_variation_mode"],
            "variation_seed_source": creative_profile["variation_seed_source"],
        },
        "planned_steps": list(MAIN_IMAGE_GENERATOR_V2_PLANNED_STEPS),
        "evidence_output_schema": list(MAIN_IMAGE_EVIDENCE_OUTPUT_SCHEMA),
        "blocked_actions": list(MAIN_IMAGE_GENERATOR_V2_BLOCKED_ACTIONS),
        "final_decision": {
            "contract_status": "READY_TO_USE_AS_FUTURE_PIPELINE_SPEC",
            "real_execution_allowed": False,
            "provider_call_allowed": False,
            "reimport_allowed": False,
            "reason": "CONTRACT_ONLY_MAIN_IMAGE_PIPELINE_DEFINED",
            "next_machine_action": (
                "DEFINE_OR_VALIDATE_LOCALIZED_DETAIL_PIPELINE_CONTRACT"
            ),
        },
    }


LOCALIZED_DETAIL_IMAGE_PIPELINE_V2_BLOCKED_ACTIONS = [
    "CALL_OCR_PROVIDER",
    "CALL_TRANSLATION_PROVIDER",
    "CALL_VISION_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "ERASE_REAL_IMAGE_TEXT",
    "EXPORT_REAL_IMAGE_FILE",
    "GENERATE_DETAIL_IMAGES_WITH_AI",
    "FULL_DETAIL_SET_REDESIGN",
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
]

LOCALIZED_DETAIL_IMAGE_PIPELINE_V2_PLANNED_STEPS = [
    "CLASSIFY_1688_SOURCE_IMAGE_ROLE",
    "DETECT_CHINESE_TEXT_FUTURE_AUTH_ONLY",
    "TRANSLATE_CHINESE_TO_RUSSIAN_FUTURE_AUTH_ONLY",
    "PLAN_TEXT_REMOVAL_OR_COVERING",
    "PLAN_RUSSIAN_RELAYOUT",
    "PLAN_JPEG_OR_PNG_EXPORT",
    "RUN_DETAIL_IMAGE_QUALITY_GATE",
    "EMIT_DETAIL_IMAGE_QUALITY_EVIDENCE",
]

LOCALIZED_DETAIL_IMAGE_EVIDENCE_OUTPUT_SCHEMA = [
    "source_role",
    "chinese_text_detection_result",
    "russian_translation_status",
    "layout_readability_status",
    "unsupported_claims_check",
    "export_format",
    "text_overlap_check",
    "source_fact_preservation_check",
]


def build_localized_detail_image_pipeline_v2_contract(
    product_context: dict,
    readiness_router: dict | None = None,
) -> dict:
    """Define 1688 detail image localization v2 contract-only schema.

    This function does not execute OCR, translation, inpainting, or export.
    It only defines the machine-readable contract for future authorization.
    """
    if readiness_router is None:
        readiness_router = build_image_execution_readiness_router(product_context)

    return {
        "version": "localized_detail_image_pipeline_v2_contract_v1",
        "status": "CONTRACT_ONLY",
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "ocr_provider_allowed": False,
        "translation_provider_allowed": False,
        "vision_provider_allowed": False,
        "real_image_read_allowed": False,
        "export_allowed": False,
        "ozon_reimport_allowed": False,
        "contract_scope": {
            "pipeline_name": "localized_detail_image_pipeline_v2",
            "pipeline_type": "LOCALIZED_1688_DETAIL_IMAGE_CONTRACT",
            "target_slots": ["detail_image_1", "detail_image_2", "detail_image_3"],
            "minimum_detail_images": 3,
            "preferred_output_ratio": "3:4",
            "output_format": "JPEG_OR_PNG",
            "detail_ai_generation_allowed": False,
        },
        "input_requirements": {
            "requires_1688_source_images": True,
            "requires_source_role_classification": True,
            "requires_text_detection": True,
            "requires_chinese_to_russian_translation": True,
            "requires_text_removal_or_covering": True,
            "requires_russian_relayout": True,
            "requires_quality_gate_contract": True,
            "requires_quality_evidence_output": True,
            "real_image_read_allowed_now": False,
        },
        "localization_policy": {
            "source_fact_preservation_required": True,
            "chinese_text_allowed_in_final": False,
            "russian_text_required": True,
            "machine_translation_must_be_reviewable": True,
            "layout_readability_required": True,
            "unsupported_claims_allowed": False,
            "text_must_not_overlap_product": True,
            "detail_ai_generation_allowed": False,
            "full_redesign_allowed": False,
        },
        "planned_steps": list(LOCALIZED_DETAIL_IMAGE_PIPELINE_V2_PLANNED_STEPS),
        "detail_image_roles": {
            "detail_image_1": "FUNCTION_OR_BENEFIT_IMAGE",
            "detail_image_2": "USAGE_OR_SCENE_IMAGE",
            "detail_image_3": "SIZE_OR_DETAIL_IMAGE",
        },
        "evidence_output_schema": list(LOCALIZED_DETAIL_IMAGE_EVIDENCE_OUTPUT_SCHEMA),
        "blocked_actions": list(LOCALIZED_DETAIL_IMAGE_PIPELINE_V2_BLOCKED_ACTIONS),
        "final_decision": {
            "contract_status": "READY_TO_USE_AS_FUTURE_PIPELINE_SPEC",
            "real_execution_allowed": False,
            "ocr_allowed": False,
            "translation_allowed": False,
            "export_allowed": False,
            "reimport_allowed": False,
            "reason": "CONTRACT_ONLY_LOCALIZED_DETAIL_PIPELINE_DEFINED",
            "next_machine_action": (
                "WAIT_FOR_REAL_IMAGE_PIPELINE_AUTHORIZATION_OR_ADAPTER_CONTRACTS"
            ),
        },
    }


IMAGE_PIPELINE_CONTRACTS_V2_BUNDLE_BLOCKED_ACTIONS = [
    "CALL_IMAGE_GENERATION_PROVIDER",
    "CALL_OCR_PROVIDER",
    "CALL_TRANSLATION_PROVIDER",
    "CALL_VISION_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "EXPORT_REAL_IMAGE_FILE",
    "ERASE_REAL_IMAGE_TEXT",
    "GENERATE_DETAIL_IMAGES_WITH_AI",
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
]


def build_image_pipeline_contracts_v2_bundle(
    product_context: dict,
    readiness_router: dict | None = None,
) -> dict:
    """Assemble main image and detail image pipeline contracts into one bundle.

    This bundle is record-only and does not enable real execution.
    """
    if readiness_router is None:
        readiness_router = build_image_execution_readiness_router(product_context)

    main_contract = build_main_image_generator_v2_contract(
        product_context,
        readiness_router=readiness_router,
    )
    detail_contract = build_localized_detail_image_pipeline_v2_contract(
        product_context,
        readiness_router=readiness_router,
    )

    blocked_actions_union = list(IMAGE_PIPELINE_CONTRACTS_V2_BUNDLE_BLOCKED_ACTIONS)

    return {
        "version": "image_pipeline_contracts_v2_bundle_v1",
        "status": "CONTRACTS_DEFINED",
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "real_image_read_allowed": False,
        "export_allowed": False,
        "ozon_reimport_allowed": False,
        "main_image_generator_v2_contract": main_contract,
        "localized_detail_image_pipeline_v2_contract": detail_contract,
        "readiness_router_snapshot": {
            "version": readiness_router["version"],
            "status": readiness_router["status"],
            "execution_allowed": readiness_router["execution_allowed"],
            "provider_calls_allowed": readiness_router["provider_calls_allowed"],
            "real_image_read_allowed": readiness_router["real_image_read_allowed"],
            "ozon_reimport_allowed": readiness_router["ozon_reimport_allowed"],
            "router_status": readiness_router["readiness_decision"]["router_status"],
        },
        "blocked_actions_union": blocked_actions_union,
        "final_decision": {
            "contracts_status": "READY_FOR_ADAPTER_CONTRACT_PLANNING",
            "real_execution_allowed": False,
            "reimport_allowed": False,
            "reason": "MAIN_AND_DETAIL_IMAGE_PIPELINE_CONTRACTS_DEFINED_ONLY",
            "next_machine_action": (
                "DEFINE_ADAPTER_CONTRACTS_FOR_OCR_TRANSLATION_INPAINT_RENDER"
                "_OR_REQUEST_AUTHORIZATION"
            ),
        },
    }


IMAGE_ADAPTER_CONTRACTS_V1_BLOCKED_ACTIONS = [
    "CALL_OCR_PROVIDER",
    "CALL_TRANSLATION_PROVIDER",
    "CALL_IMAGE_GENERATION_PROVIDER",
    "CALL_VISION_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "EXPORT_REAL_IMAGE_FILE",
    "ERASE_REAL_IMAGE_TEXT",
    "GENERATE_FULL_IMAGE_SET",
    "GENERATE_UNBOUNDED_VARIANTS",
    "MARK_READY_FOR_OZON_WITHOUT_VALIDATION",
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
]


def build_image_adapter_contracts_v1(
    product_context: dict,
    pipeline_contracts_bundle: dict | None = None,
) -> dict:
    """Define adapter contracts for future image pipeline execution.

    This function defines the machine-readable contracts for adapters that
    will be used by the image pipelines, but does not enable real execution.
    """
    if pipeline_contracts_bundle is None:
        pipeline_contracts_bundle = build_image_pipeline_contracts_v2_bundle(
            product_context
        )

    return {
        "version": "image_adapter_contracts_v1",
        "status": "ADAPTER_CONTRACTS_DEFINED",
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "real_image_read_allowed": False,
        "export_allowed": False,
        "ozon_reimport_allowed": False,
        "adapter_scope": {
            "contract_layer": "IMAGE_ADAPTER_CONTRACTS",
            "depends_on": "image_pipeline_contracts_v2_bundle_v1",
            "target_pipelines": [
                "main_image_generator_v2",
                "localized_detail_image_pipeline_v2",
            ],
            "real_execution_allowed": False,
            "provider_calls_allowed": False,
        },
        "ocr_text_detection_adapter_contract": {
            "adapter_name": "ocr_text_detection_adapter",
            "adapter_type": "OCR_TEXT_DETECTION",
            "status": "CONTRACT_ONLY",
            "provider_call_allowed": False,
            "real_image_read_allowed": False,
            "execution_allowed": False,
            "input_schema": [
                "image_reference",
                "language_hint",
                "expected_source_language",
            ],
            "output_schema": [
                "detected_text_blocks",
                "bounding_boxes",
                "source_language",
                "confidence_summary",
            ],
            "required_safety_guards": [
                "NO_PROVIDER_CALL_WITHOUT_AUTHORIZATION",
                "NO_REAL_IMAGE_READ_WITHOUT_AUTHORIZATION",
                "DO_NOT_MARK_NO_TEXT_WITHOUT_EVIDENCE",
            ],
            "blocked_actions": [
                "CALL_OCR_PROVIDER",
                "READ_REAL_IMAGE_BYTES",
                "MARK_NO_TEXT_DETECTED_WITHOUT_EVIDENCE",
            ],
        },
        "translation_adapter_contract": {
            "adapter_name": "chinese_to_russian_translation_adapter",
            "adapter_type": "TEXT_TRANSLATION",
            "status": "CONTRACT_ONLY",
            "provider_call_allowed": False,
            "execution_allowed": False,
            "source_language": "zh",
            "target_language": "ru",
            "input_schema": [
                "source_text_blocks",
                "product_context",
                "glossary_terms",
            ],
            "output_schema": [
                "translated_text_blocks",
                "translation_confidence",
                "review_required",
                "unsupported_claims_flags",
            ],
            "required_safety_guards": [
                "NO_TRANSLATION_PROVIDER_WITHOUT_AUTHORIZATION",
                "PRESERVE_PRODUCT_FACTS",
                "FLAG_UNSUPPORTED_CLAIMS",
                "KEEP_COPY_SHORT_FOR_IMAGE_LAYOUT",
            ],
            "blocked_actions": [
                "CALL_TRANSLATION_PROVIDER",
                "MODIFY_PRODUCT_FACTS_IN_TRANSLATION",
                "SKIP_UNSUPPORTED_CLAIMS_CHECK",
            ],
        },
        "text_removal_inpainting_adapter_contract": {
            "adapter_name": "text_removal_inpainting_adapter",
            "adapter_type": "TEXT_REMOVAL_OR_INPAINTING",
            "status": "CONTRACT_ONLY",
            "provider_call_allowed": False,
            "real_image_read_allowed": False,
            "execution_allowed": False,
            "input_schema": [
                "image_reference",
                "text_bounding_boxes",
                "removal_strategy",
            ],
            "output_schema": [
                "cleaned_image_reference",
                "removal_quality_status",
                "artifact_risk_flags",
            ],
            "required_safety_guards": [
                "NO_INPAINT_PROVIDER_WITHOUT_AUTHORIZATION",
                "PRESERVE_PRODUCT_SUBJECT",
                "DO_NOT_ERASE_PRODUCT_DETAILS",
                "QUALITY_EVIDENCE_REQUIRED",
            ],
            "blocked_actions": [
                "CALL_VISION_PROVIDER",
                "READ_REAL_IMAGE_BYTES",
                "ERASE_REAL_IMAGE_TEXT",
                "INPAINT_WITHOUT_QUALITY_EVIDENCE",
            ],
        },
        "russian_relayout_render_adapter_contract": {
            "adapter_name": "russian_relayout_render_adapter",
            "adapter_type": "TEXT_RELAYOUT_AND_RENDER",
            "status": "CONTRACT_ONLY",
            "execution_allowed": False,
            "real_image_read_allowed": False,
            "export_allowed": False,
            "input_schema": [
                "cleaned_image_reference",
                "translated_text_blocks",
                "layout_policy",
                "style_policy",
            ],
            "output_schema": [
                "rendered_image_reference",
                "text_overlap_check",
                "readability_status",
                "style_consistency_status",
            ],
            "required_safety_guards": [
                "NO_EXPORT_WITHOUT_AUTHORIZATION",
                "TEXT_MUST_NOT_OVERLAP_PRODUCT",
                "RUSSIAN_TEXT_READABILITY_REQUIRED",
                "STYLE_CONSISTENT_BUT_NOT_IDENTICAL",
            ],
            "blocked_actions": [
                "EXPORT_REAL_IMAGE_FILE",
                "READ_REAL_IMAGE_BYTES",
                "ALLOW_TEXT_OVERLAP_PRODUCT",
            ],
        },
        "export_file_validation_adapter_contract": {
            "adapter_name": "export_file_validation_adapter",
            "adapter_type": "EXPORT_AND_FILE_VALIDATION",
            "status": "CONTRACT_ONLY",
            "execution_allowed": False,
            "real_file_read_allowed": False,
            "export_allowed": False,
            "input_schema": [
                "candidate_image_reference",
                "expected_ratio",
                "expected_format",
            ],
            "output_schema": [
                "file_format",
                "output_ratio",
                "export_status",
                "ozon_upload_readiness",
            ],
            "required_safety_guards": [
                "NO_FILE_EXPORT_WITHOUT_AUTHORIZATION",
                "JPEG_OR_PNG_REQUIRED",
                "RATIO_3_4_REQUIRED_FOR_PRODUCT_38",
                "DO_NOT_MARK_UPLOAD_READY_WITHOUT_VALIDATION",
            ],
            "blocked_actions": [
                "EXPORT_REAL_IMAGE_FILE",
                "MARK_READY_FOR_OZON_WITHOUT_VALIDATION",
                "SKIP_FILE_VALIDATION",
            ],
        },
        "main_image_generation_provider_adapter_contract": {
            "adapter_name": "main_image_generation_provider_adapter",
            "adapter_type": "IMAGE_GENERATION_PROVIDER",
            "status": "CONTRACT_ONLY",
            "provider_call_allowed": False,
            "execution_allowed": False,
            "paid_generation_allowed_by_strategy": True,
            "full_set_generation_allowed": False,
            "max_variants": 2,
            "max_regeneration_rounds": 1,
            "input_schema": [
                "product_reference",
                "product_fidelity_constraints",
                "visual_family",
                "output_ratio",
                "text_policy",
            ],
            "output_schema": [
                "generated_candidate_references",
                "generation_metadata",
                "cost_metadata",
                "fidelity_risk_flags",
            ],
            "required_safety_guards": [
                "NO_PROVIDER_CALL_WITHOUT_AUTHORIZATION",
                "DO_NOT_GENERATE_FULL_SET",
                "PRESERVE_PRODUCT_FIDELITY",
                "LIMIT_VARIANTS_AND_REGENERATION",
                "QUALITY_GATE_REQUIRED",
            ],
            "blocked_actions": [
                "CALL_IMAGE_GENERATION_PROVIDER",
                "GENERATE_FULL_IMAGE_SET",
                "GENERATE_UNBOUNDED_VARIANTS",
                "SKIP_PRODUCT_FIDELITY_CHECK",
            ],
        },
        "adapter_route_map": {
            "main_image_generator_v2": [
                "main_image_generation_provider_adapter",
                "export_file_validation_adapter",
                "russian_relayout_render_adapter_optional",
            ],
            "localized_detail_image_pipeline_v2": [
                "ocr_text_detection_adapter",
                "chinese_to_russian_translation_adapter",
                "text_removal_inpainting_adapter",
                "russian_relayout_render_adapter",
                "export_file_validation_adapter",
            ],
        },
        "blocked_actions_union": list(IMAGE_ADAPTER_CONTRACTS_V1_BLOCKED_ACTIONS),
        "final_decision": {
            "adapter_contracts_status": "READY_FOR_FUTURE_AUTHORIZATION_PLANNING",
            "real_execution_allowed": False,
            "provider_calls_allowed": False,
            "real_image_read_allowed": False,
            "export_allowed": False,
            "reimport_allowed": False,
            "reason": "ADAPTER_CONTRACTS_DEFINED_ONLY",
            "next_machine_action": (
                "WAIT_FOR_USER_AUTHORIZATION_FOR_REAL_IMAGE_PIPELINE"
                "_OR_BUILD_DRY_RUN_ADAPTER_SIMULATION"
            ),
        },
    }


IMAGE_ADAPTER_DRY_RUN_SIMULATION_BLOCKED_ACTIONS = [
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
    "CALL_IMAGE_GENERATION_PROVIDER",
    "CALL_OCR_PROVIDER",
    "CALL_TRANSLATION_PROVIDER",
    "CALL_VISION_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "EXPORT_REAL_IMAGE_FILE",
    "USE_SIMULATED_EVIDENCE_FOR_REIMPORT",
    "MARK_REAL_QUALITY_PASSED_FROM_SIMULATION",
]


def build_image_adapter_dry_run_simulation_v1(
    product_context: dict,
    adapter_contracts: dict | None = None,
) -> dict:
    """Build a pure in-memory dry-run simulation of adapter chain.

    This function simulates the adapter chain structure without reading
    real images or calling any providers. The simulated evidence cannot
    be used for real reimport.
    """
    if adapter_contracts is None:
        adapter_contracts = build_image_adapter_contracts_v1(product_context)

    simulated_detail_evidence_drafts = [
        {
            "evidence_type": "SIMULATED_NOT_REAL",
            "source_role": "FUNCTION_OR_BENEFIT_IMAGE",
            "chinese_text_detection_result": "SIMULATED_PENDING_REAL_OCR",
            "russian_translation_status": "SIMULATED_PENDING_REAL_TRANSLATION",
            "layout_readability_status": "SIMULATED_PENDING_REAL_RENDER_REVIEW",
            "unsupported_claims_check": "SIMULATED_PENDING_REVIEW",
            "export_format": "SIMULATED_JPEG_OR_PNG",
            "can_be_used_for_real_reimport": False,
        },
        {
            "evidence_type": "SIMULATED_NOT_REAL",
            "source_role": "USAGE_OR_SCENE_IMAGE",
            "chinese_text_detection_result": "SIMULATED_PENDING_REAL_OCR",
            "russian_translation_status": "SIMULATED_PENDING_REAL_TRANSLATION",
            "layout_readability_status": "SIMULATED_PENDING_REAL_RENDER_REVIEW",
            "unsupported_claims_check": "SIMULATED_PENDING_REVIEW",
            "export_format": "SIMULATED_JPEG_OR_PNG",
            "can_be_used_for_real_reimport": False,
        },
        {
            "evidence_type": "SIMULATED_NOT_REAL",
            "source_role": "SIZE_OR_DETAIL_IMAGE",
            "chinese_text_detection_result": "SIMULATED_PENDING_REAL_OCR",
            "russian_translation_status": "SIMULATED_PENDING_REAL_TRANSLATION",
            "layout_readability_status": "SIMULATED_PENDING_REAL_RENDER_REVIEW",
            "unsupported_claims_check": "SIMULATED_PENDING_REVIEW",
            "export_format": "SIMULATED_JPEG_OR_PNG",
            "can_be_used_for_real_reimport": False,
        },
    ]

    return {
        "version": "image_adapter_dry_run_simulation_v1",
        "status": "SIMULATION_ONLY",
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "real_image_read_allowed": False,
        "export_allowed": False,
        "ozon_reimport_allowed": False,
        "simulation_evidence_is_real": False,
        "simulation_can_satisfy_quality_gate": False,
        "simulation_scope": {
            "simulation_layer": "IMAGE_ADAPTER_DRY_RUN",
            "depends_on": "image_adapter_contracts_v1",
            "target_pipelines": [
                "main_image_generator_v2",
                "localized_detail_image_pipeline_v2",
            ],
            "uses_real_images": False,
            "uses_providers": False,
            "writes_files": False,
            "calls_ozon": False,
        },
        "simulated_main_image_pipeline": {
            "pipeline_name": "main_image_generator_v2",
            "simulation_status": "PASSED_STRUCTURE_ONLY",
            "real_execution_allowed": False,
            "provider_call_allowed": False,
            "simulated_steps": [
                "SELECT_REAL_PRODUCT_REFERENCE_SIMULATED",
                "PREPARE_PRODUCT_FIDELITY_CONSTRAINTS_SIMULATED",
                "CHOOSE_CONTROLLED_VISUAL_FAMILY_SIMULATED",
                "PLAN_3_4_COMPOSITION_SIMULATED",
                "MAIN_IMAGE_PROVIDER_CALL_SKIPPED",
                "EXPORT_SKIPPED",
                "MAIN_IMAGE_QUALITY_EVIDENCE_DRAFTED_SIMULATED",
            ],
            "adapter_trace": {
                "main_image_generation_provider_adapter": {
                    "status": "SKIPPED_PROVIDER_CALL",
                    "provider_call_allowed": False,
                },
                "export_file_validation_adapter": {
                    "status": "SKIPPED_EXPORT",
                    "export_allowed": False,
                },
            },
            "simulated_evidence_draft": {
                "evidence_type": "SIMULATED_NOT_REAL",
                "output_ratio": "3:4",
                "file_format": "SIMULATED_JPEG_OR_PNG",
                "product_fidelity_review": "SIMULATED_PENDING_REAL_REVIEW",
                "hallucination_check": "SIMULATED_PENDING_REAL_REVIEW",
                "ozon_ui_ratio_warning": "SIMULATED_UNKNOWN",
                "primary_image_flag": "SIMULATED_TRUE",
                "commercial_style_review": "SIMULATED_PENDING_REAL_REVIEW",
                "text_density_review": "SIMULATED_PENDING_REAL_REVIEW",
                "can_be_used_for_real_reimport": False,
            },
        },
        "simulated_detail_image_pipeline": {
            "pipeline_name": "localized_detail_image_pipeline_v2",
            "simulation_status": "PASSED_STRUCTURE_ONLY",
            "real_execution_allowed": False,
            "provider_call_allowed": False,
            "simulated_detail_count": 3,
            "simulated_steps": [
                "CLASSIFY_1688_SOURCE_IMAGE_ROLE_SIMULATED",
                "OCR_PROVIDER_CALL_SKIPPED",
                "TRANSLATION_PROVIDER_CALL_SKIPPED",
                "INPAINTING_PROVIDER_CALL_SKIPPED",
                "RUSSIAN_RELAYOUT_RENDER_SKIPPED",
                "EXPORT_SKIPPED",
                "DETAIL_IMAGE_QUALITY_EVIDENCE_DRAFTED_SIMULATED",
            ],
            "adapter_trace": {
                "ocr_text_detection_adapter": {
                    "status": "SKIPPED_PROVIDER_CALL",
                    "provider_call_allowed": False,
                },
                "chinese_to_russian_translation_adapter": {
                    "status": "SKIPPED_PROVIDER_CALL",
                    "provider_call_allowed": False,
                },
                "text_removal_inpainting_adapter": {
                    "status": "SKIPPED_REAL_IMAGE_PROCESSING",
                    "real_image_read_allowed": False,
                },
                "russian_relayout_render_adapter": {
                    "status": "SKIPPED_EXPORT",
                    "export_allowed": False,
                },
                "export_file_validation_adapter": {
                    "status": "SKIPPED_EXPORT",
                    "export_allowed": False,
                },
            },
            "simulated_evidence_drafts": simulated_detail_evidence_drafts,
        },
        "simulated_image_set_evidence_draft": {
            "evidence_type": "SIMULATED_NOT_REAL",
            "image_count": 4,
            "primary_image_present": "SIMULATED_TRUE",
            "final_language_check": "SIMULATED_PENDING_REAL_VALIDATION",
            "style_consistency_check": "SIMULATED_PENDING_REAL_VALIDATION",
            "over_uniformity_check": "SIMULATED_PENDING_REAL_VALIDATION",
            "reimport_readiness_decision": "NOT_READY_SIMULATION_ONLY",
            "can_be_used_for_real_reimport": False,
        },
        "validation_policy": {
            "simulated_evidence_must_not_pass_real_quality_gate": True,
            "real_quality_evidence_required": True,
            "reimport_requires_real_evidence_and_user_authorization": True,
            "simulation_only_allowed": True,
        },
        "blocked_actions": list(IMAGE_ADAPTER_DRY_RUN_SIMULATION_BLOCKED_ACTIONS),
        "final_decision": {
            "simulation_status": "PASSED_STRUCTURE_ONLY",
            "real_execution_allowed": False,
            "provider_calls_allowed": False,
            "real_image_read_allowed": False,
            "export_allowed": False,
            "reimport_allowed": False,
            "quality_gate_status": "SIMULATION_ONLY_NOT_REAL_PASS",
            "reason": "ADAPTER_CHAIN_STRUCTURE_VALIDATED_WITH_SIMULATED_EVIDENCE_ONLY",
            "next_machine_action": (
                "WAIT_FOR_USER_AUTHORIZATION_FOR_REAL_IMAGE_PIPELINE"
                "_OR_DEFINE_EXECUTION_AUTHORIZATION_GATE"
            ),
        },
    }


IMAGE_REAL_EXECUTION_AUTHORIZATION_GATE_BLOCKED_ACTIONS = [
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
    "CALL_IMAGE_GENERATION_PROVIDER",
    "CALL_OCR_PROVIDER",
    "CALL_TRANSLATION_PROVIDER",
    "CALL_VISION_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "EXPORT_REAL_IMAGE_FILE",
    "MARK_REAL_QUALITY_PASSED_FROM_SIMULATION",
    "USE_SIMULATED_EVIDENCE_FOR_REIMPORT",
    "GRANT_BLANKET_IMAGE_AUTHORIZATION",
    "TOUCH_PRICE_STOCK_ATTRIBUTES",
]


def build_image_real_execution_authorization_gate_v1(
    product_context: dict,
    dry_run_simulation: dict | None = None,
    authorization_decisions: dict | None = None,
) -> dict:
    """Define authorization gate for transitioning from simulation to real execution.

    By default, all actions are BLOCKED. Each action requires separate explicit
    authorization. This function does not grant real execution - it only defines
    the authorization requirements.
    """
    if dry_run_simulation is None:
        dry_run_simulation = build_image_adapter_dry_run_simulation_v1(product_context)

    authorized_actions = set()
    if isinstance(authorization_decisions, dict):
        actions = authorization_decisions.get("authorized_actions", [])
        if isinstance(actions, list):
            authorized_actions = set(actions)

    def _action_status(action_name: str) -> dict:
        granted = action_name in authorized_actions
        return {
            "status": "AUTHORIZED" if granted else "BLOCKED",
            "authorization_required": True,
            "granted": granted,
            "reason": (
                "USER_AUTHORIZED"
                if granted
                else "NO_USER_AUTHORIZATION"
            ),
        }

    real_image_read_granted = "real_image_read" in authorized_actions
    ocr_granted = "ocr_text_detection" in authorized_actions
    translation_granted = "translation_provider" in authorized_actions
    inpainting_granted = "text_removal_inpainting" in authorized_actions
    render_granted = "russian_relayout_render" in authorized_actions
    main_gen_granted = "main_image_generation_provider" in authorized_actions
    export_granted = "export_real_files" in authorized_actions
    quality_granted = "quality_evidence_mark_real" in authorized_actions
    reimport_granted = "ozon_image_reimport" in authorized_actions

    real_image_read_allowed = real_image_read_granted
    provider_calls_allowed = any([
        ocr_granted,
        translation_granted,
        main_gen_granted,
    ])
    export_allowed = export_granted or render_granted
    ozon_reimport_allowed = False  # Reimport always requires real quality evidence

    any_granted = any([
        real_image_read_granted,
        ocr_granted,
        translation_granted,
        inpainting_granted,
        render_granted,
        main_gen_granted,
        export_granted,
        quality_granted,
    ])

    if any_granted and not reimport_granted:
        gate_status = "PARTIALLY_AUTHORIZED"
        status = "PARTIALLY_AUTHORIZED"
    elif any_granted:
        gate_status = "PARTIALLY_AUTHORIZED"
        status = "PARTIALLY_AUTHORIZED"
    else:
        gate_status = "BLOCKED"
        status = "AUTHORIZATION_REQUIRED"

    return {
        "version": "image_real_execution_authorization_gate_v1",
        "status": status,
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "execution_allowed": False,
        "provider_calls_allowed": provider_calls_allowed,
        "real_image_read_allowed": real_image_read_allowed,
        "export_allowed": export_allowed,
        "ozon_reimport_allowed": ozon_reimport_allowed,
        "gate_scope": {
            "authorization_layer": "IMAGE_REAL_EXECUTION_AUTHORIZATION",
            "depends_on": "image_adapter_dry_run_simulation_v1",
            "dry_run_status": dry_run_simulation.get("status", "SIMULATION_ONLY"),
            "simulation_structure_valid": True,
            "simulation_evidence_is_real": dry_run_simulation.get(
                "simulation_evidence_is_real", False
            ),
            "simulation_can_satisfy_quality_gate": dry_run_simulation.get(
                "simulation_can_satisfy_quality_gate", False
            ),
            "real_execution_requires_explicit_authorization": True,
            "reimport_requires_separate_authorization": True,
        },
        "authorization_matrix": {
            "real_image_read": _action_status("real_image_read"),
            "ocr_text_detection": _action_status("ocr_text_detection"),
            "translation_provider": _action_status("translation_provider"),
            "text_removal_inpainting": _action_status("text_removal_inpainting"),
            "russian_relayout_render": _action_status("russian_relayout_render"),
            "main_image_generation_provider": _action_status(
                "main_image_generation_provider"
            ),
            "export_real_files": _action_status("export_real_files"),
            "quality_evidence_mark_real": _action_status("quality_evidence_mark_real"),
            "ozon_image_reimport": {
                "status": "BLOCKED",
                "authorization_required": True,
                "granted": False,
                "reason": (
                    "REIMPORT_REQUIRES_PASSED_REAL_QUALITY_EVIDENCE"
                    "_AND_SEPARATE_USER_AUTHORIZATION"
                ),
            },
        },
        "authorization_token_requirements": {
            "real_image_read_token": "AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ",
            "ocr_token": "AUTHORIZE_PRODUCT_38_OCR_TEXT_DETECTION",
            "translation_token": "AUTHORIZE_PRODUCT_38_TRANSLATION_PROVIDER",
            "inpainting_token": "AUTHORIZE_PRODUCT_38_TEXT_REMOVAL_INPAINTING",
            "render_export_token": "AUTHORIZE_PRODUCT_38_RENDER_EXPORT",
            "main_image_generation_token": "AUTHORIZE_PRODUCT_38_MAIN_IMAGE_GENERATION",
            "quality_evidence_token": "AUTHORIZE_PRODUCT_38_MARK_REAL_QUALITY_EVIDENCE",
            "ozon_reimport_token": "AUTHORIZE_PRODUCT_38_OZON_IMAGE_REIMPORT",
        },
        "authorization_policy": {
            "separate_authorization_required_per_action": True,
            "blanket_authorization_allowed": False,
            "simulation_does_not_grant_real_execution": True,
            "quality_evidence_required_before_reimport": True,
            "reimport_requires_final_user_authorization": True,
            "stock_price_attributes_must_not_be_touched": True,
        },
        "readiness_result": {
            "real_image_pipeline_readiness": (
                "READY" if real_image_read_granted else "BLOCKED"
            ),
            "main_image_generation_readiness": (
                "READY" if main_gen_granted else "BLOCKED"
            ),
            "detail_localization_readiness": (
                "READY" if ocr_granted and translation_granted else "BLOCKED"
            ),
            "quality_evidence_readiness": "BLOCKED",
            "ozon_reimport_readiness": "BLOCKED",
        },
        "blocked_actions": list(IMAGE_REAL_EXECUTION_AUTHORIZATION_GATE_BLOCKED_ACTIONS),
        "final_decision": {
            "authorization_gate_status": gate_status,
            "real_execution_allowed": False,
            "provider_calls_allowed": provider_calls_allowed,
            "real_image_read_allowed": real_image_read_allowed,
            "export_allowed": export_allowed,
            "reimport_allowed": ozon_reimport_allowed,
            "reason": (
                "PARTIAL_REAL_EXECUTION_AUTHORIZATION_GRANTED"
                if any_granted
                else "NO_REAL_EXECUTION_AUTHORIZATION_GRANTED"
            ),
            "next_machine_action": (
                "WAIT_FOR_EXPLICIT_USER_AUTHORIZATION_OR_KEEP_CONTRACT_ONLY_MODE"
            ),
        },
    }


IMAGE_AUTHORIZATION_REQUEST_PACKAGE_BLOCKED_ACTIONS = [
    "CALL_OZON_API",
    "REIMPORT_PRODUCT_IMAGES",
    "CALL_IMAGE_GENERATION_PROVIDER",
    "CALL_OCR_PROVIDER",
    "CALL_TRANSLATION_PROVIDER",
    "CALL_VISION_PROVIDER",
    "READ_REAL_IMAGE_BYTES",
    "EXPORT_REAL_IMAGE_FILE",
    "GRANT_AUTHORIZATION_FROM_REQUEST_PACKAGE",
    "GRANT_BLANKET_IMAGE_AUTHORIZATION",
    "REQUEST_REIMPORT_BEFORE_REAL_QUALITY_EVIDENCE",
    "TOUCH_PRICE_STOCK_ATTRIBUTES",
]


def build_image_real_execution_authorization_request_package_v1(
    product_context: dict,
    authorization_gate: dict | None = None,
) -> dict:
    """Build authorization request package for real image pipeline execution.

    This function creates a request package for user review. It does NOT grant
    any authorization. All actions remain BLOCKED until explicit user approval.
    """
    if authorization_gate is None:
        authorization_gate = build_image_real_execution_authorization_gate_v1(
            product_context
        )

    return {
        "version": "image_real_execution_authorization_request_package_v1",
        "status": "REQUEST_PACKAGE_ONLY",
        "product_id": product_context.get("product_id"),
        "offer_id": product_context.get("offer_id"),
        "ozon_product_id": product_context.get("ozon_product_id"),
        "execution_allowed": False,
        "provider_calls_allowed": False,
        "real_image_read_allowed": False,
        "export_allowed": False,
        "ozon_reimport_allowed": False,
        "authorization_granted": False,
        "request_scope": {
            "request_layer": "IMAGE_REAL_EXECUTION_AUTHORIZATION_REQUEST",
            "depends_on": "image_real_execution_authorization_gate_v1",
            "authorization_gate_status": authorization_gate.get(
                "final_decision", {}
            ).get("authorization_gate_status", "BLOCKED"),
            "separate_authorization_required_per_action": True,
            "blanket_authorization_allowed": False,
            "request_package_does_not_grant_authorization": True,
            "real_execution_requires_explicit_user_token": True,
            "reimport_requires_separate_final_authorization": True,
        },
        "recommended_authorization_sequence": {
            "stage_1_real_image_read": {
                "stage_status": "RECOMMENDED_FIRST_REQUEST",
                "requested_actions": ["real_image_read"],
                "required_tokens": ["AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ"],
                "purpose": (
                    "允许系统读取/检查 Product 38 现有图片资产，"
                    "为后续真实 OCR/本地化/主图重建准备"
                ),
                "grants_execution": False,
                "grants_provider_calls": False,
                "grants_reimport": False,
            },
            "stage_2_detail_localization_processing": {
                "stage_status": "WAIT_UNTIL_STAGE_1_EVIDENCE",
                "requested_actions": [
                    "ocr_text_detection",
                    "translation_provider",
                    "text_removal_inpainting",
                    "russian_relayout_render",
                    "export_real_files",
                ],
                "required_tokens": [
                    "AUTHORIZE_PRODUCT_38_OCR_TEXT_DETECTION",
                    "AUTHORIZE_PRODUCT_38_TRANSLATION_PROVIDER",
                    "AUTHORIZE_PRODUCT_38_TEXT_REMOVAL_INPAINTING",
                    "AUTHORIZE_PRODUCT_38_RENDER_EXPORT",
                ],
                "grants_reimport": False,
            },
            "stage_3_main_image_generation": {
                "stage_status": "WAIT_UNTIL_ASSET_REVIEW",
                "requested_actions": ["main_image_generation_provider"],
                "required_tokens": ["AUTHORIZE_PRODUCT_38_MAIN_IMAGE_GENERATION"],
                "paid_generation_expected": True,
                "full_set_generation_allowed": False,
                "max_variants": 2,
                "grants_reimport": False,
            },
            "stage_4_mark_real_quality_evidence": {
                "stage_status": "WAIT_UNTIL_REAL_PIPELINE_OUTPUT_EXISTS",
                "requested_actions": ["quality_evidence_mark_real"],
                "required_tokens": ["AUTHORIZE_PRODUCT_38_MARK_REAL_QUALITY_EVIDENCE"],
                "grants_reimport": False,
            },
            "stage_5_ozon_image_reimport": {
                "stage_status": "WAIT_UNTIL_REAL_QUALITY_EVIDENCE_PASSED",
                "requested_actions": ["ozon_image_reimport"],
                "required_tokens": ["AUTHORIZE_PRODUCT_38_OZON_IMAGE_REIMPORT"],
                "requires_passed_real_quality_evidence": True,
                "grants_price_stock_attribute_changes": False,
            },
        },
        "next_recommended_request": {
            "recommended_action": "REQUEST_REAL_IMAGE_READ_ONLY",
            "recommended_token": "AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ",
            "reason": (
                "NEED_REAL_ASSET_REVIEW_BEFORE_PROVIDER_OR_REIMPORT_AUTHORIZATION"
            ),
            "do_not_request_provider_or_reimport_yet": True,
        },
        "token_catalog": {
            "AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ": {
                "action": "real_image_read",
                "scope": "Read Product 38 existing image assets",
                "risk_level": "LOW",
                "grants_reimport": False,
            },
            "AUTHORIZE_PRODUCT_38_OCR_TEXT_DETECTION": {
                "action": "ocr_text_detection",
                "scope": "Detect Chinese text in 1688 source images",
                "risk_level": "MEDIUM",
                "grants_reimport": False,
            },
            "AUTHORIZE_PRODUCT_38_TRANSLATION_PROVIDER": {
                "action": "translation_provider",
                "scope": "Translate Chinese to Russian",
                "risk_level": "MEDIUM",
                "grants_reimport": False,
            },
            "AUTHORIZE_PRODUCT_38_TEXT_REMOVAL_INPAINTING": {
                "action": "text_removal_inpainting",
                "scope": "Remove/cover Chinese text in images",
                "risk_level": "MEDIUM",
                "grants_reimport": False,
            },
            "AUTHORIZE_PRODUCT_38_RENDER_EXPORT": {
                "action": "russian_relayout_render",
                "scope": "Render Russian text layout and export",
                "risk_level": "MEDIUM",
                "grants_reimport": False,
            },
            "AUTHORIZE_PRODUCT_38_MAIN_IMAGE_GENERATION": {
                "action": "main_image_generation_provider",
                "scope": "Generate main image with AI provider",
                "risk_level": "MEDIUM",
                "grants_reimport": False,
            },
            "AUTHORIZE_PRODUCT_38_MARK_REAL_QUALITY_EVIDENCE": {
                "action": "quality_evidence_mark_real",
                "scope": "Mark real quality evidence as passed",
                "risk_level": "HIGH",
                "grants_reimport": False,
            },
            "AUTHORIZE_PRODUCT_38_OZON_IMAGE_REIMPORT": {
                "action": "ozon_image_reimport",
                "scope": "Reimport images to Ozon",
                "risk_level": "HIGH",
                "grants_reimport": True,
            },
        },
        "approval_input_schema": {
            "required_fields": [
                "product_id",
                "offer_id",
                "approved_actions",
                "approval_tokens",
                "explicit_user_confirmation",
            ],
            "example_minimal_stage_1_approval": {
                "product_id": 38,
                "offer_id": "PLATFORM-38",
                "approved_actions": ["real_image_read"],
                "approval_tokens": ["AUTHORIZE_PRODUCT_38_REAL_IMAGE_READ"],
                "explicit_user_confirmation": True,
            },
        },
        "blocked_actions": list(IMAGE_AUTHORIZATION_REQUEST_PACKAGE_BLOCKED_ACTIONS),
        "final_decision": {
            "request_package_status": "READY_FOR_USER_REVIEW",
            "authorization_granted": False,
            "real_execution_allowed": False,
            "provider_calls_allowed": False,
            "real_image_read_allowed": False,
            "export_allowed": False,
            "reimport_allowed": False,
            "reason": "AUTHORIZATION_REQUEST_PACKAGE_CREATED_BUT_NOT_APPROVED",
            "next_machine_action": "WAIT_FOR_USER_TO_APPROVE_EXPLICIT_ACTION_TOKEN",
        },
    }
