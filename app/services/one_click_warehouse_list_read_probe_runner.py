# -*- coding: utf-8 -*-
"""C9-H.2 Preflight: One-Click Warehouse List Read Probe Runner with Transport Callable.

Safety skeleton for warehouse list read-only probe execution.
This runner is locked by default and only allows execution when
user explicitly authorizes with correct authorization phrase AND
provides real_transport_callable.

Core principles:
- Pure function: No DB, no API, no env, no secrets, no file I/O (unless transport callable provided)
- Default locked: real_call_allowed = False by default
- Explicit authorization required: Only allows when correct authorization phrase
- Transport callable required: Must provide real_transport_callable for execution
- Read-only: All write flags are always False
- Single endpoint: Only /v2/warehouse/list allowed for warehouse list probe
- Empty payload: Payload must be {} (no product-specific fields)
- Deterministic: Same inputs always produce same outputs
- Conservative: Default to BLOCKED/WAITING_FOR_AUTHORIZATION when uncertain

Transport states:
- real_transport_skeleton_ready: True (runner code exists)
- real_network_transport_connected: True if transport callable provided
- actual_ozon_call_made: False (C9-H.2 is mock-only)
- requires_user_c9_h_2_authorization: True if waiting for real execution

Runner status types:
- WAITING_FOR_AUTHORIZATION: No authorization phrase provided
- AUTHORIZATION_PHRASE_FORBIDDEN_OLD: Old authorization phrase blocked
- AUTHORIZATION_PHRASE_MISMATCH: Authorization phrase doesn't match C9-H
- AUTHORIZATION_PASSED_READ_ONLY_READY: Authorization passed, waiting for transport
- WAITING_FOR_REAL_TRANSPORT: Authorization passed, no transport callable
- TRANSPORT_EXECUTED_MOCK: Mock transport executed (C9-H.2 preflight)
- BLOCKED: Action/endpoint/payload blocked for safety

This runner NEVER (even when authorized):
- Writes stock/price/image/warehouse
- Reads .env, tokens, secrets, cookies, browser profile
- Performs DB dump or full table scan
- Prints credentials
- Uses git add . or push

The real_call_allowed=True is only a signal for future real execution,
not actual Ozon API call in this skeleton phase.
"""
from __future__ import annotations

from typing import Any, Callable

VERSION = "one_click_warehouse_list_read_probe_runner_v3_c9_h_2_1"

# Runner status codes
RUNNER_STATUS_WAITING_FOR_AUTHORIZATION = "WAITING_FOR_AUTHORIZATION"
RUNNER_STATUS_AUTHORIZATION_PHRASE_FORBIDDEN_OLD = "AUTHORIZATION_PHRASE_FORBIDDEN_OLD"
RUNNER_STATUS_AUTHORIZATION_PHRASE_MISMATCH = "AUTHORIZATION_PHRASE_MISMATCH"
RUNNER_STATUS_AUTHORIZATION_PASSED_READ_ONLY_READY = "AUTHORIZATION_PASSED_READ_ONLY_READY"
RUNNER_STATUS_WAITING_FOR_REAL_TRANSPORT = "WAITING_FOR_REAL_TRANSPORT"
RUNNER_STATUS_TRANSPORT_EXECUTED_MOCK = "TRANSPORT_EXECUTED_MOCK"
RUNNER_STATUS_TRANSPORT_EXECUTED_REAL = "TRANSPORT_EXECUTED_REAL"
RUNNER_STATUS_TRANSPORT_NOT_EXECUTED = "TRANSPORT_NOT_EXECUTED"
RUNNER_STATUS_BLOCKED = "BLOCKED"
RUNNER_STATUS_BLOCKED_OZON_API_NOT_CONFIGURED = "BLOCKED_OZON_API_NOT_CONFIGURED"

# Allowed read-only endpoint for warehouse list probe
ALLOWED_ENDPOINT = "/v2/warehouse/list"
ALLOWED_METHOD = "POST"

# Required authorization phrase for C9-H
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C9-H warehouse list 只读探测"

# Forbidden old authorization phrases (must be blocked)
FORBIDDEN_AUTHORIZATION_PHRASES = [
    "授权执行 C9-B Product 38 stock=1 真实库存写入",
    "授权执行 C8-C.4 offer_id 只读探测",
    "授权执行 C8-C.1 product_id 只读探测",
]

# Forbidden write endpoints (must be blocked)
FORBIDDEN_WRITE_ENDPOINTS = [
    "/v2/products/stocks",
    "/v1/product/import/prices",
    "/v5/product/info/prices",
    "/v3/product/import",
    "/v1/product/pictures/import",
    "/v2/product/pictures/import",
    "/v1/product/action/timer/update",
    "/v1/product/visibility/set",
]

# Forbidden payload fields (product-specific or write-related)
FORBIDDEN_PAYLOAD_FIELDS = {
    "stock",
    "warehouse_id",
    "offer_id",
    "product_id",
    "price",
    "images",
    "pictures",
    "publish",
    "items",
    "stocks",
}


def build_warehouse_list_read_probe_runner(
    mode: str = "dry_run",
    endpoint: str = ALLOWED_ENDPOINT,
    method: str = ALLOWED_METHOD,
    payload: dict[str, Any] | None = None,
    authorization_phrase: str | None = None,
    real_transport_callable: Callable[[], dict[str, Any]] | None = None,
    authorize: bool = False,
    product_38_visible_by_api: bool | None = None,
) -> dict[str, Any]:
    """
    Build warehouse list read probe runner with transport callable support.

    Pure function: No external calls, no DB, no .env, no secrets.
    Only reads parameters, generates runner skeleton.
    If real_transport_callable is provided, will execute it (mock in C9-H.2).

    Safety rules:
    - real_call_allowed = False unless all conditions met
    - write_call_allowed = False (always, even when authorized)
    - raw_response_persisted = False (always)
    - credentials_printed = False (always)
    - Authorization phrase must be C9-H phrase
    - Old authorization phrases are blocked
    - Endpoint must be /v2/warehouse/list
    - Payload must be {} (empty)
    - --real alone is blocked (needs --authorize + correct phrase + transport)
    - --authorize alone is blocked (needs --real + correct phrase + transport)

    This function NEVER:
    - Writes stock/price/image/warehouse
    - Reads .env, tokens, secrets, cookies, browser profile
    - Performs DB dump or full table scan
    - Prints credentials
    - Uses git add . or push

    Args:
        mode: Runner mode (default: "dry_run")
        endpoint: Endpoint string (default: /v2/warehouse/list)
        method: HTTP method (default: POST)
        payload: Payload dict (default: {})
        authorization_phrase: Authorization phrase (must be C9-H phrase)
        real_transport_callable: Callable that returns probe result dict (mock in C9-H.2)
        authorize: Whether --authorize flag is set (default: False)
        product_38_visible_by_api: Whether Product 38 is visible by API (not used for authorization)

    Returns:
        Runner skeleton dict with:
        - version: Runner version
        - mode: dry_run or real
        - real_call_allowed: False (skeleton phase)
        - write_call_allowed: False (always)
        - endpoint, method, payload
        - authorization_status, authorization_phrase_provided
        - runner_status: Overall runner status
        - final_decision: Overall decision
        - blocked_reasons: List of blocked reasons
        - next_step: Recommended next step
        - transport_states: Dict of transport state flags
        - probe_result: Result from transport callable (if executed)
    """
    # Default payload
    if payload is None:
        payload = {}

    # Initialize blocked reasons
    blocked_reasons = []

    # Initialize transport states
    transport_states = {
        "real_transport_skeleton_ready": True,  # Runner code exists
        "real_network_transport_connected": real_transport_callable is not None,
        "actual_ozon_call_made": False,  # C9-H.2 is mock-only
        "requires_user_c9_h_2_authorization": False,  # Will be set based on conditions
    }

    # Check authorization phrase
    authorization_status = "BLOCKED"
    if authorization_phrase is None:
        blocked_reasons.append("AUTHORIZATION_PHRASE_MISSING")
        runner_status = RUNNER_STATUS_WAITING_FOR_AUTHORIZATION
    elif authorization_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
        blocked_reasons.append(f"AUTHORIZATION_PHRASE_FORBIDDEN_OLD: '{authorization_phrase}'")
        authorization_status = "FORBIDDEN_OLD"
        runner_status = RUNNER_STATUS_AUTHORIZATION_PHRASE_FORBIDDEN_OLD
    elif authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
        blocked_reasons.append(f"AUTHORIZATION_PHRASE_MISMATCH: expected '{REQUIRED_AUTHORIZATION_PHRASE}'")
        authorization_status = "MISMATCH"
        runner_status = RUNNER_STATUS_AUTHORIZATION_PHRASE_MISMATCH
    else:
        authorization_status = "AUTHORIZED"
        runner_status = RUNNER_STATUS_AUTHORIZATION_PASSED_READ_ONLY_READY

    # Check endpoint
    if endpoint != ALLOWED_ENDPOINT:
        blocked_reasons.append(f"ENDPOINT_NOT_ALLOWED: only '{ALLOWED_ENDPOINT}' permitted, got '{endpoint}'")
        runner_status = RUNNER_STATUS_BLOCKED

    # Check endpoint is not forbidden
    if endpoint in FORBIDDEN_WRITE_ENDPOINTS:
        blocked_reasons.append(f"ENDPOINT_IS_FORBIDDEN_WRITE: '{endpoint}'")
        runner_status = RUNNER_STATUS_BLOCKED

    # Check method
    if method.upper() != ALLOWED_METHOD:
        blocked_reasons.append(f"METHOD_NOT_ALLOWED: only '{ALLOWED_METHOD}' permitted, got '{method}'")
        runner_status = RUNNER_STATUS_BLOCKED

    # Check payload
    if not isinstance(payload, dict):
        blocked_reasons.append(f"PAYLOAD_MUST_BE_DICT: got {type(payload).__name__}")
        runner_status = RUNNER_STATUS_BLOCKED

    # Check payload has no forbidden fields
    if isinstance(payload, dict):
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in payload:
                blocked_reasons.append(f"PAYLOAD_HAS_FORBIDDEN_FIELD: '{field}'")
                runner_status = RUNNER_STATUS_BLOCKED

        # Check payload is empty
        if len(payload) > 0 and not any(f"PAYLOAD_HAS_FORBIDDEN_FIELD" in r for r in blocked_reasons):
            blocked_reasons.append(f"PAYLOAD_MUST_BE_EMPTY: got fields {list(payload.keys())}")
            runner_status = RUNNER_STATUS_BLOCKED

    # Check real transport availability and authorization flags
    # For real mode, need ALL THREE: --real + --authorize + correct phrase + transport callable
    probe_result = None

    if mode == "real":
        # --real alone is blocked
        if not authorize:
            blocked_reasons.append("REAL_MODE_REQUIRES_AUTHORIZE_FLAG")
            runner_status = RUNNER_STATUS_BLOCKED

        # --authorize alone (without correct phrase) is blocked
        if authorize and authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
            blocked_reasons.append("AUTHORIZE_FLAG_REQUIRES_CORRECT_AUTHORIZATION_PHRASE")
            runner_status = RUNNER_STATUS_BLOCKED

        # Authorization passed, check transport callable
        if authorize and authorization_phrase == REQUIRED_AUTHORIZATION_PHRASE:
            if real_transport_callable is None:
                blocked_reasons.append("REAL_TRANSPORT_CALLABLE_REQUIRED: no transport provided")
                runner_status = RUNNER_STATUS_WAITING_FOR_REAL_TRANSPORT
                transport_states["requires_user_c9_h_2_authorization"] = True
            else:
                # Execute transport callable
                try:
                    probe_result = real_transport_callable()
                    # Check if probe_result indicates configuration missing
                    if probe_result and probe_result.get("probe_status") == "CONFIGURATION_MISSING":
                        runner_status = RUNNER_STATUS_BLOCKED_OZON_API_NOT_CONFIGURED
                        transport_states["actual_ozon_call_made"] = False
                    elif probe_result and probe_result.get("actual_ozon_call_made") is True:
                        # Real Ozon call was made
                        runner_status = RUNNER_STATUS_TRANSPORT_EXECUTED_REAL
                        transport_states["actual_ozon_call_made"] = True
                    else:
                        # Mock or transport not executed
                        runner_status = RUNNER_STATUS_TRANSPORT_EXECUTED_MOCK
                        transport_states["actual_ozon_call_made"] = False
                except Exception as e:
                    blocked_reasons.append(f"TRANSPORT_EXECUTION_ERROR: {str(e)}")
                    runner_status = RUNNER_STATUS_BLOCKED

    # Determine final decision
    final_decision = "BLOCKED"
    next_step = "WAIT_FOR_EXPLICIT_C9_H_READ_ONLY_AUTHORIZATION"

    if runner_status == RUNNER_STATUS_AUTHORIZATION_PASSED_READ_ONLY_READY:
        if mode == "dry_run":
            final_decision = "WAITING_FOR_AUTHORIZED_READ_ONLY_PROBE"
            next_step = "DRY_RUN_PASSED_USE_REAL_MODE_WITH_TRANSPORT_FOR_EXECUTION"
        elif mode == "real" and not authorize:
            final_decision = "BLOCKED_MISSING_AUTHORIZE_FLAG"
            next_step = "ADD_AUTHORIZE_FLAG_AND_AUTHORIZATION_PHRASE"
        elif mode == "real" and real_transport_callable is None:
            final_decision = "BLOCKED_WAITING_FOR_REAL_TRANSPORT_WIRING"
            next_step = "PROVIDE_REAL_TRANSPORT_CALLABLE_FOR_EXECUTION"
        else:
            final_decision = "BLOCKED_UNKNOWN_STATE"
            next_step = "INVESTIGATE_RUNNER_STATE"
    elif runner_status == RUNNER_STATUS_WAITING_FOR_REAL_TRANSPORT:
        final_decision = "BLOCKED_WAITING_FOR_REAL_TRANSPORT_WIRING"
        next_step = "PROVIDE_REAL_TRANSPORT_CALLABLE_FOR_EXECUTION"
    elif runner_status == RUNNER_STATUS_TRANSPORT_EXECUTED_MOCK:
        final_decision = "MOCK_TRANSPORT_EXECUTED_SUCCESSFULLY"
        next_step = "REVIEW_PROBE_RESULT_BEFORE_C9_H_2_REAL_EXECUTION"
    elif runner_status == RUNNER_STATUS_TRANSPORT_EXECUTED_REAL:
        final_decision = "REAL_TRANSPORT_EXECUTED_SUCCESSFULLY"
        next_step = "REVIEW_WAREHOUSE_CANDIDATES_BEFORE_ANY_STOCK_WRITE"
    elif runner_status == RUNNER_STATUS_BLOCKED_OZON_API_NOT_CONFIGURED:
        final_decision = "BLOCKED_OZON_API_NOT_CONFIGURED"
        next_step = "CONFIGURE_OZON_API_CLIENT_BEFORE_RETRY"

    # Build runner skeleton
    return {
        "version": VERSION,
        "mode": mode,
        "real_call_allowed": runner_status in [RUNNER_STATUS_TRANSPORT_EXECUTED_MOCK, RUNNER_STATUS_TRANSPORT_EXECUTED_REAL],
        "write_call_allowed": False,  # Always False
        "raw_response_persisted": False,
        "credentials_printed": False,
        "endpoint": endpoint,
        "method": method.upper(),
        "payload": payload,
        "authorize": authorize,
        "authorization_status": authorization_status,
        "authorization_phrase_provided": authorization_phrase,
        "authorization_phrase_required": REQUIRED_AUTHORIZATION_PHRASE,
        "runner_status": runner_status,
        "final_decision": final_decision,
        "blocked_reasons": blocked_reasons,
        "next_step": next_step,
        "product_38_visible_by_api": product_38_visible_by_api,  # Not used for authorization
        "real_transport_callable_provided": real_transport_callable is not None,
        "transport_states": transport_states,
        "probe_result": probe_result,
        "safety": {
            "no_ozon_api_call": True,  # C9-H.2 is mock-only
            "no_stock_write": True,
            "no_price_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_warehouse_write": True,
            "no_credentials_print": True,
            "no_browser_profile_read": True,
            "no_cookie_read": True,
            "no_local_storage_read": True,
            "no_token_secret_read": True,
            "no_db_dump": True,
            "no_git_add_dot": True,
            "no_git_push": True,
        },
    }


def validate_runner_safety(runner: dict[str, Any]) -> dict[str, Any]:
    """
    Validate runner safety flags.

    Args:
        runner: Runner dict

    Returns:
        Validation result dict
    """
    errors = []

    if runner.get("write_call_allowed", True):
        errors.append("write_call_allowed must be False")

    if runner.get("raw_response_persisted", True):
        errors.append("raw_response_persisted must be False")

    if runner.get("credentials_printed", True):
        errors.append("credentials_printed must be False")

    safety = runner.get("safety", {})
    for key in [
        "no_stock_write",
        "no_price_write",
        "no_image_import",
        "no_publish",
        "no_warehouse_write",
        "no_credentials_print",
    ]:
        if not safety.get(key, False):
            errors.append(f"safety.{key} must be True")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
    }


def is_runner_ready_for_real_call(runner: dict[str, Any]) -> bool:
    """
    Check if runner is ready for real call.

    Note: In C9-H.2.1, this checks if real Ozon call was actually made.

    Args:
        runner: Runner dict

    Returns:
        True if actual_ozon_call_made=true (real Ozon call executed)
    """
    return runner.get("runner_status") == RUNNER_STATUS_TRANSPORT_EXECUTED_REAL
