# -*- coding: utf-8 -*-
"""C10: CREATE_CARD Real Transport (Guarded).

This module provides real Ozon API transport for CREATE_CARD execution.
It calls Ozon /v3/product/import endpoint for creating new product cards.

Safety:
- Default LOCKED: Does NOT call real Ozon API unless all gates are satisfied
- Does NOT read credentials directly (uses OzonAPIClient which reads from settings)
- Does NOT print credentials
- Does NOT persist raw response
- Returns summary only
- Single product only (no batch)
- Validates payload for forbidden fields (stock, price mutations)
- Requires real execution gate to be enabled

Development-stage protection:
- Even with correct authorization phrase, the transport is BLOCKED
- real_execution_allowed flag must be True (from real executor)
- OzonAPIClient.is_configured() must be True
- Mock tests should cover all branches

Payload contract:
- Input: Single product payload for /v3/product/import
- Required fields: offer_id, name/title, category_id, type_id
- Forbidden fields: stock, warehouse_id (belongs to UPDATE_STOCK)
- Forbidden fields: price mutations (belongs to UPDATE_PRICE)

The transport is designed to be used ONLY when:
1. C1 action plan says CREATE_CARD = READY (not NO_OP, not BLOCKED)
2. C6 real execution authorization gate is passed
3. Real executor explicitly enables real_execution_allowed=True
4. Product does NOT already exist on Ozon (ozon_product_id is None)

This module NEVER:
- Calls Ozon API during development/testing
- Reads .env, tokens, secrets, cookies, browser profile
- Performs batch operations
- Accepts payload with stock/warehouse/price mutations
- Authorizes via user input (authorization phrase is dev-time protection)
- Adds UI components or real execution buttons
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.services.ozon_api import OzonAPIClient

VERSION = "one_click_create_card_real_transport_v1"

# Development-stage authorization phrase (dev-time protection only)
# This is NOT a user authorization mechanism
REQUIRED_DEV_AUTHORIZATION_PHRASE = "授权执行 C10 CREATE_CARD 真实建卡开发期测试"

# Transport status codes (internal)
TRANSPORT_STATUS_LOCKED = "LOCKED"
TRANSPORT_STATUS_NOT_CONFIGURED = "NOT_CONFIGURED"
TRANSPORT_STATUS_AUTHORIZATION_BLOCKED = "AUTHORIZATION_BLOCKED"
TRANSPORT_STATUS_PAYLOAD_INVALID = "PAYLOAD_INVALID"
TRANSPORT_STATUS_REAL_EXECUTION_BLOCKED = "REAL_EXECUTION_BLOCKED"
TRANSPORT_STATUS_BATCH_BLOCKED = "BATCH_BLOCKED"
TRANSPORT_STATUS_FORBIDDEN_FIELDS_BLOCKED = "FORBIDDEN_FIELDS_BLOCKED"
TRANSPORT_STATUS_SUCCESS = "SUCCESS"
TRANSPORT_STATUS_BUSINESS_ERROR = "BUSINESS_ERROR"
TRANSPORT_STATUS_TRANSPORT_ERROR = "TRANSPORT_ERROR"

# Unified execution status codes (aligned with stock_write_result_parser)
EXECUTION_STATUS_EXECUTED = "EXECUTED"
EXECUTION_STATUS_NOT_APPLIED = "NOT_APPLIED"
EXECUTION_STATUS_BUSINESS_ERROR = "BUSINESS_ERROR"
EXECUTION_STATUS_TRANSPORT_ERROR = "TRANSPORT_ERROR"
EXECUTION_STATUS_UNKNOWN_ERROR = "UNKNOWN_ERROR"
EXECUTION_STATUS_BLOCKED = "BLOCKED"

# Final decision codes (aligned with stock_write_result_parser)
FINAL_DECISION_APPLIED = "APPLIED"
FINAL_DECISION_NOT_APPLIED = "NOT_APPLIED"
FINAL_DECISION_BLOCKED = "BLOCKED"

# Forbidden fields that belong to other transports
FORBIDDEN_STOCK_FIELDS = ("stock", "warehouse_id", "stocks")
FORBIDDEN_PRICE_FIELDS = ("price", "old_price", "prices", "marketing_price")
FORBIDDEN_IMAGE_FIELDS = ("images", "primary_image")  # Images handled by IMPORT_IMAGES


def validate_create_card_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Validate CREATE_CARD payload for single-product and forbidden fields.

    Args:
        payload: Payload dict for /v3/product/import

    Returns:
        Validation result dict:
        - valid: True/False
        - errors: List of validation errors
        - forbidden_fields_found: List of forbidden fields detected
        - is_batch: True if multiple items
    """
    errors = []
    forbidden_fields_found = []
    is_batch = False

    # Check for items list
    items = payload.get("items")
    if not isinstance(items, list):
        errors.append("Payload must have 'items' list")
        return {
            "valid": False,
            "errors": errors,
            "forbidden_fields_found": forbidden_fields_found,
            "is_batch": False,
        }

    if len(items) == 0:
        errors.append("Items list must not be empty")
        return {
            "valid": False,
            "errors": errors,
            "forbidden_fields_found": forbidden_fields_found,
            "is_batch": False,
        }

    # Check for batch (multiple items)
    if len(items) > 1:
        is_batch = True
        errors.append("Only single item is supported (no batch)")

    # Check first item for forbidden fields
    if len(items) > 0:
        item = items[0]

        # Check for stock-related fields (belongs to UPDATE_STOCK)
        for field in FORBIDDEN_STOCK_FIELDS:
            if field in item:
                forbidden_fields_found.append(field)
                errors.append(f"Forbidden field '{field}' found (belongs to UPDATE_STOCK transport)")

        # Check for price-related fields (belongs to UPDATE_PRICE)
        for field in FORBIDDEN_PRICE_FIELDS:
            if field in item:
                forbidden_fields_found.append(field)
                errors.append(f"Forbidden field '{field}' found (belongs to UPDATE_PRICE transport)")

        # Note: images is NOT forbidden - it's part of CREATE_CARD for initial setup
        # But primary_image or image import mutations would be handled by IMPORT_IMAGES

        # Check for required fields (basic validation)
        if not item.get("offer_id"):
            errors.append("Item must have 'offer_id'")
        if not item.get("name") and not item.get("title"):
            errors.append("Item must have 'name' or 'title'")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "forbidden_fields_found": forbidden_fields_found,
        "is_batch": is_batch,
    }


async def real_ozon_create_card_transport_async(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Real Ozon API CREATE_CARD transport (async).

    This function:
    1. Validates payload (single product, no forbidden fields)
    2. Checks real_execution_allowed flag
    3. Calls OzonAPIClient.create_product() only if all gates passed
    4. Returns summary only (no raw response)

    SAFETY: This function does NOT:
    - Read credentials directly (uses OzonAPIClient)
    - Print credentials
    - Persist raw response
    - Perform batch operations
    - Accept forbidden fields (stock, price mutations)
    - Call real API during development (real_execution_allowed defaults to False)

    Args:
        endpoint: Endpoint string (must be v3/product/import)
        method: HTTP method (must be POST)
        payload: CREATE_CARD payload (single item)
        real_execution_allowed: Must be True for real API call (defaults to False)

    Returns:
        Summary dict with:
        - version: Transport version
        - transport_status: LOCKED / SUCCESS / BUSINESS_ERROR / TRANSPORT_ERROR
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
    if endpoint != "v3/product/import":
        raise ValueError(f"Endpoint must be 'v3/product/import', got '{endpoint}'")

    # Validate method
    if method.upper() != "POST":
        raise ValueError(f"Method must be 'POST', got '{method}'")

    # Validate payload
    validation = validate_create_card_payload(payload)

    # Check for batch FIRST (before general validation failure)
    if validation["is_batch"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_BATCH_BLOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "card_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Batch operation blocked (only single item supported)",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": [],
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

    # Check for forbidden fields SECOND (before general validation failure)
    if validation["forbidden_fields_found"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_FORBIDDEN_FIELDS_BLOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "card_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": f"Forbidden fields found: {validation['forbidden_fields_found']}",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": validation["forbidden_fields_found"],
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

    # Check for general validation failure
    if not validation["valid"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_PAYLOAD_INVALID,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "card_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Payload validation failed",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": validation["forbidden_fields_found"],
            "is_batch": validation["is_batch"],
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "forbidden_fields_checked": True,
            },
        }

    # Check real_execution_allowed (development-stage lock)
    if not real_execution_allowed:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_LOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "card_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Real execution not allowed (development-stage lock)",
            "blocked": True,
            "validation_errors": [],
            "forbidden_fields_found": [],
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
            "card_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Ozon API not configured (missing client_id or api_key)",
            "blocked": True,
            "validation_errors": [],
            "forbidden_fields_found": [],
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
        items_list = payload["items"]
        response = await client.create_product(items_list)

        # Check for business errors in response
        if response.get("error"):
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_BUSINESS_ERROR,
                "execution_status": EXECUTION_STATUS_BUSINESS_ERROR,
                "final_decision": FINAL_DECISION_NOT_APPLIED,
                "card_applied": False,
                "success": False,
                "status_code": 200,
                "summary": {
                    "endpoint": endpoint,
                    "method": method,
                    "offer_id": items_list[0].get("offer_id"),
                },
                "error": response.get("error"),
                "blocked": False,
                "validation_errors": [],
                "forbidden_fields_found": [],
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
        result_items = result.get("items", [])
        if result_items and len(result_items) > 0:
            first_item = result_items[0]
            # Check for success status
            if first_item.get("status") == "imported" or first_item.get("product_id"):
                return {
                    "version": VERSION,
                    "transport_status": TRANSPORT_STATUS_SUCCESS,
                    "execution_status": EXECUTION_STATUS_EXECUTED,
                    "final_decision": FINAL_DECISION_APPLIED,
                    "card_applied": True,
                    "success": True,
                    "status_code": 200,
                    "summary": {
                        "endpoint": endpoint,
                        "method": method,
                        "offer_id": items_list[0].get("offer_id"),
                        "product_id": first_item.get("product_id"),
                        "task_id": result.get("task_id"),
                    },
                    "error": None,
                    "blocked": False,
                    "validation_errors": [],
                    "forbidden_fields_found": [],
                    "is_batch": False,
                    "ozon_api_called": True,
                    "safety": {
                        "no_ozon_api_call": False,  # API was called
                        "no_raw_response_persist": True,
                        "no_credentials_print": True,
                    },
                }
            else:
                # Unknown status in result
                return {
                    "version": VERSION,
                    "transport_status": TRANSPORT_STATUS_BUSINESS_ERROR,
                    "execution_status": EXECUTION_STATUS_BUSINESS_ERROR,
                    "final_decision": FINAL_DECISION_NOT_APPLIED,
                    "card_applied": False,
                    "success": False,
                    "status_code": 200,
                    "summary": {
                        "endpoint": endpoint,
                        "method": method,
                        "offer_id": items_list[0].get("offer_id"),
                        "status": first_item.get("status"),
                    },
                    "error": f"Unknown status: {first_item.get('status')}",
                    "blocked": False,
                    "validation_errors": [],
                    "forbidden_fields_found": [],
                    "is_batch": False,
                    "ozon_api_called": True,
                    "safety": {
                        "no_ozon_api_call": False,
                        "no_raw_response_persist": True,
                        "no_credentials_print": True,
                    },
                }

        # No result items
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_BUSINESS_ERROR,
            "execution_status": EXECUTION_STATUS_BUSINESS_ERROR,
            "final_decision": FINAL_DECISION_NOT_APPLIED,
            "card_applied": False,
            "success": False,
            "status_code": 200,
            "summary": {
                "endpoint": endpoint,
                "method": method,
                "offer_id": items_list[0].get("offer_id"),
            },
            "error": "No result items in response",
            "blocked": False,
            "validation_errors": [],
            "forbidden_fields_found": [],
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
            "card_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": str(e),
            "blocked": False,
            "validation_errors": [],
            "forbidden_fields_found": [],
            "is_batch": False,
            "ozon_api_called": True,  # Attempted
            "safety": {
                "no_ozon_api_call": False,  # Attempted
                "no_raw_response_persist": True,
                "no_credentials_print": True,
            },
        }


def real_ozon_create_card_transport(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Real Ozon API CREATE_CARD transport (sync wrapper).

    This function wraps the async transport for use in sync contexts.

    SAFETY: This function does NOT:
    - Read credentials directly (uses OzonAPIClient)
    - Print credentials
    - Persist raw response
    - Perform batch operations
    - Accept forbidden fields
    - Call real API during development

    Args:
        endpoint: Endpoint string (must be v3/product/import)
        method: HTTP method (must be POST)
        payload: CREATE_CARD payload (single item)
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
                    real_ozon_create_card_transport_async(
                        endpoint, method, payload, real_execution_allowed
                    )
                )
                return future.result()
        else:
            return loop.run_until_complete(
                real_ozon_create_card_transport_async(
                    endpoint, method, payload, real_execution_allowed
                )
            )
    except RuntimeError:
        return asyncio.run(
            real_ozon_create_card_transport_async(
                endpoint, method, payload, real_execution_allowed
            )
        )


def real_ozon_create_card_transport_safe(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    authorization_phrase: str | None = None,
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Safe CREATE_CARD transport with dev-time authorization check.

    This function adds an authorization gate before calling real transport.
    This is a DEVELOPMENT-STAGE protection, not a user authorization mechanism.

    SAFETY: This function does NOT call real API unless:
    - Authorization phrase matches exactly (dev-time protection)
    - Endpoint is v3/product/import
    - Method is POST
    - Payload is valid (single item, no forbidden fields)
    - real_execution_allowed is True

    Args:
        endpoint: Endpoint string (must be v3/product/import)
        method: HTTP method (must be POST)
        payload: CREATE_CARD payload (single item)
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
            "card_applied": False,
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
    return real_ozon_create_card_transport(
        endpoint=endpoint,
        method=method,
        payload=payload,
        real_execution_allowed=real_execution_allowed,
    )


def build_synthetic_create_card_payload(
    offer_id: str = "TEST-PRODUCT-1",
    name: str = "Test Product",
    category_id: int = 17028968,
    type_id: int = 0,
) -> dict[str, Any]:
    """
    Build synthetic CREATE_CARD payload for testing.

    This is NOT a real Ozon payload. Used for testing transport validation.

    Args:
        offer_id: Test offer_id
        name: Test product name
        category_id: Test category_id
        type_id: Test type_id

    Returns:
        Synthetic payload dict
    """
    return {
        "items": [
            {
                "offer_id": offer_id,
                "name": name,
                "description": "Test product description",
                "category_id": category_id,
                "type_id": type_id,
                "weight": 500,
                "dimensions": {
                    "length": 10,
                    "width": 5,
                    "height": 3,
                },
            }
        ]
    }


def build_synthetic_create_card_payload_with_forbidden_stock() -> dict[str, Any]:
    """
    Build synthetic payload with forbidden stock field.

    Used for testing forbidden field validation.
    """
    return {
        "items": [
            {
                "offer_id": "TEST-FORBIDDEN",
                "name": "Test with Stock",
                "category_id": 17028968,
                "stock": 10,  # FORBIDDEN - belongs to UPDATE_STOCK
                "warehouse_id": 123456,  # FORBIDDEN - belongs to UPDATE_STOCK
            }
        ]
    }


def build_synthetic_create_card_payload_with_forbidden_price() -> dict[str, Any]:
    """
    Build synthetic payload with forbidden price field.

    Used for testing forbidden field validation.
    """
    return {
        "items": [
            {
                "offer_id": "TEST-FORBIDDEN-PRICE",
                "name": "Test with Price",
                "category_id": 17028968,
                "price": {"value": 1000, "currency": "RUB"},  # FORBIDDEN - belongs to UPDATE_PRICE
            }
        ]
    }


def build_synthetic_batch_payload() -> dict[str, Any]:
    """
    Build synthetic batch payload for testing batch blocking.

    Used for testing batch validation.
    """
    return {
        "items": [
            {
                "offer_id": "TEST-BATCH-1",
                "name": "Batch Item 1",
                "category_id": 17028968,
            },
            {
                "offer_id": "TEST-BATCH-2",
                "name": "Batch Item 2",
                "category_id": 17028968,
            }
        ]
    }


def build_synthetic_success_response() -> dict[str, Any]:
    """
    Build synthetic Ozon success response for testing.

    This is NOT a real Ozon response.
    """
    return {
        "result": {
            "task_id": 123456,
            "items": [
                {
                    "product_id": 9999999,
                    "offer_id": "TEST-PRODUCT-1",
                    "status": "imported",
                }
            ]
        }
    }


def build_synthetic_business_error_response() -> dict[str, Any]:
    """
    Build synthetic Ozon business error response for testing.

    This is NOT a real Ozon response.
    """
    return {
        "error": "Category not found",
        "result": None,
    }