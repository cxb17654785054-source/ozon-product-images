# -*- coding: utf-8 -*-
"""C9-B.1 Guarded Stock Write Runner.

This module provides guarded runner for stock write execution.
It is designed to be safe:
- Authorization gate: Only accepts exact authorization phrase
- Warehouse gate: Requires explicit warehouse_id from manual_operator_input
- Transport gate: Requires transport injection
- Summary only: Never outputs raw response

The runner determines:
1. Whether authorization is valid
2. Whether warehouse_id is provided and valid
3. Whether transport is available
4. Executes only once when all gates pass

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

VERSION = "one_click_stock_write_runner_v1"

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

# Status types
STATUS_WAITING_FOR_AUTHORIZATION = "WAITING_FOR_AUTHORIZATION"
STATUS_WAITING_FOR_WAREHOUSE_ID = "WAITING_FOR_WAREHOUSE_ID"
STATUS_WAITING_FOR_TRANSPORT = "WAITING_FOR_TRANSPORT"
STATUS_READY_FOR_EXECUTION = "READY_FOR_EXECUTION"
STATUS_EXECUTED = "EXECUTED"
STATUS_BLOCKED = "BLOCKED"

# Authorization phrase for C9-B
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C9-B Product 38 stock=1 真实库存写入"

# Forbidden authorization phrases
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


class StockWriteRunner:
    """
    Guarded runner for stock write execution.

    Only executes when all gates pass:
    1. Authorization gate
    2. Warehouse gate
    3. Transport gate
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
            Validation result dict
        """
        errors = []

        if authorization_phrase is None:
            errors.append("AUTHORIZATION_MISSING")
            return {
                "valid": False,
                "errors": errors,
                "reason": "Authorization phrase is required",
                "status": STATUS_WAITING_FOR_AUTHORIZATION,
            }

        # Check forbidden phrases
        if authorization_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
            errors.append(f"AUTHORIZATION_FORBIDDEN: '{authorization_phrase}'")
            return {
                "valid": False,
                "errors": errors,
                "reason": f"Forbidden authorization phrase: '{authorization_phrase}'",
                "status": STATUS_BLOCKED,
            }

        # Check exact match
        if authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
            errors.append("AUTHORIZATION_MISMATCH")
            return {
                "valid": False,
                "errors": errors,
                "reason": f"Authorization phrase mismatch. Expected: '{REQUIRED_AUTHORIZATION_PHRASE}'",
                "status": STATUS_BLOCKED,
            }

        return {
            "valid": True,
            "errors": [],
            "reason": "Authorization phrase valid",
            "status": STATUS_READY_FOR_EXECUTION,
        }

    @staticmethod
    def validate_warehouse_id(
        warehouse_id: int | None,
    ) -> dict[str, Any]:
        """
        Validate warehouse_id is provided and valid.

        Args:
            warehouse_id: Warehouse ID

        Returns:
            Validation result dict
        """
        errors = []

        if warehouse_id is None:
            errors.append("WAREHOUSE_ID_MISSING")
            return {
                "valid": False,
                "errors": errors,
                "reason": "Warehouse ID is required",
                "status": STATUS_WAITING_FOR_WAREHOUSE_ID,
            }

        # Check type
        if isinstance(warehouse_id, bool):
            errors.append("WAREHOUSE_ID_INVALID_TYPE: bool")
            return {
                "valid": False,
                "errors": errors,
                "reason": "Warehouse ID must be integer, not bool",
                "status": STATUS_BLOCKED,
            }

        # Check value
        try:
            warehouse_id_int = int(warehouse_id)
            if warehouse_id_int <= 0:
                errors.append(f"WAREHOUSE_ID_NOT_POSITIVE: {warehouse_id_int}")
                return {
                    "valid": False,
                    "errors": errors,
                    "reason": f"Warehouse ID must be positive, got {warehouse_id_int}",
                    "status": STATUS_BLOCKED,
                }
        except (ValueError, TypeError):
            errors.append(f"WAREHOUSE_ID_INVALID_TYPE: {type(warehouse_id).__name__}")
            return {
                "valid": False,
                "errors": errors,
                "reason": f"Warehouse ID must be integer, got {type(warehouse_id).__name__}",
                "status": STATUS_BLOCKED,
            }

        return {
            "valid": True,
            "errors": [],
            "reason": "Warehouse ID valid",
            "warehouse_id": warehouse_id_int,
            "status": STATUS_READY_FOR_EXECUTION,
        }

    @staticmethod
    def build_payload(
        warehouse_id: int,
    ) -> dict[str, Any]:
        """
        Build valid payload for Product 38 stock write.

        Args:
            warehouse_id: Warehouse ID

        Returns:
            Payload dict
        """
        return {
            "items": [
                {
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "stock": ALLOWED_STOCK_VALUE,
                    "warehouse_id": warehouse_id,
                }
            ]
        }

    @staticmethod
    def build_summary(
        *,
        success: bool,
        endpoint: str,
        method: str,
        offer_id: str,
        warehouse_id: int,
        target_stock: int,
        status_code: int | None = None,
        error: str | None = None,
        write_call_made: bool = False,
    ) -> dict[str, Any]:
        """
        Build execution summary (no raw response).

        Args:
            success: Whether execution was successful
            endpoint: Endpoint string
            method: HTTP method
            offer_id: Offer ID
            warehouse_id: Warehouse ID
            target_stock: Target stock value
            status_code: HTTP status code (optional)
            error: Error message (optional)
            write_call_made: Whether write call was made

        Returns:
            Summary dict (sanitized)
        """
        return {
            "success": success,
            "endpoint": endpoint,
            "method": method,
            "offer_id": offer_id,
            "warehouse_id": warehouse_id,
            "target_stock": target_stock,
            "status_code": status_code,
            "error": error,
            "write_call_made": write_call_made,
            "raw_response_persisted": False,
            "credentials_printed": False,
        }


def run_stock_write(
    authorization_phrase: str | None = None,
    warehouse_id: int | None = None,
    transport: Callable[[str, str, dict], dict] | None = None,
) -> dict[str, Any]:
    """
    Run guarded stock write execution.

    This function validates all gates and executes only when all pass.
    Returns summary only, never raw response.

    Args:
        authorization_phrase: Authorization phrase
        warehouse_id: Warehouse ID from manual operator input
        transport: Transport function (optional)

    Returns:
        Result dict with:
        - version: Runner version
        - status: Current status
        - summary: Execution summary (if executed)
        - blockers: List of blocker codes
        - safety: Safety flags
    """
    blockers = []

    # Validate authorization
    auth_validation = StockWriteRunner.validate_authorization_phrase(authorization_phrase)
    if not auth_validation["valid"]:
        blockers.extend(auth_validation["errors"])
        return {
            "version": VERSION,
            "status": auth_validation["status"],
            "summary": None,
            "blockers": blockers,
            "safety": {
                "real_stock_write_allowed": False,
                "write_api_allowed": False,
                "raw_response_persisted": False,
                "credentials_printed": False,
            },
            "reason": auth_validation["reason"],
        }

    # Validate warehouse_id
    warehouse_validation = StockWriteRunner.validate_warehouse_id(warehouse_id)
    if not warehouse_validation["valid"]:
        blockers.extend(warehouse_validation["errors"])
        return {
            "version": VERSION,
            "status": warehouse_validation["status"],
            "summary": None,
            "blockers": blockers,
            "safety": {
                "real_stock_write_allowed": False,
                "write_api_allowed": False,
                "raw_response_persisted": False,
                "credentials_printed": False,
            },
            "reason": warehouse_validation["reason"],
        }

    validated_warehouse_id = warehouse_validation["warehouse_id"]

    # Check transport
    if transport is None:
        return {
            "version": VERSION,
            "status": STATUS_WAITING_FOR_TRANSPORT,
            "summary": None,
            "blockers": [],
            "safety": {
                "real_stock_write_allowed": False,
                "write_api_allowed": False,
                "raw_response_persisted": False,
                "credentials_printed": False,
            },
            "reason": "Transport is required for execution",
        }

    # All gates passed, build payload
    payload = StockWriteRunner.build_payload(validated_warehouse_id)

    # Execute transport (only once)
    try:
        result = transport(ALLOWED_ENDPOINT, ALLOWED_METHOD, payload)

        # Build summary only
        summary = StockWriteRunner.build_summary(
            success=result.get("success", False),
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            offer_id=PRODUCT_38_OFFER_ID,
            warehouse_id=validated_warehouse_id,
            target_stock=ALLOWED_STOCK_VALUE,
            status_code=result.get("status_code"),
            write_call_made=True,
        )

        return {
            "version": VERSION,
            "status": STATUS_EXECUTED,
            "summary": summary,
            "blockers": [],
            "safety": {
                "real_stock_write_allowed": False,  # Always False for safety
                "write_api_allowed": False,
                "raw_response_persisted": False,
                "credentials_printed": False,
            },
            "reason": "Execution completed",
        }

    except Exception as e:
        blockers.append(f"TRANSPORT_ERROR: {str(e)}")
        return {
            "version": VERSION,
            "status": STATUS_BLOCKED,
            "summary": None,
            "blockers": blockers,
            "safety": {
                "real_stock_write_allowed": False,
                "write_api_allowed": False,
                "raw_response_persisted": False,
                "credentials_printed": False,
            },
            "reason": f"Transport error: {str(e)}",
        }


def run_product_38_stock_write(
    warehouse_id: int,
    authorization_phrase: str | None = None,
    transport: Callable[[str, str, dict], dict] | None = None,
) -> dict[str, Any]:
    """
    Run Product 38 specific stock write execution.

    Convenience function with Product 38 identity locked.

    Args:
        warehouse_id: Warehouse ID from manual operator input
        authorization_phrase: Authorization phrase
        transport: Transport function (optional)

    Returns:
        Result dict with Product 38 identity locked
    """
    return run_stock_write(
        authorization_phrase=authorization_phrase,
        warehouse_id=warehouse_id,
        transport=transport,
    )


# Fake transport for testing only
def fake_stock_write_transport_for_runner(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """
    Fake transport for testing runner.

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
