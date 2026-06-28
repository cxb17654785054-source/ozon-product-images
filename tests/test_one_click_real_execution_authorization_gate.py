# -*- coding: utf-8 -*-
"""Tests for C6 One-Click Real Execution Authorization Gate.

Test coverage:
1. No authorization_request: default block
2. Missing explicit_operator_confirmation: block
3. Product identity mismatch: block
4. Empty requested_actions: safe no-op or block
5. Unknown action in requested_actions: block
6. BLOCKED action in requested_actions: block
7. UPDATE_STOCK blocked for current stage
8. MAKE_SELLABLE blocked for current stage
9. READY action locked waiting for stage enablement
10. NO_OP action: safe skip, no write
11. All top-level execution flags False
12. All would flags False
13. No Ozon / stock / price / image / warehouse / publish calls
14. Invalid plan / invalid real_mode_plan: safe block, no exception
"""
from __future__ import annotations

import pytest

from app.services.one_click_real_execution_authorization_gate import (
    build_one_click_real_execution_authorization_gate,
    VERSION,
    AUTH_STATUS_NOT_REQUESTED,
    AUTH_STATUS_MISSING_OPERATOR_CONFIRMATION,
    AUTH_STATUS_PRODUCT_IDENTITY_MISMATCH,
    AUTH_STATUS_INVALID_ACTION_REQUESTED,
    AUTH_STATUS_BLOCKED_ACTION_REQUESTED,
    AUTH_STATUS_STOCK_ACTION_NOT_AUTHORIZED,
    AUTH_STATUS_SELLABLE_ACTION_NOT_AUTHORIZED,
    AUTH_STATUS_READY_ACTION_LOCKED,
    AUTH_STATUS_NO_OP_SAFE_SKIP,
    AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED,
    AUTH_STATUS_REAL_EXECUTION_STAGE_LOCKED,
    AUTH_STATUS_INVALID_PLAN_BLOCKED,
    EXPECTED_PLAN_VERSION,
    EXPECTED_REAL_MODE_VERSION,
)
from app.services.one_click_listing_action_plan import build_one_click_listing_action_plan
from app.services.one_click_guarded_executor_real_mode import (
    build_one_click_guarded_executor_real_mode,
    VERSION as REAL_MODE_VERSION,
)


# === Test 1: No authorization_request: default block ===

def test_no_authorization_request_default_block():
    """Test no authorization_request results in NOT_REQUESTED and block."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request=None,
    )

    assert result["version"] == VERSION
    assert result["authorization_status"] == AUTH_STATUS_NOT_REQUESTED
    assert result["execution_allowed"] is False
    assert result["final_decision"]["decision"] == AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED
    assert result["allowed_actions"] == []


# === Test 2: Missing explicit_operator_confirmation: block ===

def test_missing_explicit_operator_confirmation_block():
    """Test missing explicit_operator_confirmation results in block."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            # Missing explicit_operator_confirmation
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_MISSING_OPERATOR_CONFIRMATION
    assert result["execution_allowed"] is False
    assert result["allowed_actions"] == []


def test_explicit_operator_confirmation_false_block():
    """Test explicit_operator_confirmation=False results in block."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": False,
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_MISSING_OPERATOR_CONFIRMATION
    assert result["execution_allowed"] is False


# === Test 3: Product identity mismatch: block ===

def test_product_id_mismatch_block():
    """Test product_id mismatch results in PRODUCT_IDENTITY_MISMATCH."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
        },
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 999,  # Mismatch
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_PRODUCT_IDENTITY_MISMATCH
    assert result["execution_allowed"] is False


def test_offer_id_mismatch_block():
    """Test offer_id mismatch results in PRODUCT_IDENTITY_MISMATCH."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "PLATFORM-38",
        },
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 38,
            "offer_id": "WRONG-OFFER",  # Mismatch
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_PRODUCT_IDENTITY_MISMATCH
    assert result["execution_allowed"] is False


# === Test 4: Empty requested_actions: safe no-op or block ===

def test_empty_requested_actions_block():
    """Test empty requested_actions results in NOT_AUTHORIZED."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "requested_actions": [],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED
    assert result["execution_allowed"] is False
    assert result["allowed_actions"] == []
    assert result["blocked_actions"] == []


# === Test 5: Unknown action in requested_actions: block ===

def test_unknown_action_requested_block():
    """Test unknown action in requested_actions results in INVALID_ACTION_REQUESTED."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "requested_actions": ["UNKNOWN_ACTION"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_REAL_EXECUTION_STAGE_LOCKED
    assert "UNKNOWN_ACTION" in result["blocked_actions"]

    decision = next(d for d in result["action_decisions"] if d["action"] == "UNKNOWN_ACTION")
    assert decision["authorization_status"] == AUTH_STATUS_INVALID_ACTION_REQUESTED
    assert decision["execution_allowed"] is False


# === Test 6: BLOCKED action in requested_actions: block ===

def test_blocked_action_requested_block():
    """Test BLOCKED action in requested_actions results in BLOCKED_ACTION_REQUESTED."""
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
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 38,
            "requested_actions": ["UPDATE_STOCK"],
            "explicit_operator_confirmation": True,
        },
    )

    decision = next(d for d in result["action_decisions"] if d["action"] == "UPDATE_STOCK")
    assert decision["authorization_status"] == AUTH_STATUS_BLOCKED_ACTION_REQUESTED
    assert decision["execution_allowed"] is False


# === Test 7: UPDATE_STOCK blocked for current stage ===

def test_update_stock_blocked_for_current_stage():
    """Test UPDATE_STOCK is blocked for current stage even if READY in plan."""
    # Create a scenario where UPDATE_STOCK would be READY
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
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": True,
        },
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 38,
            "requested_actions": ["UPDATE_STOCK"],
            "explicit_operator_confirmation": True,
        },
    )

    decision = next(d for d in result["action_decisions"] if d["action"] == "UPDATE_STOCK")
    assert decision["authorization_status"] == AUTH_STATUS_STOCK_ACTION_NOT_AUTHORIZED
    assert decision["execution_allowed"] is False
    assert "UPDATE_STOCK" in result["blocked_actions"]


# === Test 8: MAKE_SELLABLE blocked for current stage ===

def test_make_sellable_blocked_for_current_stage():
    """Test MAKE_SELLABLE is blocked for current stage even if READY in plan."""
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
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": True,
        },
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 38,
            "requested_actions": ["MAKE_SELLABLE"],
            "explicit_operator_confirmation": True,
        },
    )

    decision = next(d for d in result["action_decisions"] if d["action"] == "MAKE_SELLABLE")
    assert decision["authorization_status"] == AUTH_STATUS_SELLABLE_ACTION_NOT_AUTHORIZED
    assert decision["execution_allowed"] is False
    assert "MAKE_SELLABLE" in result["blocked_actions"]


# === Test 9: READY action locked waiting for stage enablement ===

def test_ready_action_locked_waiting_for_stage_enablement():
    """Test READY action is locked waiting for stage enablement."""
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
            "price": 735.0,
            "price_ready": True,
        },
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 38,
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    decision = next(d for d in result["action_decisions"] if d["action"] == "UPDATE_PRICE")
    assert decision["authorization_status"] == AUTH_STATUS_READY_ACTION_LOCKED
    assert decision["execution_allowed"] is False
    assert "UPDATE_PRICE" in result["blocked_actions"]


# === Test 10: NO_OP action: safe skip, no write ===

def test_no_op_action_safe_skip_no_write():
    """Test NO_OP action can be safe skip but no write."""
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
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 38,
            "requested_actions": ["CREATE_CARD"],
            "explicit_operator_confirmation": True,
        },
    )

    decision = next(d for d in result["action_decisions"] if d["action"] == "CREATE_CARD")
    assert decision["authorization_status"] == AUTH_STATUS_NO_OP_SAFE_SKIP
    assert decision["execution_allowed"] is False
    assert decision.get("safe_skip") is True
    assert decision.get("would_write") is False

    # CREATE_CARD should be in allowed_actions for safe skip
    assert "CREATE_CARD" in result["allowed_actions"]


# === Test 11: All top-level execution flags False ===

def test_all_top_level_execution_flags_false():
    """Test all top-level execution_allowed / ozon_api_allowed / real_write_allowed False."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["execution_allowed"] is False
    assert result["ozon_api_allowed"] is False
    assert result["real_write_allowed"] is False
    assert result["final_decision"]["execution_allowed"] is False
    assert result["final_decision"]["ozon_api_allowed"] is False
    assert result["final_decision"]["real_write_allowed"] is False


# === Test 12: All would flags False ===

def test_all_would_flags_false():
    """Test all would flags are False."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["safety"]["would_create_card"] is False
    assert result["safety"]["would_import_images"] is False
    assert result["safety"]["would_update_price"] is False
    assert result["safety"]["would_update_stock"] is False
    assert result["safety"]["would_make_sellable"] is False
    assert result["safety"]["would_publish"] is False


# === Test 13: No Ozon / stock / price / image / warehouse / publish calls ===

def test_no_external_calls():
    """Test function does not call Ozon / stock / price / image / warehouse / publish."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["safety"]["no_ozon_api_call"] is True
    assert result["safety"]["no_stock_write"] is True
    assert result["safety"]["no_price_write"] is True
    assert result["safety"]["no_image_import"] is True
    assert result["safety"]["no_publish"] is True
    assert result["safety"]["no_warehouse_write"] is True


# === Test 14: Invalid plan / invalid real_mode_plan: safe block ===

def test_invalid_action_plan_safe_block():
    """Test invalid action_plan results in safe block without exception."""
    result = build_one_click_real_execution_authorization_gate(
        action_plan=None,
        real_mode_plan={"version": REAL_MODE_VERSION},
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_INVALID_PLAN_BLOCKED
    assert result["execution_allowed"] is False


def test_invalid_real_mode_plan_safe_block():
    """Test invalid real_mode_plan results in safe block without exception."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=None,
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_INVALID_PLAN_BLOCKED
    assert result["execution_allowed"] is False


def test_invalid_action_plan_version_safe_block():
    """Test invalid action_plan version results in safe block."""
    result = build_one_click_real_execution_authorization_gate(
        action_plan={"version": "wrong_version", "actions": []},
        real_mode_plan={"version": REAL_MODE_VERSION},
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_INVALID_PLAN_BLOCKED


def test_invalid_real_mode_plan_version_safe_block():
    """Test invalid real_mode_plan version results in safe block."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan={"version": "wrong_version"},
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["authorization_status"] == AUTH_STATUS_INVALID_PLAN_BLOCKED


# === Additional coverage tests ===

def test_product_38_full_authorization_gate():
    """Test Product 38 full authorization gate scenario."""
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
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 38,
            "requested_actions": ["CREATE_CARD", "UPDATE_PRICE", "UPDATE_STOCK"],
            "explicit_operator_confirmation": True,
        },
    )

    # Check action decisions
    decisions_by_action = {d["action"]: d for d in result["action_decisions"]}

    # CREATE_CARD: NO_OP -> safe skip
    assert decisions_by_action["CREATE_CARD"]["authorization_status"] == AUTH_STATUS_NO_OP_SAFE_SKIP
    assert decisions_by_action["CREATE_CARD"]["execution_allowed"] is False

    # UPDATE_PRICE: READY -> locked
    assert decisions_by_action["UPDATE_PRICE"]["authorization_status"] == AUTH_STATUS_READY_ACTION_LOCKED
    assert decisions_by_action["UPDATE_PRICE"]["execution_allowed"] is False

    # UPDATE_STOCK: BLOCKED
    assert decisions_by_action["UPDATE_STOCK"]["authorization_status"] == AUTH_STATUS_BLOCKED_ACTION_REQUESTED
    assert decisions_by_action["UPDATE_STOCK"]["execution_allowed"] is False

    # Overall
    assert result["execution_allowed"] is False
    assert result["authorization_status"] == AUTH_STATUS_REAL_EXECUTION_STAGE_LOCKED


def test_all_no_op_allowed_as_safe_skip():
    """Test all NO_OP actions allowed as safe skip."""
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
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": True,
        },
        pricing_snapshot={
            "price": 735.0,
            "price_ready": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": False,
            "stock_ready": False,
            "can_make_sellable": False,
        },
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 38,
            "requested_actions": ["CREATE_CARD", "IMPORT_IMAGES"],
            "explicit_operator_confirmation": True,
        },
    )

    # Both CREATE_CARD and IMPORT_IMAGES should be NO_OP safe skip
    for action in ["CREATE_CARD", "IMPORT_IMAGES"]:
        decision = next(d for d in result["action_decisions"] if d["action"] == action)
        assert decision["authorization_status"] == AUTH_STATUS_NO_OP_SAFE_SKIP
        assert decision["execution_allowed"] is False

    # Overall status should be NO_OP safe skip
    assert result["authorization_status"] == AUTH_STATUS_NO_OP_SAFE_SKIP
    assert result["execution_allowed"] is False


def test_mixed_actions_with_blocked():
    """Test mixed actions including BLOCKED results in stage locked."""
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
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": True,
        },
        pricing_snapshot={
            "price": 735.0,
            "price_ready": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": False,
            "stock_ready": False,
            "can_make_sellable": False,
        },
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "product_id": 38,
            "requested_actions": ["CREATE_CARD", "UPDATE_PRICE", "UPDATE_STOCK", "MAKE_SELLABLE"],
            "explicit_operator_confirmation": True,
        },
    )

    # CREATE_CARD: NO_OP -> allowed (safe skip)
    # UPDATE_PRICE: READY -> locked
    # UPDATE_STOCK: BLOCKED
    # MAKE_SELLABLE: BLOCKED
    assert "CREATE_CARD" in result["allowed_actions"]
    assert "UPDATE_PRICE" in result["blocked_actions"]
    assert "UPDATE_STOCK" in result["blocked_actions"]
    assert "MAKE_SELLABLE" in result["blocked_actions"]

    assert result["authorization_status"] == AUTH_STATUS_REAL_EXECUTION_STAGE_LOCKED
    assert result["execution_allowed"] is False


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
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request=None,
    )

    assert result["product_identity"]["product_id"] == 42
    assert result["product_identity"]["offer_id"] == "test-offer-42"
    assert result["product_identity"]["ozon_product_id"] == 99999
    assert result["product_identity"]["sku"] == 88888


def test_read_only_always_true():
    """Test read_only is always True."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request={
            "requested_actions": ["UPDATE_PRICE"],
            "explicit_operator_confirmation": True,
        },
    )

    assert result["read_only"] is True


def test_version_correct():
    """Test version is correct."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 38},
    )
    real_mode_plan = build_one_click_guarded_executor_real_mode(action_plan)

    result = build_one_click_real_execution_authorization_gate(
        action_plan=action_plan,
        real_mode_plan=real_mode_plan,
        authorization_request=None,
    )

    assert result["version"] == VERSION
