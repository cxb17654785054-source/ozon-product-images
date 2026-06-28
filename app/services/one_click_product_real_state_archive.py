# -*- coding: utf-8 -*-
"""C8-D One-Click Product Real State Archive Contract.

Record sanitized summary from real Ozon identity probe.
This module NEVER saves raw response, NEVER reads credentials, NEVER writes.

Core principles:
- Record only: No write operations, no raw response persistence
- Sanitized summary: Only extracts safe fields
- SKU semantic fix: sku=None means NOT_RETURNED_BY_ENDPOINT, not mismatch
- Warehouse/Stock blocker: Blocks write if warehouse/stock not ready
- Authorization gated: Requires C8-D specific authorization for any write

Archive status types:
- FOUND_BY_OFFER_ID: Product found by offer_id match
- FOUND_BY_PRODUCT_ID: Product found by product_id match
- NOT_FOUND_ON_OZON: Product not found on Ozon
- FOUND_BUT_ID_MISMATCH: Found but ozon_product_id mismatch
- SKU_NOT_RETURNED: SKU field not returned by endpoint
- BLOCKED_WAITING_FOR_WAREHOUSE_STOCK: Waiting for warehouse/stock authorization

This module NEVER:
- Saves raw response
- Reads credentials
- Performs write operations
- Calls Ozon API
"""
from __future__ import annotations

from typing import Any

VERSION = "one_click_product_real_state_archive_v1"

# Product 38 locked identity
PRODUCT_38_LOCAL_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Archive status types
IDENTITY_STATUS_FOUND_BY_OFFER_ID = "FOUND_BY_OFFER_ID"
IDENTITY_STATUS_FOUND_BY_PRODUCT_ID = "FOUND_BY_PRODUCT_ID"
IDENTITY_STATUS_NOT_FOUND_ON_OZON = "NOT_FOUND_ON_OZON"
IDENTITY_STATUS_FOUND_BUT_ID_MISMATCH = "FOUND_BUT_ID_MISMATCH"
IDENTITY_STATUS_SKU_NOT_RETURNED = "SKU_NOT_RETURNED_BY_ENDPOINT"

# Write blocker status
WRITE_BLOCKER_WAITING_FOR_WAREHOUSE_STOCK = "BLOCKED_WAITING_FOR_WAREHOUSE_STOCK_AUTHORIZATION"

# Remote SKU status
REMOTE_SKU_STATUS_NOT_RETURNED = "NOT_RETURNED_BY_ENDPOINT"
REMOTE_SKU_STATUS_MATCHED = "MATCHED"
REMOTE_SKU_STATUS_MISMATCHED = "MISMATCHED"


class ProductRealStateArchiveContract:
    """
    Contract for recording product real state from Ozon probe.

    Only records sanitized summary, never saves raw response.
    Never performs write operations.
    """

    @staticmethod
    def build_archive_contract(
        probe_summary: dict[str, Any],
        local_product_id: int | None = None,
        known_local_sku: int | None = None,
    ) -> dict[str, Any]:
        """
        Build archive contract from probe summary.

        Args:
            probe_summary: Summary from real Ozon probe
            local_product_id: Local product ID (defaults to Product 38)
            known_local_sku: Known local SKU (defaults to Product 38 SKU)

        Returns:
            Archive contract dict with sanitized fields
        """
        # Use Product 38 defaults if not provided
        local_product_id = local_product_id or PRODUCT_38_LOCAL_ID
        known_local_sku = known_local_sku or PRODUCT_38_SKU

        # Extract fields from probe summary
        product_found = probe_summary.get("product_found", False)
        identity_matched = probe_summary.get("identity_matched", False)
        offer_id = probe_summary.get("offer_id", "")
        ozon_product_id = probe_summary.get("ozon_product_id")
        remote_sku = probe_summary.get("sku")
        visible = probe_summary.get("visible", "unknown")
        has_stock = probe_summary.get("has_stock", "unknown")
        archived = probe_summary.get("archived", "unknown")

        # Determine identity status
        identity_status = IDENTITY_STATUS_NOT_FOUND_ON_OZON
        matched_by = None

        if product_found:
            if identity_matched:
                if offer_id == PRODUCT_38_OFFER_ID:
                    identity_status = IDENTITY_STATUS_FOUND_BY_OFFER_ID
                    matched_by = "OFFER_ID_AND_PRODUCT_ID"
                elif ozon_product_id == PRODUCT_38_OZON_PRODUCT_ID:
                    identity_status = IDENTITY_STATUS_FOUND_BY_PRODUCT_ID
                    matched_by = "PRODUCT_ID"
            else:
                identity_status = IDENTITY_STATUS_FOUND_BUT_ID_MISMATCH
                matched_by = None
        else:
            identity_status = IDENTITY_STATUS_NOT_FOUND_ON_OZON
            matched_by = None

        # Determine remote SKU status (semantic fix)
        remote_sku_status = REMOTE_SKU_STATUS_NOT_RETURNED
        sku_identity_blocker = False

        if remote_sku is None:
            # SKU not returned by endpoint - NOT a mismatch
            remote_sku_status = REMOTE_SKU_STATUS_NOT_RETURNED
            sku_identity_blocker = False
        elif remote_sku == known_local_sku:
            remote_sku_status = REMOTE_SKU_STATUS_MATCHED
            sku_identity_blocker = False
        else:
            # Only if endpoint actually returned a different SKU
            remote_sku_status = REMOTE_SKU_STATUS_MISMATCHED
            sku_identity_blocker = True

        # Determine warehouse/stock readiness
        # For now, all are false because we haven't verified warehouse/stock
        warehouse_ready = False
        stock_ready = False
        sellable_ready = False

        # Write is blocked until warehouse/stock authorization
        write_allowed = False
        next_write_step = WRITE_BLOCKER_WAITING_FOR_WAREHOUSE_STOCK

        return {
            "version": VERSION,
            "mode": "record_only",
            "local_product_id": local_product_id,
            "offer_id": offer_id,
            "known_local_sku": known_local_sku,
            "ozon_product_id": ozon_product_id,

            # Identity status
            "identity_status": identity_status,
            "product_found": product_found,
            "identity_matched": identity_matched,
            "matched_by": matched_by,

            # SKU status (semantic fix)
            "remote_sku": remote_sku,
            "remote_sku_status": remote_sku_status,
            "sku_identity_blocker": sku_identity_blocker,

            # Product status
            "visible": visible,
            "has_stock": has_stock,
            "archived": archived,

            # Write blockers
            "warehouse_ready": warehouse_ready,
            "stock_ready": stock_ready,
            "sellable_ready": sellable_ready,
            "write_allowed": write_allowed,
            "next_write_step": next_write_step,

            # Safety confirmations (all False)
            "execution_allowed": False,
            "real_write_allowed": False,
            "write_api_allowed": False,
            "stock_write_allowed": False,
            "price_write_allowed": False,
            "warehouse_write_allowed": False,
            "publish_allowed": False,
            "image_import_allowed": False,
            "raw_response_persisted": False,
            "credentials_print_allowed": False,

            # Metadata
            "source_probe": "C8-C.4 offer_id real read probe",
            "archive_reason": "Sanitized summary from real Ozon identity probe",
        }

    @staticmethod
    def validate_archive_contract(archive: dict[str, Any]) -> dict[str, Any]:
        """
        Validate archive contract for safety.

        Args:
            archive: Archive contract dict

        Returns:
            Validation result dict
        """
        errors = []

        # Check all write flags are False
        write_flags = [
            "execution_allowed",
            "real_write_allowed",
            "write_api_allowed",
            "stock_write_allowed",
            "price_write_allowed",
            "warehouse_write_allowed",
            "publish_allowed",
            "image_import_allowed",
            "raw_response_persisted",
            "credentials_print_allowed",
        ]

        for flag in write_flags:
            if archive.get(flag) is not False:
                errors.append(f"{flag} must be False")

        # Check no raw response
        if "raw_response" in archive:
            errors.append("raw_response must not be present in archive")

        # Check write_allowed is False
        if archive.get("write_allowed") is not False:
            errors.append("write_allowed must be False")

        # Check SKU semantic
        remote_sku = archive.get("remote_sku")
        remote_sku_status = archive.get("remote_sku_status")

        if remote_sku is None and remote_sku_status != REMOTE_SKU_STATUS_NOT_RETURNED:
            errors.append(f"remote_sku=None must have status {REMOTE_SKU_STATUS_NOT_RETURNED}")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "safety_confirmations": {
                "no_raw_response": "raw_response" not in archive,
                "all_write_flags_false": all(archive.get(flag) is False for flag in write_flags),
                "sku_semantic_correct": remote_sku is None and remote_sku_status == REMOTE_SKU_STATUS_NOT_RETURNED,
            },
        }


def build_product_38_real_state_archive(
    probe_summary: dict[str, Any],
) -> dict[str, Any]:
    """
    Build Product 38 specific real state archive.

    Args:
        probe_summary: Summary from real Ozon probe

    Returns:
        Archive contract dict for Product 38
    """
    return ProductRealStateArchiveContract.build_archive_contract(
        probe_summary=probe_summary,
        local_product_id=PRODUCT_38_LOCAL_ID,
        known_local_sku=PRODUCT_38_SKU,
    )