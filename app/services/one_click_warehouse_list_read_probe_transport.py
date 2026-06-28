# -*- coding: utf-8 -*-
"""C9-H Read-Only Warehouse List Probe Transport.

Minimal transport for one-time read-only warehouse list probe.
This transport ONLY allows:
- endpoint: /v2/warehouse/list
- http_method: POST
- payload: {} (empty, no product-specific fields)

Core principles:
- One-time use: Only for C9-H single read-only warehouse list probe
- Read-only: Only /v2/warehouse/list allowed
- No product fields: payload must be empty {}
- No credentials print: Never log/print Client-Id/Api-Key
- No raw response persist: Only return summary
- Fail fast: Exit on any error, no retry with write endpoints
- No write operations: All write endpoints explicitly forbidden

This transport NEVER:
- Calls /v2/products/stocks, /v3/product/import, etc.
- Prints credentials
- Saves raw response
- Retries with fallback endpoints
- Accepts product-specific payload (offer_id, product_id, stock, warehouse_id)
"""
from __future__ import annotations

from typing import Any

VERSION = "one_click_warehouse_list_read_probe_transport_v1"

# Allowed read-only endpoint for warehouse list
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

# Forbidden write endpoints (never call)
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


def build_warehouse_list_read_probe_transport(
    endpoint: str = ALLOWED_ENDPOINT,
    method: str = ALLOWED_METHOD,
    payload: dict[str, Any] | None = None,
    authorization_phrase: str | None = None,
) -> dict[str, Any]:
    """
    Build read-only warehouse list probe transport (contract only, no real call).

    This function validates transport parameters and returns a contract dict.
    It does NOT call real Ozon API.

    Safety checks:
    1. endpoint must be /v2/warehouse/list
    2. method must be POST
    3. payload must be empty {} or None
    4. authorization_phrase must match required phrase (C9-H)
    5. authorization_phrase must not be forbidden old phrases
    6. payload must not contain forbidden fields

    Args:
        endpoint: Endpoint string (must be /v2/warehouse/list)
        method: HTTP method (must be POST)
        payload: Payload dict (must be {} or None)
        authorization_phrase: Authorization phrase (must match C9-H phrase)

    Returns:
        Transport contract dict with:
        - version: Transport version
        - mode: read_only_probe_transport
        - endpoint: Endpoint string
        - method: HTTP method
        - payload: Payload dict
        - read_only_effect: True
        - write_effect: False
        - ozon_write_allowed: False
        - stock_write_allowed: False
        - price_write_allowed: False
        - publish_allowed: False
        - image_import_allowed: False
        - product_import_allowed: False
        - raw_response_persisted: False
        - credentials_printed: False
        - authorization_status: AUTHORIZED or BLOCKED
        - transport_status: READY_FOR_SINGLE_READ_ONLY_CALL or BLOCKED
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

    # Check payload is empty
    if isinstance(payload, dict) and len(payload) > 0:
        # Check for forbidden fields
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in payload:
                blocked_reasons.append(f"PAYLOAD_HAS_FORBIDDEN_FIELD: '{field}'")

        # If no forbidden fields but still not empty, warn
        if not any(f"PAYLOAD_HAS_FORBIDDEN_FIELD" in r for r in blocked_reasons):
            blocked_reasons.append(f"PAYLOAD_MUST_BE_EMPTY: got {payload}")

    # Determine transport status
    transport_status = "BLOCKED" if blocked_reasons else "READY_FOR_SINGLE_READ_ONLY_CALL"

    # Build transport contract
    return {
        "version": VERSION,
        "mode": "read_only_probe_transport",
        "endpoint": endpoint,
        "method": method.upper(),
        "payload": payload,
        "read_only_effect": True,
        "write_effect": False,
        "ozon_write_allowed": False,
        "stock_write_allowed": False,
        "price_write_allowed": False,
        "publish_allowed": False,
        "image_import_allowed": False,
        "product_import_allowed": False,
        "raw_response_persisted": False,
        "credentials_printed": False,
        "authorization_status": authorization_status,
        "transport_status": transport_status,
        "blocked_reasons": blocked_reasons,
        "authorization_phrase_required": REQUIRED_AUTHORIZATION_PHRASE,
        "authorization_phrase_provided": authorization_phrase,
    }


def validate_endpoint_is_allowed(endpoint: str) -> dict[str, Any]:
    """
    Validate endpoint is allowed for warehouse list probe.

    Args:
        endpoint: Endpoint string

    Returns:
        Validation result dict
    """
    if endpoint == ALLOWED_ENDPOINT:
        return {
            "valid": True,
            "error": None,
            "endpoint": endpoint,
        }

    if endpoint in FORBIDDEN_WRITE_ENDPOINTS:
        return {
            "valid": False,
            "error": f"Endpoint '{endpoint}' is forbidden write endpoint",
            "endpoint": endpoint,
        }

    return {
        "valid": False,
        "error": f"Endpoint '{endpoint}' is not allowed, only '{ALLOWED_ENDPOINT}' permitted",
        "endpoint": endpoint,
    }


def validate_payload_is_empty(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Validate payload is empty or has no forbidden fields.

    Args:
        payload: Payload dict

    Returns:
        Validation result dict
    """
    errors = []

    if not isinstance(payload, dict):
        return {
            "valid": False,
            "errors": [f"Payload must be dict, got {type(payload).__name__}"],
        }

    # Check for forbidden fields
    for field in FORBIDDEN_PAYLOAD_FIELDS:
        if field in payload:
            errors.append(f"Forbidden field '{field}' in payload")

    # Check payload is empty
    if len(payload) > 0 and len(errors) == 0:
        errors.append(f"Payload must be empty {{}}, got fields: {list(payload.keys())}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "payload": payload,
    }


def validate_authorization_phrase(authorization_phrase: str | None) -> dict[str, Any]:
    """
    Validate authorization phrase.

    Args:
        authorization_phrase: Authorization phrase string

    Returns:
        Validation result dict
    """
    errors = []

    if authorization_phrase is None:
        errors.append("Authorization phrase is missing")
        return {
            "valid": False,
            "errors": errors,
            "status": "MISSING",
        }

    if authorization_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
        errors.append(f"Authorization phrase '{authorization_phrase}' is forbidden (old phrase)")
        return {
            "valid": False,
            "errors": errors,
            "status": "FORBIDDEN_OLD",
        }

    if authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
        errors.append(f"Authorization phrase mismatch: expected '{REQUIRED_AUTHORIZATION_PHRASE}'")
        return {
            "valid": False,
            "errors": errors,
            "status": "MISMATCH",
        }

    return {
        "valid": True,
        "errors": [],
        "status": "AUTHORIZED",
    }


def is_transport_ready_for_call(transport_contract: dict[str, Any]) -> bool:
    """
    Check if transport is ready for single read-only call.

    Args:
        transport_contract: Transport contract dict

    Returns:
        True if ready, False if blocked
    """
    return transport_contract.get("transport_status") == "READY_FOR_SINGLE_READ_ONLY_CALL"


def get_required_authorization_phrase() -> str:
    """
    Get required authorization phrase for C9-H.

    Returns:
        Required authorization phrase string
    """
    return REQUIRED_AUTHORIZATION_PHRASE