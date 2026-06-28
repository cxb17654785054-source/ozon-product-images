# -*- coding: utf-8 -*-
"""C9-K.2 Read-Only Stocks-by-Warehouse FBS Probe Transport.

Minimal transport for one-time read-only stocks-by-warehouse/fbs probe.
This transport ONLY allows:
- endpoint: /v2/product/info/stocks-by-warehouse/fbs
- http_method: POST
- payload: Product 38 anchor with offer_id filter (NO stock/warehouse_id/price fields)

Core principles:
- One-time use: Only for C9-K.2 single read-only stocks-by-warehouse probe
- Read-only: Only /v2/product/info/stocks-by-warehouse/fbs allowed
- Product anchor: Allow offer_id filter for Product 38
- No stock/warehouse fields: payload must NOT contain stock/warehouse_id/price/images
- No credentials print: Never log/print Client-Id/Api-Key
- No raw response persist: Only return summary
- Fail fast: Exit on any error, no retry with write endpoints
- No write operations: All write endpoints explicitly forbidden

This transport NEVER:
- Calls /v2/products/stocks, /v1/product/import/stocks, /v3/product/import, etc.
- Prints credentials
- Saves raw response
- Retries with fallback endpoints
- Accepts stock/warehouse_id/price/images in payload
"""
from __future__ import annotations

from typing import Any

VERSION = "one_click_realfbs_stocks_by_warehouse_probe_transport_v1"

# Allowed read-only endpoint for stocks-by-warehouse FBS probe
ALLOWED_ENDPOINT = "/v2/product/info/stocks-by-warehouse/fbs"
ALLOWED_METHOD = "POST"

# Required authorization phrase for C9-K.2
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C9-K.2 realFBS stocks-by-warehouse 只读探测"

# Forbidden old authorization phrases (must be blocked)
FORBIDDEN_AUTHORIZATION_PHRASES = [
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
    "items",  # items is used for write operations
}

# Allowed payload fields for read-only stocks-by-warehouse probe
ALLOWED_PAYLOAD_FIELDS = {
    "filter",
    "offer_id",
    "product_id",
    "limit",
}


def build_stocks_by_warehouse_fbs_probe_transport(
    endpoint: str = ALLOWED_ENDPOINT,
    method: str = ALLOWED_METHOD,
    payload: dict[str, Any] | None = None,
    authorization_phrase: str | None = None,
) -> dict[str, Any]:
    """
    Build read-only stocks-by-warehouse FBS probe transport (contract only, no real call).

    This function validates transport parameters and returns a contract dict.
    It does NOT call real Ozon API.

    Payload contract:
    - Allow: filter, offer_id, product_id, limit
    - Forbidden: stock, stocks, warehouse_id, warehouse, price, prices, images, pictures, publish, items
    - Product 38 anchor: filter.offer_id = ["PLATFORM-38"] allowed

    Safety checks:
    1. endpoint must be /v2/product/info/stocks-by-warehouse/fbs
    2. method must be POST
    3. payload must not contain forbidden fields (stock/warehouse_id/price/images/items)
    4. authorization_phrase must match required phrase (C9-K.2)
    5. authorization_phrase must not be forbidden old phrases
    6. endpoint must not be in forbidden write endpoints list

    Args:
        endpoint: Endpoint string (must be /v2/product/info/stocks-by-warehouse/fbs)
        method: HTTP method (must be POST)
        payload: Payload dict (must not contain forbidden fields)
        authorization_phrase: Authorization phrase (must match C9-K.2 phrase)

    Returns:
        Transport contract dict with:
        - version: Transport version
        - mode: read_only_probe_transport
        - endpoint: Endpoint string
        - method: HTTP method
        - payload: Payload dict
        - payload_contract_status: NEEDS_OFFICIAL_CONFIRMATION or CONFIRMED_READ_ONLY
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
        - actual_ozon_call_made: False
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

            # Check offer_id array for forbidden values
            offer_id_list = filter_dict.get("offer_id", [])
            if isinstance(offer_id_list, list):
                for offer_id in offer_id_list:
                    # offer_id should be string, not containing forbidden keywords
                    if isinstance(offer_id, str):
                        for forbidden in ["stock", "warehouse", "price", "images"]:
                            if forbidden in offer_id.lower():
                                blocked_reasons.append(f"OFFER_ID_CONTAINS_FORBIDDEN_KEYWORD: '{offer_id}'")

    # Determine payload contract status
    payload_contract_status = "NEEDS_OFFICIAL_CONFIRMATION"
    if len(blocked_reasons) == 0 and isinstance(payload, dict):
        # Check if payload only has allowed fields
        all_fields = set(payload.keys())
        if all_fields.issubset(ALLOWED_PAYLOAD_FIELDS):
            filter_dict = payload.get("filter", {})
            if isinstance(filter_dict, dict):
                filter_fields = set(filter_dict.keys())
                if filter_fields.issubset(ALLOWED_PAYLOAD_FIELDS):
                    payload_contract_status = "CONFIRMED_READ_ONLY_FIELDS"

    # Determine transport status
    transport_status = "BLOCKED" if blocked_reasons else "READY_FOR_SINGLE_READ_ONLY_CALL"

    # Build transport contract
    return {
        "version": VERSION,
        "mode": "read_only_probe_transport",
        "endpoint": endpoint,
        "method": method.upper(),
        "payload": payload,
        "payload_contract_status": payload_contract_status,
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
        "actual_ozon_call_made": False,
        "authorization_status": authorization_status,
        "transport_status": transport_status,
        "blocked_reasons": blocked_reasons,
        "authorization_phrase_required": REQUIRED_AUTHORIZATION_PHRASE,
        "authorization_phrase_provided": authorization_phrase,
        "allowed_payload_fields": list(ALLOWED_PAYLOAD_FIELDS),
        "forbidden_payload_fields": list(FORBIDDEN_PAYLOAD_FIELDS),
        "forbidden_write_endpoints": FORBIDDEN_WRITE_ENDPOINTS,
    }


def validate_endpoint_is_allowed(endpoint: str) -> dict[str, Any]:
    """
    Validate endpoint is allowed for stocks-by-warehouse FBS probe.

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


def validate_payload_has_no_forbidden_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Validate payload has no forbidden fields.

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

    # Check nested fields in filter
    filter_dict = payload.get("filter", {})
    if isinstance(filter_dict, dict):
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in filter_dict:
                errors.append(f"Forbidden field '{field}' in payload.filter")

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
    Get required authorization phrase for C9-K.2.

    Returns:
        Required authorization phrase string
    """
    return REQUIRED_AUTHORIZATION_PHRASE


def build_product_38_anchor_payload() -> dict[str, Any]:
    """
    Build Product 38 anchor payload for read-only probe.

    This is NOT a real call. Used for contract validation only.

    Returns:
        Payload dict with Product 38 anchor (offer_id filter)
    """
    return {
        "filter": {
            "offer_id": ["PLATFORM-38"],
        },
        "limit": 100,
    }