# -*- coding: utf-8 -*-
"""C9-D: Stock Write Business Error Parser.

Parse Ozon stock write response to distinguish:
- HTTP 200 + success = EXECUTED (stock applied)
- HTTP 200 + business error = NOT_APPLIED (stock NOT applied)
- HTTP error = TRANSPORT_ERROR

Critical business error pattern:
"cant find warehouses for companyID = 5089931"

This parser ensures:
1. HTTP 200 + business error is NOT success
2. stock_applied = false when business error
3. warehouse_id is marked as REJECTED_BY_OZON
4. companyID is sanitized in output (****9931)
5. retry_allowed = false
6. No raw response persisted
7. No credentials printed

SAFETY: This parser NEVER:
- Calls /v2/products/stocks
- Calls /v2/warehouse/list
- Writes stock/price/image
- Reads .env, tokens, secrets, cookies, browser profile
- Performs DB dump or full table scan
- Prints credentials
- Saves raw response
- Uses git add . or push
"""
from __future__ import annotations

import re
from typing import Any

VERSION = "one_click_stock_write_result_parser_v1"

# Known rejected warehouse_id (from C9-C real execution)
KNOWN_REJECTED_WAREHOUSE_ID = 1020005009700530

# Stock write status codes
STOCK_WRITE_STATUS_EXECUTED = "EXECUTED"
STOCK_WRITE_STATUS_NOT_APPLIED = "NOT_APPLIED"
STOCK_WRITE_STATUS_BUSINESS_ERROR = "BUSINESS_ERROR"
STOCK_WRITE_STATUS_TRANSPORT_ERROR = "TRANSPORT_ERROR"
STOCK_WRITE_STATUS_UNKNOWN_ERROR = "UNKNOWN_ERROR"

# Business error codes
BUSINESS_ERROR_WAREHOUSE_NOT_FOUND_FOR_COMPANY = "WAREHOUSE_NOT_FOUND_FOR_COMPANY"
BUSINESS_ERROR_UNKNOWN = "UNKNOWN_BUSINESS_ERROR"

# Final decision codes
FINAL_DECISION_APPLIED = "APPLIED"
FINAL_DECISION_NOT_APPLIED = "NOT_APPLIED"
FINAL_DECISION_BLOCKED = "BLOCKED"

# Warehouse status
WAREHOUSE_STATUS_REJECTED_BY_OZON = "REJECTED_BY_OZON"
WAREHOUSE_STATUS_UNKNOWN = "UNKNOWN"

# Known business error patterns (must be detected)
KNOWN_BUSINESS_ERROR_PATTERNS = [
    r"cant find warehouses for companyID\s*=\s*(\d+)",
    r"warehouse not found",
    r"warehouse_id not found",
]


def sanitize_company_id(company_id: str | int) -> str:
    """
    Sanitize companyID for safe output.

    Args:
        company_id: Full companyID (e.g., 5089931)

    Returns:
        Sanitized companyID (e.g., ****9931)
    """
    if isinstance(company_id, int):
        company_id_str = str(company_id)
    else:
        company_id_str = company_id

    if len(company_id_str) <= 4:
        return "****"
    else:
        # Show last 4 digits, mask rest
        return "****" + company_id_str[-4:]


def detect_business_error_message(response: dict[str, Any] | None) -> dict[str, Any]:
    """
    Detect business error message in Ozon response.

    Ozon returns HTTP 200 even for business errors.
    Must parse response body to detect.

    Common business error locations in Ozon response:
    - result[].errors[].message
    - errors[].message
    - error (string)
    - message (string)

    Args:
        response: Ozon response dict (sanitized/synthetic)

    Returns:
        Detection result:
        - has_business_error: bool
        - business_error_code: str
        - business_error_message_safe: str (sanitized)
        - company_id_sanitized: str (if applicable)
    """
    if response is None:
        return {
            "has_business_error": False,
            "business_error_code": BUSINESS_ERROR_UNKNOWN,
            "business_error_message_safe": "",
        }

    # Try to find error message in various locations
    error_message = None

    # Location 1: result[].errors[].message
    result = response.get("result")
    if isinstance(result, list) and len(result) > 0:
        first_result = result[0]
        errors = first_result.get("errors", [])
        if isinstance(errors, list) and len(errors) > 0:
            first_error = errors[0]
            error_message = first_error.get("message")

    # Location 2: errors[].message
    if error_message is None:
        errors = response.get("errors", [])
        if isinstance(errors, list) and len(errors) > 0:
            first_error = errors[0]
            error_message = first_error.get("message")

    # Location 3: error (string)
    if error_message is None:
        error_message = response.get("error")

    # Location 4: message (string)
    if error_message is None:
        error_message = response.get("message")

    # No error message found
    if error_message is None:
        return {
            "has_business_error": False,
            "business_error_code": BUSINESS_ERROR_UNKNOWN,
            "business_error_message_safe": "",
        }

    # Check for known business error patterns
    error_message_str = str(error_message)

    # Pattern: "cant find warehouses for companyID = 5089931"
    for pattern in KNOWN_BUSINESS_ERROR_PATTERNS:
        match = re.search(pattern, error_message_str, re.IGNORECASE)
        if match:
            # Extract companyID if present
            company_id = match.group(1) if match.lastindex else None
            company_id_sanitized = sanitize_company_id(company_id) if company_id else "****"

            # Sanitize full message
            safe_message = error_message_str.replace(str(company_id), company_id_sanitized)

            return {
                "has_business_error": True,
                "business_error_code": BUSINESS_ERROR_WAREHOUSE_NOT_FOUND_FOR_COMPANY,
                "business_error_message_safe": safe_message,
                "company_id_sanitized": company_id_sanitized,
                "warehouse_id_status": WAREHOUSE_STATUS_REJECTED_BY_OZON,
            }

    # Unknown business error
    return {
        "has_business_error": True,
        "business_error_code": BUSINESS_ERROR_UNKNOWN,
        "business_error_message_safe": error_message_str[:100],  # Truncate for safety
    }


def parse_stock_write_result(
    endpoint: str = "/v2/products/stocks",
    method: str = "POST",
    http_status: int = 200,
    response: dict[str, Any] | None = None,
    warehouse_id: int | None = None,
    write_call_made: bool = False,
) -> dict[str, Any]:
    """
    Parse Ozon stock write result with business error detection.

    Critical: HTTP 200 + business error = NOT_APPLIED, not EXECUTED.

    Args:
        endpoint: Endpoint string
        method: HTTP method
        http_status: HTTP status code
        response: Ozon response dict (sanitized/synthetic)
        warehouse_id: Warehouse ID used in write
        write_call_made: Whether write call was actually made

    Returns:
        Parse result dict:
        - version: Parser version
        - endpoint, method, http_status
        - write_call_made: bool
        - ozon_transport_status: HTTP_OK / HTTP_ERROR
        - stock_write_status: EXECUTED / NOT_APPLIED / BUSINESS_ERROR / TRANSPORT_ERROR / UNKNOWN_ERROR
        - final_decision: APPLIED / NOT_APPLIED / BLOCKED
        - stock_applied: bool
        - business_error_code: str (if business error)
        - business_error_message_safe: str (sanitized)
        - warehouse_id: int
        - warehouse_id_status: REJECTED_BY_OZON / UNKNOWN
        - retry_allowed: bool (always False)
        - next_step: str
        - raw_response_persisted: bool (always False)
        - raw_response_returned: bool (always False)
        - credentials_printed: bool (always False)
    """
    # Default values
    ozon_transport_status = "HTTP_OK" if http_status == 200 else "HTTP_ERROR"
    stock_write_status = STOCK_WRITE_STATUS_UNKNOWN_ERROR
    final_decision = FINAL_DECISION_BLOCKED
    stock_applied = False
    business_error_code = None
    business_error_message_safe = None
    warehouse_id_status = WAREHOUSE_STATUS_UNKNOWN

    # Detect business error if response exists
    business_error_detection = detect_business_error_message(response)

    if business_error_detection["has_business_error"]:
        stock_write_status = STOCK_WRITE_STATUS_BUSINESS_ERROR
        final_decision = FINAL_DECISION_NOT_APPLIED
        stock_applied = False
        business_error_code = business_error_detection["business_error_code"]
        business_error_message_safe = business_error_detection["business_error_message_safe"]

        # If warehouse not found, mark as REJECTED
        if business_error_code == BUSINESS_ERROR_WAREHOUSE_NOT_FOUND_FOR_COMPANY:
            warehouse_id_status = WAREHOUSE_STATUS_REJECTED_BY_OZON
            if warehouse_id is None:
                warehouse_id = KNOWN_REJECTED_WAREHOUSE_ID

    elif http_status == 200 and not business_error_detection["has_business_error"]:
        # HTTP 200 + no business error = check for actual success
        # Check result[].status or similar
        result = response.get("result") if response else None
        if isinstance(result, list) and len(result) > 0:
            first_result = result[0]
            # Check if status indicates success
            status = first_result.get("status", "")
            if status.lower() in ["success", "ok", "updated", "applied"]:
                stock_write_status = STOCK_WRITE_STATUS_EXECUTED
                final_decision = FINAL_DECISION_APPLIED
                stock_applied = True
            else:
                # Unknown status, treat as not applied
                stock_write_status = STOCK_WRITE_STATUS_NOT_APPLIED
                final_decision = FINAL_DECISION_NOT_APPLIED
                stock_applied = False
        else:
            # No result array, treat as unknown
            stock_write_status = STOCK_WRITE_STATUS_UNKNOWN_ERROR
            final_decision = FINAL_DECISION_NOT_APPLIED
            stock_applied = False

    elif http_status != 200:
        stock_write_status = STOCK_WRITE_STATUS_TRANSPORT_ERROR
        final_decision = FINAL_DECISION_NOT_APPLIED
        stock_applied = False

    # Determine next step based on status
    if stock_write_status == STOCK_WRITE_STATUS_BUSINESS_ERROR:
        if business_error_code == BUSINESS_ERROR_WAREHOUSE_NOT_FOUND_FOR_COMPANY:
            next_step = "BLOCKED_WAITING_FOR_OZON_WAREHOUSE_SETUP_OR_VISIBILITY"
        else:
            next_step = "INVESTIGATE_BUSINESS_ERROR_BEFORE_RETRY"
    elif stock_write_status == STOCK_WRITE_STATUS_EXECUTED:
        next_step = "STOCK_WRITE_APPLIED_SUCCESSFULLY"
    elif stock_write_status == STOCK_WRITE_STATUS_TRANSPORT_ERROR:
        next_step = "INVESTIGATE_TRANSPORT_ERROR_BEFORE_RETRY"
    else:
        next_step = "INVESTIGATE_UNKNOWN_ERROR_BEFORE_RETRY"

    # Build result
    return {
        "version": VERSION,
        "endpoint": endpoint,
        "method": method,
        "http_status": http_status,
        "ozon_transport_status": ozon_transport_status,
        "write_call_made": write_call_made,
        "stock_write_status": stock_write_status,
        "final_decision": final_decision,
        "stock_applied": stock_applied,
        "business_error_code": business_error_code,
        "business_error_message_safe": business_error_message_safe,
        "company_id_sanitized": business_error_detection.get("company_id_sanitized"),
        "warehouse_id": warehouse_id,
        "warehouse_id_status": warehouse_id_status,
        "retry_allowed": False,  # Always False
        "next_step": next_step,
        "raw_response_persisted": False,  # Always False
        "raw_response_returned": False,  # Always False
        "credentials_printed": False,  # Always False
        "safety": {
            "no_stock_write_triggered": True,  # Parser doesn't trigger write
            "no_ozon_api_call": True,
            "no_raw_response_persist": True,
            "no_credentials_print": True,
            "no_retry_triggered": True,
        },
    }


def validate_parser_safety(result: dict[str, Any]) -> dict[str, Any]:
    """
    Validate parser safety flags.

    Args:
        result: Parser result dict

    Returns:
        Validation result dict
    """
    errors = []

    if result.get("retry_allowed", True):
        errors.append("retry_allowed must be False")

    if result.get("raw_response_persisted", True):
        errors.append("raw_response_persisted must be False")

    if result.get("raw_response_returned", True):
        errors.append("raw_response_returned must be False")

    if result.get("credentials_printed", True):
        errors.append("credentials_printed must be False")

    safety = result.get("safety", {})
    for key in [
        "no_stock_write_triggered",
        "no_ozon_api_call",
        "no_raw_response_persist",
        "no_credentials_print",
        "no_retry_triggered",
    ]:
        if not safety.get(key, False):
            errors.append(f"safety.{key} must be True")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
    }


def build_synthetic_success_response() -> dict[str, Any]:
    """
    Build synthetic success response for testing.

    This is NOT a real Ozon response.
    Used for testing parser with known success structure.

    Returns:
        Synthetic success response dict
    """
    return {
        "result": [
            {
                "product_id": 5178756010,
                "offer_id": "PLATFORM-38",
                "stock": 1,
                "warehouse_id": 123456789,
                "status": "success",
            }
        ]
    }


def build_synthetic_business_error_response(
    company_id: int = 5089931,
) -> dict[str, Any]:
    """
    Build synthetic business error response for testing.

    This is NOT a real Ozon response.
    Used for testing parser with known business error structure.

    Critical error pattern from C9-C:
    "cant find warehouses for companyID = 5089931"

    Returns:
        Synthetic business error response dict
    """
    return {
        "result": [
            {
                "product_id": 5178756010,
                "offer_id": "PLATFORM-38",
                "stock": 1,
                "warehouse_id": KNOWN_REJECTED_WAREHOUSE_ID,
                "errors": [
                    {
                        "code": "WAREHOUSE_NOT_FOUND",
                        "message": f"cant find warehouses for companyID = {company_id}",
                    }
                ],
            }
        ]
    }


def build_synthetic_transport_error_response() -> dict[str, Any]:
    """
    Build synthetic transport error response for testing.

    This is NOT a real Ozon response.
    Used for testing parser with known transport error structure.

    Returns:
        Synthetic transport error response dict
    """
    return {
        "error": "Network timeout",
        "status_code": 503,
    }


def build_synthetic_unknown_error_response() -> dict[str, Any]:
    """
    Build synthetic unknown error response for testing.

    This is NOT a real Ozon response.
    Used for testing parser with unknown error structure.

    Returns:
        Synthetic unknown error response dict
    """
    return {
        "result": [
            {
                "product_id": 5178756010,
                "offer_id": "PLATFORM-38",
                "stock": 1,
                "warehouse_id": KNOWN_REJECTED_WAREHOUSE_ID,
                "status": "unknown_status_value",
            }
        ]
    }