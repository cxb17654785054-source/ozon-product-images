# -*- coding: utf-8 -*-
"""C8-B.2 One-Click Real Read Probe Execution Adapter.

Controlled execution adapter for future first Ozon read-only probe call.
This adapter uses transport injection pattern to avoid direct HTTP client imports.

Core principles:
- Transport injection: HTTP calls only through injected transport interface
- Default locked: No execution without explicit authorization and transport
- Product-38-locked: Only accepts product_id=38, offer_id=PLATFORM-38
- Read-only: All write flags are always False
- Single endpoint: Only /v3/product/info/list allowed
- Single product: Only Product 38, no batch
- Response summary only: Raw response not persisted or printed
- No credential access: No .env, token, secret, cookie, browser profile read
- No UI integration: Pure function, no FastAPI/router

Adapter status types:
- WAITING_FOR_AUTHORIZATION: No explicit authorization provided
- WAITING_FOR_TRANSPORT: Authorization passed but no transport injected
- AUTHORIZED_READY_TO_CALL: Authorization passed, transport injected (future signal)
- BLOCKED: Product/endpoint/payload validation failed
- PROBE_CALL_COMPLETED: Transport call completed (with fake transport in tests)
- PROBE_CALL_FAILED: Transport call failed (with fake transport in tests)

Transport interface:
- transport(endpoint: str, method: str, payload: dict) -> dict
- If transport is None: WAITING_FOR_TRANSPORT, no execution
- Tests should inject fake transport that returns mock response
- Real transport will be injected separately in future phase

This adapter NEVER (even with transport):
- Imports requests/httpx/aiohttp/urllib directly
- Reads .env, tokens, secrets, cookies, browser profile
- Writes stock/price/image/warehouse
- Calls write endpoints
- Persists raw response
- Prints credentials
- Uses git add . or push
"""
from __future__ import annotations

from typing import Any, Callable


VERSION = "one_click_real_read_probe_execution_adapter_v1"

# Adapter status codes
ADAPTER_STATUS_WAITING_FOR_AUTHORIZATION = "WAITING_FOR_AUTHORIZATION"
ADAPTER_STATUS_WAITING_FOR_TRANSPORT = "WAITING_FOR_TRANSPORT"
ADAPTER_STATUS_AUTHORIZED_READY_TO_CALL = "AUTHORIZED_READY_TO_CALL"
ADAPTER_STATUS_BLOCKED = "BLOCKED"
ADAPTER_STATUS_PROBE_CALL_COMPLETED = "PROBE_CALL_COMPLETED"
ADAPTER_STATUS_PROBE_CALL_FAILED = "PROBE_CALL_FAILED"

# Product 38 locked identity
PRODUCT_38_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Allowed read-only endpoint for probe
ALLOWED_PROBE_ENDPOINT = "/v3/product/info/list"
ALLOWED_PROBE_METHOD = "POST"

# Forbidden write endpoints (must never be called)
FORBIDDEN_WRITE_ENDPOINTS = frozenset({
    "/v3/product/import",
    "/v2/product/stocks/import",
    "/v1/product/import/pictures",
    "/v2/product/price/update",
    "/v1/product/publish",
})

# Forbidden payload fields (write-related)
FORBIDDEN_PAYLOAD_FIELDS = frozenset({
    "price",
    "stock",
    "warehouse",
    "images",
    "pictures",
    "publish",
})


# Transport type alias
TransportCallable = Callable[[str, str, dict], dict]


def execute_one_click_real_read_probe(
    product_identity_snapshot: dict | None = None,
    authorization_request: dict | None = None,
    transport: TransportCallable | None = None,
) -> dict[str, Any]:
    """Execute controlled real read probe for Product 38.

    Uses transport injection pattern - no direct HTTP client imports.
    Default locked: requires explicit authorization AND transport to execute.

    Safety rules:
    - execution_allowed = False by default
    - ozon_api_call_allowed = False by default
    - read_probe_call_allowed = False by default (True only with auth + transport)
    - real_write_allowed = False (always)
    - write_api_allowed = False (always)

    This function NEVER:
    - Imports requests/httpx/aiohttp/urllib
    - Reads .env, tokens, secrets, cookies, browser profile
    - Writes stock/price/image/warehouse
    - Calls write endpoints
    - Persists raw response
    - Prints credentials

    Args:
        product_identity_snapshot: Product identity information.
            Expected keys:
            - product_id: int (must be 38)
            - offer_id: str (must be "PLATFORM-38")
            - ozon_product_id: int (must be 5178756010)
            - sku: int (must be 4805980873)

        authorization_request: Authorization request dict.
            Required key for authorization:
            - operator_confirmation: str (must be "授权执行 C8-B 只读探测")
            Additional keys for validation:
            - product_id: int (must be 38)
            - offer_id: str (must be "PLATFORM-38")
            - ozon_product_id: int (must be 5178756010)
            - sku: int (must be 4805980873)
            - endpoint: str (must be "/v3/product/info/list")
            - read_only_effect: bool (must be True)
            - write_effect: bool (must be False)
            - payload: dict (optional, validated for single Product 38)

        transport: Optional transport callable for HTTP execution.
            Signature: transport(endpoint: str, method: str, payload: dict) -> dict
            If None: returns WAITING_FOR_TRANSPORT status

    Returns:
        Execution adapter result dict with:
            - version: Adapter version string
            - read_only: Always True
            - adapter_status: Overall adapter status
            - execution_allowed: Always False unless auth + transport + success
            - ozon_api_call_allowed: False unless auth + transport
            - read_probe_call_allowed: False unless auth + transport
            - real_write_allowed: Always False
            - write_api_allowed: Always False
            - credentials_print_allowed: Always False
            - probe_summary: Response summary (only if call completed)
            - transport_call_record: Transport call record (only if called)
            - safety: All safety flags True
            - final_decision: Overall decision
    """
    # Default safe response for blocked/invalid input
    def make_blocked_result(reason: str, status: str) -> dict[str, Any]:
        return {
            "version": VERSION,
            "read_only": True,
            "adapter_status": status,
            "execution_allowed": False,
            "ozon_api_call_allowed": False,
            "read_probe_call_allowed": False,
            "real_write_allowed": False,
            "write_api_allowed": False,
            "credentials_print_allowed": False,
            "product_identity": product_identity_snapshot if product_identity_snapshot else None,
            "authorization_request": authorization_request if authorization_request else None,
            "endpoint": None,
            "http_method": None,
            "payload_built": None,
            "probe_summary": None,
            "transport_call_record": None,
            "safety": {
                "no_price_write": True,
                "no_stock_write": True,
                "no_warehouse_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_batch_products": True,
                "no_token_secret_print": True,
                "no_raw_response_persist": True,
                "no_browser_profile_read": True,
                "no_cookie_read": True,
                "no_local_storage_read": True,
                "no_env_read": True,
                "no_direct_http_import": True,
                "no_ui_integration": True,
            },
            "final_decision": {
                "decision": status,
                "execution_allowed": False,
                "ozon_api_call_allowed": False,
                "read_probe_call_allowed": False,
                "real_write_allowed": False,
                "write_api_allowed": False,
                "credentials_print_allowed": False,
                "reason": reason,
            },
        }

    # === Validate product_identity_snapshot ===
    if product_identity_snapshot is None:
        return make_blocked_result(
            "PRODUCT_IDENTITY_SNAPSHOT_IS_NONE",
            ADAPTER_STATUS_BLOCKED,
        )

    product_id = product_identity_snapshot.get("product_id")
    offer_id = product_identity_snapshot.get("offer_id")
    ozon_product_id = product_identity_snapshot.get("ozon_product_id")
    sku = product_identity_snapshot.get("sku")

    # Validate product_id must be 38
    if product_id != PRODUCT_38_ID:
        return make_blocked_result(
            f"PRODUCT_ID_MISMATCH: expected {PRODUCT_38_ID}, got {product_id}",
            ADAPTER_STATUS_BLOCKED,
        )

    # Validate offer_id must be PLATFORM-38
    if offer_id != PRODUCT_38_OFFER_ID:
        return make_blocked_result(
            f"OFFER_ID_MISMATCH: expected {PRODUCT_38_OFFER_ID}, got {offer_id}",
            ADAPTER_STATUS_BLOCKED,
        )

    # Validate ozon_product_id must be 5178756010
    if ozon_product_id != PRODUCT_38_OZON_PRODUCT_ID:
        return make_blocked_result(
            f"OZON_PRODUCT_ID_MISMATCH: expected {PRODUCT_38_OZON_PRODUCT_ID}, got {ozon_product_id}",
            ADAPTER_STATUS_BLOCKED,
        )

    # Validate sku must be 4805980873
    if sku != PRODUCT_38_SKU:
        return make_blocked_result(
            f"SKU_MISMATCH: expected {PRODUCT_38_SKU}, got {sku}",
            ADAPTER_STATUS_BLOCKED,
        )

    # === Validate authorization_request ===
    if authorization_request is None:
        return make_blocked_result(
            "AUTHORIZATION_REQUEST_IS_NONE",
            ADAPTER_STATUS_WAITING_FOR_AUTHORIZATION,
        )

    # Check operator confirmation string
    operator_confirmation = authorization_request.get("operator_confirmation")
    expected_confirmation = "授权执行 C8-B 只读探测"
    if operator_confirmation != expected_confirmation:
        return make_blocked_result(
            f"OPERATOR_CONFIRMATION_MISMATCH: expected '{expected_confirmation}', got '{operator_confirmation}'",
            ADAPTER_STATUS_WAITING_FOR_AUTHORIZATION,
        )

    # Validate authorization request product identity matches snapshot
    auth_product_id = authorization_request.get("product_id")
    auth_offer_id = authorization_request.get("offer_id")
    auth_ozon_product_id = authorization_request.get("ozon_product_id")
    auth_sku = authorization_request.get("sku")

    if auth_product_id is not None and auth_product_id != PRODUCT_38_ID:
        return make_blocked_result(
            f"AUTH_PRODUCT_ID_MISMATCH: expected {PRODUCT_38_ID}, got {auth_product_id}",
            ADAPTER_STATUS_BLOCKED,
        )

    if auth_offer_id is not None and auth_offer_id != PRODUCT_38_OFFER_ID:
        return make_blocked_result(
            f"AUTH_OFFER_ID_MISMATCH: expected {PRODUCT_38_OFFER_ID}, got {auth_offer_id}",
            ADAPTER_STATUS_BLOCKED,
        )

    if auth_ozon_product_id is not None and auth_ozon_product_id != PRODUCT_38_OZON_PRODUCT_ID:
        return make_blocked_result(
            f"AUTH_OZON_PRODUCT_ID_MISMATCH: expected {PRODUCT_38_OZON_PRODUCT_ID}, got {auth_ozon_product_id}",
            ADAPTER_STATUS_BLOCKED,
        )

    if auth_sku is not None and auth_sku != PRODUCT_38_SKU:
        return make_blocked_result(
            f"AUTH_SKU_MISMATCH: expected {PRODUCT_38_SKU}, got {auth_sku}",
            ADAPTER_STATUS_BLOCKED,
        )

    # Validate endpoint
    endpoint = authorization_request.get("endpoint")

    # Check if endpoint is in forbidden write endpoints (higher priority)
    if endpoint in FORBIDDEN_WRITE_ENDPOINTS:
        return make_blocked_result(
            f"ENDPOINT_IS_FORBIDDEN_WRITE: {endpoint} has write_effect=True",
            ADAPTER_STATUS_BLOCKED,
        )

    # Check endpoint is allowed
    if endpoint != ALLOWED_PROBE_ENDPOINT:
        return make_blocked_result(
            f"ENDPOINT_NOT_ALLOWED: expected {ALLOWED_PROBE_ENDPOINT}, got {endpoint}",
            ADAPTER_STATUS_BLOCKED,
        )

    # Validate read_only_effect and write_effect flags
    read_only_effect = authorization_request.get("read_only_effect")
    write_effect = authorization_request.get("write_effect")

    if read_only_effect is not True:
        return make_blocked_result(
            f"READ_ONLY_EFFECT_MUST_BE_TRUE: got {read_only_effect}",
            ADAPTER_STATUS_BLOCKED,
        )

    if write_effect is not False:
        return make_blocked_result(
            f"WRITE_EFFECT_MUST_BE_FALSE: got {write_effect}",
            ADAPTER_STATUS_BLOCKED,
        )

    # Validate payload if provided in authorization_request
    auth_payload = authorization_request.get("payload", {})

    # Check for forbidden fields
    forbidden_found = []
    for field in FORBIDDEN_PAYLOAD_FIELDS:
        if field in auth_payload:
            forbidden_found.append(field)

    if forbidden_found:
        return make_blocked_result(
            f"PAYLOAD_HAS_FORBIDDEN_FIELDS: {forbidden_found}",
            ADAPTER_STATUS_BLOCKED,
        )

    # Check for multiple products in payload
    product_id_list = auth_payload.get("product_id", [])
    offer_id_list = auth_payload.get("offer_id", [])

    if isinstance(product_id_list, list) and len(product_id_list) > 1:
        return make_blocked_result(
            f"PAYLOAD_HAS_MULTIPLE_PRODUCTS: {len(product_id_list)} products, only single Product 38 allowed",
            ADAPTER_STATUS_BLOCKED,
        )

    if isinstance(offer_id_list, list) and len(offer_id_list) > 1:
        return make_blocked_result(
            f"PAYLOAD_HAS_MULTIPLE_OFFERS: {len(offer_id_list)} offers, only single PLATFORM-38 allowed",
            ADAPTER_STATUS_BLOCKED,
        )

    # === Authorization passed ===

    # Build minimal payload for Product 38 single product query
    # Using Ozon API convention: offer_id as identifier
    payload_built = {
        "offer_id": [PRODUCT_38_OFFER_ID],
    }

    # === Check transport ===
    if transport is None:
        return {
            "version": VERSION,
            "read_only": True,
            "adapter_status": ADAPTER_STATUS_WAITING_FOR_TRANSPORT,
            "execution_allowed": False,
            "ozon_api_call_allowed": False,
            "read_probe_call_allowed": False,  # No transport, no call
            "real_write_allowed": False,
            "write_api_allowed": False,
            "credentials_print_allowed": False,
            "product_identity": {
                "product_id": product_id,
                "offer_id": offer_id,
                "ozon_product_id": ozon_product_id,
                "sku": sku,
            },
            "authorization_request": authorization_request,
            "endpoint": endpoint,
            "http_method": ALLOWED_PROBE_METHOD,
            "payload_built": payload_built,
            "probe_summary": None,
            "transport_call_record": None,
            "safety": {
                "no_price_write": True,
                "no_stock_write": True,
                "no_warehouse_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_batch_products": True,
                "no_token_secret_print": True,
                "no_raw_response_persist": True,
                "no_browser_profile_read": True,
                "no_cookie_read": True,
                "no_local_storage_read": True,
                "no_env_read": True,
                "no_direct_http_import": True,
                "no_ui_integration": True,
            },
            "final_decision": {
                "decision": ADAPTER_STATUS_WAITING_FOR_TRANSPORT,
                "execution_allowed": False,
                "ozon_api_call_allowed": False,
                "read_probe_call_allowed": False,
                "real_write_allowed": False,
                "write_api_allowed": False,
                "credentials_print_allowed": False,
                "reason": "AUTHORIZATION_PASSED_BUT_NO_TRANSPORT_INJECTED",
                "note": "TRANSPORT_INJECTION_REQUIRED_FOR_REAL_CALL",
            },
        }

    # === Transport is provided - execute probe call ===

    # Record transport call
    transport_call_record = {
        "endpoint": endpoint,
        "method": ALLOWED_PROBE_METHOD,
        "payload": payload_built,
        "call_count": 0,
        "call_successful": False,
        "error": None,
    }

    try:
        # Call transport (fake transport in tests, real transport in future)
        raw_response = transport(endpoint, ALLOWED_PROBE_METHOD, payload_built)
        transport_call_record["call_count"] = 1
        transport_call_record["call_successful"] = True

        # Extract summary from raw response (never persist raw response)
        probe_summary = extract_probe_summary(raw_response, product_identity_snapshot)

        adapter_status = ADAPTER_STATUS_PROBE_CALL_COMPLETED

    except Exception as e:
        transport_call_record["call_count"] = 1
        transport_call_record["call_successful"] = False
        transport_call_record["error"] = str(e)

        probe_summary = {
            "product_found": "unknown",
            "identity_matched": "unknown",
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
            "visible": "unknown",
            "has_stock": "unknown",
            "archived": "unknown",
            "raw_response_persisted": False,
            "error": str(e),
        }

        adapter_status = ADAPTER_STATUS_PROBE_CALL_FAILED

    # Return result with probe summary
    return {
        "version": VERSION,
        "read_only": True,
        "adapter_status": adapter_status,
        "execution_allowed": False,  # Even after call, execution_allowed is False (read-only)
        "ozon_api_call_allowed": True,  # Transport was called
        "read_probe_call_allowed": True,  # Probe call was made
        "real_write_allowed": False,  # Always False
        "write_api_allowed": False,  # Always False
        "credentials_print_allowed": False,  # Always False
        "product_identity": {
            "product_id": product_id,
            "offer_id": offer_id,
            "ozon_product_id": ozon_product_id,
            "sku": sku,
        },
        "authorization_request": authorization_request,
        "endpoint": endpoint,
        "http_method": ALLOWED_PROBE_METHOD,
        "payload_built": payload_built,
        "probe_summary": probe_summary,
        "transport_call_record": transport_call_record,
        "safety": {
            "no_price_write": True,
            "no_stock_write": True,
            "no_warehouse_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_batch_products": True,
            "no_token_secret_print": True,
            "no_raw_response_persist": True,
            "no_browser_profile_read": True,
            "no_cookie_read": True,
            "no_local_storage_read": True,
            "no_env_read": True,
            "no_direct_http_import": True,
            "no_ui_integration": True,
        },
        "final_decision": {
            "decision": adapter_status,
            "execution_allowed": False,
            "ozon_api_call_allowed": True,
            "read_probe_call_allowed": True,
            "real_write_allowed": False,
            "write_api_allowed": False,
            "credentials_print_allowed": False,
            "reason": f"PROBE_CALL_STATUS: {adapter_status}",
            "note": "RAW_RESPONSE_NOT_PERSISTED_SUMMARY_ONLY",
        },
    }


def extract_probe_summary(
    raw_response: dict,
    product_identity_snapshot: dict,
) -> dict[str, Any]:
    """Extract probe summary from raw response.

    Never persists raw response, only extracts summary fields.
    Summary is minimal and safe to log/print.

    Args:
        raw_response: Raw response dict from transport.
        product_identity_snapshot: Product identity for matching.

    Returns:
        Probe summary dict with:
            - product_found: true/false/unknown
            - identity_matched: true/false/unknown
            - offer_id: PLATFORM-38
            - ozon_product_id: 5178756010
            - sku: 4805980873
            - visible: true/false/unknown
            - has_stock: true/false/unknown
            - archived: true/false/unknown
            - raw_response_persisted: false (always)
    """
    # Default unknown summary
    summary = {
        "product_found": "unknown",
        "identity_matched": "unknown",
        "offer_id": product_identity_snapshot.get("offer_id", PRODUCT_38_OFFER_ID),
        "ozon_product_id": product_identity_snapshot.get("ozon_product_id", PRODUCT_38_OZON_PRODUCT_ID),
        "sku": product_identity_snapshot.get("sku", PRODUCT_38_SKU),
        "visible": "unknown",
        "has_stock": "unknown",
        "archived": "unknown",
        "raw_response_persisted": False,  # Always False
    }

    # Try to extract from Ozon /v3/product/info/list response format
    # Response structure: { "result": { "items": [...] } }
    try:
        result = raw_response.get("result", {})
        items = result.get("items", [])

        if items and len(items) > 0:
            # First item should be our Product 38
            item = items[0]

            # Check product_found
            summary["product_found"] = "true" if item else "false"

            # Check identity match
            item_offer_id = item.get("offer_id")
            item_product_id = item.get("id")  # Ozon product_id
            item_sku = item.get("sku")

            expected_offer_id = product_identity_snapshot.get("offer_id", PRODUCT_38_OFFER_ID)
            expected_product_id = product_identity_snapshot.get("ozon_product_id", PRODUCT_38_OZON_PRODUCT_ID)
            expected_sku = product_identity_snapshot.get("sku", PRODUCT_38_SKU)

            offer_match = item_offer_id == expected_offer_id
            product_match = str(item_product_id) == str(expected_product_id) if item_product_id else False
            sku_match = str(item_sku) == str(expected_sku) if item_sku else False

            summary["identity_matched"] = "true" if (offer_match and product_match and sku_match) else "false"

            # Check visibility status
            # Ozon fields: status, visibility, is_archived, stocks
            status = item.get("status", "")
            visibility = item.get("visibility", "")
            archived = item.get("is_archived", False)

            # visible based on status/visibility
            if visibility == "VISIBLE" or status in ("ACTIVE", "PROCESSING"):
                summary["visible"] = "true"
            elif visibility == "NOT_VISIBLE" or status == "ARCHIVED":
                summary["visible"] = "false"
            else:
                summary["visible"] = "unknown"

            # has_stock based on stocks array
            stocks = item.get("stocks", [])
            has_stock = any(s.get("present", 0) > 0 for s in stocks) if stocks else False
            summary["has_stock"] = "true" if has_stock else "false"

            # archived
            summary["archived"] = "true" if archived else "false"

    except Exception:
        # Keep unknown values if extraction fails
        pass

    return summary