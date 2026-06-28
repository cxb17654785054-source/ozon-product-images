# -*- coding: utf-8 -*-
"""C9-K.1: realFBS / crossborder read-only endpoint static inventory.

Pure static inventory module for Ozon realFBS/crossborder warehouse endpoints.
This module NEVER:
- Calls real Ozon API
- Imports OzonAPIClient for instantiation (only static string scanning)
- Writes stock/price/image/warehouse
- Reads .env, tokens, secrets, cookies, browser profile
- Performs DB dump or full table scan
- Prints credentials
- Uses git add . or push

Core semantics:
- Static inventory only: scan code for endpoint strings
- No instantiation: OzonAPIClient not imported or instantiated
- No credentials: .env/secrets not read
- UI page ID is NOT verified stock_write_warehouse_id
- All candidates are read-only only
- stock_write_allowed=false always
"""
from __future__ import annotations

from typing import Any

VERSION = "one_click_realfbs_endpoint_inventory_v1"

# Known UI warehouses (from Seller UI screenshot)
KNOWN_UI_WAREHOUSES = [
    {
        "name": "陆空",
        "ui_page_id": 1020005009688890,
        "type": "realFBS",
        "status": "ACTIVE",
        "verified_stock_write_warehouse_id": False,  # UI page ID is NOT verified
    },
    {
        "name": "陆运",
        "ui_page_id": 1020005009700530,
        "type": "realFBS",
        "status": "ACTIVE",
        "verified_stock_write_warehouse_id": False,  # UI page ID is NOT verified
    },
]

# Inventory targets (endpoint strings to scan)
INVENTORY_TARGETS = [
    "/v2/product/info/stocks-by-warehouse/fbs",
    "/v4/product/info/stocks",
    "/v2/warehouse/list",
    "/v1/product/import/stocks",
    "/v2/products/stocks",
    "/v2/products/stocks/import",
    "realFBS",
    "crossborder",
    "warehouse",
]

# Forbidden endpoints (must be listed in all outputs)
FORBIDDEN_WRITE_ENDPOINTS = [
    "/v2/products/stocks",
    "/v2/products/stocks/import",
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


def build_endpoint_inventory_entry(
    endpoint: str,
    found_in_code: bool = False,
    found_files: list[str] | None = None,
    method: str = "UNKNOWN",
    read_only_effect: bool = True,
    write_effect: bool = False,
    can_provide_stock_write_warehouse_id: str = "UNKNOWN",
    status: str = "STATIC_INVENTORY",
) -> dict[str, Any]:
    """Build endpoint inventory entry.

    Args:
        endpoint: Endpoint path
        found_in_code: Whether endpoint string found in codebase
        found_files: Files where endpoint was found (static scan only)
        method: HTTP method
        read_only_effect: Whether endpoint is read-only
        write_effect: Whether endpoint writes (must be False for candidates)
        can_provide_stock_write_warehouse_id: Whether endpoint can provide warehouse_id
        status: Inventory status

    Returns:
        Endpoint inventory entry dict
    """
    return {
        "endpoint": endpoint,
        "found_in_code": found_in_code,
        "found_files": found_files or [],
        "method": method,
        "read_only_effect": read_only_effect,
        "write_effect": write_effect,
        "can_provide_stock_write_warehouse_id": can_provide_stock_write_warehouse_id,
        "status": status,
    }


def build_static_endpoint_inventory(
    # Static scan results (hardcoded from prior grep)
    stocks_by_warehouse_fbs_found: bool = True,
    stocks_by_warehouse_fbs_files: list[str] | None = None,
    v4_product_info_stocks_found: bool = True,
    v4_product_info_stocks_files: list[str] | None = None,
    v2_warehouse_list_found: bool = True,
    v2_warehouse_list_files: list[str] | None = None,
    v1_product_import_stocks_found: bool = True,
    v1_product_import_stocks_files: list[str] | None = None,
    v2_products_stocks_found: bool = True,
    v2_products_stocks_files: list[str] | None = None,
    v2_products_stocks_import_found: bool = True,
    v2_products_stocks_import_files: list[str] | None = None,
    realfbs_keyword_found: bool = True,
    realfbs_keyword_files: list[str] | None = None,
    crossborder_keyword_found: bool = True,
    crossborder_keyword_files: list[str] | None = None,
    warehouse_keyword_found: bool = True,
    warehouse_keyword_files: list[str] | None = None,
) -> dict[str, Any]:
    """Build static endpoint inventory.

    Pure static function. Never calls Ozon API, never reads credentials.

    Args:
        stocks_by_warehouse_fbs_found: Whether /v2/product/info/stocks-by-warehouse/fbs found
        stocks_by_warehouse_fbs_files: Files where found
        v4_product_info_stocks_found: Whether /v4/product/info/stocks found
        v4_product_info_stocks_files: Files where found
        v2_warehouse_list_found: Whether /v2/warehouse/list found
        v2_warehouse_list_files: Files where found
        v1_product_import_stocks_found: Whether /v1/product/import/stocks found
        v1_product_import_stocks_files: Files where found
        v2_products_stocks_found: Whether /v2/products/stocks found
        v2_products_stocks_files: Files where found
        v2_products_stocks_import_found: Whether /v2/products/stocks/import found
        v2_products_stocks_import_files: Files where found
        realfbs_keyword_found: Whether "realFBS" keyword found
        realfbs_keyword_files: Files where found
        crossborder_keyword_found: Whether "crossborder" keyword found
        crossborder_keyword_files: Files where found
        warehouse_keyword_found: Whether "warehouse" keyword found
        warehouse_keyword_files: Files where found

    Returns:
        Static inventory dict with:
        - version
        - mode = static_inventory
        - actual_ozon_call_made = false
        - write_allowed = false
        - stock_write_allowed = false
        - credentials_read = false
        - raw_response_persisted = false
        - ozon_api_client_imported = false
        - ozon_api_client_instantiated = false
        - known_ui_warehouses
        - inventory_targets
        - endpoint_inventory
        - candidate_next_probe
        - forbidden_endpoints
        - final_decision
        - next_step
        - safety flags
    """
    # Build endpoint inventory entries
    endpoint_inventory = [
        # Candidate read-only endpoints
        build_endpoint_inventory_entry(
            endpoint="/v2/product/info/stocks-by-warehouse/fbs",
            found_in_code=stocks_by_warehouse_fbs_found,
            found_files=stocks_by_warehouse_fbs_files,
            method="POST",
            read_only_effect=True,
            write_effect=False,
            can_provide_stock_write_warehouse_id="CONDITIONAL",
            status="CANDIDATE_NEEDS_PAYLOAD_CONTRACT_CONFIRMATION",
        ),
        build_endpoint_inventory_entry(
            endpoint="/v4/product/info/stocks",
            found_in_code=v4_product_info_stocks_found,
            found_files=v4_product_info_stocks_files,
            method="POST",
            read_only_effect=True,
            write_effect=False,
            can_provide_stock_write_warehouse_id="UNKNOWN",
            status="FOUND_IN_CLIENT_GET_WAREHOUSE_STOCKS",
        ),
        build_endpoint_inventory_entry(
            endpoint="/v2/warehouse/list",
            found_in_code=v2_warehouse_list_found,
            found_files=v2_warehouse_list_files,
            method="POST",
            read_only_effect=True,
            write_effect=False,
            can_provide_stock_write_warehouse_id="FALSE",
            status="ALREADY_PROBED_RETURNED_ZERO",
        ),
        # Forbidden write endpoints (must be listed)
        build_endpoint_inventory_entry(
            endpoint="/v1/product/import/stocks",
            found_in_code=v1_product_import_stocks_found,
            found_files=v1_product_import_stocks_files,
            method="POST",
            read_only_effect=False,  # WRITE endpoint
            write_effect=True,
            can_provide_stock_write_warehouse_id="FALSE",
            status="FORBIDDEN_WRITE_ENDPOINT",
        ),
        build_endpoint_inventory_entry(
            endpoint="/v2/products/stocks",
            found_in_code=v2_products_stocks_found,
            found_files=v2_products_stocks_files,
            method="POST",
            read_only_effect=False,  # WRITE endpoint
            write_effect=True,
            can_provide_stock_write_warehouse_id="FALSE",
            status="FORBIDDEN_WRITE_ENDPOINT",
        ),
        build_endpoint_inventory_entry(
            endpoint="/v2/products/stocks/import",
            found_in_code=v2_products_stocks_import_found,
            found_files=v2_products_stocks_import_files,
            method="POST",
            read_only_effect=False,  # WRITE endpoint
            write_effect=True,
            can_provide_stock_write_warehouse_id="FALSE",
            status="FORBIDDEN_WRITE_ENDPOINT",
        ),
    ]

    # Keyword inventory
    keyword_inventory = [
        {
            "keyword": "realFBS",
            "found_in_code": realfbs_keyword_found,
            "found_files": realfbs_keyword_files,
            "status": "STATIC_KEYWORD_FOUND",
        },
        {
            "keyword": "crossborder",
            "found_in_code": crossborder_keyword_found,
            "found_files": crossborder_keyword_files,
            "status": "STATIC_KEYWORD_FOUND",
        },
        {
            "keyword": "warehouse",
            "found_in_code": warehouse_keyword_found,
            "found_files": warehouse_keyword_files,
            "status": "STATIC_KEYWORD_FOUND",
        },
    ]

    # Return copy of known UI warehouses to avoid shared state mutation
    known_ui_warehouses_copy = [
        {
            "name": wh["name"],
            "ui_page_id": wh["ui_page_id"],
            "type": wh["type"],
            "status": wh["status"],
            "verified_stock_write_warehouse_id": wh["verified_stock_write_warehouse_id"],
        }
        for wh in KNOWN_UI_WAREHOUSES
    ]

    return {
        "version": VERSION,
        "mode": "static_inventory",
        "actual_ozon_call_made": False,
        "write_allowed": False,
        "stock_write_allowed": False,
        "credentials_read": False,
        "raw_response_persisted": False,
        "ozon_api_client_imported": False,  # This module does not import OzonAPIClient
        "ozon_api_client_instantiated": False,  # This module does not instantiate client
        "known_ui_warehouses": known_ui_warehouses_copy,
        "inventory_targets": INVENTORY_TARGETS,
        "endpoint_inventory": endpoint_inventory,
        "keyword_inventory": keyword_inventory,
        "candidate_next_probe": {
            "endpoint": "/v2/product/info/stocks-by-warehouse/fbs",
            "status": "NEEDS_PAYLOAD_CONTRACT_CONFIRMATION",
            "read_only_effect": True,
            "write_effect": False,
            "can_provide_stock_write_warehouse_id": "UNKNOWN_OR_CONDITIONAL",
        },
        "forbidden_endpoints": FORBIDDEN_WRITE_ENDPOINTS,
        "final_decision": "BLOCKED_WAITING_FOR_ENDPOINT_PAYLOAD_CONFIRMATION",
        "next_step": "PREPARE_READ_ONLY_STOCKS_BY_WAREHOUSE_FBS_CONTRACT",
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
            "no_ozon_api_client_import": True,  # This module does not import OzonAPIClient
        },
        "semantic_rules": {
            "ozon_api_client_not_imported": True,
            "ozon_api_client_not_instantiated": True,
            "no_credentials_read": True,
            "actual_ozon_call_made_false": True,
            "stock_write_allowed_false": True,
            "ui_page_id_1020005009688890_not_verified": True,
            "ui_page_id_1020005009700530_not_verified": True,
            "v2_products_stocks_forbidden": True,
            "price_publish_image_import_forbidden": True,
            "stocks_by_warehouse_fbs_candidate_not_ready": True,
            "product_38_visible_not_bypass_warehouse_blocker": True,
            "client_id_matches_not_bypass_warehouse_blocker": True,
            "no_raw_response_persist": True,
            "no_credentials_print": True,
            "inventory_blocked": True,
        },
    }


def validate_inventory_safety(inventory: dict[str, Any]) -> dict[str, Any]:
    """Validate inventory safety flags.

    Args:
        inventory: Inventory dict

    Returns:
        Validation result dict
    """
    errors = []

    if inventory.get("actual_ozon_call_made", True):
        errors.append("actual_ozon_call_made must be False")

    if inventory.get("stock_write_allowed", True):
        errors.append("stock_write_allowed must be False")

    if inventory.get("credentials_read", True):
        errors.append("credentials_read must be False")

    if inventory.get("raw_response_persisted", True):
        errors.append("raw_response_persisted must be False")

    if inventory.get("ozon_api_client_imported", True):
        errors.append("ozon_api_client_imported must be False")

    if inventory.get("ozon_api_client_instantiated", True):
        errors.append("ozon_api_client_instantiated must be False")

    # Check UI warehouses have verified_stock_write_warehouse_id=False
    for wh in inventory.get("known_ui_warehouses", []):
        if wh.get("verified_stock_write_warehouse_id", True):
            errors.append(f"UI warehouse {wh.get('name')} must have verified_stock_write_warehouse_id=False")

    # Check forbidden endpoints include /v2/products/stocks
    forbidden = inventory.get("forbidden_endpoints", [])
    if "/v2/products/stocks" not in forbidden:
        errors.append("forbidden_endpoints must include /v2/products/stocks")

    # Check endpoint inventory: no candidate with write_effect=True
    for entry in inventory.get("endpoint_inventory", []):
        if entry.get("status") not in ["FORBIDDEN_WRITE_ENDPOINT"]:
            if entry.get("write_effect", False):
                errors.append(f"candidate endpoint {entry.get('endpoint')} must have write_effect=False")

    safety = inventory.get("safety", {})
    for key in [
        "no_ozon_api_call",
        "no_stock_write",
        "no_credentials_print",
        "no_raw_response_persist",
        "no_ozon_api_client_import",
    ]:
        if not safety.get(key, False):
            errors.append(f"safety.{key} must be True")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
    }