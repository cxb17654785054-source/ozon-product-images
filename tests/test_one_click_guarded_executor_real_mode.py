# -*- coding: utf-8 -*-
"""Tests for C5 One-Click Guarded Executor Real-Mode Skeleton.

Test coverage:
1. version / mode correct
2. NO_OP -> SKIPPED_NO_OP
3. READY -> LOCKED_WAITING_FOR_AUTHORIZATION
4. BLOCKED -> BLOCKED
5. invalid plan safety block
6. Product 38 CREATE_CARD is skipped
7. Product 38 UPDATE_PRICE is locked waiting for authorization
8. Product 38 UPDATE_STOCK / MAKE_SELLABLE remain BLOCKED
9. Top-level execution_allowed / ozon_api_allowed / real_write_allowed all False
10. Per-step execution_allowed / ozon_api_allowed / real_write_allowed all False
11. Per-step attempted / executed all False
12. All would flags all False
13. No Ozon / stock / price / image / warehouse / publish calls
"""
from __future__ import annotations

import pytest

from app.services.one_click_guarded_executor_real_mode import (
    build_one_click_guarded_executor_real_mode,
    VERSION,
    EXECUTOR_STATUS_SKIPPED_NO_OP,
    EXECUTOR_STATUS_LOCKED_WAITING_FOR_AUTHORIZATION,
    EXECUTOR_STATUS_BLOCKED,
    EXECUTOR_STATUS_REAL_MODE_INVALID_PLAN_BLOCKED,
    EXPECTED_PLAN_VERSION,
)
from app.services.one_click_listing_action_plan import build_one_click_listing_action_plan


# === Test 1: version / mode correct ===

def test_version_and_mode_correct():
    """Test version is correct and mode is real_mode_locked."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    assert result["version"] == VERSION
    assert result["mode"] == "real_mode_locked"
    assert result["read_only"] is True


# === Test 2: NO_OP -> SKIPPED_NO_OP ===

def test_no_op_mapped_to_skipped_no_op():
    """Test NO_OP action is mapped to SKIPPED_NO_OP."""
    action_plan = build_one_click_listing_action_plan(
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

    result = build_one_click_guarded_executor_real_mode(action_plan)

    # CREATE_CARD should be NO_OP -> SKIPPED_NO_OP
    create_card_step = next(s for s in result["steps"] if s["action"] == "CREATE_CARD")
    assert create_card_step["plan_status"] == "NO_OP"
    assert create_card_step["executor_status"] == EXECUTOR_STATUS_SKIPPED_NO_OP


# === Test 3: READY -> LOCKED_WAITING_FOR_AUTHORIZATION ===

def test_ready_mapped_to_locked_waiting_for_authorization():
    """Test READY action is mapped to LOCKED_WAITING_FOR_AUTHORIZATION."""
    action_plan = build_one_click_listing_action_plan(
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
        pricing_snapshot={
            "price": 1000.0,
            "price_ready": True,
        },
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    # UPDATE_PRICE should be READY -> LOCKED_WAITING_FOR_AUTHORIZATION
    update_price_step = next(s for s in result["steps"] if s["action"] == "UPDATE_PRICE")
    assert update_price_step["plan_status"] == "READY"
    assert update_price_step["executor_status"] == EXECUTOR_STATUS_LOCKED_WAITING_FOR_AUTHORIZATION


# === Test 4: BLOCKED -> BLOCKED ===

def test_blocked_remains_blocked():
    """Test BLOCKED action remains BLOCKED."""
    action_plan = build_one_click_listing_action_plan(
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
            "can_make_sellable": False,
        },
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    # UPDATE_STOCK should be BLOCKED
    update_stock_step = next(s for s in result["steps"] if s["action"] == "UPDATE_STOCK")
    assert update_stock_step["plan_status"] == "BLOCKED"
    assert update_stock_step["executor_status"] == EXECUTOR_STATUS_BLOCKED

    # MAKE_SELLABLE should be BLOCKED
    make_sellable_step = next(s for s in result["steps"] if s["action"] == "MAKE_SELLABLE")
    assert make_sellable_step["plan_status"] == "BLOCKED"
    assert make_sellable_step["executor_status"] == EXECUTOR_STATUS_BLOCKED


# === Test 5: invalid plan safety block ===

def test_invalid_plan_safety_block():
    """Test invalid plan returns REAL_MODE_INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_real_mode(None)

    assert result["final_decision"]["decision"] == "REAL_MODE_INVALID_PLAN_BLOCKED"
    assert result["final_decision"]["execution_allowed"] is False
    assert result["steps"] == []
    assert result["summary"]["total"] == 0


def test_invalid_plan_version_safety_block():
    """Test invalid plan version returns REAL_MODE_INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_real_mode({
        "version": "wrong_version",
        "actions": [],
    })

    assert result["final_decision"]["decision"] == "REAL_MODE_INVALID_PLAN_BLOCKED"
    assert "PLAN_VERSION_MISMATCH" in result["final_decision"]["reason"]


def test_invalid_actions_count_safety_block():
    """Test invalid actions count returns REAL_MODE_INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_real_mode({
        "version": EXPECTED_PLAN_VERSION,
        "actions": [
            {"action": "CREATE_CARD", "status": "READY", "reason": "test"},
        ],
    })

    assert result["final_decision"]["decision"] == "REAL_MODE_INVALID_PLAN_BLOCKED"
    assert "ACTIONS_COUNT_MISMATCH" in result["final_decision"]["reason"]


def test_invalid_action_status_safety_block():
    """Test invalid action status returns REAL_MODE_INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_real_mode({
        "version": EXPECTED_PLAN_VERSION,
        "actions": [
            {"action": "CREATE_CARD", "status": "UNKNOWN", "reason": "test"},
            {"action": "IMPORT_IMAGES", "status": "READY", "reason": "test"},
            {"action": "UPDATE_PRICE", "status": "READY", "reason": "test"},
            {"action": "UPDATE_STOCK", "status": "READY", "reason": "test"},
            {"action": "MAKE_SELLABLE", "status": "READY", "reason": "test"},
        ],
    })

    assert result["final_decision"]["decision"] == "REAL_MODE_INVALID_PLAN_BLOCKED"
    assert "INVALID_ACTION_STATUS" in result["final_decision"]["reason"]


# === Test 6: Product 38 CREATE_CARD is skipped ===

def test_product_38_create_card_skipped():
    """Test Product 38 CREATE_CARD is SKIPPED_NO_OP (already exists)."""
    action_plan = build_one_click_listing_action_plan(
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
            "can_make_sellable": False,
        },
        pricing_snapshot={
            "price": 735.0,
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": True,
        },
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    create_card_step = next(s for s in result["steps"] if s["action"] == "CREATE_CARD")
    assert create_card_step["executor_status"] == EXECUTOR_STATUS_SKIPPED_NO_OP
    assert create_card_step["attempted"] is False
    assert create_card_step["executed"] is False


# === Test 7: Product 38 UPDATE_PRICE is locked waiting for authorization ===

def test_product_38_update_price_locked_waiting():
    """Test Product 38 UPDATE_PRICE is LOCKED_WAITING_FOR_AUTHORIZATION."""
    action_plan = build_one_click_listing_action_plan(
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
            "can_make_sellable": False,
        },
        pricing_snapshot={
            "price": 735.0,
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": True,
        },
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    update_price_step = next(s for s in result["steps"] if s["action"] == "UPDATE_PRICE")
    assert update_price_step["executor_status"] == EXECUTOR_STATUS_LOCKED_WAITING_FOR_AUTHORIZATION
    assert update_price_step["attempted"] is False
    assert update_price_step["executed"] is False


# === Test 8: Product 38 UPDATE_STOCK / MAKE_SELLABLE remain BLOCKED ===

def test_product_38_update_stock_make_sellable_blocked():
    """Test Product 38 UPDATE_STOCK and MAKE_SELLABLE remain BLOCKED."""
    action_plan = build_one_click_listing_action_plan(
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
            "can_make_sellable": False,
        },
        pricing_snapshot={
            "price": 735.0,
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": True,
        },
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    update_stock_step = next(s for s in result["steps"] if s["action"] == "UPDATE_STOCK")
    assert update_stock_step["executor_status"] == EXECUTOR_STATUS_BLOCKED

    make_sellable_step = next(s for s in result["steps"] if s["action"] == "MAKE_SELLABLE")
    assert make_sellable_step["executor_status"] == EXECUTOR_STATUS_BLOCKED


# === Test 9: Top-level execution flags all False ===

def test_top_level_execution_flags_all_false():
    """Test top-level execution_allowed / ozon_api_allowed / real_write_allowed all False."""
    action_plan = build_one_click_listing_action_plan(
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
            "can_make_sellable": True,
        },
        pricing_snapshot={
            "price": 735.0,
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": True,
        },
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": True,
        },
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    assert result["execution_allowed"] is False
    assert result["ozon_api_allowed"] is False
    assert result["real_write_allowed"] is False
    assert result["final_decision"]["execution_allowed"] is False
    assert result["final_decision"]["ozon_api_allowed"] is False
    assert result["final_decision"]["real_write_allowed"] is False


# === Test 10: Per-step execution flags all False ===

def test_per_step_execution_flags_all_false():
    """Test each step's execution_allowed / ozon_api_allowed / real_write_allowed all False."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    for step in result["steps"]:
        assert step["execution_allowed"] is False
        assert step["ozon_api_allowed"] is False
        assert step["real_write_allowed"] is False


# === Test 11: Per-step attempted / executed all False ===

def test_per_step_attempted_executed_all_false():
    """Test each step's attempted / executed all False."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    for step in result["steps"]:
        assert step["attempted"] is False
        assert step["executed"] is False


# === Test 12: All would flags all False ===

def test_all_would_flags_all_false():
    """Test all would flags are False at top level and per step."""
    action_plan = build_one_click_listing_action_plan(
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
            "can_make_sellable": True,
        },
        pricing_snapshot={
            "price": 735.0,
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": True,
        },
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": True,
        },
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    # Top-level would flags
    assert result["safety"]["would_publish"] is False
    assert result["safety"]["would_update_price"] is False
    assert result["safety"]["would_update_stock"] is False
    assert result["safety"]["would_import_images"] is False
    assert result["safety"]["would_create_card"] is False
    assert result["safety"]["would_make_sellable"] is False

    # Per-step would flags
    for step in result["steps"]:
        assert step["would_publish"] is False
        assert step["would_update_price"] is False
        assert step["would_update_stock"] is False
        assert step["would_import_images"] is False
        assert step["would_create_card"] is False
        assert step["would_make_sellable"] is False


# === Test 13: No Ozon / stock / price / image / warehouse / publish calls ===

def test_no_ozon_stock_price_image_warehouse_publish_calls():
    """Test function does not call Ozon / stock / price / image / warehouse / publish."""
    # This is a design contract test - the function is pure
    # It only reads the input dict and returns a new dict
    # No side effects, no external calls

    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    # Verify result is valid
    assert result["version"] == VERSION
    assert result["read_only"] is True
    assert result["mode"] == "real_mode_locked"

    # Safety flags should all be True (no writes/calls)
    assert result["safety"]["no_ozon_api_call"] is True
    assert result["safety"]["no_stock_write"] is True
    assert result["safety"]["no_price_write"] is True
    assert result["safety"]["no_image_import"] is True
    assert result["safety"]["no_publish"] is True
    assert result["safety"]["no_warehouse_write"] is True


# === Additional coverage tests ===

def test_product_38_full_snapshot_real_mode_skeleton():
    """Test Product 38 full realistic snapshot for real-mode skeleton."""
    action_plan = build_one_click_listing_action_plan(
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
            "sellable_release_policy_satisfied": False,
            "policy_status": "CARD_PUBLISH_READY",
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
        pricing_snapshot={
            "price": 735.0,
            "currency_code": "CNY",
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "main_image_ready": True,
            "images_imported": True,
            "image_count": 5,
        },
        authorization_snapshot={
            "publish_allowed": False,
            "authorization_status": "BLOCKED",
        },
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    # Verify action statuses
    steps_by_name = {s["action"]: s for s in result["steps"]}

    # CREATE_CARD: NO_OP -> SKIPPED_NO_OP (already exists)
    assert steps_by_name["CREATE_CARD"]["executor_status"] == EXECUTOR_STATUS_SKIPPED_NO_OP

    # IMPORT_IMAGES: NO_OP -> SKIPPED_NO_OP (already imported)
    assert steps_by_name["IMPORT_IMAGES"]["executor_status"] == EXECUTOR_STATUS_SKIPPED_NO_OP

    # UPDATE_PRICE: READY -> LOCKED_WAITING_FOR_AUTHORIZATION (price ready)
    assert steps_by_name["UPDATE_PRICE"]["executor_status"] == EXECUTOR_STATUS_LOCKED_WAITING_FOR_AUTHORIZATION

    # UPDATE_STOCK: BLOCKED (warehouse/stock not ready)
    assert steps_by_name["UPDATE_STOCK"]["executor_status"] == EXECUTOR_STATUS_BLOCKED

    # MAKE_SELLABLE: BLOCKED (warehouse/stock not ready)
    assert steps_by_name["MAKE_SELLABLE"]["executor_status"] == EXECUTOR_STATUS_BLOCKED

    # Final decision: PARTIAL_READY_LOCKED
    assert result["final_decision"]["decision"] == "REAL_MODE_PARTIAL_READY_LOCKED"
    assert result["final_decision"]["execution_allowed"] is False

    # Summary counts
    assert result["summary"]["skipped_noop_count"] >= 2  # CREATE_CARD, IMPORT_IMAGES
    assert result["summary"]["locked_ready_count"] >= 1  # UPDATE_PRICE
    assert result["summary"]["blocked_count"] >= 2  # UPDATE_STOCK, MAKE_SELLABLE


def test_all_no_op_scenario():
    """Test all NO_OP scenario."""
    result = build_one_click_guarded_executor_real_mode({
        "version": EXPECTED_PLAN_VERSION,
        "product_identity": {"product_id": 1},
        "actions": [
            {"action": "CREATE_CARD", "status": "NO_OP", "reason": "test"},
            {"action": "IMPORT_IMAGES", "status": "NO_OP", "reason": "test"},
            {"action": "UPDATE_PRICE", "status": "NO_OP", "reason": "test"},
            {"action": "UPDATE_STOCK", "status": "NO_OP", "reason": "test"},
            {"action": "MAKE_SELLABLE", "status": "NO_OP", "reason": "test"},
        ],
    })

    assert result["final_decision"]["decision"] == "REAL_MODE_ALL_NO_OP"
    assert result["summary"]["skipped_noop_count"] == 5
    assert result["summary"]["locked_ready_count"] == 0
    assert result["summary"]["blocked_count"] == 0


def test_all_ready_locked_scenario():
    """Test all READY scenario - all locked."""
    result = build_one_click_guarded_executor_real_mode({
        "version": EXPECTED_PLAN_VERSION,
        "product_identity": {"product_id": 1},
        "actions": [
            {"action": "CREATE_CARD", "status": "READY", "reason": "test"},
            {"action": "IMPORT_IMAGES", "status": "READY", "reason": "test"},
            {"action": "UPDATE_PRICE", "status": "READY", "reason": "test"},
            {"action": "UPDATE_STOCK", "status": "READY", "reason": "test"},
            {"action": "MAKE_SELLABLE", "status": "READY", "reason": "test"},
        ],
    })

    assert result["final_decision"]["decision"] == "REAL_MODE_READY_BUT_LOCKED"
    assert result["summary"]["locked_ready_count"] == 5
    assert result["final_decision"]["execution_allowed"] is False


def test_all_blocked_scenario():
    """Test all BLOCKED scenario."""
    result = build_one_click_guarded_executor_real_mode({
        "version": EXPECTED_PLAN_VERSION,
        "product_identity": {"product_id": 1},
        "actions": [
            {"action": "CREATE_CARD", "status": "BLOCKED", "reason": "test"},
            {"action": "IMPORT_IMAGES", "status": "BLOCKED", "reason": "test"},
            {"action": "UPDATE_PRICE", "status": "BLOCKED", "reason": "test"},
            {"action": "UPDATE_STOCK", "status": "BLOCKED", "reason": "test"},
            {"action": "MAKE_SELLABLE", "status": "BLOCKED", "reason": "test"},
        ],
    })

    assert result["final_decision"]["decision"] == "REAL_MODE_BLOCKED_DO_NOT_EXECUTE"
    assert result["summary"]["blocked_count"] == 5


def test_product_identity_preserved():
    """Test product identity from action_plan is preserved in result."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 42,
            "offer_id": "test-offer-42",
            "ozon_product_id": 99999,
            "sku": 88888,
        },
        product_real_state_snapshot={
            "real_state_status": "ALREADY_EXISTS",
            "has_real_ozon_product": True,
            "has_real_sku": True,
        },
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    assert result["product_identity"]["product_id"] == 42
    assert result["product_identity"]["offer_id"] == "test-offer-42"
    assert result["product_identity"]["ozon_product_id"] == 99999
    assert result["product_identity"]["sku"] == 88888


def test_source_plan_version_preserved():
    """Test source plan version is preserved in result."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    result = build_one_click_guarded_executor_real_mode(action_plan)

    assert result["source_plan_version"] == EXPECTED_PLAN_VERSION


def test_authorization_snapshot_not_used():
    """Test authorization_snapshot is accepted but not used in locked skeleton."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    # Even with authorization_snapshot, result should still be locked
    result = build_one_click_guarded_executor_real_mode(
        action_plan,
        authorization_snapshot={
            "publish_allowed": True,
            "authorization_status": "AUTHORIZED",
        },
    )

    # All execution flags should still be False
    assert result["execution_allowed"] is False
    assert result["ozon_api_allowed"] is False
    assert result["real_write_allowed"] is False

    for step in result["steps"]:
        assert step["execution_allowed"] is False
        assert step["attempted"] is False
        assert step["executed"] is False
