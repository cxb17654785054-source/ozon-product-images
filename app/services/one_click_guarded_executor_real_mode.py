# -*- coding: utf-8 -*-
"""C5 One-Click Guarded Executor Real-Mode Skeleton.

Locked real-mode skeleton for one-click listing flow.
This module provides a structurally complete real-mode executor that is
locked by default and cannot execute any real operations.

Core principles:
- Pure function: No DB, no API, no env, no secrets, no file I/O
- Locked: All execution flags are always False
- Deterministic: Same inputs always produce same outputs
- Conservative: Default to BLOCKED when uncertain
- Safety-first: Never bypass C1 BLOCKED decisions

Real-mode executor status types:
- SKIPPED_NO_OP: C1 said NO_OP, automatic skip
- LOCKED_WAITING_FOR_AUTHORIZATION: C1 said READY, but C5 is locked by default
- BLOCKED: C1 said BLOCKED, continues blocking
- REAL_MODE_INVALID_PLAN_BLOCKED: Input plan invalid, safety block

The executor NEVER executes anything. It only produces locked skeleton results.
"""
from __future__ import annotations

from typing import Any


VERSION = "one_click_guarded_executor_real_mode_v1"

# Executor status codes
EXECUTOR_STATUS_SKIPPED_NO_OP = "SKIPPED_NO_OP"
EXECUTOR_STATUS_LOCKED_WAITING_FOR_AUTHORIZATION = "LOCKED_WAITING_FOR_AUTHORIZATION"
EXECUTOR_STATUS_BLOCKED = "BLOCKED"
EXECUTOR_STATUS_REAL_MODE_INVALID_PLAN_BLOCKED = "REAL_MODE_INVALID_PLAN_BLOCKED"

# Expected action order from C1
EXPECTED_ACTION_ORDER = (
    "CREATE_CARD",
    "IMPORT_IMAGES",
    "UPDATE_PRICE",
    "UPDATE_STOCK",
    "MAKE_SELLABLE",
)

# Valid C1 action statuses
VALID_PLAN_STATUSES = ("READY", "NO_OP", "BLOCKED")

# Expected C1 version
EXPECTED_PLAN_VERSION = "one_click_listing_action_plan_v1"


def build_one_click_guarded_executor_real_mode(
    action_plan: dict | None = None,
    authorization_snapshot: dict | None = None,
) -> dict[str, Any]:
    """Build locked real-mode skeleton from C1 action plan.

    Pure function: No external calls, no DB, no .env, no secrets.
    Only reads action_plan input and generates locked real-mode skeleton.

    Safety rules (ALL ALWAYS FALSE):
    - execution_allowed = False
    - ozon_api_allowed = False
    - real_write_allowed = False
    - attempted = False
    - executed = False
    - would_publish = False
    - would_update_price = False
    - would_update_stock = False
    - would_import_images = False
    - would_create_card = False
    - would_make_sellable = False

    Status mapping:
    - NO_OP -> SKIPPED_NO_OP
    - READY -> LOCKED_WAITING_FOR_AUTHORIZATION
    - BLOCKED -> BLOCKED
    - Invalid plan -> REAL_MODE_INVALID_PLAN_BLOCKED

    This function NEVER:
    - Calls Ozon API
    - Writes stock/price/image/warehouse
    - Reads .env, tokens, secrets, cookies, browser profile
    - Performs DB dump or full table scan
    - Adds UI components
    - Adds real execution buttons
    - Adds authorization buttons

    Args:
        action_plan: C1 action plan dict from build_one_click_listing_action_plan.
            Expected keys:
            - version: Must be "one_click_listing_action_plan_v1"
            - actions: List of 5 action dicts in fixed order
            - Each action must have: action, status, reason
            - Each action status must be READY, NO_OP, or BLOCKED

        authorization_snapshot: Optional authorization info (not used in locked skeleton).

    Returns:
        Real-mode skeleton dict with:
            - version: Executor version string
            - read_only: Always True
            - mode: Always "real_mode_locked"
            - execution_allowed: Always False
            - ozon_api_allowed: Always False
            - real_write_allowed: Always False
            - source_plan_version: C1 plan version
            - product_identity: Product identity from C1
            - steps: Ordered list of executor step dicts
            - summary: Counts of SKIPPED_NO_OP / LOCKED_READY / BLOCKED
            - safety: Safety flags all True, would flags all False
            - final_decision: Overall decision with execution_allowed=False
    """
    # Default safe response for invalid input
    def make_invalid_plan_blocked_result(reason: str) -> dict[str, Any]:
        return {
            "version": VERSION,
            "read_only": True,
            "mode": "real_mode_locked",
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "source_plan_version": action_plan.get("version") if action_plan else None,
            "product_identity": action_plan.get("product_identity") if action_plan else None,
            "steps": [],
            "summary": {
                "total": 0,
                "skipped_noop_count": 0,
                "locked_ready_count": 0,
                "blocked_count": 0,
            },
            "safety": {
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
                "would_publish": False,
                "would_update_price": False,
                "would_update_stock": False,
                "would_import_images": False,
                "would_create_card": False,
                "would_make_sellable": False,
            },
            "final_decision": {
                "decision": "REAL_MODE_INVALID_PLAN_BLOCKED",
                "execution_allowed": False,
                "ozon_api_allowed": False,
                "real_write_allowed": False,
                "reason": reason,
            },
        }

    # Validate action_plan exists
    if action_plan is None:
        return make_invalid_plan_blocked_result("ACTION_PLAN_IS_NONE")

    # Validate version
    plan_version = action_plan.get("version")
    if plan_version != EXPECTED_PLAN_VERSION:
        return make_invalid_plan_blocked_result(
            f"PLAN_VERSION_MISMATCH: expected {EXPECTED_PLAN_VERSION}, got {plan_version}"
        )

    # Validate actions exist
    actions = action_plan.get("actions")
    if not actions or not isinstance(actions, list):
        return make_invalid_plan_blocked_result("ACTIONS_MISSING_OR_INVALID")

    # Validate actions count
    if len(actions) != len(EXPECTED_ACTION_ORDER):
        return make_invalid_plan_blocked_result(
            f"ACTIONS_COUNT_MISMATCH: expected {len(EXPECTED_ACTION_ORDER)}, got {len(actions)}"
        )

    # Validate action order and status
    for i, (expected_action, actual_action_dict) in enumerate(zip(EXPECTED_ACTION_ORDER, actions)):
        actual_action = actual_action_dict.get("action")
        if actual_action != expected_action:
            return make_invalid_plan_blocked_result(
                f"ACTION_ORDER_MISMATCH: position {i} expected {expected_action}, got {actual_action}"
            )

        status = actual_action_dict.get("status")
        if status not in VALID_PLAN_STATUSES:
            return make_invalid_plan_blocked_result(
                f"INVALID_ACTION_STATUS: action {actual_action} has invalid status {status}"
            )

    # Build executor steps
    steps: list[dict[str, Any]] = []
    skipped_noop_count = 0
    locked_ready_count = 0
    blocked_count = 0

    for action_dict in actions:
        action_name = action_dict.get("action")
        plan_status = action_dict.get("status")
        plan_reason = action_dict.get("reason")

        # Map C1 status to real-mode executor status
        if plan_status == "NO_OP":
            executor_status = EXECUTOR_STATUS_SKIPPED_NO_OP
            skipped_noop_count += 1
        elif plan_status == "READY":
            executor_status = EXECUTOR_STATUS_LOCKED_WAITING_FOR_AUTHORIZATION
            locked_ready_count += 1
        elif plan_status == "BLOCKED":
            executor_status = EXECUTOR_STATUS_BLOCKED
            blocked_count += 1
        else:
            # Should not happen due to validation, but safety fallback
            executor_status = EXECUTOR_STATUS_REAL_MODE_INVALID_PLAN_BLOCKED
            blocked_count += 1

        steps.append({
            "action": action_name,
            "plan_status": plan_status,
            "executor_status": executor_status,
            "reason": plan_reason,
            "attempted": False,
            "executed": False,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "would_publish": False,
            "would_update_price": False,
            "would_update_stock": False,
            "would_import_images": False,
            "would_create_card": False,
            "would_make_sellable": False,
        })

    # Build final decision
    total = len(steps)

    if blocked_count > 0:
        if locked_ready_count > 0 or skipped_noop_count > 0:
            decision = "REAL_MODE_PARTIAL_READY_LOCKED"
        else:
            decision = "REAL_MODE_BLOCKED_DO_NOT_EXECUTE"
    elif locked_ready_count > 0:
        decision = "REAL_MODE_READY_BUT_LOCKED"
    else:
        # All NO_OP
        decision = "REAL_MODE_ALL_NO_OP"

    return {
        "version": VERSION,
        "read_only": True,
        "mode": "real_mode_locked",
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
        "source_plan_version": plan_version,
        "product_identity": action_plan.get("product_identity"),
        "steps": steps,
        "summary": {
            "total": total,
            "skipped_noop_count": skipped_noop_count,
            "locked_ready_count": locked_ready_count,
            "blocked_count": blocked_count,
        },
        "safety": {
            "no_ozon_api_call": True,
            "no_stock_write": True,
            "no_price_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_warehouse_write": True,
            "would_publish": False,
            "would_update_price": False,
            "would_update_stock": False,
            "would_import_images": False,
            "would_create_card": False,
            "would_make_sellable": False,
        },
        "final_decision": {
            "decision": decision,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "reason": f"REAL_MODE_LOCKED: {skipped_noop_count} NO_OP, {locked_ready_count} READY (locked), {blocked_count} BLOCKED",
        },
    }
