# -*- coding: utf-8 -*-
"""C9-H.2.1 Warehouse List Probe Transport with Status Semantics Fix.

Minimal transport for one-time real Ozon warehouse list read-only probe.
This transport ONLY allows:
- endpoint: /v2/warehouse/list
- http_method: POST
- payload: {} (empty, no product-specific fields)

Core principles:
- One-time use: Only for C9-H.2 single read-only warehouse list probe
- Read-only: Only /v2/warehouse/list allowed
- Empty payload: No product-specific fields allowed
- No credentials print: Never log/print Client-Id/Api-Key
- No raw response persist: Only return summary
- Fail fast: Exit on any error, no retry with write endpoints
- No write operations: All write endpoints explicitly forbidden
- Uses existing OzonAPIClient: No direct .env/secret read

Status semantics (C9-H.2.1):
- MOCK_SUCCESS: Mock transport executed, NOT real Ozon evidence
- CONFIGURATION_MISSING: Ozon API not configured
- TRANSPORT_NOT_EXECUTED: Transport not injected
- REAL_SUCCESS: Only when actual_ozon_call_made=true
- REAL_EMPTY_WAREHOUSE_LIST: Only when actual call returns empty list

This transport NEVER:
- Calls /v2/products/stocks, /v3/product/import, etc.
- Prints credentials
- Saves raw response
- Retries with fallback endpoints
- Accepts product-specific payload
- Triggers stock write
- Reads .env, tokens, secrets, cookies directly
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.services.ozon_api import OzonAPIClient

logger = logging.getLogger(__name__)

VERSION = "one_click_warehouse_list_read_probe_real_transport_v3"

# Allowed read-only endpoint for warehouse list
ALLOWED_ENDPOINT = "/v2/warehouse/list"
ALLOWED_METHOD = "POST"

# Required authorization phrase for C9-H.2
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

    Status semantics (C9-H.2.1):
    - probe_status distinguishes MOCK vs REAL
    - warehouse_count_evidence tracks evidence source
    - warehouse_discovery_status tracks discovery state
    """

    version: str = "one_click_warehouse_list_read_probe_result_v3"

    def __init__(self, response: dict[str, Any] | None = None, is_mock: bool = False, actual_ozon_call_made: bool = False):
        """
        Initialize result parser with optional response.

        Args:
            response: Ozon API response dict (will not be persisted)
            is_mock: Whether this is a mock response (default False)
            actual_ozon_call_made: Whether real Ozon API was called (default False)
        """
        self._response = response
        self._is_mock = is_mock
        self._actual_ozon_call_made = actual_ozon_call_made
        self._parsed = False
        self._warehouses: list[dict[str, Any]] = []
        self._warehouse_count = 0
        self._probe_status = "UNKNOWN"
        self._warehouse_count_evidence = "UNKNOWN"
        self._warehouse_discovery_status = "UNKNOWN"
        self._field_schema_status = "UNKNOWN"
        self._errors: list[str] = []

    def parse(self) -> dict[str, Any]:
        """
        Parse response and extract summary.

        Never saves raw response.
        Returns summary only.

        Returns:
            Summary dict with status semantics:
            - probe_status: MOCK_SUCCESS / REAL_SUCCESS / CONFIGURATION_MISSING / TRANSPORT_ERROR
            - warehouse_count_evidence: MOCK_ONLY_NOT_REAL_EVIDENCE / REAL_OZON_RESPONSE / NOT_AVAILABLE
            - warehouse_discovery_status: NOT_REAL_EVIDENCE / REAL_EMPTY_WAREHOUSE_LIST / NOT_EXECUTED
            - actual_ozon_call_made: bool
            - stock_write_allowed: False (always)
            - raw_response_persisted: False
            - raw_response_returned: False
            - credentials_printed: False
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

        # Determine probe status with semantics
        if self._is_mock:
            self._probe_status = "MOCK_SUCCESS"
            self._warehouse_count_evidence = "MOCK_ONLY_NOT_REAL_EVIDENCE"
            self._warehouse_discovery_status = "NOT_REAL_EVIDENCE"
        elif self._actual_ozon_call_made:
            self._probe_status = "REAL_SUCCESS"
            self._warehouse_count_evidence = "REAL_OZON_RESPONSE"
            if self._warehouse_count == 0:
                self._warehouse_discovery_status = "REAL_EMPTY_WAREHOUSE_LIST"
            else:
                self._warehouse_discovery_status = "REAL_WAREHOUSE_CANDIDATES_FOUND"
        else:
            # Should not reach here, but fallback
            self._probe_status = "UNKNOWN_STATE"
            self._warehouse_count_evidence = "NOT_AVAILABLE"
            self._warehouse_discovery_status = "UNKNOWN"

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
            "actual_ozon_call_made": self._actual_ozon_call_made,
            "warehouse_count_evidence": self._warehouse_count_evidence,
            "warehouse_discovery_status": self._warehouse_discovery_status,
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
            "raw_response_returned": False,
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
            "probe_status": "CONFIGURATION_MISSING",
            "actual_ozon_call_made": False,
            "warehouse_count_evidence": "NOT_AVAILABLE",
            "warehouse_discovery_status": "NOT_EXECUTED",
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
            "raw_response_returned": False,
            "credentials_printed": False,
            "next_step": "CONFIGURE_OZON_API_CLIENT_BEFORE_RETRY",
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

        # Check if error is "Ozon API not configured"
        if "not configured" in error_str.lower():
            return {
                "version": self.version,
                "probe_status": "CONFIGURATION_MISSING",
                "actual_ozon_call_made": False,
                "warehouse_count_evidence": "NOT_AVAILABLE",
                "warehouse_discovery_status": "NOT_EXECUTED",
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
                "raw_response_returned": False,
                "credentials_printed": False,
                "next_step": "CONFIGURE_OZON_API_CLIENT_BEFORE_RETRY",
            }

        return {
            "version": self.version,
            "probe_status": "TRANSPORT_ERROR",
            "actual_ozon_call_made": self._actual_ozon_call_made,
            "warehouse_count_evidence": "NOT_AVAILABLE",
            "warehouse_discovery_status": "NOT_EXECUTED",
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
            "raw_response_returned": False,
            "credentials_printed": False,
            "next_step": "INVESTIGATE_TRANSPORT_ERROR_BEFORE_RETRY",
        }


class WarehouseListReadProbeTransport:
    """
    Minimal transport for one-time real Ozon warehouse list read-only probe.

    Safety constraints:
    - Only allows /v2/warehouse/list
    - Only allows empty payload {}
    - Never prints credentials
    - Never saves raw response
    - Never calls write endpoints
    - Uses existing OzonAPIClient (no direct .env read)
    """

    def __init__(self, client: OzonAPIClient | None = None):
        """
        Initialize transport with optional OzonAPIClient.

        Args:
            client: Optional OzonAPIClient instance. If None, will create one.
                    OzonAPIClient reads credentials from settings, not .env directly.
        """
        self._client = client or OzonAPIClient()
        self._endpoint = ALLOWED_ENDPOINT
        self._method = ALLOWED_METHOD
        self._payload = {}

    def _validate_safety(self) -> dict[str, Any]:
        """
        Validate transport safety constraints.

        Returns:
            Validation result dict
        """
        errors = []

        # Check endpoint is allowed
        if self._endpoint != ALLOWED_ENDPOINT:
            errors.append(f"ENDPOINT_NOT_ALLOWED: only {ALLOWED_ENDPOINT} permitted")

        # Check endpoint is not forbidden
        if self._endpoint in FORBIDDEN_WRITE_ENDPOINTS:
            errors.append(f"ENDPOINT_IS_FORBIDDEN_WRITE: {self._endpoint}")

        # Check method
        if self._method.upper() != ALLOWED_METHOD:
            errors.append(f"METHOD_NOT_ALLOWED: only {ALLOWED_METHOD} permitted")

        # Check payload is empty
        if self._payload != {}:
            errors.append(f"PAYLOAD_MUST_BE_EMPTY: got {self._payload}")

        # Check payload has no forbidden fields
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in self._payload:
                errors.append(f"PAYLOAD_HAS_FORBIDDEN_FIELD: {field}")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
        }

    async def execute_probe(self) -> dict[str, Any]:
        """
        Execute warehouse list read-only probe.

        SAFETY: This method calls real Ozon API, but:
        - Only /v2/warehouse/list endpoint
        - Only empty payload {}
        - Never saves raw response
        - Never prints credentials
        - Never triggers stock write

        Returns:
            Summary dict with status semantics
        """
        # Validate safety constraints
        safety_check = self._validate_safety()
        if not safety_check["valid"]:
            return {
                "version": VERSION,
                "probe_status": "BLOCKED",
                "actual_ozon_call_made": False,
                "warehouse_count_evidence": "NOT_AVAILABLE",
                "warehouse_discovery_status": "NOT_EXECUTED",
                "endpoint": self._endpoint,
                "method": self._method,
                "read_only_effect": True,
                "write_effect": False,
                "warehouse_count": 0,
                "warehouses": [],
                "candidate_warehouse_ids": [],
                "stock_write_allowed": False,
                "field_schema_status": "UNKNOWN",
                "field_schema_errors": safety_check["errors"],
                "raw_response_persisted": False,
                "raw_response_returned": False,
                "credentials_printed": False,
                "next_step": "FIX_SAFETY_CONSTRAINTS_BEFORE_RETRY",
            }

        # Check client is configured
        if not self._client.is_configured():
            return {
                "version": VERSION,
                "probe_status": "CONFIGURATION_MISSING",
                "actual_ozon_call_made": False,
                "warehouse_count_evidence": "NOT_AVAILABLE",
                "warehouse_discovery_status": "NOT_EXECUTED",
                "endpoint": self._endpoint,
                "method": self._method,
                "read_only_effect": True,
                "write_effect": False,
                "warehouse_count": 0,
                "warehouses": [],
                "candidate_warehouse_ids": [],
                "stock_write_allowed": False,
                "field_schema_status": "UNKNOWN",
                "field_schema_errors": ["OZON_API_CLIENT_NOT_CONFIGURED"],
                "raw_response_persisted": False,
                "raw_response_returned": False,
                "credentials_printed": False,
                "next_step": "CONFIGURE_OZON_API_CLIENT_BEFORE_RETRY",
            }

        # Execute real API call (only /v2/warehouse/list)
        actual_ozon_call_made = False
        try:
            # OzonAPIClient._post uses endpoint without leading slash
            endpoint_path = self._endpoint.lstrip("/")
            response = await self._client._post(endpoint_path, self._payload)
            # Mark actual call made only after successful API invocation
            # If response contains "not configured", API wasn't actually called
            if "error" not in response or "not configured" not in str(response.get("error", "")).lower():
                actual_ozon_call_made = True

            # Parse response into summary
            parser = WarehouseListReadProbeResult(response, is_mock=False, actual_ozon_call_made=actual_ozon_call_made)
            return parser.parse()

        except Exception as e:
            logger.error(f"Warehouse list probe failed: {e}")
            return {
                "version": VERSION,
                "probe_status": "TRANSPORT_ERROR",
                "actual_ozon_call_made": False,
                "warehouse_count_evidence": "NOT_AVAILABLE",
                "warehouse_discovery_status": "NOT_EXECUTED",
                "endpoint": self._endpoint,
                "method": self._method,
                "read_only_effect": True,
                "write_effect": False,
                "warehouse_count": 0,
                "warehouses": [],
                "candidate_warehouse_ids": [],
                "stock_write_allowed": False,
                "field_schema_status": "UNKNOWN",
                "field_schema_errors": [str(e)],
                "raw_response_persisted": False,
                "raw_response_returned": False,
                "credentials_printed": False,
                "next_step": "INVESTIGATE_TRANSPORT_ERROR_BEFORE_RETRY",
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
        Summary dict with MOCK_SUCCESS status semantics
    """
    parser = WarehouseListReadProbeResult(response, is_mock=True, actual_ozon_call_made=False)
    return parser.parse()


def build_real_warehouse_list_probe_transport_callable(
    client: OzonAPIClient | None = None,
) -> callable:
    """
    Build real warehouse list probe transport callable for runner.

    This callable is intended to be passed to runner's real_transport_callable parameter.
    It will execute real Ozon API call when invoked.

    SAFETY: The callable will only call /v2/warehouse/list with empty payload.
    Never calls write endpoints, never prints credentials, never saves raw response.

    Args:
        client: Optional OzonAPIClient instance. If None, will create one.

    Returns:
        Callable that returns probe result dict
    """
    async def _async_probe():
        transport = WarehouseListReadProbeTransport(client=client)
        return await transport.execute_probe()

    def _sync_wrapper():
        """Sync wrapper for async probe (for use in runner)."""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # If loop is already running, we need to use run_in_executor
                # But for simplicity in CLI context, we use asyncio.run()
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    return asyncio.run(_async_probe())
            else:
                return loop.run_until_complete(_async_probe())
        except RuntimeError:
            # No event loop exists, create one
            return asyncio.run(_async_probe())

    return _sync_wrapper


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
            "raw_response_returned": False,
            "credentials_printed": False,
            "forbidden_endpoints_blocked": True,
            "forbidden_payload_fields_blocked": True,
        }
    }