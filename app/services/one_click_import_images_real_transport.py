# -*- coding: utf-8 -*-
"""C11: IMPORT_IMAGES Real Transport (Guarded).

This module provides real Ozon API transport for IMPORT_IMAGES execution.
It calls Ozon /v1/product/pictures/import endpoint for importing product images.

Safety:
- Default LOCKED: Does NOT call real Ozon API unless all gates are satisfied
- Does NOT read credentials directly (uses OzonAPIClient which reads from settings)
- Does NOT print credentials
- Does NOT persist raw response
- Returns summary only
- Single product only (no batch)
- Validates payload for forbidden fields (stock, price mutations)
- Validates payload for image URL presence
- Requires real execution gate to be enabled
- Does NOT download images, read image binary, or call OCR/vision/AI providers

Development-stage protection:
- Even with correct authorization phrase, the transport is BLOCKED
- real_execution_allowed flag must be True (from real executor)
- OzonAPIClient.is_configured() must be True
- Mock tests should cover all branches

Payload contract:
- Input: Single product payload for /v1/product/pictures/import
- Required fields: product_id OR offer_id + ozon_product_id, images (list of URLs)
- Forbidden fields: stock, warehouse_id (belongs to UPDATE_STOCK)
- Forbidden fields: price mutations (belongs to UPDATE_PRICE)

The transport is designed to be used ONLY when:
1. C1 action plan says IMPORT_IMAGES = READY (not NO_OP, not BLOCKED)
2. C6 real execution authorization gate is passed
3. Real executor explicitly enables real_execution_allowed=True
4. Product has images ready for import (from evidence images readiness check)

This module NEVER:
- Calls Ozon API during development/testing
- Reads .env, tokens, secrets, cookies, browser profile
- Performs batch operations
- Accepts payload with stock/warehouse/price mutations
- Authorizes via user input (authorization phrase is dev-time protection)
- Adds UI components or real execution buttons
- Downloads images or reads image binary content
- Calls OCR / vision / AI providers
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.services.ozon_api import OzonAPIClient

VERSION = "one_click_import_images_real_transport_v1"

# Development-stage authorization phrase (dev-time protection only)
# This is NOT a user authorization mechanism
REQUIRED_DEV_AUTHORIZATION_PHRASE = "授权执行 C11 IMPORT_IMAGES 真实图片导入开发期测试"

# Transport status codes (internal)
TRANSPORT_STATUS_LOCKED = "LOCKED"
TRANSPORT_STATUS_NOT_CONFIGURED = "NOT_CONFIGURED"
TRANSPORT_STATUS_AUTHORIZATION_BLOCKED = "AUTHORIZATION_BLOCKED"
TRANSPORT_STATUS_PAYLOAD_INVALID = "PAYLOAD_INVALID"
TRANSPORT_STATUS_REAL_EXECUTION_BLOCKED = "REAL_EXECUTION_BLOCKED"
TRANSPORT_STATUS_BATCH_BLOCKED = "BATCH_BLOCKED"
TRANSPORT_STATUS_FORBIDDEN_FIELDS_BLOCKED = "FORBIDDEN_FIELDS_BLOCKED"
TRANSPORT_STATUS_MISSING_IMAGE_FIELDS_BLOCKED = "MISSING_IMAGE_FIELDS_BLOCKED"
TRANSPORT_STATUS_SUCCESS = "SUCCESS"
TRANSPORT_STATUS_BUSINESS_ERROR = "BUSINESS_ERROR"
TRANSPORT_STATUS_TRANSPORT_ERROR = "TRANSPORT_ERROR"

# Unified execution status codes (aligned with CREATE_CARD and stock_write_result_parser)
EXECUTION_STATUS_EXECUTED = "EXECUTED"
EXECUTION_STATUS_NOT_APPLIED = "NOT_APPLIED"
EXECUTION_STATUS_BUSINESS_ERROR = "BUSINESS_ERROR"
EXECUTION_STATUS_TRANSPORT_ERROR = "TRANSPORT_ERROR"
EXECUTION_STATUS_UNKNOWN_ERROR = "UNKNOWN_ERROR"
EXECUTION_STATUS_BLOCKED = "BLOCKED"

# Final decision codes (aligned with CREATE_CARD and stock_write_result_parser)
FINAL_DECISION_APPLIED = "APPLIED"
FINAL_DECISION_NOT_APPLIED = "NOT_APPLIED"
FINAL_DECISION_BLOCKED = "BLOCKED"

# Forbidden fields that belong to other transports
FORBIDDEN_STOCK_FIELDS = ("stock", "warehouse_id", "stocks")
FORBIDDEN_PRICE_FIELDS = ("price", "old_price", "prices", "marketing_price")

# Required image fields (at least one must be present)
REQUIRED_IMAGE_FIELDS = ("images", "primary_image")


def validate_import_images_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Validate IMPORT_IMAGES payload for single-product, forbidden fields, and image fields.

    Args:
        payload: Payload dict for /v1/product/pictures/import

    Returns:
        Validation result dict:
        - valid: True/False
        - errors: List of validation errors
        - forbidden_fields_found: List of forbidden fields detected
        - missing_image_fields: True if no image fields present
        - has_product_identifier: True if product_id or offer_id present
        - is_batch: True if multiple items (not applicable for this endpoint)
    """
    errors = []
    forbidden_fields_found = []
    missing_image_fields = False
    has_product_identifier = False

    # This endpoint uses single product, not items list
    # Payload structure: {"product_id": 123, "images": ["url1", "url2"]}
    # OR: {"offer_id": "SKU-1", "images": ["url1", "url2"]} (but needs product_id for API)


    # Check for product identifier
    if payload.get("product_id") or payload.get("ozon_product_id"):
        has_product_identifier = True
    elif payload.get("offer_id"):
        # offer_id alone is not sufficient for /v1/product/pictures/import
        # The API requires product_id
        errors.append("Payload must have 'product_id' or 'ozon_product_id' (offer_id alone not sufficient)")
        has_product_identifier = False
    else:
        errors.append("Payload must have 'product_id' or 'ozon_product_id'")

    # Check for image fields
    has_image_field = False
    for field in REQUIRED_IMAGE_FIELDS:
        if field in payload:
            value = payload.get(field)
            if value:
                # Check if images is a non-empty list or primary_image is non-empty string
                if isinstance(value, list) and len(value) > 0:
                    has_image_field = True
                elif isinstance(value, str) and value.strip():
                    has_image_field = True
                else:
                    errors.append(f"Field '{field}' must be non-empty list or non-empty string")

    if not has_image_field:
        missing_image_fields = True
        errors.append(f"Payload must have at least one image field: {REQUIRED_IMAGE_FIELDS}")

    # Check for forbidden stock fields
    for field in FORBIDDEN_STOCK_FIELDS:
        if field in payload:
            forbidden_fields_found.append(field)
            errors.append(f"Forbidden field '{field}' found (belongs to UPDATE_STOCK transport)")

    # Check for forbidden price fields
    for field in FORBIDDEN_PRICE_FIELDS:
        if field in payload:
            forbidden_fields_found.append(field)
            errors.append(f"Forbidden field '{field}' found (belongs to UPDATE_PRICE transport)")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "forbidden_fields_found": forbidden_fields_found,
        "missing_image_fields": missing_image_fields,
        "has_product_identifier": has_product_identifier,
        "is_batch": False,  # This endpoint doesn't support batch
    }


def _extract_ozon_business_error(response: dict[str, Any]) -> dict[str, Any] | None:
    """Extract safe Ozon business-error fields without persisting raw response."""
    if response.get("error"):
        return {
            "error": str(response.get("error")),
            "code": response.get("code"),
            "message": response.get("message"),
            "details": response.get("details"),
        }

    code = response.get("code")
    message = response.get("message")
    if code is None and not message:
        return None

    error = "Ozon API business error"
    if code is not None and message:
        error = f"{error} {code}: {message}"
    elif code is not None:
        error = f"{error} {code}"
    else:
        error = f"{error}: {message}"

    return {
        "error": error,
        "code": code,
        "message": message,
        "details": response.get("details"),
    }


def _summarize_ozon_error_details(details: Any) -> list[dict[str, str]] | None:
    """Keep only safe validation fields needed for resumable diagnostics."""
    if details is None:
        return None

    raw_items = details if isinstance(details, list) else [details]
    summarized: list[dict[str, str]] = []

    for item in raw_items[:5]:
        if isinstance(item, dict):
            entry = {}
            for key in ("field", "reason", "message"):
                value = item.get(key)
                if value is not None:
                    entry[key] = str(value)[:300]
            if entry:
                summarized.append(entry)
        elif isinstance(item, str) and item.strip():
            summarized.append({"message": item.strip()[:300]})

    return summarized or None


async def real_ozon_import_images_transport_async(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Real Ozon API IMPORT_IMAGES transport (async).

    This function:
    1. Validates payload (single product, has images, no forbidden fields)
    2. Checks real_execution_allowed flag
    3. Calls OzonAPIClient.update_product_images() only if all gates passed
    4. Returns summary only (no raw response)

    SAFETY: This function does NOT:
    - Read credentials directly (uses OzonAPIClient)
    - Print credentials
    - Persist raw response
    - Perform batch operations
    - Accept forbidden fields (stock, price mutations)
    - Accept payload without image fields
    - Call real API during development (real_execution_allowed defaults to False)
    - Download images or read image binary content
    - Call OCR / vision / AI providers

    Args:
        endpoint: Endpoint string (must be v1/product/pictures/import)
        method: HTTP method (must be POST)
        payload: IMPORT_IMAGES payload (single product with images)
        real_execution_allowed: Must be True for real API call (defaults to False)

    Returns:
        Summary dict with:
        - version: Transport version
        - transport_status: LOCKED / SUCCESS / BUSINESS_ERROR / TRANSPORT_ERROR
        - execution_status: EXECUTED / BUSINESS_ERROR / TRANSPORT_ERROR / BLOCKED
        - final_decision: APPLIED / NOT_APPLIED / BLOCKED
        - image_import_applied: True/False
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
    if endpoint != "v1/product/pictures/import":
        raise ValueError(f"Endpoint must be 'v1/product/pictures/import', got '{endpoint}'")

    # Validate method
    if method.upper() != "POST":
        raise ValueError(f"Method must be 'POST', got '{method}'")

    # Validate payload
    validation = validate_import_images_payload(payload)

    # Check for forbidden fields FIRST (before other validation failures)
    if validation["forbidden_fields_found"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_FORBIDDEN_FIELDS_BLOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "image_import_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": f"Forbidden fields found: {validation['forbidden_fields_found']}",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": validation["forbidden_fields_found"],
            "missing_image_fields": validation["missing_image_fields"],
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "forbidden_fields_blocked": True,
                "no_image_download": True,
                "no_ocr_vision_ai": True,
            },
        }

    # Check for missing image fields SECOND
    if validation["missing_image_fields"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_MISSING_IMAGE_FIELDS_BLOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "image_import_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Missing required image fields (images or primary_image)",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": [],
            "missing_image_fields": True,
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "missing_image_fields_blocked": True,
                "no_image_download": True,
                "no_ocr_vision_ai": True,
            },
        }

    # Check for general validation failure
    if not validation["valid"]:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_PAYLOAD_INVALID,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "image_import_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Payload validation failed",
            "blocked": True,
            "validation_errors": validation["errors"],
            "forbidden_fields_found": validation["forbidden_fields_found"],
            "missing_image_fields": validation["missing_image_fields"],
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "no_image_download": True,
                "no_ocr_vision_ai": True,
            },
        }

    # Check real_execution_allowed (development-stage lock)
    if not real_execution_allowed:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_LOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "image_import_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Real execution not allowed (development-stage lock)",
            "blocked": True,
            "validation_errors": [],
            "forbidden_fields_found": [],
            "missing_image_fields": False,
            "ozon_api_called": False,
            "real_execution_allowed": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "payload_validated": True,
                "real_execution_locked": True,
                "no_image_download": True,
                "no_ocr_vision_ai": True,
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
            "image_import_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Ozon API not configured (missing client_id or api_key)",
            "blocked": True,
            "validation_errors": [],
            "forbidden_fields_found": [],
            "missing_image_fields": False,
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "api_not_configured": True,
                "no_image_download": True,
                "no_ocr_vision_ai": True,
            },
        }

    # Real API call would happen here (currently blocked during development)
    # This path is for future real executor integration
    try:
        product_id = payload.get("product_id") or payload.get("ozon_product_id")
        images = payload.get("images", [])

        # If primary_image is provided, convert to images list
        if not images and payload.get("primary_image"):
            images = [payload.get("primary_image")]

        response = await client.update_product_images(product_id, images)

        # Check for business errors in response.
        business_error = _extract_ozon_business_error(response)
        if business_error:
            summary = {
                "endpoint": endpoint,
                "method": method,
                "product_id": product_id,
                "images_count": len(images),
            }
            if business_error.get("code") is not None:
                summary["ozon_error_code"] = business_error.get("code")
            if business_error.get("message"):
                summary["ozon_error_message"] = business_error.get("message")
            details_summary = _summarize_ozon_error_details(business_error.get("details"))
            if details_summary is not None:
                summary["ozon_error_details_summary"] = details_summary

            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_BUSINESS_ERROR,
                "execution_status": EXECUTION_STATUS_BUSINESS_ERROR,
                "final_decision": FINAL_DECISION_NOT_APPLIED,
                "image_import_applied": False,
                "success": False,
                "status_code": 200,
                "summary": summary,
                "error": business_error["error"],
                "blocked": False,
                "validation_errors": [],
                "forbidden_fields_found": [],
                "missing_image_fields": False,
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,  # API was called
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                    "no_image_download": True,
                    "no_ocr_vision_ai": True,
                },
            }

        # Check for successful pictures/import result shapes.
        # Ozon may return {"result": true}, {"result": {}},
        # {"result": {"ok": true}}, or a richer result with picture details.
        result = response.get("result", {})
        result_success = result is True or (
            isinstance(result, dict)
            and (result == {} or result.get("ok") is True or bool(result.get("pictures")))
        )
        if result_success:
            pictures = result.get("pictures", []) if isinstance(result, dict) else []
            # Success - images imported
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_SUCCESS,
                "execution_status": EXECUTION_STATUS_EXECUTED,
                "final_decision": FINAL_DECISION_APPLIED,
                "image_import_applied": True,
                "success": True,
                "status_code": 200,
                "summary": {
                    "endpoint": endpoint,
                    "method": method,
                    "product_id": product_id,
                    "images_count": len(images),
                    "pictures_imported": len(pictures) if pictures else len(images),
                },
                "error": None,
                "blocked": False,
                "validation_errors": [],
                "forbidden_fields_found": [],
                "missing_image_fields": False,
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,  # API was called
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                    "no_image_download": True,
                    "no_ocr_vision_ai": True,
                },
            }

        # No result - unknown response
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_BUSINESS_ERROR,
            "execution_status": EXECUTION_STATUS_BUSINESS_ERROR,
            "final_decision": FINAL_DECISION_NOT_APPLIED,
            "image_import_applied": False,
            "success": False,
            "status_code": 200,
            "summary": {
                "endpoint": endpoint,
                "method": method,
                "product_id": product_id,
                "images_count": len(images),
            },
            "error": "No result in response",
            "blocked": False,
            "validation_errors": [],
            "forbidden_fields_found": [],
            "missing_image_fields": False,
            "ozon_api_called": True,
            "safety": {
                "no_ozon_api_call": False,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "no_image_download": True,
                "no_ocr_vision_ai": True,
            },
        }

    except Exception as e:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_TRANSPORT_ERROR,
            "execution_status": EXECUTION_STATUS_TRANSPORT_ERROR,
            "final_decision": FINAL_DECISION_NOT_APPLIED,
            "image_import_applied": False,
            "success": False,
            "status_code": None,
            "summary": None,
            "error": str(e),
            "blocked": False,
            "validation_errors": [],
            "forbidden_fields_found": [],
            "missing_image_fields": False,
            "ozon_api_called": True,  # Attempted
            "safety": {
                "no_ozon_api_call": False,  # Attempted
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "no_image_download": True,
                "no_ocr_vision_ai": True,
            },
        }


def real_ozon_import_images_transport(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Real Ozon API IMPORT_IMAGES transport (sync wrapper).

    This function wraps the async transport for use in sync contexts.

    SAFETY: This function does NOT:
    - Read credentials directly (uses OzonAPIClient)
    - Print credentials
    - Persist raw response
    - Perform batch operations
    - Accept forbidden fields
    - Accept payload without image fields
    - Call real API during development
    - Download images or read image binary content

    Args:
        endpoint: Endpoint string (must be v1/product/pictures/import)
        method: HTTP method (must be POST)
        payload: IMPORT_IMAGES payload (single product with images)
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
                    real_ozon_import_images_transport_async(
                        endpoint, method, payload, real_execution_allowed
                    )
                )
                return future.result()
        else:
            return loop.run_until_complete(
                real_ozon_import_images_transport_async(
                    endpoint, method, payload, real_execution_allowed
                )
            )
    except RuntimeError:
        return asyncio.run(
            real_ozon_import_images_transport_async(
                endpoint, method, payload, real_execution_allowed
            )
        )


def real_ozon_import_images_transport_safe(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    authorization_phrase: str | None = None,
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Safe IMPORT_IMAGES transport with dev-time authorization check.

    This function adds an authorization gate before calling real transport.
    This is a DEVELOPMENT-STAGE protection, not a user authorization mechanism.

    SAFETY: This function does NOT call real API unless:
    - Authorization phrase matches exactly (dev-time protection)
    - Endpoint is v1/product/pictures/import
    - Method is POST
    - Payload is valid (has images, no forbidden fields)
    - real_execution_allowed is True

    Args:
        endpoint: Endpoint string (must be v1/product/pictures/import)
        method: HTTP method (must be POST)
        payload: IMPORT_IMAGES payload (single product with images)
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
            "image_import_applied": False,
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
                "no_image_download": True,
                "no_ocr_vision_ai": True,
            },
        }

    # Call transport with real_execution_allowed flag
    return real_ozon_import_images_transport(
        endpoint=endpoint,
        method=method,
        payload=payload,
        real_execution_allowed=real_execution_allowed,
    )


def build_synthetic_import_images_payload(
    product_id: int = 5178756010,
    images: list[str] = None,
) -> dict[str, Any]:
    """
    Build synthetic IMPORT_IMAGES payload for testing.

    This is NOT a real Ozon payload. Used for testing transport validation.

    Args:
        product_id: Test product_id (defaults to Product 38's ozon_product_id)
        images: List of test image URLs

    Returns:
        Synthetic payload dict
    """
    if images is None:
        images = [
            "https://example.com/image1.jpg",
            "https://example.com/image2.jpg",
        ]

    return {
        "product_id": product_id,
        "images": images,
    }


def build_synthetic_import_images_payload_with_primary_image(
    product_id: int = 5178756010,
    primary_image: str = "https://example.com/primary.jpg",
) -> dict[str, Any]:
    """
    Build synthetic payload with primary_image field.

    Used for testing primary_image validation.
    """
    return {
        "product_id": product_id,
        "primary_image": primary_image,
    }


def build_synthetic_import_images_payload_missing_images() -> dict[str, Any]:
    """
    Build synthetic payload missing image fields.

    Used for testing missing image fields validation.
    """
    return {
        "product_id": 5178756010,
        # No images or primary_image
    }


def build_synthetic_import_images_payload_with_forbidden_stock() -> dict[str, Any]:
    """
    Build synthetic payload with forbidden stock field.

    Used for testing forbidden field validation.
    """
    return {
        "product_id": 5178756010,
        "images": ["https://example.com/image.jpg"],
        "stock": 10,  # FORBIDDEN - belongs to UPDATE_STOCK
        "warehouse_id": 123456,  # FORBIDDEN - belongs to UPDATE_STOCK
    }


def build_synthetic_import_images_payload_with_forbidden_price() -> dict[str, Any]:
    """
    Build synthetic payload with forbidden price field.

    Used for testing forbidden field validation.
    """
    return {
        "product_id": 5178756010,
        "images": ["https://example.com/image.jpg"],
        "price": 1000,  # FORBIDDEN - belongs to UPDATE_PRICE
    }


def build_synthetic_import_images_payload_with_offer_id_only() -> dict[str, Any]:
    """
    Build synthetic payload with only offer_id (no product_id).

    Used for testing product identifier validation.
    """
    return {
        "offer_id": "PLATFORM-38",
        "images": ["https://example.com/image.jpg"],
    }


def build_synthetic_success_response() -> dict[str, Any]:
    """
    Build synthetic Ozon success response for testing.

    This is NOT a real Ozon response.
    """
    return {
        "result": {
            "pictures": [
                {"index": 0, "url": "https://example.com/image1.jpg"},
                {"index": 1, "url": "https://example.com/image2.jpg"},
            ],
        },
    }


def build_synthetic_business_error_response() -> dict[str, Any]:
    """
    Build synthetic Ozon business error response for testing.

    This is NOT a real Ozon response.
    """
    return {
        "error": "Invalid image URL",
        "result": None,
    }
