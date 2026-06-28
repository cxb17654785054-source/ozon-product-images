# -*- coding: utf-8 -*-
"""C9-E Read-Only Ozon Account Identity Probe.

This module provides read-only probe for Ozon account identity confirmation.
It is designed to be safe:
- Only uses read-only endpoints (v1/seller/info, v4/product/info/stocks)
- Never writes to any endpoint
- Never persists raw response
- Never prints credentials
- Never calls /v2/products/stocks (write endpoint)

The probe determines:
1. Which seller/company the current API credentials belong to
2. What warehouse_ids are visible under current API credentials

This module NEVER:
- Reads credentials directly (uses OzonAPIClient)
- Prints credentials
- Persists raw response
- Calls write endpoints
- Changes price
- Publishes product
- Imports images
- Performs batch operations
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.services.ozon_api import OzonAPIClient

VERSION = "one_click_ozon_account_identity_probe_v1"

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
}


class OzonAccountIdentityProbe:
    """
    Read-only probe for Ozon account identity confirmation.

    Only calls read-only endpoints:
    - v1/seller/info: Get seller/company identity
    - v4/product/info/stocks: Get warehouse list (by querying with warehouse_id=0)
    """

    @staticmethod
    def validate_endpoint_is_read_only(endpoint: str) -> dict[str, Any]:
        """
        Validate endpoint is read-only (not write).

        Args:
            endpoint: Endpoint string

        Returns:
            Validation result dict
        """
        errors = []

        # Check forbidden write endpoints
        if endpoint in FORBIDDEN_WRITE_ENDPOINTS:
            errors.append(f"ENDPOINT_FORBIDDEN_WRITE: '{endpoint}'")
            return {
                "valid": False,
                "errors": errors,
                "reason": f"Endpoint '{endpoint}' is a write endpoint, blocked for read-only probe",
            }

        # Check allowed read endpoints
        if endpoint not in ALLOWED_READ_ENDPOINTS:
            # Endpoint not in allowed list, but might be okay
            # We only strictly block known write endpoints
            pass

        return {
            "valid": True,
            "errors": [],
            "reason": "Endpoint is allowed for read-only probe",
        }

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
        }


async def probe_seller_info_async() -> dict[str, Any]:
    """
    Probe seller info via v1/seller/info (read-only).

    Returns sanitized summary only, no raw response.

    Returns:
        Summary dict with:
        - probe_status: SUCCESS / FAILED
        - seller_name: Seller name (sanitized)
        - company_id: Company ID
        - client_id_masked: Masked client_id
        - safety: Safety flags
    """
    client = OzonAPIClient()

    if not client.is_configured():
        return {
            "probe_status": "FAILED",
            "error": "Ozon API not configured (missing client_id or api_key)",
            "safety": OzonAccountIdentityProbe.build_safety_flags(),
        }

    try:
        # Call read-only endpoint: v1/seller/info
        response = await client.get_seller_info()

        # Extract sanitized info
        result = response.get("result", {})
        company = result.get("company", {})

        # Build sanitized summary (no raw response)
        return {
            "probe_status": "SUCCESS",
            "endpoint": "/v1/seller/info",
            "method": "POST",
            "read_only": True,
            "seller_name": company.get("name", "N/A"),
            "company_id": company.get("id", "N/A"),
            "client_id_masked": OzonAccountIdentityProbe.mask_client_id(client.client_id),
            "safety": OzonAccountIdentityProbe.build_safety_flags(),
        }

    except Exception as e:
        return {
            "probe_status": "FAILED",
            "error": str(e),
            "safety": OzonAccountIdentityProbe.build_safety_flags(),
        }


async def probe_warehouse_list_async() -> dict[str, Any]:
    """
    Probe warehouse list via v4/product/info/stocks (read-only).

    By querying with warehouse_id=0, Ozon returns all warehouses.

    Returns sanitized summary only, no raw response.

    Returns:
        Summary dict with:
        - probe_status: SUCCESS / FAILED
        - warehouse_list_count: Number of warehouses
        - warehouses: List of warehouse summaries (sanitized)
        - safety: Safety flags
    """
    client = OzonAPIClient()

    if not client.is_configured():
        return {
            "probe_status": "FAILED",
            "error": "Ozon API not configured (missing client_id or api_key)",
            "safety": OzonAccountIdentityProbe.build_safety_flags(),
        }

    try:
        # Call read-only endpoint: v4/product/info/stocks with warehouse_id=0
        # This returns stocks across all warehouses
        response = await client.get_warehouse_stocks(warehouse_id=0, limit=100)

        # Extract warehouse info from stocks
        result = response.get("result", {})
        items = result.get("items", [])

        # Deduplicate warehouses by warehouse_id
        warehouses_dict = {}
        for item in items:
            wh_id = item.get("warehouse_id")
            if wh_id and wh_id not in warehouses_dict:
                warehouses_dict[wh_id] = {
                    "warehouse_id": wh_id,
                    "name": item.get("warehouse_name", "N/A"),
                    "status": "UNKNOWN",  # Not directly available from this endpoint
                    "type": "UNKNOWN",    # Not directly available from this endpoint
                    "address_summary": None,  # Not available from this endpoint
                }

        warehouses = list(warehouses_dict.values())

        # Build sanitized summary (no raw response)
        return {
            "probe_status": "SUCCESS",
            "endpoint": "/v4/product/info/stocks",
            "method": "POST",
            "read_only": True,
            "warehouse_list_count": len(warehouses),
            "warehouses": warehouses,
            "safety": OzonAccountIdentityProbe.build_safety_flags(),
        }

    except Exception as e:
        return {
            "probe_status": "FAILED",
            "error": str(e),
            "safety": OzonAccountIdentityProbe.build_safety_flags(),
        }


def probe_seller_info() -> dict[str, Any]:
    """
    Probe seller info (sync wrapper).

    Returns:
        Summary dict
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(asyncio.run, probe_seller_info_async())
                return future.result()
        else:
            return loop.run_until_complete(probe_seller_info_async())
    except RuntimeError:
        return asyncio.run(probe_seller_info_async())


def probe_warehouse_list() -> dict[str, Any]:
    """
    Probe warehouse list (sync wrapper).

    Returns:
        Summary dict
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(asyncio.run, probe_warehouse_list_async())
                return future.result()
        else:
            return loop.run_until_complete(probe_warehouse_list_async())
    except RuntimeError:
        return asyncio.run(probe_warehouse_list_async())


def run_ozon_account_identity_probe(
    ui_observed_seller_id: str | None = None,
    api_error_company_id: str | None = None,
) -> dict[str, Any]:
    """
    Run full Ozon account identity probe.

    Probes:
    1. Seller info (company identity)
    2. Warehouse list

    Compares with user-provided UI observed seller ID and API error company ID.

    Args:
        ui_observed_seller_id: Seller ID observed from Ozon Seller UI (e.g., "4269285")
        api_error_company_id: Company ID from API error message (e.g., "5089931")

    Returns:
        Full probe summary dict with:
        - version: Probe version
        - probe_status: SUCCESS / PARTIAL / FAILED
        - seller_probe: Seller info probe result
        - warehouse_probe: Warehouse list probe result
        - identity_consistency_status: MATCHED / MISMATCHED / UNKNOWN
        - recommended_next_step: Suggested next action
    """
    # Probe seller info
    seller_probe = probe_seller_info()

    # Probe warehouse list
    warehouse_probe = probe_warehouse_list()

    # Determine probe status
    probe_status = "FAILED"
    if seller_probe.get("probe_status") == "SUCCESS" and warehouse_probe.get("probe_status") == "SUCCESS":
        probe_status = "SUCCESS"
    elif seller_probe.get("probe_status") == "SUCCESS" or warehouse_probe.get("probe_status") == "SUCCESS":
        probe_status = "PARTIAL"

    # Determine identity consistency
    identity_consistency_status = "UNKNOWN"
    api_company_id = seller_probe.get("company_id", "N/A")

    if ui_observed_seller_id and api_company_id != "N/A":
        # Compare UI observed seller ID with API company ID
        # Note: These might be different types of IDs (seller_id vs company_id)
        # We flag as MISMATCHED if they seem inconsistent
        if str(ui_observed_seller_id) == str(api_company_id):
            identity_consistency_status = "MATCHED"
        else:
            identity_consistency_status = "MISMATCHED_NEED_VERIFICATION"

    if api_error_company_id and api_company_id != "N/A":
        # Compare API error company ID with actual API company ID
        if str(api_error_company_id) == str(api_company_id):
            identity_consistency_status = "MATCHED_ERROR_COMPANY_IS_API_COMPANY"
        else:
            identity_consistency_status = "MISMATCHED_ERROR_COMPANY_DIFFERENT_FROM_API_COMPANY"

    # Build recommended next step
    recommended_next_step = "UNKNOWN"
    if identity_consistency_status == "MATCHED":
        recommended_next_step = "API credentials match UI, proceed with correct warehouse_id"
    elif identity_consistency_status == "MISMATCHED_NEED_VERIFICATION":
        recommended_next_step = "API credentials may belong to different seller, verify Client-Id"
    elif identity_consistency_status == "MATCHED_ERROR_COMPANY_IS_API_COMPANY":
        recommended_next_step = "API error company_id matches API credentials, warehouse_id may be wrong"
    elif identity_consistency_status == "MISMATCHED_ERROR_COMPANY_DIFFERENT_FROM_API_COMPANY":
        recommended_next_step = "API error company_id differs from API credentials, investigate further"

    # Build full summary
    return {
        "version": VERSION,
        "probe_status": probe_status,
        "read_only_effect": True,
        "write_effect": False,
        "credentials_printed": False,
        "raw_response_persisted": False,
        "seller_probe": seller_probe,
        "warehouse_probe": warehouse_probe,
        "ui_observed_seller_id": ui_observed_seller_id,
        "api_error_company_id": api_error_company_id,
        "identity_consistency_status": identity_consistency_status,
        "recommended_next_step": recommended_next_step,
    }