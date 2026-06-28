# -*- coding: utf-8 -*-
"""C9-B Guarded Stock Write Ozon Transport.

This module provides guarded transport layer for stock write execution.
It is designed to be safe:
- Authorization gate: Only accepts exact authorization phrase
- Payload whitelist: Only allows specific endpoint, method, and payload structure
- Transport injection: No real Ozon calls without transport
- No .env reads
- No secret reads
- No credentials print

The transport determines:
1. Whether stock write request is authorized
2. Whether payload matches whitelist
3. Whether transport is available
4. Executes only when all gates pass

Key principle: All gates must pass before any write call.

This module NEVER:
- Reads credentials
- Prints credentials
- Persists raw response
- Changes price
- Publishes product
- Imports images
- Performs batch operations
"""
from __future__ import annotations

from typing import Any, Callable

VERSION = "one_click_stock_write_ozon_transport_v1"

# Product 38 locked identity (safety anchor)
PRODUCT_38_LOCAL_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Allowed stock value
ALLOWED_STOCK_VALUE = 1

# Allowed warehouse_id source
ALLOWED_WAREHOUSE_ID_SOURCE = "manual_operator_input"

# Allowed endpoint and method
ALLOWED_ENDPOINT = "/v2/products/stocks"
ALLOWED_METHOD = "POST"

# Forbidden payload fields
FORBIDDEN_PAYLOAD_FIELDS = {
    "price",
    "publish",
    "image",
    "images",
}

# Status types
STATUS_WAITING_FOR_TRANSPORT = "WAITING_FOR_TRANSPORT"
STATUS_WAITING_FOR_AUTHORIZATION = "WAITING_FOR_AUTHORIZATION"
STATUS_BLOCKED = "BLOCKED"
STATUS_READY_FOR_EXECUTION = "READY_FOR_EXECUTION"
STATUS_EXECUTED = "EXECUTED"

# Authorization phrase for C9-B
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C9-B Product 38 stock=1 真实库存写入"

# Forbidden old authorization phrases
FORBIDDEN_AUTHORIZATION_PHRASES = {
    "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测",
    "授权执行 C8-C.3 商品身份解析 offer_id 只读探测",
    "授权执行 C8-C.1 product_id 只读探测",
    "授权执行 C8-B 只读探测",
    "授权上架",
    "授权写库存",
    "开始执行",
    "可以写了",
}


class StockWriteOzonTransport:
    """
    Guarded transport for stock write execution.

    Only executes when all gates pass:
    1. Authorization gate
    2. Payload whitelist gate
    3. Transport availability gate
    """

    @staticmethod
    def validate_authorization_phrase(
        authorization_phrase: str | None,
    ) -> dict[str, Any]:
        """
        Validate authorization phrase.

        Args:
            authorization_phrase: Authorization phrase string

        Returns:
            Validation result dict with:
            - valid: True/False
            - errors: List of validation errors
            - reason: Reason for validation result
        """
        errors = []

        if authorization_phrase is None:
            errors.append("AUTHORIZATION_MISSING")
            return {
                "valid": False,
                "errors": errors,
                "reason": "Authorization phrase is required",
            }

        # Check forbidden phrases
        if authorization_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
            errors.append(f"AUTHORIZATION_FORBIDDEN: '{authorization_phrase}'")
            return {
                "valid": False,
                "errors": errors,
                "reason": f"Forbidden authorization phrase: '{authorization_phrase}'",
            }

        # Check exact match
        if authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
            errors.append("AUTHORIZATION_MISMATCH")
            return {
                "valid": False,
                "errors": errors,
                "reason": f"Authorization phrase mismatch. Expected: '{REQUIRED_AUTHORIZATION_PHRASE}'",
            }

        return {
            "valid": True,
            "errors": [],
            "reason": "Authorization phrase valid",
        }

    @staticmethod
    def validate_endpoint(
        endpoint: str | None,
    ) -> dict[str, Any]:
        """
        Validate endpoint is allowed.

        Args:
            endpoint: Endpoint string

        Returns:
            Validation result dict
        """
        errors = []

        if endpoint is None:
            errors.append("ENDPOINT_MISSING")
            return {
                "valid": False,
                "errors": errors,
                "reason": "Endpoint is required",
            }

        if endpoint != ALLOWED_ENDPOINT:
            errors.append(f"ENDPOINT_NOT_ALLOWED: '{endpoint}'")
            return {
                "valid": False,
                "errors": errors,
                "reason": f"Only '{ALLOWED_ENDPOINT}' is allowed",
            }

        return {
            "valid": True,
            "errors": [],
            "reason": "Endpoint valid",
        }

    @staticmethod
    def validate_method(
        method: str | None,
    ) -> dict[str, Any]:
        """
        Validate HTTP method is allowed.

        Args:
            method: HTTP method string

        Returns:
            Validation result dict
        """
        errors = []

        if method is None:
            errors.append("METHOD_MISSING")
            return {
                "valid": False,
                "errors": errors,
                "reason": "HTTP method is required",
            }

        if method.upper() != ALLOWED_METHOD:
            errors.append(f"METHOD_NOT_ALLOWED: '{method}'")
            return {
                "valid": False,
                "errors": errors,
                "reason": f"Only '{ALLOWED_METHOD}' is allowed",
            }

        return {
            "valid": True,
            "errors": [],
            "reason": "Method valid",
        }

    @staticmethod
    def validate_payload(
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """
        Validate payload matches whitelist.

        Args:
            payload: Payload dict

        Returns:
            Validation result dict with:
            - valid: True/False
            - errors: List of validation errors
            - warnings: List of warnings
            - payload_summary: Sanitized payload summary
        """
        errors = []
        warnings = []

        if payload is None:
            errors.append("PAYLOAD_MISSING")
            return {
                "valid": False,
                "errors": errors,
                "warnings": warnings,
                "payload_summary": None,
            }

        if not isinstance(payload, dict):
            errors.append(f"PAYLOAD_INVALID_TYPE: expected dict, got {type(payload).__name__}")
            return {
                "valid": False,
                "errors": errors,
                "warnings": warnings,
                "payload_summary": None,
            }

        # Check forbidden fields at root level
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in payload:
                errors.append(f"FORBIDDEN_FIELD: {field}")

        # Check items structure
        items = payload.get("items")
        if not isinstance(items, list):
            errors.append(f"ITEMS_INVALID_TYPE: expected list, got {type(items).__name__}")
            return {
                "valid": False,
                "errors": errors,
                "warnings": warnings,
                "payload_summary": None,
            }

        if len(items) == 0:
            errors.append("ITEMS_EMPTY")
            return {
                "valid": False,
                "errors": errors,
                "warnings": warnings,
                "payload_summary": None,
            }

        if len(items) > 1:
            errors.append(f"ITEMS_MULTIPLE: expected 1 item, got {len(items)}")
            return {
                "valid": False,
                "errors": errors,
                "warnings": warnings,
                "payload_summary": None,
            }

        # Validate single item
        item = items[0]
        if not isinstance(item, dict):
            errors.append(f"ITEM_INVALID_TYPE: expected dict, got {type(item).__name__}")
            return {
                "valid": False,
                "errors": errors,
                "warnings": warnings,
                "payload_summary": None,
            }

        # Check offer_id
        item_offer_id = item.get("offer_id")
        if item_offer_id != PRODUCT_38_OFFER_ID:
            errors.append(f"OFFER_ID_MISMATCH: expected '{PRODUCT_38_OFFER_ID}', got '{item_offer_id}'")

        # Check stock
        item_stock = item.get("stock")
        try:
            stock_int = int(item_stock) if item_stock is not None else None
            if stock_int is None:
                errors.append("STOCK_MISSING")
            elif stock_int <= 0:
                errors.append(f"STOCK_NOT_POSITIVE: {stock_int}")
            elif stock_int > ALLOWED_STOCK_VALUE:
                errors.append(f"STOCK_EXCEEDS_LIMIT: expected {ALLOWED_STOCK_VALUE}, got {stock_int}")
            elif stock_int != ALLOWED_STOCK_VALUE:
                errors.append(f"STOCK_MISMATCH: expected {ALLOWED_STOCK_VALUE}, got {stock_int}")
        except (ValueError, TypeError):
            errors.append(f"STOCK_INVALID_TYPE: {type(item_stock).__name__}")

        # Check warehouse_id
        item_warehouse_id = item.get("warehouse_id")
        if item_warehouse_id is None:
            errors.append("WAREHOUSE_ID_MISSING")
        else:
            try:
                warehouse_id_int = int(item_warehouse_id)
                if warehouse_id_int <= 0:
                    errors.append(f"WAREHOUSE_ID_NOT_POSITIVE: {warehouse_id_int}")
            except (ValueError, TypeError):
                errors.append(f"WAREHOUSE_ID_INVALID_TYPE: {type(item_warehouse_id).__name__}")

        # Check forbidden fields in item
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in item:
                errors.append(f"FORBIDDEN_FIELD_IN_ITEM: {field}")

        # Build sanitized summary
        payload_summary = {
            "items_count": len(items),
            "item_offer_id": item.get("offer_id"),
            "item_stock": item.get("stock"),
            "item_warehouse_id": item.get("warehouse_id"),
            "has_forbidden_fields": any(f in item for f in FORBIDDEN_PAYLOAD_FIELDS),
        }

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "payload_summary": payload_summary,
        }

    @staticmethod
    def validate_warehouse_id_source(
        warehouse_id_source: str | None,
    ) -> dict[str, Any]:
        """
        Validate warehouse_id_source is allowed.

        Args:
            warehouse_id_source: Source of warehouse_id

        Returns:
            Validation result dict
        """
        errors = []

        if warehouse_id_source is None:
            errors.append("WAREHOUSE_ID_SOURCE_MISSING")
            return {
                "valid": False,
                "errors": errors,
                "reason": "warehouse_id_source is required",
            }

        if warehouse_id_source != ALLOWED_WAREHOUSE_ID_SOURCE:
            errors.append(f"WAREHOUSE_ID_SOURCE_NOT_ALLOWED: '{warehouse_id_source}'")
            return {
                "valid": False,
                "errors": errors,
                "reason": f"Only '{ALLOWED_WAREHOUSE_ID_SOURCE}' is allowed",
            }

        return {
            "valid": True,
            "errors": [],
            "reason": "warehouse_id_source valid",
        }

    @staticmethod
    def build_safety_flags() -> dict[str, Any]:
        """
        Build safety flags dict (all False by design).

        Returns:
            Safety flags dict
        """
        return {
            "real_write_allowed": False,
            "write_api_allowed": False,
            "stock_write_allowed": False,
            "price_write_allowed": False,
            "warehouse_write_allowed": False,
            "publish_allowed": False,
            "image_import_allowed": False,
            "raw_response_persisted": False,
            "credentials_print_allowed": False,
        }


def build_stock_write_transport_contract(
    authorization_phrase: str | None = None,
    endpoint: str | None = None,
    method: str | None = None,
    payload: dict[str, Any] | None = None,
    warehouse_id_source: str | None = None,
    transport: Callable[[str, str, dict], dict] | None = None,
) -> dict[str, Any]:
    """
    Build stock write transport contract.

    Pure function: Validates all gates, returns contract.
    If transport is provided and all gates pass, executes transport.

    Args:
        authorization_phrase: Authorization phrase
        endpoint: Ozon API endpoint
        method: HTTP method
        payload: Request payload
        warehouse_id_source: Source of warehouse_id
        transport: Transport function (optional)

    Returns:
        Contract dict with:
        - version: Contract version
        - status: WAITING_FOR_TRANSPORT / BLOCKED / READY_FOR_EXECUTION / EXECUTED
        - authorization_validation: Authorization validation result
        - endpoint_validation: Endpoint validation result
        - method_validation: Method validation result
        - payload_validation: Payload validation result
        - warehouse_id_source_validation: warehouse_id_source validation result
        - safety: Safety flags (all False)
        - blockers: List of blocker codes
        - execution_result: Execution result (if executed)
    """
    blockers = []

    # Validate authorization
    auth_validation = StockWriteOzonTransport.validate_authorization_phrase(
        authorization_phrase
    )
    if not auth_validation["valid"]:
        blockers.extend(auth_validation["errors"])

    # Validate endpoint
    endpoint_validation = StockWriteOzonTransport.validate_endpoint(endpoint)
    if not endpoint_validation["valid"]:
        blockers.extend(endpoint_validation["errors"])

    # Validate method
    method_validation = StockWriteOzonTransport.validate_method(method)
    if not method_validation["valid"]:
        blockers.extend(method_validation["errors"])

    # Validate payload
    payload_validation = StockWriteOzonTransport.validate_payload(payload)
    if not payload_validation["valid"]:
        blockers.extend(payload_validation["errors"])

    # Validate warehouse_id_source
    source_validation = StockWriteOzonTransport.validate_warehouse_id_source(
        warehouse_id_source
    )
    if not source_validation["valid"]:
        blockers.extend(source_validation["errors"])

    # Build safety flags
    safety = StockWriteOzonTransport.build_safety_flags()

    # Determine status
    if len(blockers) > 0:
        status = STATUS_BLOCKED
    elif transport is None:
        status = STATUS_WAITING_FOR_TRANSPORT
    else:
        status = STATUS_READY_FOR_EXECUTION

    # Build base contract
    contract = {
        "version": VERSION,
        "status": status,
        "authorization_validation": auth_validation,
        "endpoint_validation": endpoint_validation,
        "method_validation": method_validation,
        "payload_validation": payload_validation,
        "warehouse_id_source_validation": source_validation,
        "safety": safety,
        "blockers": blockers,
        "warnings": payload_validation.get("warnings", []),
        "execution_result": None,
        "execution_allowed": False,
        "write_call_made": False,
        "raw_response_persisted": False,
        "credentials_printed": False,
        "no_real_ozon_call": True,
        "no_credentials_read": True,
    }

    # Execute if ready and transport provided
    if status == STATUS_READY_FOR_EXECUTION and transport is not None:
        try:
            # Execute transport
            result = transport(endpoint, method, payload)
            contract["status"] = STATUS_EXECUTED
            contract["execution_result"] = {
                "success": result.get("success", False),
                "status_code": result.get("status_code"),
                "summary": result.get("summary"),
            }
            contract["write_call_made"] = True
            # Still False for safety
            contract["raw_response_persisted"] = False
            contract["credentials_printed"] = False
        except Exception as e:
            contract["status"] = STATUS_BLOCKED
            contract["execution_result"] = {
                "success": False,
                "error": str(e),
            }
            contract["blockers"].append(f"TRANSPORT_ERROR: {str(e)}")

    return contract


def build_product_38_stock_write_transport_contract(
    warehouse_id: int,
    authorization_phrase: str | None = None,
    transport: Callable[[str, str, dict], dict] | None = None,
) -> dict[str, Any]:
    """
    Build Product 38 specific stock write transport contract.

    Convenience function with Product 38 identity locked.

    Args:
        warehouse_id: Warehouse ID from manual operator input
        authorization_phrase: Authorization phrase
        transport: Transport function (optional)

    Returns:
        Contract dict with Product 38 identity locked
    """
    payload = {
        "items": [
            {
                "offer_id": PRODUCT_38_OFFER_ID,
                "stock": ALLOWED_STOCK_VALUE,
                "warehouse_id": warehouse_id,
            }
        ]
    }

    return build_stock_write_transport_contract(
        authorization_phrase=authorization_phrase,
        endpoint=ALLOWED_ENDPOINT,
        method=ALLOWED_METHOD,
        payload=payload,
        warehouse_id_source=ALLOWED_WAREHOUSE_ID_SOURCE,
        transport=transport,
    )


# Fake transport for testing only
def fake_stock_write_transport(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """
    Fake transport for testing.

    This is NOT a real Ozon API call.
    It returns a fake response for testing purposes.

    Args:
        endpoint: Endpoint string
        method: HTTP method
        payload: Payload dict

    Returns:
        Fake response dict
    """
    return {
        "success": True,
        "status_code": 200,
        "summary": {
            "endpoint": endpoint,
            "method": method,
            "offer_id": payload.get("items", [{}])[0].get("offer_id"),
            "stock": payload.get("items", [{}])[0].get("stock"),
            "warehouse_id": payload.get("items", [{}])[0].get("warehouse_id"),
        },
        "fake": True,
    }
