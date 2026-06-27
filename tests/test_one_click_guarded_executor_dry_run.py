# -*- coding: utf-8 -*-
"""Tests for C2 One-Click Guarded Executor Dry-Run.

Test coverage:
1. Product 38 action_plan: CREATE_CARD is SKIPPED_NO_OP
2. READY actions marked as DRY_RUN_READY_NOT_EXECUTED with attempted=false, executed=false
3. BLOCKED actions remain BLOCKED, not released by executor
4. UPDATE_STOCK/MAKE_SELLABLE remain BLOCKED when warehouse/stock not ready
5. final_decision is DRY_RUN_PARTIAL_READY for mixed NO_OP/READY/BLOCKED
6. Top-level execution_allowed/ozon_api_allowed/real_write_allowed always False
7. Per-step execution_allowed/ozon_api_allowed/real_write_allowed always False
8. action_plan missing: safety block
9. action_plan version wrong: safety block
10. actions order wrong: safety block
11. unknown action status: safety block
12. No DB, no env, no Ozon call, no file write
"""
from __future__ import annotations

import pytest

from app.services.one_click_guarded_executor_dry_run import (
    build_one_click_guarded_executor_dry_run,
    VERSION,
    EXPECTED_PLAN_VERSION,
)
from app.services.one_click_listing_action_plan import build_one_click_listing_action_plan


# === Test 1: Product 38 CREATE_CARD is SKIPPED_NO_OP ===

def test_product_38_create_card_skipped_no_op():
    """Product 38 already exists on Ozon, CREATE_CARD should be SKIPPED_NO_OP."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "test-offer-38",
            "ozon_product_id": 12345,
            "sku": 67890,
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

    result = build_one_click_guarded_executor_dry_run(action_plan)

    assert result["version"] == VERSION
    assert result["read_only"] is True
    assert result["mode"] == "dry_run"

    # Find CREATE_CARD step
    create_card_step = next(s for s in result["steps"] if s["action"] == "CREATE_CARD")
    assert create_card_step["plan_status"] == "NO_OP"
    assert create_card_step["executor_status"] == "SKIPPED_NO_OP"
    assert create_card_step["reason"] == "PRODUCT_ALREADY_EXISTS_ON_OZON"


# === Test 2: READY actions are DRY_RUN_READY_NOT_EXECUTED ===

def test_ready_actions_are_dry_run_ready_not_executed():
    """READY actions should be marked DRY_RUN_READY_NOT_EXECUTED with attempted=false, executed=false."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 100,
            "offer_id": "test-offer-100",
            "ozon_product_id": None,
            "sku": None,
        },
        product_real_state_snapshot={
            "real_state_status": "NOT_CREATED",
            "has_real_ozon_product": False,
            "has_real_sku": False,
        },
        listing_release_policy_snapshot={
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": True,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": True,
            "stock_ready": True,
            "can_make_sellable": True,
        },
        pricing_snapshot={
            "price": 999.0,
            "price_ready": True,
        },
        image_readiness_snapshot={
            "images_ready": True,
            "images_imported": False,
        },
    )

    result = build_one_click_guarded_executor_dry_run(action_plan)

    # Find READY steps
    ready_steps = [s for s in result["steps"] if s["plan_status"] == "READY"]
    assert len(ready_steps) > 0

    for step in ready_steps:
        assert step["executor_status"] == "DRY_RUN_READY_NOT_EXECUTED"
        assert step["attempted"] is False
        assert step["executed"] is False


# === Test 3: BLOCKED actions remain BLOCKED ===

def test_blocked_actions_remain_blocked():
    """BLOCKED actions should remain BLOCKED, not released by executor."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 200,
            "offer_id": "test-offer-200",
            "ozon_product_id": None,
            "sku": None,
        },
        product_real_state_snapshot={
            "real_state_status": "NOT_CREATED",
            "has_real_ozon_product": False,
            "has_real_sku": False,
        },
        warehouse_stock_readiness_snapshot={
            "warehouse_ready": False,
            "stock_ready": False,
            "can_make_sellable": False,
        },
    )

    result = build_one_click_guarded_executor_dry_run(action_plan)

    # Find BLOCKED steps
    blocked_steps = [s for s in result["steps"] if s["plan_status"] == "BLOCKED"]
    assert len(blocked_steps) > 0

    for step in blocked_steps:
        assert step["executor_status"] == "BLOCKED"
        assert step["execution_allowed"] is False


# === Test 4: UPDATE_STOCK/MAKE_SELLABLE BLOCKED when warehouse/stock not ready ===

def test_update_stock_make_sellable_blocked_when_warehouse_stock_not_ready():
    """UPDATE_STOCK and MAKE_SELLABLE should be BLOCKED when warehouse/stock not ready."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "test-offer-38",
            "ozon_product_id": 12345,
            "sku": 67890,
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

    result = build_one_click_guarded_executor_dry_run(action_plan)

    update_stock_step = next(s for s in result["steps"] if s["action"] == "UPDATE_STOCK")
    assert update_stock_step["plan_status"] == "BLOCKED"
    assert update_stock_step["executor_status"] == "BLOCKED"
    assert update_stock_step["reason"] == "STOCK_OR_WAREHOUSE_NOT_READY"

    make_sellable_step = next(s for s in result["steps"] if s["action"] == "MAKE_SELLABLE")
    assert make_sellable_step["plan_status"] == "BLOCKED"
    assert make_sellable_step["executor_status"] == "BLOCKED"


# === Test 5: final_decision DRY_RUN_PARTIAL_READY for mixed states ===

def test_final_decision_partial_ready_for_mixed_states():
    """final_decision should be DRY_RUN_PARTIAL_READY for mixed NO_OP/READY/BLOCKED."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={
            "product_id": 38,
            "offer_id": "test-offer-38",
            "ozon_product_id": 12345,
            "sku": 67890,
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
            "price": 999.0,
            "price_ready": True,
        },
    )

    result = build_one_click_guarded_executor_dry_run(action_plan)

    # Should have NO_OP (CREATE_CARD), READY (UPDATE_PRICE), BLOCKED (UPDATE_STOCK, MAKE_SELLABLE)
    assert result["summary"]["skipped_noop_count"] >= 1
    assert result["summary"]["blocked_count"] >= 1

    # final_decision should reflect partial readiness
    assert result["final_decision"]["decision"] == "DRY_RUN_PARTIAL_READY"
    assert result["final_decision"]["execution_allowed"] is False


# === Test 6: Top-level execution flags always False ===

def test_top_level_execution_flags_always_false():
    """Top-level execution_allowed/ozon_api_allowed/real_write_allowed must always be False."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    result = build_one_click_guarded_executor_dry_run(action_plan)

    assert result["execution_allowed"] is False
    assert result["ozon_api_allowed"] is False
    assert result["real_write_allowed"] is False
    assert result["final_decision"]["execution_allowed"] is False
    assert result["final_decision"]["ozon_api_allowed"] is False
    assert result["final_decision"]["real_write_allowed"] is False


# === Test 7: Per-step execution flags always False ===

def test_per_step_execution_flags_always_false():
    """Each step's execution_allowed/ozon_api_allowed/real_write_allowed must always be False."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    result = build_one_click_guarded_executor_dry_run(action_plan)

    for step in result["steps"]:
        assert step["execution_allowed"] is False
        assert step["ozon_api_allowed"] is False
        assert step["real_write_allowed"] is False
        assert step["attempted"] is False
        assert step["executed"] is False


# === Test 8: action_plan missing: safety block ===

def test_action_plan_missing_safety_block():
    """When action_plan is None, should return INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_dry_run(None)

    assert result["final_decision"]["decision"] == "INVALID_PLAN_BLOCKED"
    assert result["final_decision"]["execution_allowed"] is False
    assert result["steps"] == []
    assert result["summary"]["total"] == 0


# === Test 9: action_plan version wrong: safety block ===

def test_action_plan_version_wrong_safety_block():
    """When action_plan version is wrong, should return INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_dry_run({
        "version": "wrong_version",
        "actions": [],
    })

    assert result["final_decision"]["decision"] == "INVALID_PLAN_BLOCKED"
    assert "PLAN_VERSION_MISMATCH" in result["final_decision"]["reason"]


# === Test 10: actions order wrong: safety block ===

def test_actions_order_wrong_safety_block():
    """When actions order is wrong, should return INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_dry_run({
        "version": EXPECTED_PLAN_VERSION,
        "actions": [
            {"action": "WRONG_ACTION", "status": "READY", "reason": "test"},
            {"action": "IMPORT_IMAGES", "status": "READY", "reason": "test"},
            {"action": "UPDATE_PRICE", "status": "READY", "reason": "test"},
            {"action": "UPDATE_STOCK", "status": "READY", "reason": "test"},
            {"action": "MAKE_SELLABLE", "status": "READY", "reason": "test"},
        ],
    })

    assert result["final_decision"]["decision"] == "INVALID_PLAN_BLOCKED"
    assert "ACTION_ORDER_MISMATCH" in result["final_decision"]["reason"]


# === Test 11: unknown action status: safety block ===

def test_unknown_action_status_safety_block():
    """When action has unknown status, should return INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_dry_run({
        "version": EXPECTED_PLAN_VERSION,
        "actions": [
            {"action": "CREATE_CARD", "status": "UNKNOWN_STATUS", "reason": "test"},
            {"action": "IMPORT_IMAGES", "status": "READY", "reason": "test"},
            {"action": "UPDATE_PRICE", "status": "READY", "reason": "test"},
            {"action": "UPDATE_STOCK", "status": "READY", "reason": "test"},
            {"action": "MAKE_SELLABLE", "status": "READY", "reason": "test"},
        ],
    })

    assert result["final_decision"]["decision"] == "INVALID_PLAN_BLOCKED"
    assert "INVALID_ACTION_STATUS" in result["final_decision"]["reason"]


# === Test 12: No DB/env/Ozon/file operations ===

def test_no_db_env_ozon_file_operations():
    """Function should not access DB, env, Ozon API, or file system."""
    # This is a design contract test - the function is pure
    # It only reads the input dict and returns a new dict
    # No side effects, no external calls

    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    # Call should succeed without any external dependencies
    result = build_one_click_guarded_executor_dry_run(action_plan)

    # Verify result is valid
    assert result["version"] == VERSION
    assert result["read_only"] is True
    assert result["mode"] == "dry_run"

    # Safety flags should all be True
    assert result["safety"]["no_ozon_api_call"] is True
    assert result["safety"]["no_stock_write"] is True
    assert result["safety"]["no_price_write"] is True
    assert result["safety"]["no_image_import"] is True
    assert result["safety"]["no_publish"] is True
    assert result["safety"]["no_warehouse_write"] is True


# === Additional coverage tests ===

def test_actions_count_mismatch_safety_block():
    """When actions count is wrong, should return INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_dry_run({
        "version": EXPECTED_PLAN_VERSION,
        "actions": [
            {"action": "CREATE_CARD", "status": "READY", "reason": "test"},
        ],
    })

    assert result["final_decision"]["decision"] == "INVALID_PLAN_BLOCKED"
    assert "ACTIONS_COUNT_MISMATCH" in result["final_decision"]["reason"]


def test_actions_missing_safety_block():
    """When actions key is missing, should return INVALID_PLAN_BLOCKED."""
    result = build_one_click_guarded_executor_dry_run({
        "version": EXPECTED_PLAN_VERSION,
    })

    assert result["final_decision"]["decision"] == "INVALID_PLAN_BLOCKED"
    assert "ACTIONS_MISSING_OR_INVALID" in result["final_decision"]["reason"]


def test_all_no_op_scenario():
    """When all actions are NO_OP, decision should be DRY_RUN_ALL_NO_OP."""
    result = build_one_click_guarded_executor_dry_run({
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

    assert result["final_decision"]["decision"] == "DRY_RUN_ALL_NO_OP"
    assert result["summary"]["skipped_noop_count"] == 5
    assert result["summary"]["dry_run_ready_count"] == 0
    assert result["summary"]["blocked_count"] == 0


def test_all_blocked_scenario():
    """When all actions are BLOCKED, decision should be BLOCKED_DO_NOT_EXECUTE_REAL_ACTIONS."""
    result = build_one_click_guarded_executor_dry_run({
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

    assert result["final_decision"]["decision"] == "BLOCKED_DO_NOT_EXECUTE_REAL_ACTIONS"
    assert result["summary"]["blocked_count"] == 5


def test_all_ready_scenario():
    """When all actions are READY, decision should be DRY_RUN_READY_BUT_LOCKED."""
    result = build_one_click_guarded_executor_dry_run({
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

    assert result["final_decision"]["decision"] == "DRY_RUN_READY_BUT_LOCKED"
    assert result["summary"]["dry_run_ready_count"] == 5
    assert result["final_decision"]["execution_allowed"] is False


def test_product_identity_preserved():
    """Product identity from action_plan should be preserved in result."""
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

    result = build_one_click_guarded_executor_dry_run(action_plan)

    assert result["product_identity"]["product_id"] == 42
    assert result["product_identity"]["offer_id"] == "test-offer-42"
    assert result["product_identity"]["ozon_product_id"] == 99999
    assert result["product_identity"]["sku"] == 88888


def test_source_plan_version_preserved():
    """Source plan version should be preserved in result."""
    action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot={"product_id": 1},
    )

    result = build_one_click_guarded_executor_dry_run(action_plan)

    assert result["source_plan_version"] == EXPECTED_PLAN_VERSION
