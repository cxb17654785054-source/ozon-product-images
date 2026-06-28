# -*- coding: utf-8 -*-
"""C6 One-Click Real Execution Authorization Gate.

Authorization gate for determining whether a one-click real-mode execution
can transition from locked to allowed.

This module provides a pure in-memory authorization decision function that
always defaults to BLOCKED / NOT_AUTHORIZED. It never performs real execution.

Core principles:
- Pure function: No DB, no API, no env, no secrets, no file I/O
- Default deny: All execution flags are always False unless explicitly authorized
- Deterministic: Same inputs always produce same outputs
- Conservative: Default to BLOCKED when uncertain
- Safety-first: Never bypass C1 BLOCKED decisions or C5 locked state

Authorization status types:
- NOT_REQUESTED: No authorization request provided
- MISSING_OPERATOR_CONFIRMATION: Authorization request lacks explicit operator confirmation
- PRODUCT_IDENTITY_MISMATCH: Product identity does not match action plan
- INVALID_ACTION_REQUESTED: Requested action not in action plan
- BLOCKED_ACTION_REQUESTED: Requested action is BLOCKED in action plan
- STOCK_ACTION_NOT_AUTHORIZED: UPDATE_STOCK not authorized for current stage
- SELLABLE_ACTION_NOT_AUTHORIZED: MAKE_SELLABLE not authorized for current stage
- READY_ACTION_LOCKED: READY action locked waiting for stage enablement
- NO_OP_SAFE_SKIP: NO_OP action can be safely skipped (no write)
- REAL_EXECUTION_NOT_AUTHORIZED: Overall authorization denied
- REAL_EXECUTION_STAGE_LOCKED: Stage not enabled for real execution

The gate NEVER authorizes real execution. It only evaluates authorization requests.
"""
from __future__ import annotations

from typing import Any


VERSION = "one_click_real_execution_authorization_gate_v1"

# Authorization status codes
AUTH_STATUS_NOT_REQUESTED = "NOT_REQUESTED"
AUTH_STATUS_MISSING_OPERATOR_CONFIRMATION = "MISSING_OPERATOR_CONFIRMATION"
AUTH_STATUS_PRODUCT_IDENTITY_MISMATCH = "PRODUCT_IDENTITY_MISMATCH"
AUTH_STATUS_INVALID_ACTION_REQUESTED = "INVALID_ACTION_REQUESTED"
AUTH_STATUS_BLOCKED_ACTION_REQUESTED = "BLOCKED_ACTION_REQUESTED"
AUTH_STATUS_STOCK_ACTION_NOT_AUTHORIZED = "STOCK_ACTION_NOT_AUTHORIZED"
AUTH_STATUS_SELLABLE_ACTION_NOT_AUTHORIZED = "SELLABLE_ACTION_NOT_AUTHORIZED"
AUTH_STATUS_READY_ACTION_LOCKED = "READY_ACTION_LOCKED"
AUTH_STATUS_NO_OP_SAFE_SKIP = "NO_OP_SAFE_SKIP"
AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED = "REAL_EXECUTION_NOT_AUTHORIZED"
AUTH_STATUS_REAL_EXECUTION_STAGE_LOCKED = "REAL_EXECUTION_STAGE_LOCKED"
AUTH_STATUS_INVALID_PLAN_BLOCKED = "INVALID_PLAN_BLOCKED"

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

# Expected C5 version
EXPECTED_REAL_MODE_VERSION = "one_click_guarded_executor_real_mode_v1"

# Dangerous actions that are not authorized for current stage
DANGEROUS_ACTIONS_FOR_CURRENT_STAGE = ("UPDATE_STOCK", "MAKE_SELLABLE")


def build_one_click_real_execution_authorization_gate(
    action_plan: dict | None = None,
    real_mode_plan: dict | None = None,
    authorization_request: dict | None = None,
) -> dict[str, Any]:
    """Build authorization gate for one-click real execution.

    Pure function: No external calls, no DB, no .env, no secrets.
    Only reads input dicts and generates authorization decision.

    Safety rules (ALL ALWAYS FALSE unless explicitly authorized):
    - execution_allowed = False
    - ozon_api_allowed = False
    - real_write_allowed = False
    - would_* flags = False

    This function NEVER:
    - Calls Ozon API
    - Writes stock/price/image/warehouse
    - Reads .env, tokens, secrets, cookies, browser profile
    - Performs DB dump or full table scan
    - Adds UI components
    - Adds real execution buttons
    - Authorizes real execution (current stage locked)

    Args:
        action_plan: C1 action plan dict from build_one_click_listing_action_plan.
            Expected keys:
            - version: Must be "one_click_listing_action_plan_v1"
            - actions: List of 5 action dicts in fixed order
            - product_identity: Product identity info

        real_mode_plan: C5 real-mode plan dict from build_one_click_guarded_executor_real_mode.
            Expected keys:
            - version: Must be "one_click_guarded_executor_real_mode_v1"
            - steps: List of 5 step dicts in fixed order

        authorization_request: Optional authorization request dict.
            Expected keys:
            - explicit_operator_confirmation: bool (required for authorization)
            - product_id: int (must match action_plan)
            - offer_id: str (must match action_plan)
            - requested_actions: list[str] (actions to authorize)

    Returns:
        Authorization gate dict with:
            - version: Gate version string
            - read_only: Always True
            - execution_allowed: Always False
            - ozon_api_allowed: Always False
            - real_write_allowed: Always False
            - authorization_status: Overall authorization status
            - product_identity: Product identity from action_plan
            - requested_actions: Actions requested in authorization_request
            - allowed_actions: Actions that would be allowed (empty in current stage)
            - blocked_actions: Actions that are blocked
            - action_decisions: Per-action authorization decisions
            - safety: Safety flags all True, would flags all False
            - final_decision: Overall decision with execution_allowed=False
    """
    # Default safe response for invalid input
    def make_invalid_blocked_result(reason: str) -> dict[str, Any]:
        return {
            "version": VERSION,
            "read_only": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "authorization_status": AUTH_STATUS_INVALID_PLAN_BLOCKED,
            "product_identity": action_plan.get("product_identity") if action_plan else None,
            "requested_actions": authorization_request.get("requested_actions") if authorization_request else None,
            "allowed_actions": [],
            "blocked_actions": authorization_request.get("requested_actions", []) if authorization_request else [],
            "action_decisions": [],
            "safety": {
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
                "would_create_card": False,
                "would_import_images": False,
                "would_update_price": False,
                "would_update_stock": False,
                "would_make_sellable": False,
                "would_publish": False,
            },
            "final_decision": {
                "decision": AUTH_STATUS_INVALID_PLAN_BLOCKED,
                "execution_allowed": False,
                "ozon_api_allowed": False,
                "real_write_allowed": False,
                "reason": reason,
            },
        }

    # === Validate action_plan ===
    if action_plan is None:
        return make_invalid_blocked_result("ACTION_PLAN_IS_NONE")

    plan_version = action_plan.get("version")
    if plan_version != EXPECTED_PLAN_VERSION:
        return make_invalid_blocked_result(
            f"PLAN_VERSION_MISMATCH: expected {EXPECTED_PLAN_VERSION}, got {plan_version}"
        )

    actions = action_plan.get("actions")
    if not actions or not isinstance(actions, list):
        return make_invalid_blocked_result("ACTIONS_MISSING_OR_INVALID")

    if len(actions) != len(EXPECTED_ACTION_ORDER):
        return make_invalid_blocked_result(
            f"ACTIONS_COUNT_MISMATCH: expected {len(EXPECTED_ACTION_ORDER)}, got {len(actions)}"
        )

    # Build action lookup
    actions_by_name: dict[str, dict[str, Any]] = {}
    for action_dict in actions:
        action_name = action_dict.get("action")
        if action_name:
            actions_by_name[action_name] = action_dict

    # === Validate real_mode_plan ===
    if real_mode_plan is None:
        return make_invalid_blocked_result("REAL_MODE_PLAN_IS_NONE")

    real_mode_version = real_mode_plan.get("version")
    if real_mode_version != EXPECTED_REAL_MODE_VERSION:
        return make_invalid_blocked_result(
            f"REAL_MODE_VERSION_MISMATCH: expected {EXPECTED_REAL_MODE_VERSION}, got {real_mode_version}"
        )

    # Build steps lookup
    steps_by_name: dict[str, dict[str, Any]] = {}
    steps = real_mode_plan.get("steps", [])
    for step in steps:
        action_name = step.get("action")
        if action_name:
            steps_by_name[action_name] = step

    # Get product identity
    product_identity = action_plan.get("product_identity", {})

    # === Check authorization_request ===
    if authorization_request is None:
        return {
            "version": VERSION,
            "read_only": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "authorization_status": AUTH_STATUS_NOT_REQUESTED,
            "product_identity": product_identity,
            "requested_actions": [],
            "allowed_actions": [],
            "blocked_actions": list(EXPECTED_ACTION_ORDER),
            "action_decisions": [],
            "safety": {
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
                "would_create_card": False,
                "would_import_images": False,
                "would_update_price": False,
                "would_update_stock": False,
                "would_make_sellable": False,
                "would_publish": False,
            },
            "final_decision": {
                "decision": AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED,
                "execution_allowed": False,
                "ozon_api_allowed": False,
                "real_write_allowed": False,
                "reason": "NO_AUTHORIZATION_REQUEST_PROVIDED",
            },
        }

    # === Check explicit_operator_confirmation ===
    explicit_confirmation = authorization_request.get("explicit_operator_confirmation")
    if not explicit_confirmation:
        return {
            "version": VERSION,
            "read_only": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "authorization_status": AUTH_STATUS_MISSING_OPERATOR_CONFIRMATION,
            "product_identity": product_identity,
            "requested_actions": authorization_request.get("requested_actions", []),
            "allowed_actions": [],
            "blocked_actions": authorization_request.get("requested_actions", []),
            "action_decisions": [],
            "safety": {
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
                "would_create_card": False,
                "would_import_images": False,
                "would_update_price": False,
                "would_update_stock": False,
                "would_make_sellable": False,
                "would_publish": False,
            },
            "final_decision": {
                "decision": AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED,
                "execution_allowed": False,
                "ozon_api_allowed": False,
                "real_write_allowed": False,
                "reason": "MISSING_EXPLICIT_OPERATOR_CONFIRMATION",
            },
        }

    # === Check product identity match ===
    req_product_id = authorization_request.get("product_id")
    req_offer_id = authorization_request.get("offer_id")

    if req_product_id is not None and product_identity.get("product_id") != req_product_id:
        return {
            "version": VERSION,
            "read_only": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "authorization_status": AUTH_STATUS_PRODUCT_IDENTITY_MISMATCH,
            "product_identity": product_identity,
            "requested_actions": authorization_request.get("requested_actions", []),
            "allowed_actions": [],
            "blocked_actions": authorization_request.get("requested_actions", []),
            "action_decisions": [],
            "safety": {
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
                "would_create_card": False,
                "would_import_images": False,
                "would_update_price": False,
                "would_update_stock": False,
                "would_make_sellable": False,
                "would_publish": False,
            },
            "final_decision": {
                "decision": AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED,
                "execution_allowed": False,
                "ozon_api_allowed": False,
                "real_write_allowed": False,
                "reason": f"PRODUCT_ID_MISMATCH: request has {req_product_id}, plan has {product_identity.get('product_id')}",
            },
        }

    if req_offer_id is not None and product_identity.get("offer_id") != req_offer_id:
        return {
            "version": VERSION,
            "read_only": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "authorization_status": AUTH_STATUS_PRODUCT_IDENTITY_MISMATCH,
            "product_identity": product_identity,
            "requested_actions": authorization_request.get("requested_actions", []),
            "allowed_actions": [],
            "blocked_actions": authorization_request.get("requested_actions", []),
            "action_decisions": [],
            "safety": {
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
                "would_create_card": False,
                "would_import_images": False,
                "would_update_price": False,
                "would_update_stock": False,
                "would_make_sellable": False,
                "would_publish": False,
            },
            "final_decision": {
                "decision": AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED,
                "execution_allowed": False,
                "ozon_api_allowed": False,
                "real_write_allowed": False,
                "reason": f"OFFER_ID_MISMATCH: request has {req_offer_id}, plan has {product_identity.get('offer_id')}",
            },
        }

    # === Process requested_actions ===
    requested_actions = authorization_request.get("requested_actions", [])

    # If no actions requested, safe no-op
    if not requested_actions:
        return {
            "version": VERSION,
            "read_only": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "authorization_status": AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED,
            "product_identity": product_identity,
            "requested_actions": [],
            "allowed_actions": [],
            "blocked_actions": [],
            "action_decisions": [],
            "safety": {
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
                "would_create_card": False,
                "would_import_images": False,
                "would_update_price": False,
                "would_update_stock": False,
                "would_make_sellable": False,
                "would_publish": False,
            },
            "final_decision": {
                "decision": AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED,
                "execution_allowed": False,
                "ozon_api_allowed": False,
                "real_write_allowed": False,
                "reason": "NO_ACTIONS_REQUESTED",
            },
        }

    # Process each requested action
    action_decisions: list[dict[str, Any]] = []
    allowed_actions: list[str] = []
    blocked_actions: list[str] = []

    for action_name in requested_actions:
        # Check if action is valid
        if action_name not in EXPECTED_ACTION_ORDER:
            action_decisions.append({
                "action": action_name,
                "authorization_status": AUTH_STATUS_INVALID_ACTION_REQUESTED,
                "execution_allowed": False,
                "reason": f"ACTION_NOT_IN_EXPECTED_ORDER: {action_name}",
            })
            blocked_actions.append(action_name)
            continue

        # Get action from plan
        action_info = actions_by_name.get(action_name, {})
        plan_status = action_info.get("status", "UNKNOWN")

        # Check if action is BLOCKED in plan
        if plan_status == "BLOCKED":
            action_decisions.append({
                "action": action_name,
                "authorization_status": AUTH_STATUS_BLOCKED_ACTION_REQUESTED,
                "execution_allowed": False,
                "plan_status": plan_status,
                "reason": action_info.get("reason", "ACTION_BLOCKED_IN_PLAN"),
            })
            blocked_actions.append(action_name)
            continue

        # Check if action is NO_OP - can be safe skip but no write
        if plan_status == "NO_OP":
            action_decisions.append({
                "action": action_name,
                "authorization_status": AUTH_STATUS_NO_OP_SAFE_SKIP,
                "execution_allowed": False,
                "plan_status": plan_status,
                "reason": "NO_OP_SAFE_SKIP_NO_WRITE",
                "safe_skip": True,
                "would_write": False,
            })
            # NO_OP is "allowed" in the sense of safe skip, but no write
            allowed_actions.append(action_name)
            continue

        # Check for dangerous actions (UPDATE_STOCK, MAKE_SELLABLE)
        if action_name in DANGEROUS_ACTIONS_FOR_CURRENT_STAGE:
            if action_name == "UPDATE_STOCK":
                action_decisions.append({
                    "action": action_name,
                    "authorization_status": AUTH_STATUS_STOCK_ACTION_NOT_AUTHORIZED,
                    "execution_allowed": False,
                    "plan_status": plan_status,
                    "reason": "STOCK_OR_WAREHOUSE_NOT_READY_OR_NOT_AUTHORIZED_FOR_CURRENT_STAGE",
                })
            else:  # MAKE_SELLABLE
                action_decisions.append({
                    "action": action_name,
                    "authorization_status": AUTH_STATUS_SELLABLE_ACTION_NOT_AUTHORIZED,
                    "execution_allowed": False,
                    "plan_status": plan_status,
                    "reason": "MAKE_SELLABLE_NOT_AUTHORIZED_FOR_CURRENT_STAGE",
                })
            blocked_actions.append(action_name)
            continue

        # READY actions - locked waiting for stage enablement
        if plan_status == "READY":
            action_decisions.append({
                "action": action_name,
                "authorization_status": AUTH_STATUS_READY_ACTION_LOCKED,
                "execution_allowed": False,
                "plan_status": plan_status,
                "reason": "READY_ACTION_LOCKED_WAITING_FOR_STAGE_ENABLEMENT",
            })
            blocked_actions.append(action_name)
            continue

        # Unknown status - block for safety
        action_decisions.append({
            "action": action_name,
            "authorization_status": AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED,
            "execution_allowed": False,
            "plan_status": plan_status,
            "reason": f"UNKNOWN_PLAN_STATUS: {plan_status}",
        })
        blocked_actions.append(action_name)

    # Determine overall authorization status
    has_blocked = len(blocked_actions) > 0
    has_only_noop = len(allowed_actions) > 0 and all(
        d.get("authorization_status") == AUTH_STATUS_NO_OP_SAFE_SKIP
        for d in action_decisions
        if d.get("action") in allowed_actions
    )

    if has_blocked:
        overall_status = AUTH_STATUS_REAL_EXECUTION_STAGE_LOCKED
        decision = "REAL_EXECUTION_STAGE_LOCKED"
        reason = f"BLOCKED_ACTIONS: {blocked_actions}"
    elif has_only_noop:
        overall_status = AUTH_STATUS_NO_OP_SAFE_SKIP
        decision = "REAL_EXECUTION_NO_OP_SAFE_SKIP_NO_WRITE"
        reason = "ALL_REQUESTED_ACTIONS_ARE_NO_OP_SAFE_SKIP_NO_WRITE"
    else:
        overall_status = AUTH_STATUS_REAL_EXECUTION_NOT_AUTHORIZED
        decision = "REAL_EXECUTION_NOT_AUTHORIZED"
        reason = "NO_ACTIONS_AUTHORIZED"

    return {
        "version": VERSION,
        "read_only": True,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
        "authorization_status": overall_status,
        "product_identity": product_identity,
        "requested_actions": requested_actions,
        "allowed_actions": allowed_actions,
        "blocked_actions": blocked_actions,
        "action_decisions": action_decisions,
        "safety": {
            "no_ozon_api_call": True,
            "no_stock_write": True,
            "no_price_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_warehouse_write": True,
            "would_create_card": False,
            "would_import_images": False,
            "would_update_price": False,
            "would_update_stock": False,
            "would_make_sellable": False,
            "would_publish": False,
        },
        "final_decision": {
            "decision": decision,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "reason": reason,
        },
    }
