# -*- coding: utf-8 -*-
"""C8 One-Click Read-Only Probe Plan.

Contract/dry-run layer for first Ozon read-only probe call.
This module provides a pure in-memory plan builder that defines
allowed read methods and forbidden write methods.

Core principles:
- Pure function: No DB, no API, no env, no secrets, no file I/O
- Contract-only: Defines allowed/forbidden methods, no real execution
- Product-38-locked: Only accepts product_id=38, offer_id=PLATFORM-38
- Read-only: All write flags are always False
- Deterministic: Same inputs always produce same outputs
- Conservative: Default to BLOCKED when uncertain

Probe plan status types:
- PROBE_PLAN_READY: Product identity matches, ready for read-only probe (contract)
- PROBE_PLAN_PRODUCT_IDENTITY_MISMATCH: Product identity does not match
- PROBE_PLAN_WRITE_ACTION_REQUESTED: Write action requested, BLOCKED
- PROBE_PLAN_NOT_AUTHORIZED: Real execution not authorized

Allowed read methods:
- /v3/product/info/list - Read product info (POST, read-only effect)
- /v2/product/info - Read product details (POST, read-only effect)
- /v1/product/import/info - Read import task status (POST, read-only effect)
- /v4/product/info/limit - Read quota limits (POST, read-only effect)

Forbidden write methods:
- /v3/product/import - Create/update product (POST, write effect)
- /v2/product/stocks/import - Update stock (POST, write effect)
- /v1/product/import/pictures - Import images (POST, write effect)
- /v2/product/price/update - Update price (POST, write effect)
- /v1/product/publish - Publish product (POST, write effect)

The plan NEVER calls Ozon API. It only defines the contract.
"""
from __future__ import annotations

from typing import Any


VERSION = "one_click_read_only_probe_plan_v1"

# Probe plan status codes
PROBE_STATUS_READY = "PROBE_PLAN_READY"
PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH = "PROBE_PLAN_PRODUCT_IDENTITY_MISMATCH"
PROBE_STATUS_WRITE_ACTION_REQUESTED = "PROBE_PLAN_WRITE_ACTION_REQUESTED"
PROBE_STATUS_NOT_AUTHORIZED = "PROBE_PLAN_NOT_AUTHORIZED"

# Product 38 locked identity
PRODUCT_38_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Allowed read methods (read-only effect, may use POST in Ozon API)
# Key distinction: HTTP method vs. write effect
# - Some Ozon "read" APIs use POST (e.g., /v3/product/info/list)
# - These have read_only_effect=True, write_effect=False
ALLOWED_READ_METHODS = {
    "/v3/product/info/list": {
        "http_method": "POST",
        "read_only_effect": True,
        "write_effect": False,
        "purpose": "get product info by identifiers",
    },
    "/v2/product/info": {
        "http_method": "POST",
        "read_only_effect": True,
        "write_effect": False,
        "purpose": "get product details",
    },
    "/v1/product/import/info": {
        "http_method": "POST",
        "read_only_effect": True,
        "write_effect": False,
        "purpose": "get import task status",
    },
    "/v4/product/info/limit": {
        "http_method": "POST",
        "read_only_effect": True,
        "write_effect": False,
        "purpose": "get product upload/update limits",
    },
}

# Forbidden write methods (real write effect)
# These have write_effect=True and are blocked in read-only probe
FORBIDDEN_WRITE_METHODS = {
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

# All write actions are forbidden
FORBIDDEN_WRITE_ACTIONS = (
    "CREATE_CARD",
    "IMPORT_IMAGES",
    "UPDATE_PRICE",
    "UPDATE_STOCK",
    "MAKE_SELLABLE",
)


def build_one_click_read_only_probe_plan(
    product_identity_snapshot: dict | None = None,
    probe_request: dict | None = None,
) -> dict[str, Any]:
    """Build read-only probe plan contract for Product 38.

    Pure function: No external calls, no DB, no .env, no secrets.
    Only reads product_identity and probe_request, generates plan contract.

    Safety rules:
    - execution_allowed = False (contract only, no real execution)
    - real_write_allowed = False (read-only)
    - write_api_allowed = False (no POST calls)
    - credentials_print_allowed = False (no credential printing)
    - mode = read_only_probe (contract)

    This function NEVER:
    - Calls Ozon API
    - Writes stock/price/image/warehouse
    - Reads .env, tokens, secrets, cookies, browser profile
    - Performs DB dump or full table scan
    - Adds UI components
    - Prints credentials

    Args:
        product_identity_snapshot: Product identity information.
            Expected keys:
            - product_id: int (must be 38)
            - offer_id: str (must be "PLATFORM-38")
            - ozon_product_id: int | None (must be 5178756010 if provided)
            - sku: int | None (must be 4805980873 if provided)

        probe_request: Optional probe request dict.
            Expected keys:
            - mode: str (must be "read_only_probe")
            - requested_actions: list[str] (must be empty or read-only)

    Returns:
        Read-only probe plan dict with:
            - version: Plan version string
            - read_only: Always True
            - mode: Always "read_only_probe"
            - execution_allowed: Always False
            - real_write_allowed: Always False
            - write_api_allowed: Always False
            - credentials_print_allowed: Always False
            - probe_status: Overall probe plan status
            - product_identity: Product identity from input
            - allowed_read_methods: Dict of allowed read-only effect methods
            - forbidden_write_methods: Dict of forbidden write effect methods
            - safety: Safety flags all True
            - final_decision: Overall decision with execution_allowed=False
    """
    # Default safe response for invalid input
    def make_blocked_result(reason: str, status: str) -> dict[str, Any]:
        return {
            "version": VERSION,
            "read_only": True,
            "mode": "read_only_probe",
            "execution_allowed": False,
            "real_write_allowed": False,
            "write_api_allowed": False,
            "credentials_print_allowed": False,
            "probe_status": status,
            "product_identity": product_identity_snapshot if product_identity_snapshot else None,
            "allowed_read_methods": dict(ALLOWED_READ_METHODS),
            "forbidden_write_methods": dict(FORBIDDEN_WRITE_METHODS),
            "requested_actions": probe_request.get("requested_actions", []) if probe_request else [],
            "blocked_actions": probe_request.get("requested_actions", []) if probe_request else [],
            "safety": {
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
                "no_credentials_print": True,
            },
            "final_decision": {
                "decision": status,
                "execution_allowed": False,
                "real_write_allowed": False,
                "write_api_allowed": False,
                "credentials_print_allowed": False,
                "reason": reason,
            },
        }

    # Validate product_identity_snapshot exists
    if product_identity_snapshot is None:
        return make_blocked_result("PRODUCT_IDENTITY_SNAPSHOT_IS_NONE", PROBE_STATUS_NOT_AUTHORIZED)

    # Extract identity fields
    product_id = product_identity_snapshot.get("product_id")
    offer_id = product_identity_snapshot.get("offer_id")
    ozon_product_id = product_identity_snapshot.get("ozon_product_id")
    sku = product_identity_snapshot.get("sku")

    # Validate product_id must be 38
    if product_id != PRODUCT_38_ID:
        return make_blocked_result(
            f"PRODUCT_ID_MISMATCH: expected {PRODUCT_38_ID}, got {product_id}",
            PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH,
        )

    # Validate offer_id must be PLATFORM-38
    if offer_id != PRODUCT_38_OFFER_ID:
        return make_blocked_result(
            f"OFFER_ID_MISMATCH: expected {PRODUCT_38_OFFER_ID}, got {offer_id}",
            PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH,
        )

    # Validate ozon_product_id if provided
    if ozon_product_id is not None and ozon_product_id != PRODUCT_38_OZON_PRODUCT_ID:
        return make_blocked_result(
            f"OZON_PRODUCT_ID_MISMATCH: expected {PRODUCT_38_OZON_PRODUCT_ID}, got {ozon_product_id}",
            PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH,
        )

    # Validate sku if provided
    if sku is not None and sku != PRODUCT_38_SKU:
        return make_blocked_result(
            f"SKU_MISMATCH: expected {PRODUCT_38_SKU}, got {sku}",
            PROBE_STATUS_PRODUCT_IDENTITY_MISMATCH,
        )

    # Validate probe_request if provided
    if probe_request is not None:
        # Check mode must be read_only_probe
        mode = probe_request.get("mode")
        if mode != "read_only_probe":
            return make_blocked_result(
                f"MODE_MISMATCH: expected read_only_probe, got {mode}",
                PROBE_STATUS_NOT_AUTHORIZED,
            )

        # Check requested_actions must not contain write actions
        requested_actions = probe_request.get("requested_actions", [])
        blocked_actions = []

        for action in requested_actions:
            if action in FORBIDDEN_WRITE_ACTIONS:
                blocked_actions.append(action)

        if blocked_actions:
            return make_blocked_result(
                f"WRITE_ACTIONS_REQUESTED: {blocked_actions}",
                PROBE_STATUS_WRITE_ACTION_REQUESTED,
            )

    # Build successful probe plan (contract only)
    return {
        "version": VERSION,
        "read_only": True,
        "mode": "read_only_probe",
        "execution_allowed": False,
        "real_write_allowed": False,
        "write_api_allowed": False,
        "credentials_print_allowed": False,
        "probe_status": PROBE_STATUS_READY,
        "product_identity": {
            "product_id": product_id,
            "offer_id": offer_id,
            "ozon_product_id": ozon_product_id,
            "sku": sku,
        },
        "allowed_read_methods": dict(ALLOWED_READ_METHODS),
        "forbidden_write_methods": dict(FORBIDDEN_WRITE_METHODS),
        "requested_actions": probe_request.get("requested_actions", []) if probe_request else [],
        "blocked_actions": [],
        "safety": {
            "no_ozon_api_call": True,
            "no_stock_write": True,
            "no_price_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_warehouse_write": True,
            "no_credentials_print": True,
        },
        "final_decision": {
            "decision": "PROBE_PLAN_READY_READ_ONLY_CONTRACT",
            "execution_allowed": False,
            "real_write_allowed": False,
            "write_api_allowed": False,
            "credentials_print_allowed": False,
            "reason": "PRODUCT_38_READ_ONLY_PROBE_CONTRACT_READY_NO_REAL_EXECUTION",
            "note": "C8_IS_CONTRACT_DRY_RUN_LAYER_NO_REAL_OZON_CALL",
        },
    }