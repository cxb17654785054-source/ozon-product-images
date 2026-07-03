# -*- coding: utf-8 -*-
"""One-Click Listing Real Execution Service Facade.

This service orchestrates the complete one-click listing flow:
1. Run dry-run orchestrator (C2)
2. Build transport payloads (C14)
3. Run real executor (C13)

Key principles:
- Default real_execution_allowed=False (development-stage lock)
- No real Ozon API calls in default mode
- No credential reads
- No DB writes
- Respects action plan decisions (BLOCKED/NO_OP are never bypassed)
- stop_on_failure enforcement

Service modes:
- LOCKED: real_execution_allowed=False, no API calls
- MOCKED: injected transports for testing
- REAL: real_execution_allowed=True, actual API calls (future)

This service NEVER:
- Bypasses action plan BLOCKED/NO_OP
- Calls Ozon API without real_execution_allowed=True
- Reads .env, tokens, secrets, cookies, browser profile
- Writes to DB
- Adds UI components
- Requires user authorization input
"""
from __future__ import annotations

from typing import Any

from app.services.one_click_listing_dry_run_orchestrator import (
    run_one_click_listing_dry_run,
    run_product_38_dry_run,
    aggregate_blocked_reasons,
)
from app.services.one_click_transport_payload_builder import (
    build_one_click_transport_payloads,
    build_product_38_payloads,
    PAYLOAD_READINESS_READY,
    PAYLOAD_READINESS_NO_OP,
    PAYLOAD_READINESS_BLOCKED,
    PAYLOAD_READINESS_MISSING_INPUT,
)
from app.services.one_click_real_executor import (
    run_one_click_real_executor,
    EXECUTION_MODE_LOCKED,
    EXECUTION_MODE_MOCKED,
    EXECUTION_MODE_REAL,
    EXECUTOR_STATUS_EXECUTED,
    EXECUTOR_STATUS_SKIPPED_NO_OP,
    EXECUTOR_STATUS_SKIPPED_BLOCKED,
    EXECUTOR_STATUS_STOPPED_AFTER_FAILURE,
    EXECUTOR_STATUS_NOT_EXECUTED_LOCKED,
    FINAL_DECISION_APPLIED,
    FINAL_DECISION_BLOCKED,
)

VERSION = "one_click_listing_real_execution_service_v1"

POLICY_GATED_ACTIONS = frozenset({
    "CREATE_CARD",
    "IMPORT_IMAGES",
    "UPDATE_PRICE",
    "UPDATE_STOCK",
})


def run_one_click_listing_real_execution(
    product_id: int,
    product_data: dict[str, Any] | None = None,
    real_execution_allowed: bool = False,
    stop_on_failure: bool = True,
    transports: dict[str, Any] | None = None,
    warehouse_id: int | None = None,
    stock: int | None = None,
    sellable_release_allowed: bool = False,
    allowed_actions: list[str] | None = None,
) -> dict[str, Any]:
    """Run complete one-click listing real execution flow.

    This service orchestrates the three-stage flow:
    1. Dry-run orchestrator -> action plan with READY/NO_OP/BLOCKED
    2. Payload builder -> payloads for READY actions only
    3. Real executor -> execute READY payloads

    SAFETY: This function NEVER:
    - Calls real Ozon API without real_execution_allowed=True
    - Bypasses action plan BLOCKED/NO_OP decisions
    - Reads credentials or secrets
    - Writes to database
    - Downloads images

    Args:
        product_id: Local product ID (required)
        product_data: Product data dict with offer_id, ozon_product_id, name, etc.
        real_execution_allowed: Must be True for real API calls. Default False.
        stop_on_failure: If True, stop after first transport failure. Default True.
        transports: Optional dict of mock transports for testing.
        warehouse_id: Warehouse ID (if known)
        stock: Stock quantity (if known)
        sellable_release_allowed: Whether sellable release is allowed
        allowed_actions: Optional service policy allow-list. READY actions not
            in this list are blocked before payload building; NO_OP/BLOCKED
            actions keep their original resume semantics.

    Returns:
        Complete execution result with:
        - version: Service version
        - product_id: Product ID
        - dry_run: Dry-run orchestrator result
        - transport_payloads: Payload builder result
        - real_executor: Real executor result
        - final_decision: Overall decision
        - blocked_reasons: All blocked reasons
        - safety: Safety flags
    """
    # Stage 1: Dry-run orchestrator
    dry_run_result = run_one_click_listing_dry_run(
        product_id=product_id,
        product_data=product_data,
        warehouse_id=warehouse_id,
        stock=stock,
        sellable_release_allowed=sellable_release_allowed,
    )

    action_plan = dry_run_result["action_plan"]
    policy_gate = _build_policy_gate(
        action_plan=action_plan,
        allowed_actions=allowed_actions,
    )
    action_plan_for_execution = _apply_allowed_actions_policy(
        action_plan=action_plan,
        allowed_actions=allowed_actions,
    )

    # Stage 2: Transport payload builder
    # Pass action_plan to payload builder for NO_OP/BLOCKED respect
    payload_builder_result = build_one_click_transport_payloads(
        product_id=product_id,
        product_data=product_data,
        action_plan=action_plan_for_execution,
    )

    # Build transport payloads dict for executor
    # Only include payloads that are READY (not NO_OP, BLOCKED, or MISSING_INPUT)
    transport_payloads: dict[str, dict[str, Any]] = {}
    for action_name, payload in payload_builder_result["payloads"].items():
        readiness = payload_builder_result["payload_readiness"].get(action_name)
        if readiness == PAYLOAD_READINESS_READY and payload is not None:
            transport_payloads[action_name] = payload

    # Stage 3: Real executor
    # Pass action_plan and transport_payloads
    executor_result = run_one_click_real_executor(
        action_plan=action_plan_for_execution,
        transport_payloads=transport_payloads,
        real_execution_allowed=real_execution_allowed,
        stop_on_failure=stop_on_failure,
        transports=transports,
    )

    # Aggregate final decision and blocked reasons
    final_decision = executor_result["final_decision"]

    # Get warehouse_source from payload builder
    warehouse_source = payload_builder_result.get("warehouse_source", "MISSING")

    # Combine blocked reasons from all stages
    blocked_reasons: list[dict[str, Any]] = []

    # From dry-run action plan
    dry_run_blocked = dry_run_result.get("blocked_reasons", [])
    blocked_reasons.extend(dry_run_blocked)

    # From payload builder missing inputs
    for missing_input in payload_builder_result.get("missing_inputs", []):
        blocked_reasons.append({
            "gate": "payload_builder",
            "action": _extract_action_from_missing_input(missing_input),
            "blocker": missing_input,
            "severity": "HIGH",
        })

    # From executor
    for executor_blocked in executor_result.get("blocked_reasons", []):
        blocked_reasons.append({
            "gate": "real_executor",
            "action": None,
            "blocker": executor_blocked,
            "severity": "HIGH",
        })

    # Build safety flags
    safety_flags = {
        "no_ozon_api_call": dry_run_result["safety"]["no_ozon_api_call"]
            and executor_result["safety"]["no_ozon_api_call"],
        "no_db_write": dry_run_result["safety"]["no_db_write"]
            and payload_builder_result["safety"]["no_db_write"],
        "no_credential_read": dry_run_result["safety"]["no_credential_read"]
            and payload_builder_result["safety"]["no_credential_read"],
        "dry_run_completed": True,
        "payloads_built": True,
        "real_executor_completed": True,
    }

    final_sellable_check = build_final_sellable_check(
        action_plan=action_plan,
        action_plan_for_execution=action_plan_for_execution,
        executor_result=executor_result,
        state_snapshots=dry_run_result.get("snapshots"),
        no_ozon_api_call=safety_flags["no_ozon_api_call"],
    )

    return {
        "version": VERSION,
        "product_id": product_id,
        "dry_run": dry_run_result,
        "policy_gate": policy_gate,
        "action_plan_for_execution": action_plan_for_execution,
        "transport_payloads": payload_builder_result,
        "real_executor": executor_result,
        "final_decision": final_decision,
        "final_sellable_check": final_sellable_check,
        "blocked_reasons": blocked_reasons,
        "warehouse_source": warehouse_source,
        "safety": safety_flags,
    }


def _build_policy_gate(
    action_plan: dict[str, Any],
    allowed_actions: list[str] | None,
) -> dict[str, Any] | None:
    """Build service policy gate metadata when an allow-list is supplied."""
    if allowed_actions is None:
        return None

    allowed_set = set(allowed_actions)
    ready_actions = [
        action.get("action")
        for action in action_plan.get("actions", [])
        if action.get("status") == "READY" and action.get("action")
    ]
    policy_gated_ready_actions = [
        action for action in ready_actions if action in POLICY_GATED_ACTIONS
    ]

    return {
        "allowed_actions": allowed_actions,
        "ready_actions": ready_actions,
        "blocked_ready_actions": [
            action
            for action in policy_gated_ready_actions
            if action not in allowed_set
        ],
        "gate": "allowed_actions",
    }


def _apply_allowed_actions_policy(
    action_plan: dict[str, Any],
    allowed_actions: list[str] | None,
) -> dict[str, Any]:
    """Block non-allowed READY actions while preserving NO_OP/BLOCKED states."""
    if allowed_actions is None:
        return action_plan

    allowed_set = set(allowed_actions)
    filtered_plan = dict(action_plan)
    filtered_actions = []

    for action in action_plan.get("actions", []):
        filtered_action = dict(action)
        action_name = filtered_action.get("action")
        action_status = filtered_action.get("status")

        if (
            action_status == "READY"
            and action_name in POLICY_GATED_ACTIONS
            and action_name not in allowed_set
        ):
            filtered_action["status"] = "BLOCKED"
            filtered_action["reason"] = f"POLICY_ACTION_NOT_ALLOWED: {action_name}"
            filtered_action["execution_allowed"] = False
            filtered_action["ozon_api_allowed"] = False
            filtered_action["real_write_allowed"] = False

        filtered_actions.append(filtered_action)

    filtered_plan["actions"] = filtered_actions
    return filtered_plan


def _extract_action_from_missing_input(missing_input: str) -> str | None:
    """Extract action name from missing input string."""
    # Format: "ACTION_NAME: something missing"
    if ":" in missing_input:
        parts = missing_input.split(":")
        if len(parts) >= 1:
            return parts[0].strip()
    return None


def build_final_sellable_check(
    *,
    action_plan: dict[str, Any],
    action_plan_for_execution: dict[str, Any] | None = None,
    executor_result: dict[str, Any] | None = None,
    state_snapshots: dict[str, Any] | None = None,
    no_ozon_api_call: bool = True,
) -> dict[str, Any]:
    """Summarize whether the one-click chain has reached sellable state."""
    execution_plan = action_plan_for_execution or action_plan
    original_actions = _actions_by_name(action_plan)
    execution_actions = _actions_by_name(execution_plan)
    executor_actions = _executor_actions_by_name(executor_result)

    checks = {
        "identity": _build_action_check(
            action_name="CREATE_CARD",
            original_actions=original_actions,
            execution_actions=execution_actions,
            executor_actions=executor_actions,
            state_snapshots=state_snapshots,
        ),
        "images": _build_action_check(
            action_name="IMPORT_IMAGES",
            original_actions=original_actions,
            execution_actions=execution_actions,
            executor_actions=executor_actions,
            state_snapshots=state_snapshots,
        ),
        "price": _build_action_check(
            action_name="UPDATE_PRICE",
            original_actions=original_actions,
            execution_actions=execution_actions,
            executor_actions=executor_actions,
            state_snapshots=state_snapshots,
        ),
        "stock": _build_action_check(
            action_name="UPDATE_STOCK",
            original_actions=original_actions,
            execution_actions=execution_actions,
            executor_actions=executor_actions,
            state_snapshots=state_snapshots,
        ),
    }

    policy_check = _build_policy_check(original_actions, checks)
    checks["policy"] = policy_check

    blocked_reasons = [
        check["action"]
        for check in checks.values()
        if check["status"] == "BLOCKED"
    ]
    pending_reasons = [
        check["action"]
        for check in checks.values()
        if check["status"] == "PENDING"
    ]

    sellable_ready = all(check["status"] == "PASSED" for check in checks.values())
    if sellable_ready:
        status = "SELLABLE_READY"
    elif blocked_reasons:
        status = "SELLABLE_BLOCKED"
    else:
        status = "SELLABLE_PENDING_EXECUTION"

    return {
        "status": status,
        "sellable_ready": sellable_ready,
        "checks": checks,
        "blocked_reasons": blocked_reasons,
        "pending_reasons": pending_reasons,
        "no_ozon_api_call": no_ozon_api_call,
    }


def _actions_by_name(action_plan: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        action.get("action"): action
        for action in action_plan.get("actions", [])
        if action.get("action")
    }


def _executor_actions_by_name(executor_result: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not executor_result:
        return {}
    return {
        action.get("action"): action
        for action in executor_result.get("actions", [])
        if action.get("action")
    }


def _build_action_check(
    *,
    action_name: str,
    original_actions: dict[str, dict[str, Any]],
    execution_actions: dict[str, dict[str, Any]],
    executor_actions: dict[str, dict[str, Any]],
    state_snapshots: dict[str, Any] | None = None,
) -> dict[str, Any]:
    original_action = original_actions.get(action_name, {})
    execution_action = execution_actions.get(action_name, original_action)
    executor_action = executor_actions.get(action_name, {})
    plan_status = execution_action.get("status") or original_action.get("status")
    executor_status = executor_action.get("executor_status")
    transport_result = executor_action.get("transport_result") or {}
    transport_failed = (
        transport_result.get("success") is False
        or transport_result.get("final_decision") == "NOT_APPLIED"
    )

    if transport_failed or executor_status == EXECUTOR_STATUS_STOPPED_AFTER_FAILURE:
        status = "BLOCKED"
    elif executor_status == EXECUTOR_STATUS_EXECUTED and not _state_probe_confirms_action(
        action_name=action_name,
        state_snapshots=state_snapshots,
    ):
        status = "PENDING"
    elif plan_status == "NO_OP" or executor_status == EXECUTOR_STATUS_EXECUTED:
        status = "PASSED"
    elif plan_status == "READY":
        status = "PENDING"
    else:
        status = "BLOCKED"

    return {
        "action": action_name,
        "status": status,
        "plan_status": plan_status,
        "reason": execution_action.get("reason") or original_action.get("reason"),
        "executor_status": executor_status,
    }


def _state_probe_confirms_action(
    *,
    action_name: str,
    state_snapshots: dict[str, Any] | None,
) -> bool:
    if action_name == "IMPORT_IMAGES":
        image_snapshot = (state_snapshots or {}).get("image_readiness_snapshot") or {}
        return image_snapshot.get("images_imported") is True
    if action_name == "UPDATE_PRICE":
        pricing_snapshot = (state_snapshots or {}).get("pricing_snapshot") or {}
        return pricing_snapshot.get("price_applied") is True
    if action_name == "UPDATE_STOCK":
        stock_snapshot = (
            (state_snapshots or {}).get("warehouse_stock_readiness_snapshot") or {}
        )
        return stock_snapshot.get("stock_applied") is True
    return True


def _build_policy_check(
    original_actions: dict[str, dict[str, Any]],
    checks: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    make_sellable = original_actions.get("MAKE_SELLABLE", {})
    make_sellable_status = make_sellable.get("status")
    prerequisite_statuses = [
        checks["identity"]["status"],
        checks["images"]["status"],
        checks["price"]["status"],
        checks["stock"]["status"],
    ]

    if make_sellable_status in ("READY", "NO_OP") and all(
        status == "PASSED" for status in prerequisite_statuses
    ):
        status = "PASSED"
    elif make_sellable_status == "BLOCKED":
        status = "BLOCKED"
    elif any(status == "BLOCKED" for status in prerequisite_statuses):
        status = "BLOCKED"
    else:
        status = "PENDING"

    return {
        "action": "MAKE_SELLABLE",
        "status": status,
        "plan_status": make_sellable_status,
        "reason": make_sellable.get("reason"),
        "executor_status": None,
    }


# Product 38 helper for testing
def run_product_38_real_execution_service(
    warehouse_id: int | None = None,
    stock: int | None = None,
    real_execution_allowed: bool = False,
    stop_on_failure: bool = True,
    transports: dict[str, Any] | None = None,
    sellable_release_allowed: bool = False,
) -> dict[str, Any]:
    """Run real execution service for Product 38.

    Product 38 has:
    - ozon_product_id = 5178756010 (already exists on Ozon)
    - offer_id = PLATFORM-38
    - CREATE_CARD should be NO_OP

    Expected results:
    - CREATE_CARD = NO_OP (payload=None)
    - IMPORT_IMAGES = READY (has images)
    - UPDATE_PRICE = READY (has price)
    - UPDATE_STOCK = BLOCKED/MISSING_INPUT if warehouse_id missing

    Args:
        warehouse_id: Warehouse ID (if provided)
        stock: Stock quantity (if provided)
        real_execution_allowed: Must be True for real API calls
        stop_on_failure: Stop after first failure
        transports: Mock transports for testing
        sellable_release_allowed: Whether sellable release is allowed

    Returns:
        Complete execution result for Product 38
    """
    product_data = {
        "product_id": 38,
        "id": 38,
        "offer_id": "PLATFORM-38",
        "ozon_product_id": 5178756010,
        "sku": 4805980873,
        "name": "Product 38 Test Item",
        "title_ru_seo": "Тестовый товар Product 38",
        "rich_description": "Описание тестового товара для Product 38",
        "ozon_category_id": 17028968,
        "sell_price_rub": 1990.0,
        "images": '["https://example.com/image1.jpg"]',
        "main_image": "https://example.com/image1.jpg",
    }

    if warehouse_id is not None:
        product_data["warehouse_id"] = warehouse_id
    if stock is not None:
        product_data["stock"] = stock

    return run_one_click_listing_real_execution(
        product_id=38,
        product_data=product_data,
        real_execution_allowed=real_execution_allowed,
        stop_on_failure=stop_on_failure,
        transports=transports,
        warehouse_id=warehouse_id,
        stock=stock,
        sellable_release_allowed=sellable_release_allowed,
    )
