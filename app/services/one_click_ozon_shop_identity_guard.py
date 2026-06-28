# -*- coding: utf-8 -*-
"""C9-F Guard Stock Write by Ozon Shop Identity.

This module provides a guard that blocks stock write if API credentials
don't match the expected UI shop.

It is designed to be safe:
- Only uses read-only endpoints
- Never writes to any endpoint
- Never persists raw response
- Never prints credentials
- Blocks all write operations if shop identity mismatch

The guard determines:
1. Which seller/company the current API credentials belong to
2. What warehouse_ids are visible under current API credentials
3. Whether Product 38 is visible under current API credentials
4. Whether Product 38 identity matches expected values

This module NEVER:
- Reads credentials directly (uses OzonAPIClient)
- Prints credentials
- Persists raw response
- Calls write endpoints
- Allows stock write if shop mismatch
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.services.ozon_api import OzonAPIClient

VERSION = "one_click_ozon_shop_identity_guard_v1"

# Product 38 locked identity (expected values)
EXPECTED_PRODUCT_38_OFFER_ID = "PLATFORM-38"
EXPECTED_PRODUCT_38_OZON_PRODUCT_ID = 5178756010
EXPECTED_PRODUCT_38_SKU = 4805980873

# Forbidden write endpoints (must never be called)
FORBIDDEN_WRITE_ENDPOINTS = {
    "/v2/products/stocks",
    "/v1/product/import/prices",
    "/v1/product/import/stocks",
    "/v3/product/import",
    "/v1/product/import/pictures",
    "/v2/product/import/pictures",
}

# Allowed read-only endpoints
ALLOWED_READ_ENDPOINTS = {
    "/v1/seller/info",
    "/v4/product/info/stocks",
    "/v3/product/list",
    "/v3/product/info",
    "/v3/product/info/list",
}

# Identity consistency status
STATUS_MATCHED = "MATCHED"
STATUS_MISMATCHED = "MISMATCHED"
STATUS_UNKNOWN = "UNKNOWN"
STATUS_BLOCKED = "BLOCKED"

# Final decision
DECISION_API_SHOP_MATCHED_READ_ONLY_CONFIRMED = "API_SHOP_MATCHED_READ_ONLY_CONFIRMED"
DECISION_API_SHOP_MISMATCH = "API_SHOP_MISMATCH"
DECISION_BLOCKED_NO_WAREHOUSES = "BLOCKED_NO_WAREHOUSES"
DECISION_BLOCKED_PRODUCT_38_NOT_VISIBLE = "BLOCKED_PRODUCT_38_NOT_VISIBLE"
DECISION_BLOCKED_PRODUCT_38_IDENTITY_MISMATCH = "BLOCKED_PRODUCT_38_IDENTITY_MISMATCH"
DECISION_BLOCKED_UNKNOWN = "BLOCKED_UNKNOWN"


class OzonShopIdentityGuard:
    """
    Guard that blocks stock write if API credentials don't match expected shop.

    Only calls read-only endpoints:
    - v1/seller/info: Get seller/company identity
    - v3/product/list: Check if Product 38 is visible
    - v3/product/info/list: Verify Product 38 identity
    - v4/product/info/stocks: Get warehouse list
    """

    @staticmethod
    def mask_client_id(client_id: str) -> str:
        """
        Mask client_id, only show last 4 digits.

        Args:
            client_id: Full client_id string

        Returns:
            Masked client_id (e.g., "****1234")
        """
        if len(client_id) <= 4:
            return "****"
        return "****" + client_id[-4:]

    @staticmethod
    def build_safety_flags() -> dict[str, Any]:
        """
        Build safety flags dict (all read-only).

        Returns:
            Safety flags dict
        """
        return {
            "read_only_effect": True,
            "write_effect": False,
            "raw_response_persisted": False,
            "credentials_printed": False,
            "batch_operation": False,
            "price_change": False,
            "publish": False,
            "image_import": False,
            "stock_write": False,
        }


async def probe_seller_identity_async() -> dict[str, Any]:
    """
    Probe seller identity via v1/seller/info (read-only).

    Returns sanitized summary only, no raw response.

    Returns:
        Summary dict with seller/company identity
    """
    client = OzonAPIClient()

    if not client.is_configured():
        return {
            "probe_status": "FAILED",
            "error": "Ozon API not configured",
            "api_client_id_masked": None,
            "api_company_id": None,
            "api_seller_name": None,
        }

    try:
        response = await client.get_seller_info()
        result = response.get("result", {})
        company = result.get("company", {})

        return {
            "probe_status": "SUCCESS",
            "api_client_id_masked": OzonShopIdentityGuard.mask_client_id(client.client_id),
            "api_company_id": company.get("id", "N/A"),
            "api_seller_name": company.get("name", "N/A"),
        }

    except Exception as e:
        return {
            "probe_status": "FAILED",
            "error": str(e),
            "api_client_id_masked": OzonShopIdentityGuard.mask_client_id(client.client_id),
            "api_company_id": None,
            "api_seller_name": None,
        }


async def probe_warehouse_list_async() -> dict[str, Any]:
    """
    Probe warehouse list via v4/product/info/stocks (read-only).

    Returns sanitized summary only, no raw response.

    Returns:
        Summary dict with warehouse list
    """
    client = OzonAPIClient()

    if not client.is_configured():
        return {
            "probe_status": "FAILED",
            "error": "Ozon API not configured",
            "warehouse_list_count": 0,
            "warehouses_summary": [],
        }

    try:
        # Query with limit=100 to get stocks across all warehouses
        response = await client.get_warehouse_stocks(warehouse_id=0, limit=100)

        result = response.get("result", {})
        items = result.get("items", [])

        # Deduplicate warehouses
        warehouses_dict = {}
        for item in items:
            wh_id = item.get("warehouse_id")
            if wh_id and wh_id not in warehouses_dict:
                warehouses_dict[wh_id] = {
                    "warehouse_id": wh_id,
                    "name": item.get("warehouse_name", "N/A"),
                    "type": "UNKNOWN",
                    "status": "UNKNOWN",
                }

        warehouses = list(warehouses_dict.values())

        return {
            "probe_status": "SUCCESS",
            "warehouse_list_count": len(warehouses),
            "warehouses_summary": warehouses,
        }

    except Exception as e:
        return {
            "probe_status": "FAILED",
            "error": str(e),
            "warehouse_list_count": 0,
            "warehouses_summary": [],
        }


async def probe_product_38_visibility_async() -> dict[str, Any]:
    """
    Probe Product 38 visibility via v3/product/list (read-only).

    Returns sanitized summary only, no raw response.

    Returns:
        Summary dict with Product 38 visibility status
    """
    client = OzonAPIClient()

    if not client.is_configured():
        return {
            "probe_status": "FAILED",
            "error": "Ozon API not configured",
            "product_38_visible_by_api": False,
        }

    try:
        # Query product list with Product 38's offer_id
        response = await client.get_products(
            limit=100,
            offer_ids=[EXPECTED_PRODUCT_38_OFFER_ID],
        )

        result = response.get("result", {})
        items = result.get("items", [])

        # Check if Product 38 is found
        product_38_found = False
        product_38_data = None

        for item in items:
            if item.get("offer_id") == EXPECTED_PRODUCT_38_OFFER_ID:
                product_38_found = True
                product_38_data = item
                break

        if not product_38_found:
            return {
                "probe_status": "SUCCESS",
                "product_38_visible_by_api": False,
                "product_38_offer_id_matched": False,
                "product_38_ozon_product_id_matched": False,
            }

        # Check identity match
        offer_id_matched = product_38_data.get("offer_id") == EXPECTED_PRODUCT_38_OFFER_ID
        ozon_product_id = product_38_data.get("product_id")
        ozon_product_id_matched = ozon_product_id == EXPECTED_PRODUCT_38_OZON_PRODUCT_ID

        return {
            "probe_status": "SUCCESS",
            "product_38_visible_by_api": True,
            "product_38_offer_id_matched": offer_id_matched,
            "product_38_ozon_product_id_matched": ozon_product_id_matched,
            "product_38_ozon_product_id_actual": ozon_product_id,
        }

    except Exception as e:
        return {
            "probe_status": "FAILED",
            "error": str(e),
            "product_38_visible_by_api": False,
        }


async def run_shop_identity_guard_async(
    expected_ui_shop_name: str = "LY",
    expected_ui_seller_id: str = "4269285",
) -> dict[str, Any]:
    """
    Run full shop identity guard (async).

    Probes:
    1. Seller identity
    2. Warehouse list
    3. Product 38 visibility

    Blocks all write operations if mismatch detected.

    Args:
        expected_ui_shop_name: Expected UI shop name (e.g., "LY")
        expected_ui_seller_id: Expected UI seller ID (e.g., "4269285")

    Returns:
        Guard summary dict
    """
    # Probe seller identity
    seller_probe = await probe_seller_identity_async()

    # Probe warehouse list
    warehouse_probe = await probe_warehouse_list_async()

    # Probe Product 38 visibility
    product_38_probe = await probe_product_38_visibility_async()

    # Determine identity consistency
    identity_consistency_status = STATUS_UNKNOWN
    write_allowed = False
    final_decision = DECISION_BLOCKED_UNKNOWN
    blockers = []

    # Check seller identity
    if seller_probe.get("probe_status") == "SUCCESS":
        api_client_id_masked = seller_probe.get("api_client_id_masked", "")
        api_company_id = seller_probe.get("api_company_id", "N/A")

        # If we got company_id, compare with expected seller_id
        # Note: seller_id and company_id might be different representations
        if api_company_id != "N/A":
            # Check if api_company_id matches expected_ui_seller_id
            # Or if masked client_id matches expected pattern
            if str(api_company_id) == expected_ui_seller_id:
                identity_consistency_status = STATUS_MATCHED
            else:
                identity_consistency_status = STATUS_MISMATCHED
                blockers.append(f"API_SHOP_MISMATCH: api_company_id={api_company_id} != expected_seller_id={expected_ui_seller_id}")

    # Check warehouse availability
    if warehouse_probe.get("probe_status") == "SUCCESS":
        if warehouse_probe.get("warehouse_list_count", 0) == 0:
            blockers.append("NO_WAREHOUSES_VISIBLE: API credentials have no visible warehouses")
            final_decision = DECISION_BLOCKED_NO_WAREHOUSES
        else:
            # Warehouses available, continue checking
            pass
    else:
        blockers.append("WAREHOUSE_PROBE_FAILED: Cannot verify warehouse availability")

    # Check Product 38 visibility
    if product_38_probe.get("probe_status") == "SUCCESS":
        if not product_38_probe.get("product_38_visible_by_api", False):
            blockers.append("PRODUCT_38_NOT_VISIBLE: Product 38 not found in API product list")
            final_decision = DECISION_BLOCKED_PRODUCT_38_NOT_VISIBLE
        else:
            # Product 38 visible, check identity match
            if not product_38_probe.get("product_38_ozon_product_id_matched", False):
                blockers.append(f"PRODUCT_38_IDENTITY_MISMATCH: expected_product_id={EXPECTED_PRODUCT_38_OZON_PRODUCT_ID} != actual={product_38_probe.get('product_38_ozon_product_id_actual')}")
                final_decision = DECISION_BLOCKED_PRODUCT_38_IDENTITY_MISMATCH
    else:
        blockers.append("PRODUCT_38_PROBE_FAILED: Cannot verify Product 38 visibility")

    # Determine final decision
    if len(blockers) == 0:
        if identity_consistency_status == STATUS_MATCHED:
            final_decision = DECISION_API_SHOP_MATCHED_READ_ONLY_CONFIRMED
            # Still don't allow write by default - need explicit authorization
            write_allowed = False
        elif identity_consistency_status == STATUS_MISMATCHED:
            final_decision = DECISION_API_SHOP_MISMATCH
            write_allowed = False
        else:
            final_decision = STATUS_UNKNOWN
            write_allowed = False
    else:
        # Has blockers, write not allowed
        write_allowed = False

    # Build recommended next step
    next_step = "UNKNOWN"
    if final_decision == DECISION_API_SHOP_MISMATCH:
        next_step = "Switch API credentials to shop LY (seller_id 4269285) in Ozon Seller settings"
    elif final_decision == DECISION_BLOCKED_NO_WAREHOUSES:
        next_step = "Configure warehouse in Ozon Seller for current API credentials"
    elif final_decision == DECISION_BLOCKED_PRODUCT_38_NOT_VISIBLE:
        next_step = "Verify Product 38 exists under current API credentials shop"
    elif final_decision == DECISION_BLOCKED_PRODUCT_38_IDENTITY_MISMATCH:
        next_step = "Product 38 identity mismatch, investigate actual product_id"
    elif final_decision == DECISION_API_SHOP_MATCHED_READ_ONLY_CONFIRMED:
        next_step = "API credentials matched, proceed with authorized stock write (requires C9-C)"

    # Build summary
    return {
        "version": VERSION,
        "mode": "read_only",
        "read_only_effect": True,
        "write_effect": False,
        "expected_ui_shop_name": expected_ui_shop_name,
        "expected_ui_seller_id": expected_ui_seller_id,
        "api_client_id_masked": seller_probe.get("api_client_id_masked"),
        "api_company_id": seller_probe.get("api_company_id"),
        "api_seller_name": seller_probe.get("api_seller_name"),
        "warehouse_list_count": warehouse_probe.get("warehouse_list_count", 0),
        "warehouses_summary": warehouse_probe.get("warehouses_summary", []),
        "product_38_visible_by_api": product_38_probe.get("product_38_visible_by_api", False),
        "product_38_offer_id_matched": product_38_probe.get("product_38_offer_id_matched", False),
        "product_38_ozon_product_id_matched": product_38_probe.get("product_38_ozon_product_id_matched", False),
        "identity_consistency_status": identity_consistency_status,
        "write_allowed": write_allowed,
        "final_decision": final_decision,
        "blockers": blockers,
        "next_step": next_step,
        "raw_response_persisted": False,
        "credentials_printed": False,
        "seller_probe": seller_probe,
        "warehouse_probe": warehouse_probe,
        "product_38_probe": product_38_probe,
    }


def run_shop_identity_guard(
    expected_ui_shop_name: str = "LY",
    expected_ui_seller_id: str = "4269285",
) -> dict[str, Any]:
    """
    Run full shop identity guard (sync wrapper).

    Args:
        expected_ui_shop_name: Expected UI shop name
        expected_ui_seller_id: Expected UI seller ID

    Returns:
        Guard summary dict
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(
                    asyncio.run,
                    run_shop_identity_guard_async(expected_ui_shop_name, expected_ui_seller_id)
                )
                return future.result()
        else:
            return loop.run_until_complete(
                run_shop_identity_guard_async(expected_ui_shop_name, expected_ui_seller_id)
            )
    except RuntimeError:
        return asyncio.run(
            run_shop_identity_guard_async(expected_ui_shop_name, expected_ui_seller_id)
        )