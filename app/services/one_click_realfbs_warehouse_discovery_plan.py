# -*- coding: utf-8 -*-
"""C9-K: realFBS / crossborder warehouse read-only endpoint semantics plan.

Pure planning-only module for realFBS/crossborder warehouse discovery semantics.
This module NEVER:
- Calls real Ozon API
- Writes stock/price/image/warehouse
- Reads .env, tokens, secrets, cookies, browser profile
- Performs DB dump or full table scan
- Prints credentials
- Uses git add . or push

Core semantics:
- UI 有 realFBS/crossborder 仓库 ≠ API 已发现 stock_write_warehouse_id
- Client ID 对上 ≠ 可以写库存
- /v2/warehouse/list 返回 0 ≠ 可以写库存
- Product 38 可见 ≠ 绕过 warehouse blocker
- UI page ID ≠ verified stock_write_warehouse_id
- 所有 candidate source 必须是 read-only
- 未验证前 stock_write_allowed=false
"""
from __future__ import annotations

from typing import Any

VERSION = "one_click_realfbs_warehouse_discovery_plan_v1"

# Semantic status codes
SEMANTIC_STATUS_NEEDS_REALFBS_ENDPOINT = "NEEDS_REALFBS_OR_CROSSBORDER_WAREHOUSE_ENDPOINT"
SEMANTIC_STATUS_NEEDS_OFFICIAL_DOC_CONFIRMATION = "NEEDS_OFFICIAL_DOC_OR_PROJECT_CLIENT_CONFIRMATION"

# Stock write blocker codes
STOCK_WRITE_BLOCKER_NO_VERIFIED_WAREHOUSE_ID = "NO_VERIFIED_STOCK_WRITE_WAREHOUSE_ID"
STOCK_WRITE_BLOCKER_NO_REAL_WAREHOUSE_CANDIDATES = "NO_REAL_WAREHOUSE_CANDIDATES"

# Forbidden write endpoints (must be listed in all outputs)
FORBIDDEN_WRITE_ENDPOINTS = [
    "/v2/products/stocks",
    "/v3/product/import",
    "/v1/product/pictures/import",
    "/v2/product/pictures/import",
    "/v1/product/import/prices",
    "/v5/product/info/prices",
    "/v1/product/action/timer/update",
    "/v1/product/visibility/set",
    "/v2/product/publish",
    "/v1/product/publish",
]


def build_ui_warehouse_info(
    name: str,
    ui_page_id: int,
    warehouse_type: str = "realFBS",
    ui_status: str = "ACTIVE",
    stock_item_count: int = 0,
) -> dict[str, Any]:
    """Build UI warehouse info dict.

    Args:
        name: Warehouse name from Seller UI
        ui_page_id: UI page ID from Seller UI (NOT verified stock_write_warehouse_id)
        warehouse_type: Warehouse type (realFBS, crossborder, etc.)
        ui_status: Status from Seller UI
        stock_item_count: Stock item count shown in UI

    Returns:
        UI warehouse info dict with verified_stock_write_warehouse_id=False
    """
    return {
        "name": name,
        "ui_page_id": ui_page_id,
        "warehouse_type": warehouse_type,
        "ui_status": ui_status,
        "visible_in_ui": True,
        "stock_item_count_in_ui": stock_item_count,
        "verified_stock_write_warehouse_id": False,  # UI page ID is NOT verified
    }


def build_candidate_endpoint_source(
    source_name: str,
    endpoint: str,
    method: str,
    status: str,
    previous_result: str | None = None,
    can_explain_ui_realfbs: bool = False,
    can_provide_stock_write_warehouse_id: str = "UNKNOWN",
    confidence: str = "UNKNOWN",
) -> dict[str, Any]:
    """Build candidate endpoint source dict.

    All candidate sources must be read-only.

    Args:
        source_name: Source name identifier
        endpoint: Endpoint path
        method: HTTP method
        status: Status code
        previous_result: Previous result if applicable
        can_explain_ui_realfbs: Whether this endpoint can explain UI realFBS warehouses
        can_provide_stock_write_warehouse_id: Whether this endpoint can provide warehouse_id
        confidence: Confidence level

    Returns:
        Candidate endpoint source dict with read_only_effect=True, write_effect=False
    """
    return {
        "source_name": source_name,
        "endpoint": endpoint,
        "method": method,
        "status": status,
        "previous_result": previous_result,
        "can_explain_ui_realfbs_warehouses": can_explain_ui_realfbs,
        "can_provide_stock_write_warehouse_id": can_provide_stock_write_warehouse_id,
        "confidence": confidence,
        "read_only_effect": True,  # All candidates must be read-only
        "write_effect": False,  # All candidates must NOT write
    }


def build_realfbs_warehouse_discovery_plan(
    ui_shop_name: str = "LY",
    ui_seller_id: int = 4269285,
    api_client_id_verified: int = 4269285,
    ui_warehouses: list[dict[str, Any]] | None = None,
    previous_probe_endpoint: str = "/v2/warehouse/list",
    previous_probe_result: str = "REAL_EMPTY_WAREHOUSE_LIST",
    previous_probe_warehouse_count: int = 0,
) -> dict[str, Any]:
    """Build realFBS warehouse discovery plan.

    Pure planning function. Never calls real Ozon API.

    Args:
        ui_shop_name: Shop name from Seller UI
        ui_seller_id: Seller ID from Seller UI
        api_client_id_verified: Verified API Client ID
        ui_warehouses: List of UI warehouse info dicts
        previous_probe_endpoint: Previous probe endpoint
        previous_probe_result: Previous probe result status
        previous_probe_warehouse_count: Previous probe warehouse count

    Returns:
        Plan dict with:
        - version
        - mode = read_only_plan
        - write_allowed = false
        - stock_write_allowed = false
        - actual_ozon_call_made = false
        - UI/shop info
        - UI warehouses (verified_stock_write_warehouse_id = false)
        - previous probe result
        - candidate sources (all read-only)
        - forbidden endpoints
        - semantic status
        - safety flags
    """
    # Default UI warehouses if not provided
    if ui_warehouses is None:
        ui_warehouses = [
            build_ui_warehouse_info(
                name="陆空",
                ui_page_id=1020005009688890,
                warehouse_type="realFBS",
                ui_status="ACTIVE",
                stock_item_count=3,
            ),
            build_ui_warehouse_info(
                name="陆运",
                ui_page_id=1020005009700530,
                warehouse_type="realFBS",
                ui_status="ACTIVE",
                stock_item_count=1,
            ),
        ]

    # Build candidate sources
    candidate_sources = [
        build_candidate_endpoint_source(
            source_name="WAREHOUSE_LIST_V2",
            endpoint="/v2/warehouse/list",
            method="POST",
            status="ALREADY_PROBED",
            previous_result=previous_probe_result,
            can_explain_ui_realfbs=False,
            can_provide_stock_write_warehouse_id="FALSE",
            confidence="LOW_FOR_REALFBS_CROSSBORDER",
        ),
        build_candidate_endpoint_source(
            source_name="FBS_STOCKS_BY_WAREHOUSE_V2",
            endpoint="/v2/product/info/stocks-by-warehouse/fbs",
            method="POST",
            status="CANDIDATE_NEEDS_CONTRACT_CONFIRMATION",
            can_explain_ui_realfbs=True,
            can_provide_stock_write_warehouse_id="CONDITIONAL",
            confidence="MEDIUM",
        ),
        build_candidate_endpoint_source(
            source_name="REALFBS_OR_CROSSBORDER_SPECIFIC_ENDPOINT",
            endpoint="UNKNOWN",
            method="UNKNOWN",
            status="NEEDS_OFFICIAL_DOC_OR_PROJECT_CLIENT_CONFIRMATION",
            can_explain_ui_realfbs=True,
            can_provide_stock_write_warehouse_id="UNKNOWN",
            confidence="UNKNOWN",
        ),
    ]

    # Check client_id matches UI
    client_id_matches_ui = api_client_id_verified == ui_seller_id

    # Build plan
    return {
        "version": VERSION,
        "mode": "read_only_plan",
        "write_allowed": False,
        "stock_write_allowed": False,
        "actual_ozon_call_made": False,
        "ui_shop_name": ui_shop_name,
        "ui_seller_id": ui_seller_id,
        "api_client_id_verified": api_client_id_verified,
        "client_id_matches_ui": client_id_matches_ui,
        "ui_warehouses": ui_warehouses,
        "previous_probe": {
            "endpoint": previous_probe_endpoint,
            "method": "POST",
            "actual_ozon_call_made": True,  # Previous probe was real
            "warehouse_count": previous_probe_warehouse_count,
            "warehouse_discovery_status": previous_probe_result,
        },
        "semantic_status": SEMANTIC_STATUS_NEEDS_REALFBS_ENDPOINT,
        "stock_write_blocker": STOCK_WRITE_BLOCKER_NO_VERIFIED_WAREHOUSE_ID,
        "candidate_sources": candidate_sources,
        "forbidden_endpoints": FORBIDDEN_WRITE_ENDPOINTS,
        "next_step": "PREPARE_READ_ONLY_REALFBS_WAREHOUSE_ENDPOINT_PROBE",
        "safety": {
            "no_ozon_api_call": True,
            "no_stock_write": True,
            "no_price_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_warehouse_write": True,
            "no_credentials_print": True,
            "no_browser_profile_read": True,
            "no_cookie_read": True,
            "no_local_storage_read": True,
            "no_token_secret_read": True,
            "no_db_dump": True,
            "no_git_add_dot": True,
            "no_git_push": True,
            "no_raw_response_persist": True,
        },
        "semantic_rules": {
            "client_id_matches_ui_not_equal_can_write_stock": True,
            "ui_has_realfbs_warehouses_not_equal_api_discovered_stock_warehouse_id": True,
            "warehouse_list_returned_zero_not_equal_can_write_stock": True,
            "warehouse_list_returned_zero_not_equal_can_retry_stocks": True,
            "ui_page_id_not_equal_verified_stock_write_warehouse_id": True,
            "product_38_visible_not_bypass_warehouse_blocker": True,
            "all_candidate_sources_must_be_read_only": True,
            "unverified_candidate_source_not_equal_stock_write_allowed": True,
        },
    }


def validate_plan_safety(plan: dict[str, Any]) -> dict[str, Any]:
    """Validate plan safety flags.

    Args:
        plan: Plan dict

    Returns:
        Validation result dict
    """
    errors = []

    if plan.get("write_allowed", True):
        errors.append("write_allowed must be False")

    if plan.get("stock_write_allowed", True):
        errors.append("stock_write_allowed must be False")

    if plan.get("actual_ozon_call_made", True):
        errors.append("actual_ozon_call_made must be False")

    # Check all candidate sources are read-only
    for source in plan.get("candidate_sources", []):
        if not source.get("read_only_effect", False):
            errors.append(f"candidate_source {source.get('source_name')} must be read_only_effect=True")
        if source.get("write_effect", False):
            errors.append(f"candidate_source {source.get('source_name')} must be write_effect=False")

    # Check forbidden endpoints include /v2/products/stocks
    forbidden = plan.get("forbidden_endpoints", [])
    if "/v2/products/stocks" not in forbidden:
        errors.append("forbidden_endpoints must include /v2/products/stocks")

    # Check UI warehouses have verified_stock_write_warehouse_id=False
    for wh in plan.get("ui_warehouses", []):
        if wh.get("verified_stock_write_warehouse_id", True):
            errors.append(f"UI warehouse {wh.get('name')} must have verified_stock_write_warehouse_id=False")

    safety = plan.get("safety", {})
    for key in [
        "no_stock_write",
        "no_price_write",
        "no_image_import",
        "no_publish",
        "no_warehouse_write",
        "no_credentials_print",
        "no_ozon_api_call",
        "no_raw_response_persist",
    ]:
        if not safety.get(key, False):
            errors.append(f"safety.{key} must be True")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
    }