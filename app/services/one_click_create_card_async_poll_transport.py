# -*- coding: utf-8 -*-
"""C10.5: CREATE_CARD Async Task Poll Transport.

This module polls the status of an async CREATE_CARD task and extracts
the resulting ozon_product_id / sku / offer_id.

Safety:
- Default LOCKED: Does NOT call real Ozon API unless all gates are satisfied
- Read-only: Only queries task status, no mutations
- Does NOT read credentials directly (uses OzonAPIClient)
- Returns summary only

Ozon async task pattern:
1. /v3/product/import returns task_id
2. Poll /v1/product/import/info?task_id=...
3. Response contains status, product_id, validation_errors

Task statuses:
- pending / processing: Task still running
- imported: Product created successfully
- failed: Task failed
- skipped: Product not created (validation error)
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.services.ozon_api import OzonAPIClient

VERSION = "one_click_create_card_async_poll_transport_v1"

# Transport status codes
TRANSPORT_STATUS_LOCKED = "LOCKED"
TRANSPORT_STATUS_NOT_CONFIGURED = "NOT_CONFIGURED"
TRANSPORT_STATUS_SUCCESS = "SUCCESS"
TRANSPORT_STATUS_PENDING = "PENDING"
TRANSPORT_STATUS_FAILED = "FAILED"
TRANSPORT_STATUS_SKIPPED = "SKIPPED"
TRANSPORT_STATUS_TRANSPORT_ERROR = "TRANSPORT_ERROR"

# Poll result statuses
POLL_STATUS_IMPORTED = "imported"
POLL_STATUS_PENDING = "pending"
POLL_STATUS_FAILED = "failed"
POLL_STATUS_SKIPPED = "skipped"


async def real_ozon_create_card_async_poll_transport_async(
    task_id: int,
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Poll CREATE_CARD async task status (async).

    This function:
    1. Checks real_execution_allowed flag
    2. Calls OzonAPIClient.get_product_import_status() only if allowed
    3. Extracts product_id, sku, offer_id, validation_errors
    4. Returns summary only

    SAFETY: This function does NOT:
    - Read credentials directly (uses OzonAPIClient)
    - Print credentials
    - Persist raw response
    - Perform any mutations

    Args:
        task_id: Ozon task_id from CREATE_CARD response
        real_execution_allowed: Must be True for real API call (defaults to False)

    Returns:
        Summary dict with:
        - version: Transport version
        - transport_status: LOCKED / SUCCESS / PENDING / FAILED / SKIPPED / TRANSPORT_ERROR
        - poll_status: imported / pending / failed / skipped
        - success: True if product created
        - ozon_product_id: Product ID if created
        - sku: SKU if available
        - offer_id: Offer ID
        - validation_errors: List of validation errors (if any)
        - error: Error message (if failed)
        - ozon_api_called: True if real API was called
        - safety: Safety flags
    """
    # Check real_execution_allowed (development-stage lock)
    if not real_execution_allowed:
        return {
            "version": VERSION,
            "transport_status": TRANSPORT_STATUS_LOCKED,
            "poll_status": None,
            "success": False,
            "task_id": task_id,
            "ozon_product_id": None,
            "sku": None,
            "offer_id": None,
            "validation_errors": [],
            "error": "Real execution not allowed (development-stage lock)",
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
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
            "poll_status": None,
            "success": False,
            "task_id": task_id,
            "ozon_product_id": None,
            "sku": None,
            "offer_id": None,
            "validation_errors": [],
            "error": "Ozon API not configured (missing client_id or api_key)",
            "ozon_api_called": False,
            "safety": {
                "no_ozon_api_call": True,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
                "api_not_configured": True,
            },
        }

    # Real API call
    try:
        response = await client.get_product_import_status(task_id)

        # Check for top-level error
        if response.get("error"):
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_TRANSPORT_ERROR,
                "poll_status": None,
                "success": False,
                "task_id": task_id,
                "ozon_product_id": None,
                "sku": None,
                "offer_id": None,
                "validation_errors": [],
                "error": response.get("error"),
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                },
            }

        # Extract result
        result = response.get("result", {})
        items = result.get("items", [])

        if not items:
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_TRANSPORT_ERROR,
                "poll_status": None,
                "success": False,
                "task_id": task_id,
                "ozon_product_id": None,
                "sku": None,
                "offer_id": None,
                "validation_errors": [],
                "error": "No items in task result",
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                },
            }

        # Get first item
        item = items[0]
        status = item.get("status", "").lower()
        product_id = item.get("product_id")
        sku = item.get("sku")
        offer_id = item.get("offer_id")
        errors = item.get("errors", [])

        # Build validation_errors list
        validation_errors = []
        for err in errors:
            if isinstance(err, dict):
                validation_errors.append({
                    "code": err.get("code"),
                    "field": err.get("field"),
                    "attribute_id": err.get("attribute_id"),
                    "message": err.get("message"),
                })
            else:
                validation_errors.append({"code": str(err)})

        # Handle different statuses
        if status == POLL_STATUS_IMPORTED:
            # Product created successfully (may have validation errors)
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_SUCCESS,
                "poll_status": POLL_STATUS_IMPORTED,
                "success": True,
                "task_id": task_id,
                "ozon_product_id": product_id,
                "sku": sku,
                "offer_id": offer_id,
                "validation_errors": validation_errors,
                "error": None,
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                },
            }
        elif status == POLL_STATUS_PENDING or status == "processing":
            # Task still running
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_PENDING,
                "poll_status": POLL_STATUS_PENDING,
                "success": False,
                "task_id": task_id,
                "ozon_product_id": None,
                "sku": None,
                "offer_id": offer_id,
                "validation_errors": [],
                "error": "Task still pending",
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                },
            }
        elif status == POLL_STATUS_FAILED:
            # Task failed
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_FAILED,
                "poll_status": POLL_STATUS_FAILED,
                "success": False,
                "task_id": task_id,
                "ozon_product_id": None,
                "sku": None,
                "offer_id": offer_id,
                "validation_errors": validation_errors,
                "error": "Task failed",
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                },
            }
        elif status == POLL_STATUS_SKIPPED:
            # Product not created (validation error before import)
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_SKIPPED,
                "poll_status": POLL_STATUS_SKIPPED,
                "success": False,
                "task_id": task_id,
                "ozon_product_id": None,
                "sku": None,
                "offer_id": offer_id,
                "validation_errors": validation_errors,
                "error": "Product creation skipped due to validation errors",
                "ozon_api_called": True,
                "safety": {
                    "no_ozon_api_call": False,
                    "no_raw_response_persist": True,
                    "no_credentials_print": True,
                },
            }
        else:
            # Unknown status
            return {
                "version": VERSION,
                "transport_status": TRANSPORT_STATUS_TRANSPORT_ERROR,
                "poll_status": status,
                "success": False,
                "task_id": task_id,
                "ozon_product_id": None,
                "sku": None,
                "offer_id": offer_id,
                "validation_errors": validation_errors,
                "error": f"Unknown task status: {status}",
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
            "poll_status": None,
            "success": False,
            "task_id": task_id,
            "ozon_product_id": None,
            "sku": None,
            "offer_id": None,
            "validation_errors": [],
            "error": str(e),
            "ozon_api_called": True,
            "safety": {
                "no_ozon_api_call": False,
                "no_raw_response_persist": True,
                "no_credentials_print": True,
            },
        }


def real_ozon_create_card_async_poll_transport(
    task_id: int,
    real_execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Poll CREATE_CARD async task status (sync wrapper).

    SAFETY: This function does NOT call real API unless real_execution_allowed=True.

    Args:
        task_id: Ozon task_id from CREATE_CARD response
        real_execution_allowed: Must be True for real API call

    Returns:
        Summary dict with task status and extracted identity
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(
                    asyncio.run,
                    real_ozon_create_card_async_poll_transport_async(
                        task_id, real_execution_allowed
                    )
                )
                return future.result()
        else:
            return loop.run_until_complete(
                real_ozon_create_card_async_poll_transport_async(
                    task_id, real_execution_allowed
                )
            )
    except RuntimeError:
        return asyncio.run(
            real_ozon_create_card_async_poll_transport_async(
                task_id, real_execution_allowed
            )
        )
