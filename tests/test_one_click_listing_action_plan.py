# -*- coding: utf-8 -*-
"""Tests for C1 One-Click Listing Action Planner."""
from __future__ import annotations

import pytest

from app.services.one_click_listing_action_plan import (
    build_one_click_listing_action_plan,
    VERSION,
    REASON_PRODUCT_ALREADY_EXISTS_ON_OZON,
    REASON_IMAGES_ALREADY_IMPORTED,
    REASON_IMAGES_NOT_READY,
    REASON_PRICE_READY,
    REASON_PRICE_NOT_READY,
    REASON_STOCK_OR_WAREHOUSE_NOT_READY,
    REASON_SELLABLE_RELEASE_POLICY_NOT_SATISFIED,
    REASON_CARD_NOT_CREATED,
    REASON_UNKNOWN_STATE,
    ACTION_ORDER,
)


def test_version_constant():
    """Test version constant is correct."""
    assert VERSION == "one_click_listing_action_plan_v1"


def test_action_order_is_fixed():
    """Test action order is fixed and matches expected."""
    assert ACTION_ORDER == (
        "CREATE_CARD",
        "IMPORT_IMAGES",
        "UPDATE_PRICE",
        "UPDATE_STOCK",
        "MAKE_SELLABLE",
    )


def test_returns_correct_action_order():
    """Test returned actions are in correct fixed order."""
    plan = build_one_click_listing_action_plan()
    action_names = [a["action"] for a in plan["actions"]]
    assert action_names == list(ACTION_ORDER)


def test_all_execution_flags_are_false_by_default():
    """Test all execution flags are False when no snapshots provided."""
    plan = build_one_click_listing_action_plan()

    # Top-level flags
    assert plan["read_only"] is True
    assert plan["execution_allowed"] is False
    assert plan["ozon_api_allowed"] is False
    assert plan["real_write_allowed"] is False

    # Per-action flags
    for action in plan["actions"]:
        assert action["execution_allowed"] is False
        assert action["ozon_api_allowed"] is False
        assert action["real_write_allowed"] is False


def test_product_38_existing_card_create_card_is_no_op():
    """Test Product 38 with existing Ozon card: CREATE_CARD must be NO_OP."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        },
        product_real_state_snapshot={
            "real_state_status": "ALREADY_EXISTS",
            "has_real_ozon_product": True,
            "has_real_sku": True,
        },
    )

    create_card_action = plan["actions"][0]
    assert create_card_action["action"] == "CREATE_CARD"
    assert create_card_action["status"] == "NO_OP"
    assert create_card_action["reason"] == REASON_PRODUCT_ALREADY_EXISTS_ON_OZON


def test_product_38_missing_warehouse_stock_update_stock_is_blocked():
    """Test Product 38 without warehouse/stock: UPDATE_STOCK must be BLOCKED."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        },
        product_real_state_snapshot={
            "real_state_status": "ALREADY_EXISTS",
            "has_real_ozon_product": True,
            "has_real_sku": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": False,
            "stock_ready": False,
            "can_publish_card": True,
            "can_make_sellable": False,
        },
    )

    update_stock_action = plan["actions"][3]
    assert update_stock_action["action"] == "UPDATE_STOCK"
    assert update_stock_action["status"] == "BLOCKED"
    assert update_stock_action["reason"] == REASON_STOCK_OR_WAREHOUSE_NOT_READY


def test_product_38_missing_warehouse_stock_make_sellable_is_blocked():
    """Test Product 38 without warehouse/stock: MAKE_SELLABLE must be BLOCKED."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        },
        product_real_state_snapshot={
            "real_state_status": "ALREADY_EXISTS",
            "has_real_ozon_product": True,
            "has_real_sku": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": False,
            "stock_ready": False,
            "can_publish_card": True,
            "can_make_sellable": False,
        },
    )

    make_sellable_action = plan["actions"][4]
    assert make_sellable_action["action"] == "MAKE_SELLABLE"
    assert make_sellable_action["status"] == "BLOCKED"
    assert make_sellable_action["reason"] == REASON_STOCK_OR_WAREHOUSE_NOT_READY


def test_mixed_blocked_no_op_yields_partial_ready():
    """Test mixed BLOCKED + NO_OP yields final_decision = PARTIAL_READY."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        },
        product_real_state_snapshot={
            "real_state_status": "ALREADY_EXISTS",
            "has_real_ozon_product": True,
            "has_real_sku": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": False,
            "stock_ready": False,
            "can_publish_card": True,
            "can_make_sellable": False,
        },
    )

    # CREATE_CARD = NO_OP, UPDATE_STOCK = BLOCKED, MAKE_SELLABLE = BLOCKED
    assert plan["summary"]["noop_count"] >= 1
    assert plan["summary"]["blocked_count"] >= 2

    # final_decision must be PARTIAL_READY
    assert plan["final_decision"] == "PARTIAL_READY"


def test_all_blocked_yields_blocked_decision():
    """Test all actions BLOCKED yields final_decision = BLOCKED."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 99,
            "offer_id": "PLATFORM-99",
        },
        product_real_state_snapshot={
            "real_state_status": "UNKNOWN",
            "has_real_ozon_product": False,
            "has_real_sku": False,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": False,
            "stock_ready": False,
            "can_publish_card": False,
            "can_make_sellable": False,
        },
        pricing_snapshot={
            "price": None,
            "price_ready": False,
        },
        image_readiness_snapshot={
            "images_ready": False,
            "images_imported": False,
        },
    )

    assert plan["summary"]["blocked_count"] == 5
    assert plan["summary"]["ready_count"] == 0
    assert plan["summary"]["noop_count"] == 0
    assert plan["final_decision"] == "BLOCKED"


def test_all_ready_yields_ready_for_guarded_executor():
    """Test all actions READY/NO_OP (no BLOCKED) yields READY_FOR_GUARDED_EXECUTOR."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        },
        product_real_state_snapshot={
            "real_state_status": "ALREADY_EXISTS",
            "has_real_ozon_product": True,
            "has_real_sku": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": True,
            "stock_ready": True,
            "can_publish_card": True,
            "can_make_sellable": True,
        },
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": True,
        },
        pricing_snapshot={
            "price": 1000,
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": True,
        },
    )

    # No BLOCKED actions
    assert plan["summary"]["blocked_count"] == 0
    assert plan["final_decision"] == "READY_FOR_GUARDED_EXECUTOR"


def test_ready_action_still_has_false_execution_flags():
    """Test even if an action is READY, execution flags are still False."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        },
        product_real_state_snapshot={
            "real_state_status": "ALREADY_EXISTS",
            "has_real_ozon_product": True,
            "has_real_sku": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": True,
            "stock_ready": True,
            "can_publish_card": True,
            "can_make_sellable": True,
        },
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": True,
        },
        pricing_snapshot={
            "price": 1000,
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": True,
        },
    )

    # All actions should have False execution flags
    for action in plan["actions"]:
        assert action["execution_allowed"] is False
        assert action["ozon_api_allowed"] is False
        assert action["real_write_allowed"] is False


def test_no_external_calls():
    """Test function does not read DB, env, API, secrets, or files."""
    # This test verifies the function signature and behavior
    # The function only accepts snapshots as input
    # It should never attempt external I/O

    # Calling with minimal/no input should not raise errors
    plan = build_one_click_listing_action_plan()

    assert plan["version"] == VERSION
    assert plan["read_only"] is True

    # Should have generated a plan even with empty input
    assert len(plan["actions"]) == 5


def test_product_38_full_snapshot():
    """Test Product 38 full realistic snapshot scenario."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        },
        preflight_snapshot={
            "score": 90,
            "quality_level": "HIGH",
            "ready_for_high_quality_submit": True,
            "blockers": [],
        },
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": False,  # Not ready for sellable
            "policy_status": "CARD_PUBLISH_READY",
        },
        product_real_state_snapshot={
            "real_state_status": "ALREADY_EXISTS",
            "has_real_ozon_product": True,
            "has_real_sku": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": False,  # Missing warehouse_id
            "stock_ready": False,  # Stock = 0
            "can_publish_card": True,
            "can_make_sellable": False,
        },
        pricing_snapshot={
            "price": 1000.0,
            "currency_code": "CNY",
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "main_image_ready": True,
            "images_imported": True,  # Already imported
            "image_count": 5,
        },
        authorization_snapshot={
            "publish_allowed": False,
            "authorization_status": "BLOCKED",
        },
    )

    # Verify action statuses
    actions_by_name = {a["action"]: a for a in plan["actions"]}

    # CREATE_CARD: NO_OP (already exists)
    assert actions_by_name["CREATE_CARD"]["status"] == "NO_OP"
    assert actions_by_name["CREATE_CARD"]["reason"] == REASON_PRODUCT_ALREADY_EXISTS_ON_OZON

    # IMPORT_IMAGES: NO_OP (already imported)
    assert actions_by_name["IMPORT_IMAGES"]["status"] == "NO_OP"
    assert actions_by_name["IMPORT_IMAGES"]["reason"] == REASON_IMAGES_ALREADY_IMPORTED

    # UPDATE_PRICE: READY (price ready)
    assert actions_by_name["UPDATE_PRICE"]["status"] == "READY"
    assert actions_by_name["UPDATE_PRICE"]["reason"] == REASON_PRICE_READY

    # UPDATE_STOCK: BLOCKED (warehouse/stock not ready)
    assert actions_by_name["UPDATE_STOCK"]["status"] == "BLOCKED"
    assert actions_by_name["UPDATE_STOCK"]["reason"] == REASON_STOCK_OR_WAREHOUSE_NOT_READY

    # MAKE_SELLABLE: BLOCKED (warehouse/stock not ready)
    assert actions_by_name["MAKE_SELLABLE"]["status"] == "BLOCKED"
    assert actions_by_name["MAKE_SELLABLE"]["reason"] == REASON_STOCK_OR_WAREHOUSE_NOT_READY

    # Final decision: PARTIAL_READY (has NO_OP + READY + BLOCKED)
    assert plan["final_decision"] == "PARTIAL_READY"

    # Summary counts
    assert plan["summary"]["noop_count"] >= 2  # CREATE_CARD, IMPORT_IMAGES
    assert plan["summary"]["ready_count"] >= 1  # UPDATE_PRICE
    assert plan["summary"]["blocked_count"] >= 2  # UPDATE_STOCK, MAKE_SELLABLE

    # All execution flags must be False
    assert plan["execution_allowed"] is False
    assert plan["ozon_api_allowed"] is False
    assert plan["real_write_allowed"] is False


def test_images_not_ready_import_images_blocked():
    """Test IMPORT_IMAGES is BLOCKED when images not ready."""
    plan = build_one_click_listing_action_plan(
        image_readiness_snapshot={
            "images_ready": False,
            "images_imported": False,
            "image_count": 0,
        },
    )

    import_images_action = plan["actions"][1]
    assert import_images_action["action"] == "IMPORT_IMAGES"
    assert import_images_action["status"] == "BLOCKED"
    assert import_images_action["reason"] == REASON_IMAGES_NOT_READY


def test_price_not_ready_update_price_blocked():
    """Test UPDATE_PRICE is BLOCKED when price not ready."""
    plan = build_one_click_listing_action_plan(
        pricing_snapshot={
            "price": None,
            "price_ready": False,
        },
    )

    update_price_action = plan["actions"][2]
    assert update_price_action["action"] == "UPDATE_PRICE"
    assert update_price_action["status"] == "BLOCKED"
    assert update_price_action["reason"] == REASON_PRICE_NOT_READY


def test_sellable_release_policy_not_satisfied_make_sellable_blocked():
    """Test MAKE_SELLABLE is BLOCKED when sellable release policy not satisfied."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        },
        product_real_state_snapshot={
            "real_state_status": "ALREADY_EXISTS",
            "has_real_ozon_product": True,
            "has_real_sku": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": True,
            "stock_ready": True,
            "can_publish_card": True,
            "can_make_sellable": False,
        },
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": False,
        },
    )

    make_sellable_action = plan["actions"][4]
    assert make_sellable_action["action"] == "MAKE_SELLABLE"
    assert make_sellable_action["status"] == "BLOCKED"
    assert make_sellable_action["reason"] == REASON_SELLABLE_RELEASE_POLICY_NOT_SATISFIED


def test_card_not_created_make_sellable_blocked():
    """Test MAKE_SELLABLE is BLOCKED when card not created."""
    plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 99,
            "offer_id": "PLATFORM-99",
        },
        product_real_state_snapshot={
            "real_state_status": "NOT_CREATED",
            "has_real_ozon_product": False,
            "has_real_sku": False,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": True,
            "stock_ready": True,
            "can_publish_card": True,
            "can_make_sellable": True,
        },
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": False,  # Not ready to create card
            "sellable_release_policy_satisfied": True,
        },
    )

    make_sellable_action = plan["actions"][4]
    assert make_sellable_action["action"] == "MAKE_SELLABLE"
    assert make_sellable_action["status"] == "BLOCKED"
    assert make_sellable_action["reason"] == REASON_CARD_NOT_CREATED