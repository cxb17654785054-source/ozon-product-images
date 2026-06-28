# -*- coding: utf-8 -*-
"""C9-H.3: Warehouse Discovery Archive - Real Empty Warehouse Result Blocker.

Archive module for C9-H.2 real warehouse list probe result.
Blocks stock write propagation when no real warehouse candidates exist.

Core principles:
- Pure function: No DB, no API, no env, no secrets, no file I/O
- Archive-only: Records probe result, never triggers real call
- Blocker: Prevents stock write when warehouse_count=0
- No bypass: Product 38 visibility doesn't bypass warehouse blocker
- No retry: Empty warehouse doesn't trigger stock write retry
- Evidence integrity: Only actual_ozon_call_made=true is real evidence

SAFETY: This module NEVER:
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

from typing import Any

VERSION = "one_click_warehouse_discovery_archive_v1"

# Archive status codes
ARCHIVE_STATUS_REAL_EMPTY_WAREHOUSE_LIST = "REAL_EMPTY_WAREHOUSE_LIST"
ARCHIVE_STATUS_REAL_WAREHOUSE_CANDIDATES_FOUND = "REAL_WAREHOUSE_CANDIDATES_FOUND"
ARCHIVE_STATUS_MOCK_NOT_REAL_EVIDENCE = "MOCK_NOT_REAL_EVIDENCE"
ARCHIVE_STATUS_CONFIGURATION_MISSING = "CONFIGURATION_MISSING"
ARCHIVE_STATUS_NOT_EXECUTED = "NOT_EXECUTED"

# Stock write blocker codes
STOCK_WRITE_BLOCKER_NO_REAL_WAREHOUSE_CANDIDATES = "NO_REAL_WAREHOUSE_CANDIDATES"
STOCK_WRITE_BLOCKER_WAREHOUSE_REJECTED_BY_OZON = "WAREHOUSE_REJECTED_BY_OZON"
STOCK_WRITE_BLOCKER_NO_BLOCKER = "NO_BLOCKER"

# Known rejected warehouse_id (from prior investigations)
KNOWN_REJECTED_WAREHOUSE_ID = 1020005009700530
KNOWN_REJECTED_STATUS = "REJECTED_BY_OZON"

# Forbidden endpoints (must remain blocked)
FORBIDDEN_ENDPOINTS = [
    "/v2/products/stocks",
    "/v1/product/import/prices",
    "/v5/product/info/prices",
    "/v3/product/import",
    "/v1/product/pictures/import",
    "/v2/product/pictures/import",
    "/v1/product/action/timer/update",
    "/v1/product/visibility/set",
]


def build_warehouse_discovery_archive(
    source_step: str = "C9-H.2",
    source_endpoint: str = "/v2/warehouse/list",
    source_method: str = "POST",
    actual_ozon_call_made: bool = False,
    probe_status: str = "NOT_EXECUTED",
    warehouse_count_evidence: str = "NOT_AVAILABLE",
    warehouse_discovery_status: str = "NOT_EXECUTED",
    warehouse_count: int = 0,
    warehouses: list[dict[str, Any]] | None = None,
    candidate_warehouse_ids: list[int] | None = None,
    product_38_visible_by_api: bool | None = None,
    current_failed_warehouse_id: int | None = None,
    current_failed_warehouse_id_status: str | None = None,
) -> dict[str, Any]:
    """
    Build warehouse discovery archive from probe result.

    Pure function: No external calls, no DB, no .env, no secrets.
    Only archives probe result, never triggers real call.

    Safety rules:
    - warehouse_ready = False when warehouse_count=0
    - stock_write_allowed = False (always)
    - write_allowed = False (always)
    - Product 38 visibility doesn't bypass warehouse blocker
    - No retry triggered by empty warehouse
    - Only actual_ozon_call_made=true is real evidence

    Args:
        source_step: Source step identifier (default: C9-H.2)
        source_endpoint: Source endpoint (default: /v2/warehouse/list)
        source_method: Source HTTP method (default: POST)
        actual_ozon_call_made: Whether real Ozon call was made
        probe_status: Probe status from transport
        warehouse_count_evidence: Evidence type
        warehouse_discovery_status: Discovery status
        warehouse_count: Number of warehouses found
        warehouses: List of warehouse dicts
        candidate_warehouse_ids: List of candidate warehouse IDs
        product_38_visible_by_api: Product 38 visibility status
        current_failed_warehouse_id: Known failed warehouse ID
        current_failed_warehouse_id_status: Known failed warehouse status

    Returns:
        Archive dict with:
        - version: Archive version
        - source_*: Source metadata
        - archive_status: Archive classification
        - warehouse_ready: Whether warehouse is ready for stock write
        - stock_write_allowed: False (always)
        - write_allowed: False (always)
        - stock_write_blocker: Blocker reason
        - product_38_visibility_bypasses_warehouse_blocker: False (always)
        - safety: Safety flags dict
    """
    # Default values
    if warehouses is None:
        warehouses = []
    if candidate_warehouse_ids is None:
        candidate_warehouse_ids = []

    # Determine archive status (evidence integrity check)
    archive_status = ARCHIVE_STATUS_NOT_EXECUTED
    if not actual_ozon_call_made:
        # Mock or not executed cannot be real evidence
        if probe_status == "MOCK_SUCCESS":
            archive_status = ARCHIVE_STATUS_MOCK_NOT_REAL_EVIDENCE
        elif probe_status == "CONFIGURATION_MISSING":
            archive_status = ARCHIVE_STATUS_CONFIGURATION_MISSING
        else:
            archive_status = ARCHIVE_STATUS_NOT_EXECUTED
    elif actual_ozon_call_made and warehouse_count_evidence == "REAL_OZON_RESPONSE":
        # Only actual_ozon_call_made=true + REAL_OZON_RESPONSE is real evidence
        if warehouse_count == 0:
            archive_status = ARCHIVE_STATUS_REAL_EMPTY_WAREHOUSE_LIST
        else:
            archive_status = ARCHIVE_STATUS_REAL_WAREHOUSE_CANDIDATES_FOUND
    else:
        # Inconsistent evidence, mark as not executed
        archive_status = ARCHIVE_STATUS_NOT_EXECUTED

    # Determine stock write blocker
    stock_write_blocker = STOCK_WRITE_BLOCKER_NO_BLOCKER
    if warehouse_count == 0 or len(candidate_warehouse_ids) == 0:
        stock_write_blocker = STOCK_WRITE_BLOCKER_NO_REAL_WAREHOUSE_CANDIDATES
    elif current_failed_warehouse_id == KNOWN_REJECTED_WAREHOUSE_ID:
        stock_write_blocker = STOCK_WRITE_BLOCKER_WAREHOUSE_REJECTED_BY_OZON

    # Warehouse ready only when:
    # 1. Real evidence (actual_ozon_call_made=true)
    # 2. warehouse_count > 0
    # 3. candidate_warehouse_ids exists
    # 4. No known rejected warehouse
    warehouse_ready = (
        actual_ozon_call_made
        and warehouse_count_evidence == "REAL_OZON_RESPONSE"
        and warehouse_count > 0
        and len(candidate_warehouse_ids) > 0
        and current_failed_warehouse_id != KNOWN_REJECTED_WAREHOUSE_ID
    )

    # Build archive
    return {
        "version": VERSION,
        "source_step": source_step,
        "source_endpoint": source_endpoint,
        "source_method": source_method,
        "actual_ozon_call_made": actual_ozon_call_made,
        "probe_status": probe_status,
        "warehouse_count_evidence": warehouse_count_evidence,
        "warehouse_discovery_status": warehouse_discovery_status,
        "archive_status": archive_status,
        "warehouse_count": warehouse_count,
        "warehouses": warehouses,
        "candidate_warehouse_ids": candidate_warehouse_ids,
        "warehouse_ready": warehouse_ready,
        "stock_write_allowed": False,  # Always False
        "write_allowed": False,  # Always False
        "stock_write_blocker": stock_write_blocker,
        "current_failed_warehouse_id": current_failed_warehouse_id or KNOWN_REJECTED_WAREHOUSE_ID,
        "current_failed_warehouse_id_status": current_failed_warehouse_id_status or KNOWN_REJECTED_STATUS,
        "product_38_visible_by_api": product_38_visible_by_api,
        "product_38_visibility_bypasses_warehouse_blocker": False,  # Always False
        "forbidden_endpoints": FORBIDDEN_ENDPOINTS,
        "raw_response_persisted": False,  # Always False
        "raw_response_returned": False,  # Always False
        "credentials_printed": False,  # Always False
        "next_step": "SET_UP_OR_FIX_OZON_WAREHOUSE_VISIBILITY_BEFORE_STOCK_WRITE",
        "safety": {
            "no_ozon_api_call": True,  # Archive never calls Ozon
            "no_stock_write": True,
            "no_price_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_warehouse_write": True,
            "no_credentials_print": True,
            "no_raw_response_persist": True,
            "no_retry_triggered": True,
        },
    }


def validate_archive_safety(archive: dict[str, Any]) -> dict[str, Any]:
    """
    Validate archive safety flags.

    Args:
        archive: Archive dict

    Returns:
        Validation result dict
    """
    errors = []

    if archive.get("stock_write_allowed", True):
        errors.append("stock_write_allowed must be False")

    if archive.get("write_allowed", True):
        errors.append("write_allowed must be False")

    if archive.get("raw_response_persisted", True):
        errors.append("raw_response_persisted must be False")

    if archive.get("raw_response_returned", True):
        errors.append("raw_response_returned must be False")

    if archive.get("credentials_printed", True):
        errors.append("credentials_printed must be False")

    if archive.get("product_38_visibility_bypasses_warehouse_blocker", True):
        errors.append("product_38_visibility_bypasses_warehouse_blocker must be False")

    safety = archive.get("safety", {})
    for key in [
        "no_ozon_api_call",
        "no_stock_write",
        "no_price_write",
        "no_image_import",
        "no_publish",
        "no_warehouse_write",
        "no_credentials_print",
        "no_raw_response_persist",
        "no_retry_triggered",
    ]:
        if not safety.get(key, False):
            errors.append(f"safety.{key} must be True")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
    }


def is_archive_real_evidence(archive: dict[str, Any]) -> bool:
    """
    Check if archive is real Ozon evidence (not mock or config-missing).

    Args:
        archive: Archive dict

    Returns:
        True only if actual_ozon_call_made=true and warehouse_count_evidence=REAL_OZON_RESPONSE
    """
    return (
        archive.get("actual_ozon_call_made") is True
        and archive.get("warehouse_count_evidence") == "REAL_OZON_RESPONSE"
    )


def is_stock_write_blocked_by_warehouse(archive: dict[str, Any]) -> bool:
    """
    Check if stock write is blocked by warehouse issue.

    Args:
        archive: Archive dict

    Returns:
        True if stock_write_blocker is warehouse-related
    """
    blocker = archive.get("stock_write_blocker", "")
    return blocker in [
        STOCK_WRITE_BLOCKER_NO_REAL_WAREHOUSE_CANDIDATES,
        STOCK_WRITE_BLOCKER_WAREHOUSE_REJECTED_BY_OZON,
    ]


def get_forbidden_endpoints() -> list[str]:
    """
    Get list of forbidden endpoints.

    Returns:
        List of forbidden endpoint strings
    """
    return FORBIDDEN_ENDPOINTS