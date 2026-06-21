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
