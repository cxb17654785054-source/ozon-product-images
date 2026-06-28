# -*- coding: utf-8 -*-
"""C8-B One-Click Real Read Probe Runner.

Safety skeleton for future first Ozon read-only probe execution.
This runner is locked by default and only allows execution when
user explicitly authorizes with explicit_authorization=true.

Core principles:
- Pure function: No DB, no API, no env, no secrets, no file I/O (current skeleton)
- Default locked: read_probe_allowed = False by default
- Explicit authorization required: Only allows when explicit_authorization=True
- Product-38-locked: Only accepts product_id=38, offer_id=PLATFORM-38
- Read-only: All write flags are always False
- Single endpoint: Only /v3/product/info/list allowed for read-only probe
- Deterministic: Same inputs always produce same outputs
- Conservative: Default to BLOCKED/WAITING_FOR_AUTHORIZATION when uncertain

Runner status types:
- WAITING_FOR_AUTHORIZATION: No explicit authorization provided
- REAL_READ_PROBE_NOT_AUTHORIZED: Authorization request invalid or incomplete
- REAL_READ_PROBE_AUTHORIZED: Authorization passed (read_probe_allowed=True)
- BLOCKED: Action/endpoint/product blocked for safety
- INVALID_REQUEST: Request validation failed

This runner NEVER (even when authorized):
- Calls Ozon API (current skeleton phase)
- Writes stock/price/image/warehouse
- Reads .env, tokens, secrets, cookies, browser profile
- Performs DB dump or full table scan
- Prints credentials
- Uses git add . or push

The read_probe_allowed=True is only a signal for future real execution,
not actual Ozon API call in this skeleton phase.
"""
from __future__ import annotations

from typing import Any


VERSION = "one_click_real_read_probe_runner_v1"

# Runner status codes
RUNNER_STATUS_WAITING_FOR_AUTHORIZATION = "WAITING_FOR_AUTHORIZATION"
RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED = "REAL_READ_PROBE_NOT_AUTHORIZED"
RUNNER_STATUS_REAL_READ_PROBE_AUTHORIZED = "REAL_READ_PROBE_AUTHORIZED"
RUNNER_STATUS_BLOCKED = "BLOCKED"
RUNNER_STATUS_INVALID_REQUEST = "INVALID_REQUEST"

# Product 38 locked identity
PRODUCT_38_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Allowed read-only endpoint for first probe
ALLOWED_READ_PROBE_ENDPOINTS = {
    "/v3/product/info/list": {
        "http_method": "POST",
        "read_only_effect": True,
        "write_effect": False,
        "purpose": "get product info by identifiers",
    },
}

# Forbidden write endpoints (must be blocked)
FORBIDDEN_WRITE_ENDPOINTS = {
    "/v3/product/import": {
        "http_method": "POST",
        "read_only_effect": False,
        "write_effect": True,
        "purpose": "create/update product",
        "forbidden_reason": "creates or modifies product data",
    },
    "/v2/product/stocks/import": {
        "http_method": "POST",
        "read_only_effect": False,
        "write_effect": True,
        "purpose": "update stock",
        "forbidden_reason": "modifies inventory",
    },
    "/v1/product/import/pictures": {
        "http_method": "POST",
        "read_only_effect": False,
        "write_effect": True,
        "purpose": "import images",
        "forbidden_reason": "modifies product images",
    },
    "/v2/product/price/update": {
        "http_method": "POST",
        "read_only_effect": False,
        "write_effect": True,
        "purpose": "update price",
        "forbidden_reason": "modifies pricing",
    },
    "/v1/product/publish": {
        "http_method": "POST",
        "read_only_effect": False,
        "write_effect": True,
        "purpose": "publish product",
        "forbidden_reason": "changes product visibility",
    },
}

# Forbidden payload fields (write-related)
FORBIDDEN_PAYLOAD_FIELDS = (
    "price",
    "stock",
    "warehouse",
    "images",
    "pictures",
    "publish",
)


def build_one_click_real_read_probe_runner(
    product_identity_snapshot: dict | None = None,
    authorization_request: dict | None = None,
) -> dict[str, Any]:
    """Build real read probe runner safety skeleton for Product 38.

    Pure function: No external calls, no DB, no .env, no secrets.
    Only reads product_identity and authorization_request, generates runner skeleton.

    Safety rules:
    - execution_allowed = False (current skeleton phase)
    - real_write_allowed = False (always, even when authorized)
    - write_api_allowed = False (always, even when authorized)
    - credentials_print_allowed = False (always, even when authorized)
    - response_raw_persist_allowed = False (always, even when authorized)
    - read_probe_allowed = False by default, True only with explicit authorization

    This function NEVER:
    - Calls Ozon API (skeleton phase)
    - Writes stock/price/image/warehouse
    - Reads .env, tokens, secrets, cookies, browser profile
    - Performs DB dump or full table scan
    - Prints credentials
    - Uses git add . or push

    Args:
        product_identity_snapshot: Product identity information.
            Expected keys:
            - product_id: int (must be 38)
            - offer_id: str (must be "PLATFORM-38")
            - ozon_product_id: int (must be 5178756010)
            - sku: int (must be 4805980873)

        authorization_request: Authorization request dict.
            Expected keys for authorization:
            - explicit_authorization: bool (required, must be True)
            - operator_confirmation: str (required, must be "授权执行 C8-B 只读探测")
            - product_id: int (must be 38)
            - offer_id: str (must be "PLATFORM-38")
            - ozon_product_id: int (must be 5178756010)
            - sku: int (must be 4805980873)
            - endpoint: str (must be "/v3/product/info/list")
            - read_only_effect: bool (must be True)
            - write_effect: bool (must be False)
            - payload: dict (optional, will be validated)

    Returns:
        Real read probe runner skeleton dict with:
            - version: Runner version string
            - read_only: Always True
            - execution_allowed: Always False (skeleton phase)
            - real_write_allowed: Always False
            - write_api_allowed: Always False
            - credentials_print_allowed: Always False
            - response_raw_persist_allowed: Always False
            - read_probe_allowed: False by default, True with explicit authorization
            - runner_status: Overall runner status
            - product_identity: Product identity from input
            - authorization_request: Authorization request from input
            - endpoint: Target endpoint (if valid)
            - http_method: Endpoint HTTP method (if valid)
            - payload_summary: Payload validation summary
            - authorization_checklist: Detailed authorization checklist for user review
            - safety: Safety flags all True
            - final_decision: Overall decision
    """
    # Default safe response for invalid input
    def make_blocked_result(reason: str, status: str) -> dict[str, Any]:
        return {
            "version": VERSION,
            "read_only": True,
            "execution_allowed": False,
            "real_write_allowed": False,
            "write_api_allowed": False,
            "credentials_print_allowed": False,
            "response_raw_persist_allowed": False,
            "read_probe_allowed": False,
            "runner_status": status,
            "product_identity": product_identity_snapshot if product_identity_snapshot else None,
            "authorization_request": authorization_request if authorization_request else None,
            "endpoint": None,
            "http_method": None,
            "payload_summary": None,
            "authorization_checklist": None,
            "safety": {
                "no_ozon_api_call": True,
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
                "confirmed_no_write_endpoints": True,
                "confirmed_no_stock_write": True,
                "confirmed_no_price_write": True,
                "confirmed_no_image_import": True,
                "confirmed_no_warehouse_write": True,
                "confirmed_no_publish": True,
                "confirmed_no_token_or_secret_print": True,
            },
            "final_decision": {
                "decision": status,
                "execution_allowed": False,
                "real_write_allowed": False,
                "write_api_allowed": False,
                "credentials_print_allowed": False,
                "response_raw_persist_allowed": False,
                "read_probe_allowed": False,
                "reason": reason,
            },
        }

    # Validate product_identity_snapshot exists
    if product_identity_snapshot is None:
        return make_blocked_result(
            "PRODUCT_IDENTITY_SNAPSHOT_IS_NONE",
            RUNNER_STATUS_INVALID_REQUEST,
        )

    # Extract identity fields
    product_id = product_identity_snapshot.get("product_id")
    offer_id = product_identity_snapshot.get("offer_id")
    ozon_product_id = product_identity_snapshot.get("ozon_product_id")
    sku = product_identity_snapshot.get("sku")

    # Validate product_id must be 38
    if product_id != PRODUCT_38_ID:
        return make_blocked_result(
            f"PRODUCT_ID_MISMATCH: expected {PRODUCT_38_ID}, got {product_id}",
            RUNNER_STATUS_BLOCKED,
        )

    # Validate offer_id must be PLATFORM-38
    if offer_id != PRODUCT_38_OFFER_ID:
        return make_blocked_result(
            f"OFFER_ID_MISMATCH: expected {PRODUCT_38_OFFER_ID}, got {offer_id}",
            RUNNER_STATUS_BLOCKED,
        )

    # Validate ozon_product_id must be 5178756010
    if ozon_product_id != PRODUCT_38_OZON_PRODUCT_ID:
        return make_blocked_result(
            f"OZON_PRODUCT_ID_MISMATCH: expected {PRODUCT_38_OZON_PRODUCT_ID}, got {ozon_product_id}",
            RUNNER_STATUS_BLOCKED,
        )

    # Validate sku must be 4805980873
    if sku != PRODUCT_38_SKU:
        return make_blocked_result(
            f"SKU_MISMATCH: expected {PRODUCT_38_SKU}, got {sku}",
            RUNNER_STATUS_BLOCKED,
        )

    # Validate authorization_request exists
    if authorization_request is None:
        return make_blocked_result(
            "AUTHORIZATION_REQUEST_IS_NONE",
            RUNNER_STATUS_WAITING_FOR_AUTHORIZATION,
        )

    # Check explicit_authorization flag
    explicit_authorization = authorization_request.get("explicit_authorization")
    if not explicit_authorization:
        return make_blocked_result(
            "EXPLICIT_AUTHORIZATION_NOT_PROVIDED",
            RUNNER_STATUS_WAITING_FOR_AUTHORIZATION,
        )

    # Check operator_confirmation string
    operator_confirmation = authorization_request.get("operator_confirmation")
    expected_confirmation = "授权执行 C8-B 只读探测"
    if operator_confirmation != expected_confirmation:
        return make_blocked_result(
            f"OPERATOR_CONFIRMATION_MISMATCH: expected '{expected_confirmation}', got '{operator_confirmation}'",
            RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED,
        )

    # Validate authorization request product identity matches snapshot
    auth_product_id = authorization_request.get("product_id")
    auth_offer_id = authorization_request.get("offer_id")
    auth_ozon_product_id = authorization_request.get("ozon_product_id")
    auth_sku = authorization_request.get("sku")

    if auth_product_id != PRODUCT_38_ID:
        return make_blocked_result(
            f"AUTH_PRODUCT_ID_MISMATCH: expected {PRODUCT_38_ID}, got {auth_product_id}",
            RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED,
        )

    if auth_offer_id != PRODUCT_38_OFFER_ID:
        return make_blocked_result(
            f"AUTH_OFFER_ID_MISMATCH: expected {PRODUCT_38_OFFER_ID}, got {auth_offer_id}",
            RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED,
        )

    if auth_ozon_product_id != PRODUCT_38_OZON_PRODUCT_ID:
        return make_blocked_result(
            f"AUTH_OZON_PRODUCT_ID_MISMATCH: expected {PRODUCT_38_OZON_PRODUCT_ID}, got {auth_ozon_product_id}",
            RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED,
        )

    if auth_sku != PRODUCT_38_SKU:
        return make_blocked_result(
            f"AUTH_SKU_MISMATCH: expected {PRODUCT_38_SKU}, got {auth_sku}",
            RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED,
        )

    # Validate endpoint
    endpoint = authorization_request.get("endpoint")

    # First check if endpoint is in forbidden write endpoints (higher priority)
    if endpoint in FORBIDDEN_WRITE_ENDPOINTS:
        return make_blocked_result(
            f"ENDPOINT_IS_FORBIDDEN_WRITE: {endpoint} has write_effect=True",
            RUNNER_STATUS_BLOCKED,
        )

    # Then check if endpoint is in allowed read probe endpoints
    if endpoint not in ALLOWED_READ_PROBE_ENDPOINTS:
        return make_blocked_result(
            f"ENDPOINT_NOT_ALLOWED: {endpoint} is not in allowed read probe endpoints",
            RUNNER_STATUS_BLOCKED,
        )

    # Validate read_only_effect and write_effect flags
    read_only_effect = authorization_request.get("read_only_effect")
    write_effect = authorization_request.get("write_effect")

    if not read_only_effect:
        return make_blocked_result(
            f"READ_ONLY_EFFECT_MUST_BE_TRUE: got {read_only_effect}",
            RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED,
        )

    if write_effect:
        return make_blocked_result(
            f"WRITE_EFFECT_MUST_BE_FALSE: got {write_effect}",
            RUNNER_STATUS_BLOCKED,
        )

    # Validate payload if provided
    payload = authorization_request.get("payload", {})
    payload_summary = {
        "has_multiple_products": False,
        "has_forbidden_fields": False,
        "forbidden_fields_found": [],
        "product_count": 0,
        "is_single_product_38": True,
    }

    # Check for multiple product identifiers
    product_id_list = payload.get("product_id", [])
    if isinstance(product_id_list, list):
        payload_summary["product_count"] = len(product_id_list)
        payload_summary["has_multiple_products"] = len(product_id_list) > 1
        if len(product_id_list) > 1:
            return make_blocked_result(
                f"PAYLOAD_HAS_MULTIPLE_PRODUCTS: {len(product_id_list)} products requested, only single Product 38 allowed",
                RUNNER_STATUS_BLOCKED,
            )
        if len(product_id_list) == 1 and product_id_list[0] != PRODUCT_38_ID:
            payload_summary["is_single_product_38"] = False
            return make_blocked_result(
                f"PAYLOAD_PRODUCT_ID_NOT_38: expected [{PRODUCT_38_ID}], got {product_id_list}",
                RUNNER_STATUS_BLOCKED,
            )

    # Check for forbidden fields in payload
    for field in FORBIDDEN_PAYLOAD_FIELDS:
        if field in payload:
            payload_summary["has_forbidden_fields"] = True
            payload_summary["forbidden_fields_found"].append(field)

    if payload_summary["has_forbidden_fields"]:
        return make_blocked_result(
            f"PAYLOAD_HAS_FORBIDDEN_FIELDS: {payload_summary['forbidden_fields_found']}",
            RUNNER_STATUS_BLOCKED,
        )

    # Get endpoint info
    endpoint_info = ALLOWED_READ_PROBE_ENDPOINTS[endpoint]
    http_method = endpoint_info["http_method"]

    # Build authorization checklist for user review
    authorization_checklist = {
        "header": "准备执行 C8-B 真实 Ozon 只读探测，请用户确认授权。",
        "endpoint": endpoint,
        "http_method": http_method,
        "read_only_effect": True,
        "write_effect": False,
        "product_id": PRODUCT_38_ID,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "sku": PRODUCT_38_SKU,
        "payload_summary": payload_summary,
        "confirmed_no_write_endpoints": True,
        "confirmed_no_stock_write": True,
        "confirmed_no_price_write": True,
        "confirmed_no_image_import": True,
        "confirmed_no_warehouse_write": True,
        "confirmed_no_publish": True,
        "confirmed_no_token_or_secret_print": True,
        "failure_exit_conditions": [
            "product_id != 38",
            "offer_id != PLATFORM-38",
            "ozon_product_id != 5178756010",
            "sku != 4805980873",
            "endpoint not in ALLOWED_READ_PROBE_ENDPOINTS",
            "endpoint in FORBIDDEN_WRITE_ENDPOINTS",
            "read_only_effect != True",
            "write_effect != False",
            "payload has multiple products",
            "payload has forbidden fields (price, stock, warehouse, images, pictures, publish)",
            "explicit_authorization != True",
            "operator_confirmation != '授权执行 C8-B 只读探测'",
        ],
    }

    # Authorization passed - set read_probe_allowed=True
    # BUT: all write flags remain False, execution_allowed remains False (skeleton phase)
    return {
        "version": VERSION,
        "read_only": True,
        "execution_allowed": False,  # Skeleton phase: no real execution
        "real_write_allowed": False,  # Always False
        "write_api_allowed": False,  # Always False
        "credentials_print_allowed": False,  # Always False
        "response_raw_persist_allowed": False,  # Always False
        "read_probe_allowed": True,  # Authorization signal for future real execution
        "runner_status": RUNNER_STATUS_REAL_READ_PROBE_AUTHORIZED,
        "product_identity": {
            "product_id": product_id,
            "offer_id": offer_id,
            "ozon_product_id": ozon_product_id,
            "sku": sku,
        },
        "authorization_request": authorization_request,
        "endpoint": endpoint,
        "http_method": http_method,
        "payload_summary": payload_summary,
        "authorization_checklist": authorization_checklist,
        "safety": {
            "no_ozon_api_call": True,  # Skeleton phase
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
            "confirmed_no_write_endpoints": True,
            "confirmed_no_stock_write": True,
            "confirmed_no_price_write": True,
            "confirmed_no_image_import": True,
            "confirmed_no_warehouse_write": True,
            "confirmed_no_publish": True,
            "confirmed_no_token_or_secret_print": True,
        },
        "final_decision": {
            "decision": RUNNER_STATUS_REAL_READ_PROBE_AUTHORIZED,
            "execution_allowed": False,  # Skeleton phase
            "real_write_allowed": False,  # Always False
            "write_api_allowed": False,  # Always False
            "credentials_print_allowed": False,  # Always False
            "response_raw_persist_allowed": False,  # Always False
            "read_probe_allowed": True,  # Authorization signal
            "reason": "AUTHORIZATION_PASSED_READ_PROBE_ALLOWED_NO_REAL_EXECUTION_IN_SKELETON_PHASE",
            "note": "C8-B_IS_SKELETON_PHASE_NO_REAL_OZON_CALL_YET",
        },
    }