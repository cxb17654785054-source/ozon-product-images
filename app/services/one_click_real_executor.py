# -*- coding: utf-8 -*-
"""C13: Unified Real Executor for One-Click Listing.

This module orchestrates real execution of one-click listing actions.
It consumes C1 action plan and calls appropriate transports.

Core principles:
- Action plan driven: Only executes READY actions, skips NO_OP and BLOCKED
- Stop on failure: If any transport fails, subsequent actions are stopped
- Transport isolation: Each action has dedicated transport
- Safety-first: Never bypasses action plan decisions
- Auto-poll: CREATE_CARD returns task_id -> auto poll -> extract ozon_product_id

Action order (fixed):
1. CREATE_CARD - Create product card on Ozon (async, returns task_id)
   - Auto-poll task_id to get ozon_product_id
   - Store ozon_product_id in execution_context
2. IMPORT_IMAGES - Import images to Ozon (uses execution_context ozon_product_id)
3. UPDATE_PRICE - Set product price
4. UPDATE_STOCK - Set stock quantity
5. MAKE_SELLABLE - Not implemented as separate transport (stock>0 = sellable)

execution_context:
- ozon_product_id: From CREATE_CARD async poll result
- sku: From CREATE_CARD async poll result (if available)
- offer_id: From original product_identity or CREATE_CARD poll
- validation_errors: Collected from CREATE_CARD poll

Executor status types:
- SKIPPED_NO_OP: Action plan said NO_OP
- SKIPPED_BLOCKED: Action plan said BLOCKED
- STOPPED_AFTER_FAILURE: Previous transport failed
- EXECUTED: Transport was called
- NOT_EXECUTED_LOCKED: real_execution_allowed=False

Final decision:
- APPLIED: All READY actions executed successfully
- PARTIAL_APPLIED: Some READY actions succeeded, some NO_OP
- NOT_APPLIED: At least one transport failed
- BLOCKED: All actions BLOCKED or NO_OP

This executor NEVER:
- Bypasses action plan decisions
- Calls transport for NO_OP or BLOCKED actions
- Reads .env, tokens, secrets, cookies, browser profile
- Adds UI components
- Requires user authorization input
"""
from __future__ import annotations

from typing import Any, Callable

VERSION = "one_click_real_executor_v2"

# Executor status codes
EXECUTOR_STATUS_SKIPPED_NO_OP = "SKIPPED_NO_OP"
EXECUTOR_STATUS_SKIPPED_BLOCKED = "SKIPPED_BLOCKED"
EXECUTOR_STATUS_STOPPED_AFTER_FAILURE = "STOPPED_AFTER_FAILURE"
EXECUTOR_STATUS_EXECUTED = "EXECUTED"
EXECUTOR_STATUS_NOT_EXECUTED_LOCKED = "NOT_EXECUTED_LOCKED"
EXECUTOR_STATUS_NO_SEPARATE_TRANSPORT = "NO_SEPARATE_TRANSPORT"  # For MAKE_SELLABLE

# Final decision codes
FINAL_DECISION_APPLIED = "APPLIED"
FINAL_DECISION_PARTIAL_APPLIED = "PARTIAL_APPLIED"
FINAL_DECISION_NOT_APPLIED = "NOT_APPLIED"
FINAL_DECISION_BLOCKED = "BLOCKED"

# Execution modes
EXECUTION_MODE_LOCKED = "LOCKED"
EXECUTION_MODE_MOCKED = "MOCKED"
EXECUTION_MODE_REAL = "REAL"

# Action order (must match C1)
ACTION_ORDER = (
    "CREATE_CARD",
    "IMPORT_IMAGES",
    "UPDATE_PRICE",
    "UPDATE_STOCK",
    "MAKE_SELLABLE",
)

ACTION_ENDPOINTS = {
    "CREATE_CARD": "v3/product/import",
    "IMPORT_IMAGES": "v1/product/pictures/import",
    "UPDATE_PRICE": "v1/product/import/prices",
    "UPDATE_STOCK": "/v2/products/stocks",
}

ACTION_METHODS = {
    "CREATE_CARD": "POST",
    "IMPORT_IMAGES": "POST",
    "UPDATE_PRICE": "POST",
    "UPDATE_STOCK": "POST",
}


def _image_urls_from_payload(payload: dict[str, Any]) -> list[str]:
    images = payload.get("images", [])
    if not isinstance(images, list):
        return []

    urls: list[str] = []
    for image in images:
        if isinstance(image, str) and image:
            urls.append(image)
        elif isinstance(image, dict):
            url = image.get("url") or image.get("file_name")
            if isinstance(url, str) and url:
                urls.append(url)
    return urls


def _image_failure_status_from_summary(summary: Any) -> str:
    if not isinstance(summary, dict):
        return "IMPORT_IMAGES_FAILED"

    error_message = str(summary.get("ozon_error_message") or "").upper()
    details = summary.get("ozon_error_details_summary", [])
    detail_text = str(details).upper() if isinstance(details, list) else ""
    if "VALIDATION" in error_message or "VALIDATION" in detail_text:
        return "OZON_VALIDATION_FAILED"
    return "IMPORT_IMAGES_FAILED"


def _record_image_candidate_failures(
    execution_context: dict[str, Any],
    payload: dict[str, Any],
    transport_result: dict[str, Any],
) -> None:
    final_decision = transport_result.get("final_decision")
    if transport_result.get("success") or final_decision == FINAL_DECISION_APPLIED:
        return

    urls = _image_urls_from_payload(payload)
    if not urls:
        return

    summary = transport_result.get("summary")
    if not isinstance(summary, dict):
        summary = {}

    failure = {
        "last_import_status": _image_failure_status_from_summary(summary),
        "ozon_error_code": str(summary.get("ozon_error_code") or ""),
        "ozon_error_message": str(summary.get("ozon_error_message") or transport_result.get("error") or ""),
        "final_decision": final_decision or FINAL_DECISION_NOT_APPLIED,
    }
    existing_urls = {
        item.get("url")
        for item in execution_context.get("image_candidate_failures", [])
        if isinstance(item, dict)
    }
    for url in urls:
        if url in existing_urls:
            continue
        execution_context["image_candidate_failures"].append({"url": url, **failure})
        existing_urls.add(url)


def run_one_click_real_executor(
    action_plan: dict[str, Any] | None = None,
    transport_payloads: dict[str, dict[str, Any]] | None = None,
    real_execution_allowed: bool = False,
    stop_on_failure: bool = True,
    transports: dict[str, Callable] | None = None,
    poll_transport: Callable | None = None,
) -> dict[str, Any]:
    """
    Run unified real executor for one-click listing.

    This function orchestrates execution of one-click listing actions
    by consuming C1 action plan and calling appropriate transports.

    Key feature: Auto-poll for CREATE_CARD async tasks.
    - CREATE_CARD returns task_id
    - Executor auto-calls poll_transport to get ozon_product_id
    - ozon_product_id is stored in execution_context
    - Subsequent actions (IMPORT_IMAGES, etc.) use execution_context

    Args:
        action_plan: C1 action plan dict with:
            - version: Must be "one_click_listing_action_plan_v1"
            - actions: List of 5 action dicts with status READY/NO_OP/BLOCKED
            - product_identity: Product identity info

        transport_payloads: Dict mapping action names to transport payloads:
            - CREATE_CARD: {"items": [...]}
            - IMPORT_IMAGES: {"product_id": ..., "images": [...]}
            - UPDATE_PRICE: {"offer_id": ..., "price": ...}
            - UPDATE_STOCK: {"items": [...]}
            Note: IMPORT_IMAGES product_id can be from execution_context

        real_execution_allowed: Must be True for real API calls.
            Defaults to False (development-stage lock).

        stop_on_failure: If True, stop execution after first failure.
            If False, continue executing subsequent actions.

        transports: Optional dict of transport functions for testing.
            If provided, execution_mode is set to MOCKED.
            If None, uses default imports (real transports).

        poll_transport: Optional poll transport function for testing.
            If None, uses default import.

    Returns:
        Executor result dict with:
            - version: Executor version
            - execution_mode: LOCKED / MOCKED / REAL
            - final_decision: APPLIED / PARTIAL_APPLIED / NOT_APPLIED / BLOCKED
            - execution_context: Runtime identity (ozon_product_id, sku, offer_id)
            - validation_errors: Collected from CREATE_CARD poll
            - actions: List of action execution results
            - blocked_reasons: List of blocked reasons
            - applied_actions: List of successfully applied actions
            - not_applied_actions: List of failed or blocked actions
            - safety: Safety flags

    Execution Mode Semantics:
        - MOCKED: injected transports (tests), transport_called=True, ozon_api_called=False
        - LOCKED: real transports, real_execution_allowed=False, transport_called=True, but blocked
        - REAL: real transports, real_execution_allowed=True, actual API calls possible
    """
    # Track if using injected transports (mock mode)
    using_injected_transports = transports is not None
    using_injected_poll = poll_transport is not None

    # Import transports lazily to allow injection for testing
    if transports is None:
        from app.services.one_click_create_card_real_transport import (
            real_ozon_create_card_transport,
        )
        from app.services.one_click_import_images_real_transport import (
            real_ozon_import_images_transport,
        )
        from app.services.one_click_update_price_real_transport import (
            real_ozon_update_price_transport,
        )
        from app.services.one_click_stock_write_real_transport import (
            real_ozon_stock_write_transport,
        )

        transports = {
            "CREATE_CARD": real_ozon_create_card_transport,
            "IMPORT_IMAGES": real_ozon_import_images_transport,
            "UPDATE_PRICE": real_ozon_update_price_transport,
            "UPDATE_STOCK": real_ozon_stock_write_transport,
        }

    # Import poll transport
    if poll_transport is None:
        from app.services.one_click_create_card_async_poll_transport import (
            real_ozon_create_card_async_poll_transport,
        )
        poll_transport = real_ozon_create_card_async_poll_transport

    # Default transport payloads
    if transport_payloads is None:
        transport_payloads = {}

    # Validate action plan
    if action_plan is None:
        return _make_invalid_result("ACTION_PLAN_IS_NONE")

    plan_version = action_plan.get("version")
    if plan_version != "one_click_listing_action_plan_v1":
        return _make_invalid_result(f"PLAN_VERSION_MISMATCH: {plan_version}")

    actions = action_plan.get("actions")
    if not actions or not isinstance(actions, list):
        return _make_invalid_result("ACTIONS_MISSING_OR_INVALID")

    if len(actions) != len(ACTION_ORDER):
        return _make_invalid_result(f"ACTIONS_COUNT_MISMATCH: expected {len(ACTION_ORDER)}, got {len(actions)}")

    # Extract product identity
    product_identity = action_plan.get("product_identity", {})
    initial_ozon_product_id = product_identity.get("ozon_product_id")
    initial_sku = product_identity.get("sku")
    initial_offer_id = product_identity.get("offer_id")

    # Determine execution mode based on transport source and real_execution_allowed
    # Priority: MOCKED > REAL > LOCKED
    if using_injected_transports or using_injected_poll:
        # Injected transports = testing mode
        execution_mode = EXECUTION_MODE_MOCKED
    elif real_execution_allowed:
        # Real transports with permission = real mode
        execution_mode = EXECUTION_MODE_REAL
    else:
        # Real transports without permission = locked mode
        execution_mode = EXECUTION_MODE_LOCKED

    # Initialize execution_context with initial identity
    execution_context = {
        "ozon_product_id": initial_ozon_product_id,
        "sku": initial_sku,
        "offer_id": initial_offer_id,
        "validation_errors": [],
        "create_card_task_id": None,
        "create_card_poll_status": None,
        "image_candidate_failures": [],
    }

    # Track execution state
    action_results: list[dict[str, Any]] = []
    blocked_reasons: list[str] = []
    applied_actions: list[str] = []
    not_applied_actions: list[str] = []
    failure_occurred = False
    any_ozon_api_call = False
    all_validation_errors: list[dict[str, Any]] = []

    # Process each action
    for action_dict in actions:
        action_name = action_dict.get("action")
        plan_status = action_dict.get("status")
        plan_reason = action_dict.get("reason")

        # Validate action name
        if action_name not in ACTION_ORDER:
            action_results.append({
                "action": action_name,
                "plan_status": plan_status,
                "executor_status": EXECUTOR_STATUS_SKIPPED_BLOCKED,
                "reason": f"UNKNOWN_ACTION: {action_name}",
                "endpoint": None,
                "method": None,
                "transport_called": False,
                "ozon_api_called": False,
                "transport_mode": execution_mode,
                "transport_result": None,
            })
            not_applied_actions.append(action_name)
            continue

        # Check if stopped after previous failure
        if failure_occurred and stop_on_failure and plan_status == "READY":
            action_results.append({
                "action": action_name,
                "plan_status": plan_status,
                "executor_status": EXECUTOR_STATUS_STOPPED_AFTER_FAILURE,
                "reason": "Stopped after previous transport failure",
                "endpoint": None,
                "method": None,
                "transport_called": False,
                "ozon_api_called": False,
                "transport_mode": execution_mode,
                "transport_result": None,
            })
            not_applied_actions.append(action_name)
            continue

        # Handle MAKE_SELLABLE - not implemented as separate transport
        # MAKE_SELLABLE is automatic when stock > 0 after UPDATE_STOCK succeeds
        if action_name == "MAKE_SELLABLE":
            if plan_status == "NO_OP":
                executor_status = EXECUTOR_STATUS_SKIPPED_NO_OP
            elif plan_status == "BLOCKED":
                executor_status = EXECUTOR_STATUS_SKIPPED_BLOCKED
                blocked_reasons.append(f"MAKE_SELLABLE: {plan_reason}")
            elif plan_status == "READY":
                # READY means conditions met (stock>0), but no separate transport
                executor_status = EXECUTOR_STATUS_NO_SEPARATE_TRANSPORT
            else:
                executor_status = EXECUTOR_STATUS_SKIPPED_BLOCKED

            action_results.append({
                "action": action_name,
                "plan_status": plan_status,
                "executor_status": executor_status,
                "reason": plan_reason,
                "endpoint": None,
                "method": None,
                "transport_called": False,
                "ozon_api_called": False,
                "transport_mode": execution_mode,
                "transport_result": None,
                "note": "No separate Ozon API for MAKE_SELLABLE; sellable is automatic when stock>0",
            })

            if executor_status == EXECUTOR_STATUS_SKIPPED_BLOCKED:
                not_applied_actions.append(action_name)
            continue

        # Handle NO_OP - skip without calling transport
        if plan_status == "NO_OP":
            action_results.append({
                "action": action_name,
                "plan_status": plan_status,
                "executor_status": EXECUTOR_STATUS_SKIPPED_NO_OP,
                "reason": plan_reason,
                "endpoint": None,
                "method": None,
                "transport_called": False,
                "ozon_api_called": False,
                "transport_mode": execution_mode,
                "transport_result": None,
            })
            continue

        # Handle BLOCKED - skip with blocked reason
        if plan_status == "BLOCKED":
            action_results.append({
                "action": action_name,
                "plan_status": plan_status,
                "executor_status": EXECUTOR_STATUS_SKIPPED_BLOCKED,
                "reason": plan_reason,
                "endpoint": None,
                "method": None,
                "transport_called": False,
                "ozon_api_called": False,
                "transport_mode": execution_mode,
                "transport_result": None,
            })
            blocked_reasons.append(f"{action_name}: {plan_reason}")
            not_applied_actions.append(action_name)
            continue

        # Handle READY - call transport
        if plan_status == "READY":
            transport = transports.get(action_name)
            if transport is None:
                action_results.append({
                    "action": action_name,
                    "plan_status": plan_status,
                    "executor_status": EXECUTOR_STATUS_SKIPPED_BLOCKED,
                    "reason": f"NO_TRANSPORT_REGISTERED: {action_name}",
                    "endpoint": None,
                    "method": None,
                    "transport_called": False,
                    "ozon_api_called": False,
                    "transport_mode": execution_mode,
                    "transport_result": None,
                })
                not_applied_actions.append(action_name)
                failure_occurred = True
                continue

            # Get payload for this action
            payload = transport_payloads.get(action_name, {})

            # Special handling for IMPORT_IMAGES - use execution_context if no product_id in payload
            if action_name == "IMPORT_IMAGES":
                # IMPORT_IMAGES needs ozon_product_id
                if not payload.get("product_id") and execution_context.get("ozon_product_id"):
                    # Use execution_context ozon_product_id
                    payload = {**payload, "product_id": execution_context["ozon_product_id"]}
                elif not payload.get("product_id"):
                    # No ozon_product_id available
                    action_results.append({
                        "action": action_name,
                    "plan_status": plan_status,
                    "executor_status": EXECUTOR_STATUS_SKIPPED_BLOCKED,
                    "reason": "IMPORT_IMAGES requires ozon_product_id (not in payload or execution_context)",
                    "endpoint": None,
                    "method": None,
                    "transport_called": False,
                    "ozon_api_called": False,
                    "transport_mode": execution_mode,
                        "transport_result": None,
                    })
                    blocked_reasons.append("IMPORT_IMAGES: missing ozon_product_id")
                    not_applied_actions.append(action_name)
                    failure_occurred = True
                    continue

            # Call transport based on action type
            endpoint = ACTION_ENDPOINTS.get(action_name)
            method = ACTION_METHODS.get(action_name)
            try:
                if action_name == "CREATE_CARD":
                    transport_result = transport(
                        endpoint=endpoint,
                        method=method,
                        payload=payload,
                        real_execution_allowed=real_execution_allowed,
                    )

                    # Check if CREATE_CARD returned a task_id
                    # Task_id is in transport_result.get("summary", {}).get("task_id")
                    # OR in mock mode, task_id might be directly in result
                    task_id = None
                    if transport_result.get("success"):
                        summary = transport_result.get("summary", {})
                        task_id = summary.get("task_id") if isinstance(summary, dict) else None
                        # In mock mode, check for task_id in transport_result directly
                        if task_id is None:
                            task_id = transport_result.get("task_id")

                    # Auto-poll if task_id exists
                    if task_id:
                        execution_context["create_card_task_id"] = task_id

                        # Call poll transport
                        poll_result = poll_transport(
                            task_id=task_id,
                            real_execution_allowed=real_execution_allowed,
                        )

                        execution_context["create_card_poll_status"] = poll_result.get("poll_status")

                        # Check poll success
                        if poll_result.get("success"):
                            # Extract ozon_product_id from poll result
                            poll_ozon_product_id = poll_result.get("ozon_product_id")
                            poll_sku = poll_result.get("sku")
                            poll_offer_id = poll_result.get("offer_id")
                            poll_validation_errors = poll_result.get("validation_errors", [])

                            if poll_ozon_product_id:
                                execution_context["ozon_product_id"] = poll_ozon_product_id
                            if poll_sku:
                                execution_context["sku"] = poll_sku
                            if poll_offer_id:
                                execution_context["offer_id"] = poll_offer_id
                            if poll_validation_errors:
                                execution_context["validation_errors"] = poll_validation_errors
                                all_validation_errors.extend(poll_validation_errors)

                            # Track ozon_api_called from poll
                            if poll_result.get("ozon_api_called"):
                                any_ozon_api_call = True

                        elif poll_result.get("poll_status") in ("failed", "skipped"):
                            # Poll failed/skipped - product not created
                            failure_occurred = True
                            poll_validation_errors = poll_result.get("validation_errors", [])
                            if poll_validation_errors:
                                all_validation_errors.extend(poll_validation_errors)

                            blocked_reasons.append(f"CREATE_CARD_POLL: {poll_result.get('poll_status')} - {poll_result.get('error')}")

                            # Append poll result to transport_result for transparency
                            transport_result["poll_result"] = poll_result

                        elif poll_result.get("poll_status") in ("pending", None) and not poll_result.get("success"):
                            # Poll pending or locked - consider as failure for stop_on_failure
                            if stop_on_failure:
                                failure_occurred = True
                                blocked_reasons.append(f"CREATE_CARD_POLL: {poll_result.get('poll_status')} - {poll_result.get('error')}")
                                transport_result["poll_result"] = poll_result

                elif action_name == "IMPORT_IMAGES":
                    transport_result = transport(
                        endpoint=endpoint,
                        method=method,
                        payload=payload,
                        real_execution_allowed=real_execution_allowed,
                    )
                elif action_name == "UPDATE_PRICE":
                    transport_result = transport(
                        endpoint=endpoint,
                        method=method,
                        payload=payload,
                        real_execution_allowed=real_execution_allowed,
                    )
                elif action_name == "UPDATE_STOCK":
                    transport_result = transport(
                        endpoint=endpoint,
                        method=method,
                        payload=payload,
                        real_execution_allowed=real_execution_allowed,
                    )
                else:
                    transport_result = {
                        "success": False,
                        "error": f"Unknown action: {action_name}",
                    }
            except Exception as e:
                transport_result = {
                    "success": False,
                    "error": str(e),
                    "execution_status": "TRANSPORT_ERROR",
                    "final_decision": "NOT_APPLIED",
                }

            if action_name == "IMPORT_IMAGES":
                _record_image_candidate_failures(
                    execution_context=execution_context,
                    payload=payload,
                    transport_result=transport_result,
                )

            # Distinguish three concepts:
            # - transport_called: executor invoked transport function
            # - ozon_api_called: transport actually called Ozon API
            # - transport_mode: LOCKED/MOCKED/REAL
            transport_called = True  # We called the transport function
            ozon_api_called = transport_result.get("ozon_api_called", False)
            if ozon_api_called:
                any_ozon_api_call = True

            # Determine executor status based on transport result and execution mode
            final_decision = transport_result.get("final_decision")
            success = transport_result.get("success", False)
            execution_status = transport_result.get("execution_status")

            # Key semantic: EXECUTED status only valid when ozon_api_called=True (REAL mode)
            # or when using injected mock transports (MOCKED mode)
            if execution_mode == EXECUTION_MODE_MOCKED:
                # MOCKED mode: mock transport was called
                if final_decision == "APPLIED" or success:
                    executor_status = EXECUTOR_STATUS_EXECUTED
                    applied_actions.append(action_name)
                else:
                    executor_status = EXECUTOR_STATUS_NOT_EXECUTED_LOCKED
                    failure_occurred = True
                    not_applied_actions.append(action_name)
                    blocked_reasons.append(f"{action_name}: {transport_result.get('error', 'Mock transport failed')}")
            elif execution_mode == EXECUTION_MODE_LOCKED:
                # LOCKED mode: real transport called but blocked
                # Never mark as EXECUTED - use NOT_EXECUTED_LOCKED
                if final_decision == "APPLIED" or success:
                    executor_status = EXECUTOR_STATUS_NOT_EXECUTED_LOCKED
                    # Treat as applied for flow control, but not truly executed
                    applied_actions.append(action_name)
                else:
                    failure_occurred = True
                    executor_status = EXECUTOR_STATUS_NOT_EXECUTED_LOCKED
                    not_applied_actions.append(action_name)
                    blocked_reasons.append(f"{action_name}: {transport_result.get('error', 'Transport locked')}")
            else:
                # REAL mode: actual API calls
                if final_decision == "APPLIED" or (success and execution_status == "EXECUTED"):
                    executor_status = EXECUTOR_STATUS_EXECUTED
                    applied_actions.append(action_name)
                else:
                    # Transport failed in real mode
                    executor_status = EXECUTOR_STATUS_EXECUTED  # Was called but failed
                    failure_occurred = True
                    not_applied_actions.append(action_name)
                    blocked_reasons.append(f"{action_name}: {transport_result.get('error', 'Transport failed')}")

            action_results.append({
                "action": action_name,
                "plan_status": plan_status,
                "executor_status": executor_status,
                "reason": plan_reason,
                "endpoint": endpoint,
                "method": method,
                "transport_called": transport_called,
                "ozon_api_called": ozon_api_called,
                "transport_mode": execution_mode,
                "transport_result": {
                    "success": transport_result.get("success"),
                    "execution_status": transport_result.get("execution_status"),
                    "final_decision": transport_result.get("final_decision"),
                    "error": transport_result.get("error"),
                    "summary": transport_result.get("summary"),
                    "poll_result": transport_result.get("poll_result"),  # For CREATE_CARD with poll
                },
            })
            continue

        # Unknown status - safety fallback
        action_results.append({
            "action": action_name,
            "plan_status": plan_status,
            "executor_status": EXECUTOR_STATUS_SKIPPED_BLOCKED,
            "reason": f"UNKNOWN_STATUS: {plan_status}",
            "endpoint": None,
            "method": None,
            "transport_called": False,
            "ozon_api_called": False,
            "transport_mode": execution_mode,
            "transport_result": None,
        })
        not_applied_actions.append(action_name)

    # Determine final decision
    # Note: MAKE_SELLABLE with READY status has NO_SEPARATE_TRANSPORT
    # It should be considered "applied" for final decision purposes only if no prior failures
    ready_actions = [a for a in action_results if a["plan_status"] == "READY"]
    noop_actions = [a for a in action_results if a["plan_status"] == "NO_OP"]
    blocked_actions = [a for a in action_results if a["plan_status"] == "BLOCKED"]

    # Count MAKE_SELLABLE READY as applied only if no failures occurred
    # (MAKE_SELLABLE is auto when stock>0, but if prior action failed, it's not applied)
    effective_applied_count = len(applied_actions)
    if not failure_occurred:
        for a in ready_actions:
            if a["action"] == "MAKE_SELLABLE" and a["executor_status"] == EXECUTOR_STATUS_NO_SEPARATE_TRANSPORT:
                effective_applied_count += 1

    if len(blocked_actions) == len(actions):
        # All actions blocked
        final_decision = FINAL_DECISION_BLOCKED
    elif failure_occurred:
        # Any transport failure results in NOT_APPLIED (per spec)
        final_decision = FINAL_DECISION_NOT_APPLIED
    elif effective_applied_count == len(ready_actions) and len(blocked_actions) == 0:
        # All READY actions applied (including MAKE_SELLABLE auto-apply), no blocked
        final_decision = FINAL_DECISION_APPLIED
    elif effective_applied_count > 0:
        # Some actions applied (no failures, but some blocked)
        final_decision = FINAL_DECISION_PARTIAL_APPLIED
    else:
        # No actions applied
        final_decision = FINAL_DECISION_NOT_APPLIED

    return {
        "version": VERSION,
        "execution_mode": execution_mode,
        "final_decision": final_decision,
        "product_identity": product_identity,
        "execution_context": execution_context,
        "validation_errors": all_validation_errors,
        "actions": action_results,
        "blocked_reasons": blocked_reasons,
        "applied_actions": applied_actions,
        "not_applied_actions": not_applied_actions,
        "summary": {
            "total": len(actions),
            "ready_count": len(ready_actions),
            "noop_count": len(noop_actions),
            "blocked_count": len(blocked_actions),
            "applied_count": len(applied_actions),
            "not_applied_count": len(not_applied_actions),
        },
        "safety": {
            "no_ozon_api_call": not any_ozon_api_call,
            "no_unplanned_action": True,
            "no_blocked_action_called": True,
            "no_noop_action_called": True,
            "stop_on_failure_enforced": stop_on_failure and failure_occurred,
        },
    }


def _make_invalid_result(reason: str) -> dict[str, Any]:
    """Create invalid plan blocked result."""
    return {
        "version": VERSION,
        "execution_mode": EXECUTION_MODE_LOCKED,
        "final_decision": FINAL_DECISION_BLOCKED,
        "product_identity": None,
        "execution_context": {
            "ozon_product_id": None,
            "sku": None,
            "offer_id": None,
            "validation_errors": [],
            "create_card_task_id": None,
            "create_card_poll_status": None,
        },
        "validation_errors": [],
        "actions": [],
        "blocked_reasons": [reason],
        "applied_actions": [],
        "not_applied_actions": [],
        "summary": {
            "total": 0,
            "ready_count": 0,
            "noop_count": 0,
            "blocked_count": 0,
            "applied_count": 0,
            "not_applied_count": 0,
        },
        "safety": {
            "no_ozon_api_call": True,
            "no_unplanned_action": True,
            "no_blocked_action_called": True,
            "no_noop_action_called": True,
            "stop_on_failure_enforced": False,
        },
    }


def build_synthetic_action_plan(
    create_card_status: str = "READY",
    import_images_status: str = "READY",
    update_price_status: str = "READY",
    update_stock_status: str = "READY",
    make_sellable_status: str = "READY",
    product_id: int = 38,
    offer_id: str = "PLATFORM-38",
    ozon_product_id: int = 5178756010,
) -> dict[str, Any]:
    """
    Build synthetic action plan for testing.

    Args:
        create_card_status: CREATE_CARD status (READY/NO_OP/BLOCKED)
        import_images_status: IMPORT_IMAGES status
        update_price_status: UPDATE_PRICE status
        update_stock_status: UPDATE_STOCK status
        make_sellable_status: MAKE_SELLABLE status
        product_id: Test product ID
        offer_id: Test offer ID
        ozon_product_id: Test Ozon product ID

    Returns:
        Synthetic action plan dict
    """
    return {
        "version": "one_click_listing_action_plan_v1",
        "read_only": True,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
        "product_identity": {
            "product_id": product_id,
            "offer_id": offer_id,
            "ozon_product_id": ozon_product_id,
            "sku": None,
        },
        "actions": [
            {"action": "CREATE_CARD", "status": create_card_status, "reason": "TEST"},
            {"action": "IMPORT_IMAGES", "status": import_images_status, "reason": "TEST"},
            {"action": "UPDATE_PRICE", "status": update_price_status, "reason": "TEST"},
            {"action": "UPDATE_STOCK", "status": update_stock_status, "reason": "TEST"},
            {"action": "MAKE_SELLABLE", "status": make_sellable_status, "reason": "TEST"},
        ],
        "summary": {
            "ready_count": sum(1 for s in [create_card_status, import_images_status, update_price_status, update_stock_status, make_sellable_status] if s == "READY"),
            "noop_count": sum(1 for s in [create_card_status, import_images_status, update_price_status, update_stock_status, make_sellable_status] if s == "NO_OP"),
            "blocked_count": sum(1 for s in [create_card_status, import_images_status, update_price_status, update_stock_status, make_sellable_status] if s == "BLOCKED"),
            "total": 5,
        },
        "final_decision": "READY_FOR_GUARDED_EXECUTOR",
    }


def build_synthetic_transport_payloads() -> dict[str, dict[str, Any]]:
    """
    Build synthetic transport payloads for testing.
    """
    return {
        "CREATE_CARD": {
            "items": [{"offer_id": "PLATFORM-38", "name": "Test Product", "category_id": 17028968}],
        },
        "IMPORT_IMAGES": {
            "product_id": 5178756010,
            "images": ["https://example.com/image.jpg"],
        },
        "UPDATE_PRICE": {
            "offer_id": "PLATFORM-38",
            "price": 1000,
        },
        "UPDATE_STOCK": {
            "items": [{"offer_id": "PLATFORM-38", "product_id": 5178756010, "stock": 1, "warehouse_id": 123456}],
        },
    }
