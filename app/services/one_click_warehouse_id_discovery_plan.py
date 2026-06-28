# -*- coding: utf-8 -*-
"""C9-G Read-Only Warehouse ID Discovery Plan.

This module builds a read-only plan for discovering correct warehouse_id
for stock write operations. It is designed to be safe:
- Only proposes read-only endpoints
- Never calls real Ozon API
- Never writes to any endpoint
- Never persists raw response
- Never prints credentials

The plan determines:
1. Which endpoints can provide warehouse_id for stock write
2. Priority order for probing
3. Safety validation for each candidate source

This module NEVER:
- Calls real Ozon API
- Reads credentials directly
- Prints credentials
- Persists raw response
- Calls write endpoints
- Triggers stock write
"""
from __future__ import annotations

from typing import Any

VERSION = "one_click_warehouse_id_discovery_plan_v1"

# Product 38 locked identity (safety anchor)
PRODUCT_38_LOCAL_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Forbidden write endpoints (must never be called)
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

# Candidate sources for warehouse_id discovery
# Ordered by priority and confidence
CANDIDATE_SOURCES = [
    {
        "source_name": "WAREHOUSE_LIST_V2",
        "endpoint": "/v2/warehouse/list",
        "method": "POST",
        "read_only_effect": True,
        "write_effect": False,
        "expected_fields": ["warehouses[].warehouse_id", "warehouses[].name", "warehouses[].status"],
        "can_provide_stock_write_warehouse_id": True,
        "confidence": "HIGH",
        "risk_level": "LOW",
        "priority": 1,
        "description": "Primary warehouse list endpoint, returns all warehouses for current seller",
    },
    {
        "source_name": "FBS_STOCKS_BY_WAREHOUSE_V2",
        "endpoint": "/v2/product/info/stocks-by-warehouse/fbs",
        "method": "POST",
        "read_only_effect": True,
        "write_effect": False,
        "expected_fields": ["items[].offer_id or items[].sku", "items[].stocks[].warehouse_id"],
        "can_provide_stock_write_warehouse_id": "CONDITIONAL",
        "confidence": "MEDIUM",
        "risk_level": "LOW",
        "priority": 2,
        "description": "Product-specific warehouse stocks, requires product to have FBS stocks",
    },
    {
        "source_name": "PRODUCT_INFO_STOCKS_V4",
        "endpoint": "/v4/product/info/stocks",
        "method": "POST",
        "read_only_effect": True,
        "write_effect": False,
        "expected_fields": ["items[].stocks", "items[].stocks.warehouse_ids"],
        "can_provide_stock_write_warehouse_id": False,
        "confidence": "LOW_DEPRECATED_OR_UNRELIABLE",
        "risk_level": "LOW",
        "priority": 3,
        "description": "Product stocks endpoint, may not return warehouse_id reliably for stock write",
    },
]


def build_product_38_warehouse_id_discovery_plan(
    current_failed_warehouse_id: int | str = 1020005009700530,
    current_failed_reason: str = "WAREHOUSE_NOT_FOUND_FOR_COMPANY",
    product_38_visible_by_api: bool = True,
    api_shop_identity_status: str = "UNKNOWN",
    warehouse_list_count: int = 0,
) -> dict[str, Any]:
    """
    Build read-only warehouse_id discovery plan for Product 38.

    This function:
    1. Records the failed warehouse_id and reason
    2. Validates safety constraints
    3. Builds candidate sources list
    4. Determines next step

    SAFETY: This function does NOT:
    - Call real Ozon API
    - Read credentials directly
    - Print credentials
    - Persist raw response
    - Trigger stock write

    Args:
        current_failed_warehouse_id: The warehouse_id that failed in C9-C
        current_failed_reason: The reason for failure
        product_38_visible_by_api: Whether Product 38 is visible via API
        api_shop_identity_status: API shop identity status
        warehouse_list_count: Number of warehouses visible via API

    Returns:
        Plan dict with:
        - version: Plan version
        - mode: read_only_plan
        - write_allowed: Always False
        - stock_write_allowed: Always False
        - current_failed_warehouse_id: The failed warehouse_id
        - current_failed_warehouse_id_status: REJECTED_BY_OZON or UNVERIFIED_FOR_STOCK_WRITE
        - candidate_sources: List of candidate sources
        - forbidden_endpoints: List of forbidden endpoints
        - final_decision: BLOCKED_WAITING_FOR_READ_ONLY_WAREHOUSE_DISCOVERY
        - next_step: PREPARE_READ_ONLY_WAREHOUSE_LIST_V2_PROBE
    """
    # Determine failed warehouse_id status
    if current_failed_reason == "WAREHOUSE_NOT_FOUND_FOR_COMPANY":
        current_failed_warehouse_id_status = "REJECTED_BY_OZON"
    else:
        current_failed_warehouse_id_status = "UNVERIFIED_FOR_STOCK_WRITE"

    # Build warehouse discovery status
    if warehouse_list_count == 0:
        warehouse_discovery_status = "NEEDS_CORRECT_READ_ONLY_ENDPOINT"
    else:
        warehouse_discovery_status = "HAS_WAREHOUSES_NEED_VALIDATION"

    # Build candidate sources (copy and add runtime info)
    candidate_sources = []
    for source in CANDIDATE_SOURCES:
        candidate_sources.append({
            "source_name": source["source_name"],
            "endpoint": source["endpoint"],
            "method": source["method"],
            "read_only_effect": source["read_only_effect"],
            "write_effect": source["write_effect"],
            "expected_fields": source["expected_fields"],
            "can_provide_stock_write_warehouse_id": source["can_provide_stock_write_warehouse_id"],
            "confidence": source["confidence"],
            "risk_level": source["risk_level"],
            "priority": source["priority"],
            "description": source["description"],
        })

    # Sort by priority
    candidate_sources.sort(key=lambda x: x["priority"])

    # Build final decision
    # Always blocked - this is a plan, not execution
    final_decision = "BLOCKED_WAITING_FOR_READ_ONLY_WAREHOUSE_DISCOVERY"
    next_step = "PREPARE_READ_ONLY_WAREHOUSE_LIST_V2_PROBE"

    # Build plan
    return {
        "version": VERSION,
        "mode": "read_only_plan",
        "write_allowed": False,
        "stock_write_allowed": False,
        "raw_response_persisted": False,
        "credentials_printed": False,
        # Product 38 identity
        "product_38_local_id": PRODUCT_38_LOCAL_ID,
        "product_38_offer_id": PRODUCT_38_OFFER_ID,
        "product_38_ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "product_38_sku": PRODUCT_38_SKU,
        # Failed warehouse_id
        "current_failed_warehouse_id": current_failed_warehouse_id,
        "current_failed_warehouse_id_status": current_failed_warehouse_id_status,
        "current_failed_reason": current_failed_reason,
        # API status
        "product_38_visible_by_api": product_38_visible_by_api,
        "api_shop_identity_status": api_shop_identity_status,
        "warehouse_list_count": warehouse_list_count,
        "warehouse_discovery_status": warehouse_discovery_status,
        # Candidate sources
        "candidate_sources": candidate_sources,
        # Forbidden endpoints
        "forbidden_endpoints": FORBIDDEN_ENDPOINTS,
        # Final decision
        "final_decision": final_decision,
        "next_step": next_step,
    }


def validate_candidate_source_is_read_only(source: dict[str, Any]) -> dict[str, Any]:
    """
    Validate that a candidate source is read-only.

    Args:
        source: Candidate source dict

    Returns:
        Validation result dict
    """
    errors = []

    if not source.get("read_only_effect", False):
        errors.append("read_only_effect must be True")

    if source.get("write_effect", False):
        errors.append("write_effect must be False")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "source_name": source.get("source_name", "UNKNOWN"),
    }


def validate_endpoint_not_forbidden(endpoint: str) -> dict[str, Any]:
    """
    Validate that an endpoint is not forbidden.

    Args:
        endpoint: Endpoint string

    Returns:
        Validation result dict
    """
    if endpoint in FORBIDDEN_ENDPOINTS:
        return {
            "valid": False,
            "error": f"Endpoint '{endpoint}' is forbidden",
            "endpoint": endpoint,
        }

    return {
        "valid": True,
        "error": None,
        "endpoint": endpoint,
    }


def get_highest_priority_candidate() -> dict[str, Any]:
    """
    Get the highest priority candidate source.

    Returns:
        Highest priority candidate source dict
    """
    sorted_sources = sorted(CANDIDATE_SOURCES, key=lambda x: x["priority"])
    return sorted_sources[0]


def is_warehouse_list_v2_highest_priority() -> bool:
    """
    Check if /v2/warehouse/list is the highest priority candidate.

    Returns:
        True if /v2/warehouse/list is highest priority
    """
    highest = get_highest_priority_candidate()
    return highest["endpoint"] == "/v2/warehouse/list"


def validate_plan_safety(plan: dict[str, Any]) -> dict[str, Any]:
    """
    Validate that a plan is safe (read-only, no writes).

    Args:
        plan: Plan dict

    Returns:
        Validation result dict
    """
    errors = []

    # Check write_allowed is False
    if plan.get("write_allowed", True):
        errors.append("write_allowed must be False")

    # Check stock_write_allowed is False
    if plan.get("stock_write_allowed", True):
        errors.append("stock_write_allowed must be False")

    # Check raw_response_persisted is False
    if plan.get("raw_response_persisted", True):
        errors.append("raw_response_persisted must be False")

    # Check credentials_printed is False
    if plan.get("credentials_printed", True):
        errors.append("credentials_printed must be False")

    # Check all candidate sources are read-only
    for source in plan.get("candidate_sources", []):
        validation = validate_candidate_source_is_read_only(source)
        if not validation["valid"]:
            errors.append(f"Candidate source '{source.get('source_name')}' is not read-only: {validation['errors']}")

    # Check final_decision is blocked
    final_decision = plan.get("final_decision", "")
    if "READY_FOR_STOCK_WRITE" in final_decision:
        errors.append(f"final_decision must not be READY_FOR_STOCK_WRITE, got: {final_decision}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
    }
