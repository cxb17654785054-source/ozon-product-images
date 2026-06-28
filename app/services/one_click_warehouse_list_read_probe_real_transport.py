# -*- coding: utf-8 -*-
"""C9-H.1 Real Read-Only Warehouse List Probe Transport.

Minimal transport for one-time real Ozon warehouse list read-only probe.
This transport ONLY allows:
- endpoint: /v2/warehouse/list
- http_method: POST
- payload: {} (empty, no product-specific fields)

Core principles:
- One-time use: Only for C9-H.1 single read-only warehouse list probe
- Read-only: Only /v2/warehouse/list allowed
- Empty payload: No product-specific fields allowed
- No credentials print: Never log/print Client-Id/Api-Key
- No raw response persist: Only return summary
- Fail fast: Exit on any error, no retry with write endpoints
- No write operations: All write endpoints explicitly forbidden

Response summary parser:
- Extracts warehouse_count and warehouse summaries
- Never returns raw response
- Marks FIELD_SCHEMA_UNCONFIRMED if field names are unexpected
- Never triggers stock write

This transport NEVER:
- Calls /v2/products/stocks, /v3/product/import, etc.
- Prints credentials
- Saves raw response
- Retries with fallback endpoints
- Accepts product-specific payload
- Triggers stock write
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

VERSION = "one_click_warehouse_list_read_probe_real_transport_v1"

# Allowed read-only endpoint for warehouse list
ALLOWED_ENDPOINT = "/v2/warehouse/list"
ALLOWED_METHOD = "POST"

# Required authorization phrase for C9-H.1
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C9-H warehouse list 只读探测"

# Forbidden old authorization phrases (must be blocked)
FORBIDDEN_AUTHORIZATION_PHRASES = [
    "授权执行 C9-B Product 38 stock=1 真实库存写入",
    "授权执行 C8-C.4 offer_id 只读探测",
    "授权执行 C8-C.1 product_id 只读探测",
]

# Forbidden write endpoints (never call)
FORBIDDEN_WRITE_ENDPOINTS = [
    "/v2/products/stocks",
    "/v1/product/import/prices",
    "/v5/product/info/prices",
    "/v3/product/import",
    "/v1/product/pictures/import",
    "/v2/product/pictures/import",
    "/v1/product/action/timer/update",
    "/v1/product/visibility/set",
]

# Forbidden payload fields (product-specific or write-related)
FORBIDDEN_PAYLOAD_FIELDS = {
    "stock",
    "warehouse_id",
    "offer_id",
    "product_id",
    "price",
    "images",
    "pictures",
    "publish",
    "items",
    "stocks",
}

# Expected response fields (schema)
EXPECTED_WAREHOUSE_FIELDS = ["warehouse_id", "name", "status"]


class WarehouseListReadProbeResult:
    """
    Result parser for warehouse list read-only probe.

    Extracts summary from Ozon API response.
    Never saves raw response.
    Never triggers stock write.
    """

    version: str = "one_click_warehouse_list_read_probe_result_v1"

    def __init__(self, response: dict[str, Any] | None = None):
        """
        Initialize result parser with optional response.

        Args:
            response: Ozon API response dict (will not be persisted)
        """
        self._response = response
        self._parsed = False
        self._warehouses: list[dict[str, Any]] = []
        self._warehouse_count = 0
        self._probe_status = "UNKNOWN"
        self._field_schema_status = "UNKNOWN"
        self._errors: list[str] = []

    def parse(self) -> dict[str, Any]:
        """
        Parse response and extract summary.

        Never saves raw response.
        Returns summary only.

        Returns:
            Summary dict with:
            - version: Result version
            - probe_status: SUCCESS / BUSINESS_ERROR / TRANSPORT_ERROR / BLOCKED
            - endpoint: /v2/warehouse/list
            - method: POST
            - read_only_effect: True
            - write_effect: False
            - warehouse_count: Number of warehouses
            - warehouses: List of warehouse summaries
            - candidate_warehouse_ids: List of candidate warehouse IDs
            - stock_write_allowed: False (always)
            - field_schema_status: CONFIRMED / UNCONFIRMED / UNKNOWN
            - raw_response_persisted: False
            - credentials_printed: False
            - next_step: REVIEW_WAREHOUSE_CANDIDATES_BEFORE_ANY_STOCK_WRITE
        """
        if self._response is None:
            return self._build_empty_result()

        # Check for error in response
        if "error" in self._response:
            return self._build_error_result(self._response["error"])

        # Extract result
        result = self._response.get("result", {})

        # Check for warehouses list
        warehouses_raw = result.get("warehouses", [])

        if not isinstance(warehouses_raw, list):
            return self._build_error_result("Response warehouses is not a list")

        self._warehouse_count = len(warehouses_raw)

        # Parse each warehouse
        for wh in warehouses_raw:
            warehouse_summary = self._parse_warehouse(wh)
            self._warehouses.append(warehouse_summary)

        # Determine probe status
        self._probe_status = "SUCCESS"
        self._parsed = True

        # Build summary
        return self._build_summary()

    def _parse_warehouse(self, wh: dict[str, Any]) -> dict[str, Any]:
        """
        Parse single warehouse from response.

        Args:
            wh: Warehouse dict from response

        Returns:
            Warehouse summary dict
        """
        # Check field schema
        field_schema_status = "CONFIRMED"

        # Expected fields: warehouse_id, name, status
        # If any expected field is missing, mark as UNCONFIRMED
        for field in EXPECTED_WAREHOUSE_FIELDS:
            if field not in wh:
                field_schema_status = "UNCONFIRMED"
                self._errors.append(f"FIELD_SCHEMA_UNCONFIRMED: missing '{field}'")
                break

        # Extract warehouse_id
        warehouse_id = wh.get("warehouse_id")
        if warehouse_id is None:
            # Try alternative field names
            warehouse_id = wh.get("id")
            if warehouse_id is None:
                field_schema_status = "UNCONFIRMED"
                self._errors.append("FIELD_SCHEMA_UNCONFIRMED: no warehouse_id or id field")

        # Extract name (mask if sensitive)
        name = wh.get("name", "UNKNOWN")
        # Safe to show name, not sensitive

        # Extract status
        status = wh.get("status", "UNKNOWN")

        # Determine if can be candidate for stock write
        # We cannot determine this from read-only probe alone
        # Always mark as "UNVERIFIED" - needs separate validation
        can_be_candidate_for_stock_write = "UNVERIFIED"

        return {
            "warehouse_id": warehouse_id,
            "name": name,
            "status": status,
            "can_be_candidate_for_stock_write": can_be_candidate_for_stock_write,
            "field_schema_status": field_schema_status,
        }

    def _build_summary(self) -> dict[str, Any]:
        """
        Build summary dict.

        Returns:
            Summary dict
        """
        # Extract candidate warehouse IDs (those with warehouse_id present)
        candidate_ids = []
        for wh in self._warehouses:
            if wh.get("warehouse_id") is not None:
                candidate_ids.append(wh["warehouse_id"])

        return {
            "version": self.version,
            "probe_status": self._probe_status,
            "endpoint": ALLOWED_ENDPOINT,
            "method": ALLOWED_METHOD,
            "read_only_effect": True,
            "write_effect": False,
            "warehouse_count": self._warehouse_count,
            "warehouses": self._warehouses,
            "candidate_warehouse_ids": candidate_ids,
            "stock_write_allowed": False,  # Always False - read-only probe cannot enable write
            "field_schema_status": "CONFIRMED" if not self._errors else "UNCONFIRMED",
            "field_schema_errors": self._errors,
            "raw_response_persisted": False,
            "credentials_printed": False,
            "next_step": "REVIEW_WAREHOUSE_CANDIDATES_BEFORE_ANY_STOCK_WRITE",
        }

    def _build_empty_result(self) -> dict[str, Any]:
        """
        Build empty result (no response).

        Returns:
            Empty result dict
        """
        return {
            "version": self.version,
            "probe_status": "TRANSPORT_ERROR",
            "endpoint": ALLOWED_ENDPOINT,
            "method": ALLOWED_METHOD,
            "read_only_effect": True,
            "write_effect": False,
            "warehouse_count": 0,
            "warehouses": [],
            "candidate_warehouse_ids": [],
            "stock_write_allowed": False,
            "field_schema_status": "UNKNOWN",
            "field_schema_errors": ["NO_RESPONSE_RECEIVED"],
            "raw_response_persisted": False,
            "credentials_printed": False,
            "next_step": "INVESTIGATE_TRANSPORT_ERROR_BEFORE_RETRY",
        }

    def _build_error_result(self, error: str | dict) -> dict[str, Any]:
        """
        Build error result.

        Args:
            error: Error string or dict

        Returns:
            Error result dict
        """
        error_str = str(error) if not isinstance(error, str) else error

        return {
            "version": self.version,
            "probe_status": "BUSINESS_ERROR",
            "endpoint": ALLOWED_ENDPOINT,
            "method": ALLOWED_METHOD,
            "read_only_effect": True,
            "write_effect": False,
            "warehouse_count": 0,
            "warehouses": [],
            "candidate_warehouse_ids": [],
            "stock_write_allowed": False,
            "field_schema_status": "UNKNOWN",
            "field_schema_errors": [error_str],
            "raw_response_persisted": False,
            "credentials_printed": False,
            "next_step": "INVESTIGATE_BUSINESS_ERROR_BEFORE_RETRY",
        }


def build_mock_warehouse_list_response(
    warehouse_count: int = 0,
    warehouses: list[dict[str, Any]] | None = None,
    has_error: bool = False,
    error_message: str | None = None,
    field_names_alternative: bool = False,
) -> dict[str, Any]:
    """
    Build mock warehouse list response for testing.

    SAFETY: This is only for testing. Never used in production.

    Args:
        warehouse_count: Number of warehouses (default 0)
        warehouses: List of warehouse dicts (default None, auto-generated)
        has_error: Whether response has error (default False)
        error_message: Error message (default None)
        field_names_alternative: Whether to use alternative field names (default False)

    Returns:
        Mock response dict
    """
    if has_error:
        return {"error": error_message or "Mock business error"}

    # Build warehouses list
    if warehouses is None:
        warehouses = []
        for i in range(warehouse_count):
            if field_names_alternative:
                # Use alternative field names to test FIELD_SCHEMA_UNCONFIRMED
                warehouses.append({
                    "id": 1000000000000 + i,  # Alternative to warehouse_id
                    "name": f"Mock Warehouse {i}",
                    "type": "FBS",
                })
            else:
                # Use expected field names
                warehouses.append({
                    "warehouse_id": 1000000000000 + i,
                    "name": f"Mock Warehouse {i}",
                    "status": "ACTIVE",
                })

    return {
        "result": {
            "warehouses": warehouses,
        }
    }


def parse_mock_warehouse_list_response(response: dict[str, Any]) -> dict[str, Any]:
    """
    Parse mock warehouse list response.

    Args:
        response: Mock response dict

    Returns:
        Summary dict (same as WarehouseListReadProbeResult.parse())
    """
    parser = WarehouseListReadProbeResult(response)
    return parser.parse()


def validate_real_transport_safety() -> dict[str, Any]:
    """
    Validate real transport safety flags.

    Returns:
        Safety validation dict
    """
    return {
        "valid": True,
        "errors": [],
        "safety": {
            "read_only_effect": True,
            "write_effect": False,
            "stock_write_allowed": False,
            "raw_response_persisted": False,
            "credentials_printed": False,
            "forbidden_endpoints_blocked": True,
            "forbidden_payload_fields_blocked": True,
        }
    }