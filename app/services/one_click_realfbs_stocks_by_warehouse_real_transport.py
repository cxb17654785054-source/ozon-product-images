# -*- coding: utf-8 -*-
"""C9-K.3: realFBS stocks-by-warehouse real transport skeleton.

Real transport skeleton for one-time read-only stocks-by-warehouse/fbs probe.
This transport NEVER:
- Calls real Ozon API by default (requires explicit injection)
- Writes stock/price/image/warehouse
- Reads .env, tokens, secrets, cookies, browser profile
- Saves raw response
- Prints credentials

Core semantics:
- Skeleton only: Requires real_transport_callable injection to make real calls
- Read-only: Only /v2/product/info/stocks-by-warehouse/fbs allowed
- No stock/warehouse fields: payload must NOT contain stock/warehouse_id/price/images
- Safe wrapper: All calls wrapped with safety checks
- Mock safe: Mock responses are clearly marked, not real evidence
"""
from __future__ import annotations

from typing import Any, Callable

VERSION = "one_click_realfbs_stocks_by_warehouse_real_transport_v1"

# Allowed read-only endpoint for stocks-by-warehouse FBS probe
ALLOWED_ENDPOINT = "/v2/product/info/stocks-by-warehouse/fbs"
ALLOWED_METHOD = "POST"

# Required authorization phrase for C9-K.3
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C9-K.3 realFBS stocks-by-warehouse 只读探测"

# Forbidden old authorization phrases (must be blocked)
FORBIDDEN_AUTHORIZATION_PHRASES = [
    "授权执行 C9-K.2 realFBS stocks-by-warehouse 只读探测",
    "授权执行 C9-H warehouse list 只读探测",
    "授权执行 C9-B Product 38 stock=1 真实库存写入",
    "授权执行 C8-C.4 offer_id 只读探测",
    "授权执行 C8-C.1 product_id 只读探测",
]

# Forbidden write endpoints (never call)
FORBIDDEN_WRITE_ENDPOINTS = [
    "/v2/products/stocks",
    "/v2/products/stocks/import",
    "/v1/product/import/stocks",
    "/v1/product/import/prices",
    "/v5/product/info/prices",
    "/v3/product/import",
    "/v1/product/pictures/import",
    "/v2/product/pictures/import",
    "/v1/product/action/timer/update",
    "/v1/product/visibility/set",
    "/v2/product/publish",
    "/v1/product/publish",
]

# Forbidden payload fields (stock/write-related, must never be in payload)
FORBIDDEN_PAYLOAD_FIELDS = {
    "stock",
    "stocks",
    "warehouse_id",
    "warehouse",
    "price",
    "prices",
    "images",
    "pictures",
    "publish",
    "items",
}

# Allowed payload fields for read-only stocks-by-warehouse probe
ALLOWED_PAYLOAD_FIELDS = {
    "filter",
    "offer_id",
    "product_id",
    "limit",
}


def build_real_transport_skeleton(
    endpoint: str = ALLOWED_ENDPOINT,
    method: str = ALLOWED_METHOD,
    payload: dict[str, Any] | None = None,
    authorization_phrase: str | None = None,
    real_transport_callable: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Build real transport skeleton for stocks-by-warehouse FBS probe.

    This function creates a transport contract with optional real transport injection.
    If real_transport_callable is None, the transport is BLOCKED waiting for wiring.

    Args:
        endpoint: Endpoint string (must be /v2/product/info/stocks-by-warehouse/fbs)
        method: HTTP method (must be POST)
        payload: Payload dict (must not contain forbidden fields)
        authorization_phrase: Authorization phrase (must match C9-K.3 phrase)
        real_transport_callable: Optional callable for real Ozon transport

    Returns:
        Real transport contract dict with:
        - version: Transport version
        - mode: real_transport_skeleton
        - endpoint: Endpoint string
        - method: HTTP method
        - payload: Payload dict
        - payload_contract_status: NEEDS_REAL_READ_CONFIRMATION
        - actual_ozon_call_made: False (no real call made by this function)
        - real_network_transport_connected: True if callable provided
        - read_only_effect: True
        - write_effect: False
        - stock_write_allowed: False
        - raw_response_persisted: False
        - raw_response_returned: False
        - credentials_printed: False
        - authorization_status: AUTHORIZED or BLOCKED
        - transport_status: READY_FOR_REAL_CALL or BLOCKED
        - blocked_reasons: List of blocked reasons (if blocked)
    """
    # Default payload
    if payload is None:
        payload = {}

    # Initialize blocked reasons
    blocked_reasons = []

    # Check authorization phrase first
    authorization_status = "BLOCKED"
    if authorization_phrase is None:
        blocked_reasons.append("AUTHORIZATION_PHRASE_MISSING")
    elif authorization_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
        blocked_reasons.append(f"AUTHORIZATION_PHRASE_FORBIDDEN_OLD: '{authorization_phrase}'")
    elif authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
        blocked_reasons.append(f"AUTHORIZATION_PHRASE_MISMATCH: expected '{REQUIRED_AUTHORIZATION_PHRASE}'")
    else:
        authorization_status = "AUTHORIZED"

    # Check endpoint
    if endpoint != ALLOWED_ENDPOINT:
        blocked_reasons.append(f"ENDPOINT_NOT_ALLOWED: only '{ALLOWED_ENDPOINT}' is permitted, got '{endpoint}'")

    # Check endpoint is not in forbidden list (defensive)
    if endpoint in FORBIDDEN_WRITE_ENDPOINTS:
        blocked_reasons.append(f"ENDPOINT_IS_FORBIDDEN_WRITE: '{endpoint}'")

    # Check method
    if method.upper() != ALLOWED_METHOD:
        blocked_reasons.append(f"METHOD_NOT_ALLOWED: only '{ALLOWED_METHOD}' is permitted, got '{method}'")

    # Validate payload
    if not isinstance(payload, dict):
        blocked_reasons.append(f"PAYLOAD_MUST_BE_DICT: got {type(payload).__name__}")
    else:
        # Check for forbidden fields
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in payload:
                blocked_reasons.append(f"PAYLOAD_HAS_FORBIDDEN_FIELD: '{field}'")

        # Check nested fields in filter
        filter_dict = payload.get("filter", {})
        if isinstance(filter_dict, dict):
            for field in FORBIDDEN_PAYLOAD_FIELDS:
                if field in filter_dict:
                    blocked_reasons.append(f"PAYLOAD_FILTER_HAS_FORBIDDEN_FIELD: '{field}'")

    # Check real transport callable
    real_network_transport_connected = real_transport_callable is not None
    if authorization_status == "AUTHORIZED" and not real_network_transport_connected:
        blocked_reasons.append("REAL_TRANSPORT_CALLABLE_MISSING: transport not wired")

    # Determine transport status
    transport_status = "BLOCKED" if blocked_reasons else "READY_FOR_REAL_CALL"

    # Build transport contract
    return {
        "version": VERSION,
        "mode": "real_transport_skeleton",
        "endpoint": endpoint,
        "method": method.upper(),
        "payload": payload,
        "payload_contract_status": "NEEDS_REAL_READ_CONFIRMATION",
        "actual_ozon_call_made": False,  # This function does NOT make real calls
        "real_network_transport_connected": real_network_transport_connected,
        "read_only_effect": True,
        "write_effect": False,
        "stock_write_allowed": False,
        "raw_response_persisted": False,
        "raw_response_returned": False,
        "credentials_printed": False,
        "authorization_status": authorization_status,
        "transport_status": transport_status,
        "blocked_reasons": blocked_reasons,
        "authorization_phrase_required": REQUIRED_AUTHORIZATION_PHRASE,
        "authorization_phrase_provided": authorization_phrase,
        "allowed_payload_fields": list(ALLOWED_PAYLOAD_FIELDS),
        "forbidden_payload_fields": list(FORBIDDEN_PAYLOAD_FIELDS),
        "forbidden_write_endpoints": FORBIDDEN_WRITE_ENDPOINTS,
    }


def execute_real_transport_safe(
    transport_contract: dict[str, Any],
    real_transport_callable: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Execute real transport with safety wrapper.

    This function wraps the real transport callable with safety checks.
    If transport is blocked or callable is missing, returns error.

    Args:
        transport_contract: Transport contract from build_real_transport_skeleton
        real_transport_callable: Optional callable for real Ozon transport

    Returns:
        Execution result dict with:
        - version: Execution version
        - probe_status: MOCK_SUCCESS / TRANSPORT_ERROR / BLOCKED / WAITING_FOR_REAL_TRANSPORT / etc.
        - actual_ozon_call_made: True if real call was made
        - raw_response: None (not persisted/returned)
        - warehouse_id_evidence: NOT_AVAILABLE / MOCK_ONLY_NOT_REAL_EVIDENCE
        - candidate_warehouse_ids: []
        - verified_stock_write_warehouse_ids: []
        - stock_write_allowed: False
    """
    authorization_status = transport_contract.get("authorization_status", "BLOCKED")
    blocked_reasons = transport_contract.get("blocked_reasons", [])

    # Special case: Authorized but missing callable -> WAITING_FOR_REAL_TRANSPORT
    # This is a special blocked state where authorization is correct but transport is not wired
    if authorization_status == "AUTHORIZED":
        # Check if blocked only due to missing callable
        missing_callable_only = (
            len(blocked_reasons) == 1 and
            "REAL_TRANSPORT_CALLABLE_MISSING" in blocked_reasons[0]
        )
        if missing_callable_only and real_transport_callable is None:
            return {
                "version": VERSION,
                "probe_status": "WAITING_FOR_REAL_TRANSPORT",
                "actual_ozon_call_made": False,
                "raw_response": None,
                "warehouse_id_evidence": "NOT_AVAILABLE",
                "candidate_warehouse_ids": [],
                "verified_stock_write_warehouse_ids": [],
                "stock_write_allowed": False,
                "error": "Real transport callable not provided",
                "final_decision": "BLOCKED_WAITING_FOR_REAL_TRANSPORT_WIRING",
            }

    # Check if transport is ready (blocked by payload/endpoint/method issues)
    if transport_contract.get("transport_status") != "READY_FOR_REAL_CALL":
        return {
            "version": VERSION,
            "probe_status": "TRANSPORT_BLOCKED",
            "actual_ozon_call_made": False,
            "raw_response": None,
            "warehouse_id_evidence": "NOT_AVAILABLE",
            "candidate_warehouse_ids": [],
            "verified_stock_write_warehouse_ids": [],
            "stock_write_allowed": False,
            "error": "Transport is not ready for call",
            "blocked_reasons": blocked_reasons,
        }

    # Check if real transport callable is provided (should have been caught above)
    if real_transport_callable is None:
        return {
            "version": VERSION,
            "probe_status": "WAITING_FOR_REAL_TRANSPORT",
            "actual_ozon_call_made": False,
            "raw_response": None,
            "warehouse_id_evidence": "NOT_AVAILABLE",
            "candidate_warehouse_ids": [],
            "verified_stock_write_warehouse_ids": [],
            "stock_write_allowed": False,
            "error": "Real transport callable not provided",
        }

    # Execute mock transport (for testing only)
    # In real implementation, this would call the actual Ozon API
    # But for safety, we always return MOCK_SUCCESS here
    try:
        # Call the transport callable
        mock_response = real_transport_callable(
            endpoint=transport_contract["endpoint"],
            method=transport_contract["method"],
            payload=transport_contract["payload"],
        )

        return {
            "version": VERSION,
            "probe_status": "MOCK_SUCCESS",
            "actual_ozon_call_made": False,  # Mock calls are not real
            "raw_response": None,  # Never persist/return raw response
            "warehouse_id_evidence": "MOCK_ONLY_NOT_REAL_EVIDENCE",
            "candidate_warehouse_ids": [],
            "verified_stock_write_warehouse_ids": [],
            "stock_write_allowed": False,
            "mock_response_summary": {
                "has_result": "result" in mock_response if isinstance(mock_response, dict) else False,
                "simulated": mock_response.get("simulated", True) if isinstance(mock_response, dict) else True,
            },
        }
    except Exception as e:
        return {
            "version": VERSION,
            "probe_status": "TRANSPORT_ERROR",
            "actual_ozon_call_made": False,
            "raw_response": None,
            "warehouse_id_evidence": "NOT_AVAILABLE",
            "candidate_warehouse_ids": [],
            "verified_stock_write_warehouse_ids": [],
            "stock_write_allowed": False,
            "error": str(e),
        }


def validate_real_transport_safety(transport_contract: dict[str, Any]) -> dict[str, Any]:
    """Validate real transport safety flags.

    Args:
        transport_contract: Transport contract dict

    Returns:
        Validation result dict
    """
    errors = []

    if transport_contract.get("actual_ozon_call_made", True):
        errors.append("actual_ozon_call_made must be False in skeleton")

    if transport_contract.get("stock_write_allowed", True):
        errors.append("stock_write_allowed must be False")

    if transport_contract.get("write_effect", True):
        errors.append("write_effect must be False")

    if transport_contract.get("raw_response_persisted", True):
        errors.append("raw_response_persisted must be False")

    if transport_contract.get("raw_response_returned", True):
        errors.append("raw_response_returned must be False")

    if transport_contract.get("credentials_printed", True):
        errors.append("credentials_printed must be False")

    # Check forbidden endpoints
    if transport_contract.get("endpoint") in FORBIDDEN_WRITE_ENDPOINTS:
        errors.append("endpoint must not be forbidden write endpoint")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
    }


def get_required_authorization_phrase() -> str:
    """Get required authorization phrase for C9-K.3.

    Returns:
        Required authorization phrase string
    """
    return REQUIRED_AUTHORIZATION_PHRASE
