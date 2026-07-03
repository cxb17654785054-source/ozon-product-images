# -*- coding: utf-8 -*-
"""C9-B.2 Real Ozon Stock Write Transport (Guarded).

This module provides real Ozon API transport for stock write execution.
It adapts the guarded transport payload format (items) to Ozon API format (stocks).

Safety:
- Adapts payload format only (items → stocks)
- Does NOT read credentials (uses OzonAPIClient which reads from settings)
- Does NOT print credentials
- Does NOT persist raw response
- Returns summary only

The transport is designed to be used with authorization phrase validation.
It should only be passed to run_stock_write() when authorization is confirmed.

Payload adapter:
- Input: {"items": [{"offer_id", "stock", "warehouse_id"}]}
- Output: {"stocks": [{"offer_id", "product_id", "stock", "warehouse_id"}]}

Note: product_id is required by Ozon API but not in guarded transport payload.
      We use Product 38's locked product_id for this.
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.services.ozon_api import OzonAPIClient

# Product 38 locked identity (safety anchor)
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_OFFER_ID = "PLATFORM-38"

VERSION = "one_click_stock_write_real_transport_v1"
TRANSPORT_STATUS_LOCKED = "LOCKED"
EXECUTION_STATUS_BLOCKED = "BLOCKED"
FINAL_DECISION_BLOCKED = "BLOCKED"


def adapt_items_to_stocks(
    payload: dict[str, Any],
    product_id: int = PRODUCT_38_OZON_PRODUCT_ID,
) -> dict[str, Any]:
    """
    Adapt guarded transport payload format to Ozon API format.

    Converts:
    - {"items": [{"offer_id", "stock", "warehouse_id"}]}
    - To: {"stocks": [{"offer_id", "product_id", "stock", "warehouse_id"}]}

    Args:
        payload: Guarded transport payload (items format)
        product_id: Ozon product_id (defaults to Product 38)

    Returns:
        Ozon API payload (stocks format)

    Raises:
        ValueError: If payload is invalid
    """
    items = payload.get("items")
    if not isinstance(items, list):
        raise ValueError("Payload must have 'items' list")

    if len(items) == 0:
        raise ValueError("Items list must not be empty")

    if len(items) > 1:
        raise ValueError("Only single item is supported")

    item = items[0]

    # Extract fields
    offer_id = item.get("offer_id")
    item_product_id = item.get("product_id", product_id)
    stock = item.get("stock")
    warehouse_id = item.get("warehouse_id")

    if offer_id is None:
        raise ValueError("Item must have 'offer_id'")
    if stock is None:
        raise ValueError("Item must have 'stock'")
    if warehouse_id is None:
        raise ValueError("Item must have 'warehouse_id'")

    # Build Ozon format
    stocks_payload = {
        "stocks": [
            {
                "offer_id": offer_id,
                "product_id": int(item_product_id),
                "stock": int(stock),
                "warehouse_id": int(warehouse_id),
            }
        ]
    }

    return stocks_payload


async def real_ozon_stock_write_transport_async(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Real Ozon API stock write transport (async).

    This function:
    1. Adapts payload format (items → stocks)
    2. Calls OzonAPIClient.update_stocks_v2()
    3. Returns summary only (no raw response)

    SAFETY: This function does NOT:
    - Read credentials directly (uses OzonAPIClient)
    - Print credentials
    - Persist raw response
    - Perform batch operations

    Args:
        endpoint: Endpoint string (must be /v2/products/stocks)
        method: HTTP method (must be POST)
        payload: Guarded transport payload (items format)

    Returns:
        Summary dict with:
        - success: True/False
        - status_code: HTTP status code
        - summary: Sanitized summary
        - error: Error message (if failed)

    Raises:
        ValueError: If endpoint/method/payload is invalid
    """
    # Validate endpoint
    if endpoint != "/v2/products/stocks":
        raise ValueError(f"Endpoint must be '/v2/products/stocks', got '{endpoint}'")

    # Validate method
    if method.upper() != "POST":
        raise ValueError(f"Method must be 'POST', got '{method}'")

    # Adapt payload
    stocks_payload = adapt_items_to_stocks(payload)
    stock_item = stocks_payload["stocks"][0]

    if not real_execution_allowed:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_LOCKED,
            "execution_status": EXECUTION_STATUS_BLOCKED,
            "final_decision": FINAL_DECISION_BLOCKED,
            "stock_applied": False,
            "success": False,
            "status_code": None,
            "summary": {
                "endpoint": endpoint,
                "method": method,
                "offer_id": stock_item["offer_id"],
                "product_id": stock_item["product_id"],
                "stock": stock_item["stock"],
                "warehouse_id": stock_item["warehouse_id"],
            },
            "error": "Real execution not allowed (development-stage lock)",
            "blocked": True,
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

    if not client.is_configured():
        return {
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Ozon API not configured (missing client_id or api_key)",
            "ozon_api_called": False,
        }

    try:
        # Call real Ozon API
        stocks_list = stocks_payload["stocks"]
        response = await client.update_stocks_v2(stocks_list)

        # Build summary only (no raw response)
        return {
            "success": True,
            "status_code": 200,
            "summary": {
                "endpoint": endpoint,
                "method": method,
                "offer_id": stocks_list[0]["offer_id"],
                "product_id": stocks_list[0]["product_id"],
                "stock": stocks_list[0]["stock"],
                "warehouse_id": stocks_list[0]["warehouse_id"],
            },
            "error": None,
            "ozon_api_called": True,
        }

    except Exception as e:
        return {
            "success": False,
            "status_code": None,
            "summary": None,
            "error": str(e),
            "ozon_api_called": True,
        }


def real_ozon_stock_write_transport(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Real Ozon API stock write transport (sync wrapper).

    This function wraps the async transport for use in sync contexts.

    SAFETY: This function does NOT:
    - Read credentials directly (uses OzonAPIClient)
    - Print credentials
    - Persist raw response
    - Perform batch operations

    Args:
        endpoint: Endpoint string (must be /v2/products/stocks)
        method: HTTP method (must be POST)
        payload: Guarded transport payload (items format)

    Returns:
        Summary dict with:
        - success: True/False
        - status_code: HTTP status code
        - summary: Sanitized summary
        - error: Error message (if failed)
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # If loop is already running, use run_until_complete workaround
            # This should not happen in typical usage
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(
                    asyncio.run,
                    real_ozon_stock_write_transport_async(
                        endpoint, method, payload, real_execution_allowed
                    )
                )
                return future.result()
        else:
            return loop.run_until_complete(
                real_ozon_stock_write_transport_async(
                    endpoint, method, payload, real_execution_allowed
                )
            )
    except RuntimeError:
        # No event loop, create new one
        return asyncio.run(
            real_ozon_stock_write_transport_async(
                endpoint, method, payload, real_execution_allowed
            )
        )


def real_ozon_stock_write_transport_safe(
    endpoint: str,
    method: str,
    payload: dict[str, Any],
    authorization_phrase: str | None = None,
) -> dict[str, Any]:
    """
    Safe real Ozon API stock write transport with authorization check.

    This function adds an authorization gate before calling real transport.

    SAFETY: This function does NOT call real API unless:
    - Authorization phrase matches exactly
    - Endpoint is /v2/products/stocks
    - Method is POST
    - Payload is valid

    Args:
        endpoint: Endpoint string (must be /v2/products/stocks)
        method: HTTP method (must be POST)
        payload: Guarded transport payload (items format)
        authorization_phrase: Authorization phrase (must match exactly)

    Returns:
        Summary dict or blocked dict
    """
    REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C9-B Product 38 stock=1 真实库存写入"

    # Check authorization
    if authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
        return {
            "success": False,
            "status_code": None,
            "summary": None,
            "error": "Authorization phrase mismatch or missing",
            "blocked": True,
            "reason": f"Expected: '{REQUIRED_AUTHORIZATION_PHRASE}'",
        }

    # Call real transport
    return real_ozon_stock_write_transport(
        endpoint,
        method,
        payload,
        real_execution_allowed=True,
    )
