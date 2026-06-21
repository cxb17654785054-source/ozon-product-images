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
