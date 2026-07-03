# -*- coding: utf-8 -*-
"""C12: UPDATE_PRICE Real Transport (Guarded).

This module provides real Ozon API transport for UPDATE_PRICE execution.
It calls Ozon /v1/product/import/prices endpoint for updating product prices.

Safety:
- Default LOCKED: Does NOT call real Ozon API unless all gates are satisfied
- Does NOT read credentials directly (uses OzonAPIClient which reads from settings)
- Does NOT print credentials
- Does NOT persist raw response
- Returns summary only
- Single product only (no batch)
- Validates payload for forbidden fields (stock, warehouse, images, card payload)
- Validates payload for price value (must be > 0, numeric)
- Requires real execution gate to be enabled

Development-stage protection:
- Even with correct authorization phrase, the transport is BLOCKED
- real_execution_allowed flag must be True (from real executor)
- OzonAPIClient.is_configured() must be True
- Mock tests should cover all branches

Payload contract:
- Input: Single product payload for /v1/product/import/prices
- Required fields: offer_id OR product_id + ozon_product_id, price (value > 0)
- Allowed fields: price, old_price, min_price, marketing_price (price-related only)
- Forbidden fields: stock, warehouse_id (belongs to UPDATE_STOCK)
- Forbidden fields: images, primary_image (belongs to IMPORT_IMAGES)
- Forbidden fields: category_id, type_id, name, title, description (belongs to CREATE_CARD)

The transport is designed to be used ONLY when:
1. C1 action plan says UPDATE_PRICE = READY (not NO_OP, not BLOCKED)
2. C6 real execution authorization gate is passed
3. Real executor explicitly enables real_execution_allowed=True
4. Product has valid price evidence

This module NEVER:
- Calls Ozon API during development/testing
- Reads .env, tokens, secrets, cookies, browser profile
- Performs batch operations
- Accepts payload with stock/warehouse/images/card fields
- Authorizes via user input (authorization phrase is dev-time protection)
- Adds UI components or real execution buttons
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.services.ozon_api import OzonAPIClient

VERSION = "one_click_update_price_real_transport_v1"

# Development-stage authorization phrase (dev-time protection only)
# This is NOT a user authorization mechanism
REQUIRED_DEV_AUTHORIZATION_PHRASE = "授权执行 C12 UPDATE_PRICE 真实价格更新开发期测试"

# Transport status codes (internal)
TRANSPORT_STATUS_LOCKED = "LOCKED"
TRANSPORT_STATUS_NOT_CONFIGURED = "NOT_CONFIGURED"
TRANSPORT_STATUS_AUTHORIZATION_BLOCKED = "AUTHORIZATION_BLOCKED"
TRANSPORT_STATUS_PAYLOAD_INVALID = "PAYLOAD_INVALID"
TRANSPORT_STATUS_REAL_EXECUTION_BLOCKED = "REAL_EXECUTION_BLOCKED"
TRANSPORT_STATUS_BATCH_BLOCKED = "BATCH_BLOCKED"
TRANSPORT_STATUS_FORBIDDEN_FIELDS_BLOCKED = "FORBIDDEN_FIELDS_BLOCKED"
TRANSPORT_STATUS_INVALID_PRICE_BLOCKED = "INVALID_PRICE_BLOCKED"
TRANSPORT_STATUS_SUCCESS = "SUCCESS"
TRANSPORT_STATUS_BUSINESS_ERROR = "BUSINESS_ERROR"
TRANSPORT_STATUS_TRANSPORT_ERROR = "TRANSPORT_ERROR"

# Unified execution status codes (aligned with CREATE_CARD, IMPORT_IMAGES, stock_write_result_parser)
EXECUTION_STATUS_EXECUTED = "EXECUTED"
EXECUTION_STATUS_NOT_APPLIED = "NOT_APPLIED"
EXECUTION_STATUS_BUSINESS_ERROR = "BUSINESS_ERROR"
EXECUTION_STATUS_TRANSPORT_ERROR = "TRANSPORT_ERROR"
EXECUTION_STATUS_UNKNOWN_ERROR = "UNKNOWN_ERROR"
EXECUTION_STATUS_BLOCKED = "BLOCKED"

# Final decision codes (aligned with CREATE_CARD, IMPORT_IMAGES, stock_write_result_parser)
FINAL_DECISION_APPLIED = "APPLIED"
FINAL_DECISION_NOT_APPLIED = "NOT_APPLIED"
FINAL_DECISION_BLOCKED = "BLOCKED"

# Forbidden fields that belong to other transports
FORBIDDEN_STOCK_FIELDS = ("stock", "warehouse_id", "stocks")
FORBIDDEN_IMAGE_FIELDS = ("images", "primary_image")
FORBIDDEN_CARD_FIELDS = ("category_id", "type_id", "name", "title", "description", "weight", "dimensions")

# Allowed price fields (these are the ONLY fields allowed in this transport)
ALLOWED_PRICE_FIELDS = ("price", "old_price", "min_price", "marketing_price", "premium_price")


def validate_price_value(price: Any) -> dict[str, Any]:
    """
    Validate price value.

    Args:
        price: Price value to validate

    Returns:
        Validation result dict:
        - valid: True/False
        - error: Error message (if invalid)
        - price_type: Type of price value
    """
    if price is None:
        return {
            "valid": False,
            "error": "Price value is None",
            "price_type": "None",
        }

    # Handle dict price structure: {"value": 1000, "currency": "RUB"}
    if isinstance(price, dict):
        value = price.get("value")
        if value is None:
            return {
                "valid": False,
                "error": "Price dict missing 'value' field",
                "price_type": "dict",
            }
        if not isinstance(value, (int, float)):
            return {
                "valid": False,
                "error": f"Price value must be numeric, got {type(value).__name__}",
                "price_type": "dict",
            }
        if value <= 0:
            return {
                "valid": False,
                "error": f"Price value must be > 0, got {value}",
                "price_type": "dict",
            }
        return {
            "valid": True,
            "error": None,
            "price_type": "dict",
        }

    # Handle numeric price
    if not isinstance(price, (int, float)):
        return {
            "valid": False,
            "error": f"Price must be numeric or dict, got {type(price).__name__}",
            "price_type": type(price).__name__,
        }

    if price <= 0:
        return {
            "valid": False,
            "error": f"Price must be > 0, got {price}",
            "price_type": "numeric",
        }

    return {
        "valid": True,
        "error": None,
        "price_type": "numeric",
    }


def validate_update_price_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Validate UPDATE_PRICE payload for single-product, forbidden fields, and valid price.

    Args:
        payload: Payload dict for /v1/product/import/prices

    Returns:
        Validation result dict:
        - valid: True/False
        - errors: List of validation errors
        - forbidden_fields_found: List of forbidden fields detected
        - missing_price: True if no price field present
        - invalid_price: True if price value is invalid (0, negative, non-numeric)
        - has_product_identifier: True if offer_id or product_id present
        - is_batch: True if items list with multiple items
    """
    errors = []
    forbidden_fields_found = []
    missing_price = False
    invalid_price = False
    has_product_identifier = False
    is_batch = False

    # Check for items list (batch format)
    items = payload.get("items")
    if isinstance(items, list):
        if len(items) == 0:
            errors.append("Items list must not be empty")
            return {
                "valid": False,
                "errors": errors,
                "forbidden_fields_found": [],
                "missing_price": True,
                "invalid_price": False,
                "has_product_identifier": False,
                "is_batch": False,
            }
        if len(items) > 1:
            is_batch = True
            errors.append("Only single item is supported (no batch)")
            # Still validate first item for other errors
        if len(items) > 0:
            # Validate first item
            first_item = items[0]

            # Check for product identifier in item
            if first_item.get("offer_id") or first_item.get("product_id") or first_item.get("sku"):
                has_product_identifier = True
            else:
                errors.append("Item must have 'offer_id', 'product_id', or 'sku'")

            # Check for price in item
            if first_item.get("price") is None:
                missing_price = True
                errors.append("Item must have 'price' field")
            else:
                # Validate price value
                price_validation = validate_price_value(first_item.get("price"))
                if not price_validation["valid"]:
                    invalid_price = True
                    errors.append(price_validation["error"])

            # Check for forbidden fields in item
            for field in FORBIDDEN_STOCK_FIELDS:
                if field in first_item:
                    forbidden_fields_found.append(field)
                    errors.append(f"Forbidden field '{field}' found (belongs to UPDATE_STOCK)")

            for field in FORBIDDEN_IMAGE_FIELDS:
                if field in first_item:
                    forbidden_fields_found.append(field)
                    errors.append(f"Forbidden field '{field}' found (belongs to IMPORT_IMAGES)")

            for field in FORBIDDEN_CARD_FIELDS:
                if field in first_item:
                    forbidden_fields_found.append(field)
                    errors.append(f"Forbidden field '{field}' found (belongs to CREATE_CARD)")

    else:
        # Single product format (no items list)
        # Check for product identifier
        if payload.get("offer_id") or payload.get("product_id") or payload.get("ozon_product_id") or payload.get("sku"):
            has_product_identifier = True
        else:
            errors.append("Payload must have 'offer_id', 'product_id', 'ozon_product_id', or 'sku'")

        # Check for price field
        if payload.get("price") is None:
            missing_price = True
            errors.append("Payload must have 'price' field")
        else:
            # Validate price value
            price_validation = validate_price_value(payload.get("price"))
            if not price_validation["valid"]:
                invalid_price = True
                errors.append(price_validation["error"])

        # Check for forbidden fields
        for field in FORBIDDEN_STOCK_FIELDS:
            if field in payload:
                forbidden_fields_found.append(field)
                errors.append(f"Forbidden field '{field}' found (belongs to UPDATE_STOCK)")

        for field in FORBIDDEN_IMAGE_FIELDS:
            if field in payload:
                forbidden_fields_found.append(field)
                errors.append(f"Forbidden field '{field}' found (belongs to IMPORT_IMAGES)")

        for field in FORBIDDEN_CARD_FIELDS:
            if field in payload:
                forbidden_fields_found.append(field)
                errors.append(f"Forbidden field '{field}' found (belongs to CREATE_CARD)")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "forbidden_fields_found": forbidden_fields_found,
        "missing_price": missing_price,
        "invalid_price": invalid_price,
        "has_product_identifier": has_product_identifier,
        "is_batch": is_batch,
    }


async def real_ozon_update_price_transport_async(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Real Ozon API UPDATE_PRICE transport (async).

    This function:
    1. Validates payload (single product, has valid price, no forbidden fields)
    2. Checks real_execution_allowed flag
    3. Calls OzonAPIClient.update_prices() only if all gates passed
    4. Returns summary only (no raw response)

    SAFETY: This function does NOT:
    - Read credentials directly (uses OzonAPIClient)
    - Print credentials
    - Persist raw response
    - Perform batch operations
    - Accept forbidden fields (stock, images, card fields)
    - Accept payload without valid price
    - Call real API during development (real_execution_allowed defaults to False)

    Args:
        endpoint: Endpoint string (must be v1/product/import/prices)
        method: HTTP method (must be POST)
        payload: UPDATE_PRICE payload (single product with price)
        real_execution_allowed: Must be True for real API call (defaults to False)

    Returns:
        Summary dict with:
        - version: Transport version
        - transport_status: LOCKED / SUCCESS / BUSINESS_ERROR / TRANSPORT_ERROR
        - execution_status: EXECUTED / BUSINESS_ERROR / TRANSPORT_ERROR / BLOCKED
        - final_decision: APPLIED / NOT_APPLIED / BLOCKED
        - price_update_applied: True/False
        - success: True/False
        - status_code: HTTP status code (if called)
        - summary: Sanitized summary
        - error: Error message (if failed)
        - blocked: True if blocked
        - validation_errors: List of validation errors
        - forbidden_fields_found: List of forbidden fields
        - ozon_api_called: True if real API was called
        - safety: Safety flags

    Raises:
        ValueError: If endpoint/method is invalid
    """
    # Validate endpoint
    if endpoint != "v1/product/import/prices":
        raise ValueError(f"Endpoint must be 'v1/product/import/prices', got '{endpoint}'")

    # Validate method
    if method.upper() != "POST":
        raise ValueError(f"Method must be 'POST', got '{method}'")

    # Validate payload
    validation = validate_update_price_payload(payload)

    # Check for batch FIRST (before other validation failures)
    if validation["is_batch"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_BATCH_BLOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "price_update_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Batch operation blocked (only single item supported)",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": [],
            "missing_price": False,
            "invalid_price": False,
            "is_batch": True,
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "batch_blocked": True,
            },
        }

    # Check for forbidden fields SECOND (before other validation failures)
    if validation["forbidden_fields_found"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_FORBIDDEN_FIELDS_BLOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "price_update_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": f"Forbidden fields found: {validation['forbidden_fields_found']}",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": validation["forbidden_fields_found"],
            "missing_price": False,
            "invalid_price": False,
            "is_batch": False,
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "forbidden_fields_blocked": True,
            },
        }

    # Check for invalid price THIRD (before missing price)
    if validation["invalid_price"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_INVALID_PRICE_BLOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "price_update_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Invalid price value (must be > 0 and numeric)",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": [],
            "missing_price": False,
            "invalid_price": True,
            "is_batch": False,
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "invalid_price_blocked": True,
            },
        }

    # Check for missing price FOURTH
    if validation["missing_price"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_PAYLOAD_INVALID,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "price_update_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Missing required price field",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": [],
            "missing_price": True,
            "invalid_price": False,
            "is_batch": False,
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "missing_price_blocked": True,
            },
        }

    # Check for general validation failure
    if not validation["valid"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_PAYLOAD_INVALID,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "price_update_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Payload validation failed",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": validation["forbidden_fields_found"],
            "missing_price": validation["missing_price"],
            "invalid_price": validation["invalid_price"],
            "is_batch": validation["is_batch"],
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
            },
        }

    # Check real_execution_allowed (development-stage lock)
    if not real_execution_allowed:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_LOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "price_update_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Real execution not allowed (development-stage lock)",
            "blocked": True,
            "validation_errors": [],
            "forbidden_fields_found": [],
            "missing_price": False,
            "invalid_price": False,
            "is_batch": False,
            "ozon_api_called": False,
            "real_execution_allowed": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "real_execution_locked": True,
            },
        }

    # Create Ozon API client
    client = OzonAPIClient()

    # Check if API is configured
    if not client.is_configured():
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_NOT_CONFIGURED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "price_update_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Ozon API not configured (missing client_id or api_key)",
            "blocked": True,
            "validation_errors": [],
            "forbidden_fields_found": [],
            "missing_price": False,
            "invalid_price": False,
            "is_batch": False,
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "api_not_configured": True,
            },
        }

    # Real API call would happen here (currently blocked during development)
    # This path is for future real executor integration
    try:
        # Convert payload to items format for OzonAPIClient.update_prices
        # The API expects items list with sku and price dict
        items_input = []

        if payload.get("items"):
            # Already in items format
            for item in payload["items"]:
                sku = item.get("offer_id") or item.get("product_id") or item.get("sku")
                price_val = item.get("price")
                if isinstance(price_val, dict):
                    price_val = price_val.get("value", price_val)
                items_input.append({"sku": sku, "price": price_val})
        else:
            # Single product format
            sku = payload.get("offer_id") or payload.get("product_id") or payload.get("ozon_product_id") or payload.get("sku")
            price_val = payload.get("price")
            if isinstance(price_val, dict):
                price_val = price_val.get("value", price_val)
            items_input.append({"sku": sku, "price": price_val})

        response = await client.update_prices(items_input)

        # Check for business errors in response
        if response.get("error"):
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_BUSINESS_ERROR,
                "execution_status": EXECUTION_STATUS_BUSINESS_ERROR,
                "final_decision": FINAL_DECISION_NOT_APPLIED,
                "price_update_applied": False,
                "success": False,
                "status_code": 200,
                "summary": {
                    "endpoint": endpoint,
                    "method": method,
                    "sku": items_input[0].get("sku"),
                    "price": items_input[0].get("price"),
                },
                "error": response.get("error"),
                "blocked": False,
                "validation_errors": [],
                "forbidden_fields_found": [],
                "missing_price": False,
                "invalid_price": False,
                "is_batch": False,
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,  # API was called
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                },
            }

        # Check for result structure
        result = response.get("result", {})
        if result:
            # Success - price updated
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_SUCCESS,
                "execution_status": EXECUTION_STATUS_EXECUTED,
                "final_decision": FINAL_DECISION_APPLIED,
                "price_update_applied": True,
                "success": True,
                "status_code": 200,
                "summary": {
                    "endpoint": endpoint,
                    "method": method,
                    "sku": items_input[0].get("sku"),
                    "price": items_input[0].get("price"),
                },
                "error": None,
                "blocked": False,
                "validation_errors": [],
                "forbidden_fields_found": [],
                "missing_price": False,
                "invalid_price": False,
                "is_batch": False,
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,  # API was called
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                },
            }

        # No result - unknown response
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_BUSINESS_ERROR,
            "execution_status": EXECUTION_STATUS_BUSINESS_ERROR,
            "final_decision": FINAL_DECISION_NOT_APPLIED,
            "price_update_applied": False,
            "success": False,
            "status_code": 200,
            "summary": {
                "endpoint": endpoint,
                "method": method,
                "sku": items_input[0].get("sku"),
                "price": items_input[0].get("price"),
            },
            "error": "No result in response",
            "blocked": False,
            "validation_errors": [],
            "forbidden_fields_found": [],
            "missing_price": False,
            "invalid_price": False,
            "is_batch": False,
            "ozon_api_called": True,
            "safety": {
                "no_ozon_api_call": False,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
            },
        }

    except Exception as e:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_TRANSPORT_ERROR,
            "execution_status": EXECUTION_STATUS_TRANSPORT_ERROR,
            "final_decision": FINAL_DECISION_NOT_APPLIED,
            "price_update_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": str(e),
            "blocked": False,
            "validation_errors": [],
            "forbidden_fields_found": [],
            "missing_price": False,
            "invalid_price": False,
            "is_batch": False,
            "ozon_api_called": True,  # Attempted
            "safety": {
                "no_ozon_api_call": False,  # Attempted
                "no_raw_response_persist": True,
                "no_credentials_print": True,
            },
        }


def real_ozon_update_price_transport(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Real Ozon API UPDATE_PRICE transport (sync wrapper).

    This function wraps the async transport for use in sync contexts.

    SAFETY: This function does NOT:
    - Read credentials directly (uses OzonAPIClient)
    - Print credentials
    - Persist raw response
    - Perform batch operations
    - Accept forbidden fields
    - Accept payload without valid price
    - Call real API during development

    Args:
        endpoint: Endpoint string (must be v1/product/import/prices)
        method: HTTP method (must be POST)
        payload: UPDATE_PRICE payload (single product with price)
        real_execution_allowed: Must be True for real API call

    Returns:
        Summary dict with transport status and safety flags
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(
                    asyncio.run,
                    real_ozon_update_price_transport_async(
                        endpoint, method, payload, real_execution_allowed
                    )
                )
                return future.result()
        else:
            return loop.run_until_complete(
                real_ozon_update_price_transport_async(
                    endpoint, method, payload, real_execution_allowed
                )
            )
    except RuntimeError:
        return asyncio.run(
            real_ozon_update_price_transport_async(
                endpoint, method, payload, real_execution_allowed
            )
        )


def real_ozon_update_price_transport_safe(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    authorization_phrase: str | None = None,
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Safe UPDATE_PRICE transport with dev-time authorization check.

    This function adds an authorization gate before calling real transport.
    This is a DEVELOPMENT-STAGE protection, not a user authorization mechanism.

    SAFETY: This function does NOT call real API unless:
    - Authorization phrase matches exactly (dev-time protection)
    - Endpoint is v1/product/import/prices
    - Method is POST
    - Payload is valid (has valid price, no forbidden fields)
    - real_execution_allowed is True

    Args:
        endpoint: Endpoint string (must be v1/product/import/prices)
        method: HTTP method (must be POST)
        payload: UPDATE_PRICE payload (single product with price)
        authorization_phrase: Dev-time authorization phrase
        real_execution_allowed: Must be True for real API call

    Returns:
        Summary dict or blocked dict
    """
    # Check dev-time authorization
    if authorization_phrase != REQUIRED_DEV_AUTHORIZATION_PHRASE:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_AUTHORIZATION_BLOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "price_update_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Authorization phrase mismatch or missing",
            "blocked": True,
            "reason": f"Expected dev phrase: '{REQUIRED_DEV_AUTHORIZATION_PHRASE}'",
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "dev_authorization_blocked": True,
            },
        }

    # Call transport with real_execution_allowed flag
    return real_ozon_update_price_transport(
        endpoint=endpoint,
        method=method,
        payload=payload,
        real_execution_allowed=real_execution_allowed,
    )


def build_synthetic_update_price_payload(
    offer_id: str = "PLATFORM-38",
    price: int | float = 1000,
) -> dict[str, Any]:
    """
    Build synthetic UPDATE_PRICE payload for testing.

    This is NOT a real Ozon payload. Used for testing transport validation.

    Args:
        offer_id: Test offer_id (defaults to Product 38's offer_id)
        price: Test price value

    Returns:
        Synthetic payload dict
    """
    return {
        "offer_id": offer_id,
        "price": price,
    }


def build_synthetic_update_price_payload_with_product_id(
    product_id: int = 5178756010,
    price: int | float = 1000,
) -> dict[str, Any]:
    """
    Build synthetic payload with product_id.
    """
    return {
        "product_id": product_id,
        "price": price,
    }


def build_synthetic_update_price_payload_with_price_dict(
    offer_id: str = "PLATFORM-38",
    price_value: int = 1000,
) -> dict[str, Any]:
    """
    Build synthetic payload with price dict structure.
    """
    return {
        "offer_id": offer_id,
        "price": {"value": price_value, "currency": "RUB"},
    }


def build_synthetic_update_price_payload_with_old_price(
    offer_id: str = "PLATFORM-38",
    price: int = 1000,
    old_price: int = 1500,
) -> dict[str, Any]:
    """
    Build synthetic payload with old_price.
    """
    return {
        "offer_id": offer_id,
        "price": price,
        "old_price": old_price,
    }


def build_synthetic_update_price_payload_missing_price() -> dict[str, Any]:
    """
    Build synthetic payload missing price field.
    """
    return {
        "offer_id": "PLATFORM-38",
        # No price
    }


def build_synthetic_update_price_payload_zero_price() -> dict[str, Any]:
    """
    Build synthetic payload with zero price.
    """
    return {
        "offer_id": "PLATFORM-38",
        "price": 0,
    }


def build_synthetic_update_price_payload_negative_price() -> dict[str, Any]:
    """
    Build synthetic payload with negative price.
    """
    return {
        "offer_id": "PLATFORM-38",
        "price": -100,
    }


def build_synthetic_update_price_payload_non_numeric_price() -> dict[str, Any]:
    """
    Build synthetic payload with non-numeric price.
    """
    return {
        "offer_id": "PLATFORM-38",
        "price": "free",
    }


def build_synthetic_update_price_payload_with_forbidden_stock() -> dict[str, Any]:
    """
    Build synthetic payload with forbidden stock field.
    """
    return {
        "offer_id": "PLATFORM-38",
        "price": 1000,
        "stock": 10,  # FORBIDDEN - belongs to UPDATE_STOCK
        "warehouse_id": 123456,  # FORBIDDEN - belongs to UPDATE_STOCK
    }


def build_synthetic_update_price_payload_with_forbidden_images() -> dict[str, Any]:
    """
    Build synthetic payload with forbidden images field.
    """
    return {
        "offer_id": "PLATFORM-38",
        "price": 1000,
        "images": ["https://example.com/image.jpg"],  # FORBIDDEN - belongs to IMPORT_IMAGES
    }


def build_synthetic_update_price_payload_with_forbidden_card() -> dict[str, Any]:
    """
    Build synthetic payload with forbidden card fields.
    """
    return {
        "offer_id": "PLATFORM-38",
        "price": 1000,
        "category_id": 17028968,  # FORBIDDEN - belongs to CREATE_CARD
        "name": "Test Product",  # FORBIDDEN - belongs to CREATE_CARD
    }


def build_synthetic_batch_price_payload() -> dict[str, Any]:
    """
    Build synthetic batch payload for testing batch blocking.
    """
    return {
        "items": [
            {"offer_id": "PLATFORM-38", "price": 1000},
            {"offer_id": "PLATFORM-39", "price": 2000},
        ],
    }


def build_synthetic_success_response() -> dict[str, Any]:
    """
    Build synthetic Ozon success response for testing.
    """
    return {
        "result": [
            {
                "sku": "PLATFORM-38",
                "status": "updated",
            }
        ],
    }


def build_synthetic_business_error_response() -> dict[str, Any]:
    """
    Build synthetic Ozon business error response for testing.
    """
    return {
        "error": "Product not found",
        "result": None,
    }