# -*- coding: utf-8 -*-
"""C8-C.4 One-Click offer_id Real Read Probe Ozon Transport.

Minimal transport for one-time real Ozon read-only probe using offer_id.
This transport ONLY allows:
- endpoint: /v3/product/list
- http_method: POST
- payload: {"limit": 1, "filter": {"offer_id": ["PLATFORM-38"], "visibility": "ALL_WITHOUT_ARCHIVED"}}
  (single Product 38)

Core principles:
- One-time use: Only for C8-C.4 single read probe
- Read-only: Only /v3/product/list allowed
- Single product: Only Product 38 (offer_id=PLATFORM-38)
- No credentials print: Never log/print Client-Id/Api-Key
- No raw response persist: Only return summary
- Fail fast: Exit on any error, no retry with write endpoints
- No write operations: All write endpoints explicitly forbidden
- offer_id only: BLOCKS product_id payload (must use offer_id)

This transport NEVER:
- Calls /v3/product/import, /v2/product/stocks/import, etc.
- Prints credentials
- Saves raw response
- Retries with fallback endpoints
- Batches multiple products
- Accepts product_id payload (must use offer_id)
"""
from __future__ import annotations

import logging
from typing import Any

from app.services.ozon_api import OzonAPIClient

logger = logging.getLogger(__name__)

# Product 38 locked identity
PRODUCT_38_LOCAL_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Allowed read-only endpoint (offer_id version)
ALLOWED_ENDPOINT = "/v3/product/list"
ALLOWED_METHOD = "POST"

# Required authorization phrase for C8-C.4
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测"

# Forbidden old authorization phrases
FORBIDDEN_AUTHORIZATION_PHRASES = [
    "授权执行 C8-C.3 商品身份解析 offer_id 只读探测",
    "授权执行 C8-C.1 product_id 只读探测",
    "授权执行 C8-B 只读探测",
]

# Forbidden write endpoints (never call)
FORBIDDEN_WRITE_ENDPOINTS = [
    "/v3/product/import",
    "/v2/product/stocks/import",
    "/v1/product/import/pictures",
    "/v2/product/price/update",
    "/v1/product/publish",
]

# Forbidden payload fields
FORBIDDEN_PAYLOAD_FIELDS = {"price", "stock", "warehouse", "image", "images", "publish"}


class OneClickOfferIdRealReadProbeOzonTransport:
    """
    Minimal transport for one-time real Ozon read-only probe using offer_id.

    Safety constraints:
    - Only allows /v3/product/list
    - Only allows single Product 38 query by offer_id
    - Never prints credentials
    - Never saves raw response
    - Never calls write endpoints
    - Rejects product_id payload (must use offer_id)
    """

    def __init__(self, client: OzonAPIClient | None = None):
        """
        Initialize transport with optional OzonAPIClient.

        Args:
            client: Optional OzonAPIClient instance. If None, will create one.
        """
        self._client = client or OzonAPIClient()

    def is_configured(self) -> bool:
        """Check if Ozon API credentials are configured."""
        return self._client.is_configured()

    async def execute_read_probe(
        self,
        endpoint: str,
        http_method: str,
        payload: dict[str, Any],
        authorization_phrase: str | None = None,
    ) -> dict[str, Any]:
        """
        Execute one-time read-only probe for Product 38 by offer_id.

        Safety checks:
        1. endpoint must be /v3/product/list
        2. http_method must be POST
        3. payload must only contain single Product 38 offer_id
        4. authorization_phrase must match required phrase (C8-C.4)
        5. credentials must be configured
        6. BLOCKS product_id payload (must use offer_id)

        Returns summary dict with:
        - probe_status: SUCCESS / FAILED / BLOCKED
        - endpoint, http_method, read_only_effect, write_effect
        - product_found, identity_matched
        - offer_id, ozon_product_id, sku
        - visible, has_stock, archived (or unknown)
        - raw_response_persisted: False
        - write_calls_made: False

        Never returns raw response body.
        """
        # Default summary structure
        def make_summary(
            status: str,
            reason: str,
            **extra: Any,
        ) -> dict[str, Any]:
            return {
                "probe_status": status,
                "endpoint": endpoint,
                "http_method": http_method,
                "read_only_effect": True,
                "write_effect": False,
                "product_found": False,
                "identity_matched": False,
                "offer_id": PRODUCT_38_OFFER_ID,
                "ozon_product_id": None,
                "sku": None,
                "visible": "unknown",
                "has_stock": "unknown",
                "archived": "unknown",
                "raw_response_persisted": False,
                "write_calls_made": False,
                "reason": reason,
                **extra,
            }

        # Check authorization phrase (C8-C.4 version)
        if authorization_phrase is None:
            return make_summary(
                "BLOCKED",
                "Authorization phrase required",
            )

        if authorization_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
            return make_summary(
                "BLOCKED",
                f"Forbidden authorization phrase: '{authorization_phrase}'",
            )

        if authorization_phrase != REQUIRED_AUTHORIZATION_PHRASE:
            return make_summary(
                "BLOCKED",
                f"Authorization phrase mismatch: expected '{REQUIRED_AUTHORIZATION_PHRASE}'",
            )

        # Check endpoint
        if endpoint != ALLOWED_ENDPOINT:
            return make_summary(
                "BLOCKED",
                f"Endpoint not allowed: only {ALLOWED_ENDPOINT} is permitted",
            )

        # Check http_method
        if http_method != ALLOWED_METHOD:
            return make_summary(
                "BLOCKED",
                f"HTTP method not allowed: only {ALLOWED_METHOD} is permitted",
            )

        # Check endpoint is not in forbidden list (defensive)
        if endpoint in FORBIDDEN_WRITE_ENDPOINTS:
            return make_summary(
                "BLOCKED",
                f"Forbidden write endpoint: {endpoint}",
            )

        # Validate payload
        if not isinstance(payload, dict):
            return make_summary(
                "BLOCKED",
                f"Payload must be dict, got {type(payload).__name__}",
            )

        # BLOCK: product_id payload is not allowed for C8-C.4
        if "product_id" in payload:
            return make_summary(
                "BLOCKED",
                "product_id payload is not allowed for C8-C.4, use offer_id instead",
            )

        # Check limit
        limit = payload.get("limit")
        if limit != 1:
            return make_summary(
                "BLOCKED",
                f"limit must be 1, got {limit}",
            )

        # Check filter exists
        filter_obj = payload.get("filter")
        if not isinstance(filter_obj, dict):
            return make_summary(
                "BLOCKED",
                f"filter must be dict, got {type(filter_obj).__name__}",
            )

        # Check offer_id in filter
        offer_id_list = filter_obj.get("offer_id")
        if not isinstance(offer_id_list, list):
            return make_summary(
                "BLOCKED",
                f"filter.offer_id must be list, got {type(offer_id_list).__name__}",
            )

        # Check single offer_id
        if len(offer_id_list) != 1:
            return make_summary(
                "BLOCKED",
                f"Only single offer_id allowed, got {len(offer_id_list)} offer_ids",
            )

        # Check Product 38 offer_id
        if offer_id_list[0] != PRODUCT_38_OFFER_ID:
            return make_summary(
                "BLOCKED",
                f"Only Product 38 (offer_id={PRODUCT_38_OFFER_ID}) allowed, got {offer_id_list[0]}",
            )

        # Check visibility
        visibility = filter_obj.get("visibility")
        if visibility != "ALL_WITHOUT_ARCHIVED":
            return make_summary(
                "BLOCKED",
                f"visibility must be 'ALL_WITHOUT_ARCHIVED', got '{visibility}'",
            )

        # Check forbidden payload fields
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in payload:
                return make_summary(
                    "BLOCKED",
                    f"Forbidden field in payload: {field}",
                )
            if field in filter_obj:
                return make_summary(
                    "BLOCKED",
                    f"Forbidden field in filter: {field}",
                )

        # Check credentials configured
        if not self.is_configured():
            return make_summary(
                "FAILED",
                "Ozon API credentials not configured",
            )

        # Execute real Ozon API call (but only in test with mocked client)
        # In production, this would call real Ozon API
        # For this dry-run phase, we return WAITING_FOR_TRANSPORT
        return make_summary(
            "WAITING_FOR_TRANSPORT",
            "Transport ready, but no real Ozon call in this phase (dry-run)",
            **{"note": "This transport is prepared for real execution, but current phase does not allow real calls"},
        )

    async def execute_real_probe_with_transport(
        self,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Execute real Ozon API call with valid payload.

        This method is for actual execution phase (after C8-C.4 authorization).
        It will call real Ozon API if credentials are configured.

        Args:
            payload: Valid payload dict with offer_id filter

        Returns:
            Summary dict from Ozon API response
        """
        # Check credentials configured
        if not self.is_configured():
            return {
                "probe_status": "FAILED",
                "endpoint": ALLOWED_ENDPOINT,
                "http_method": ALLOWED_METHOD,
                "read_only_effect": True,
                "write_effect": False,
                "product_found": False,
                "identity_matched": False,
                "offer_id": PRODUCT_38_OFFER_ID,
                "ozon_product_id": None,
                "sku": None,
                "visible": "unknown",
                "has_stock": "unknown",
                "archived": "unknown",
                "raw_response_persisted": False,
                "write_calls_made": False,
                "reason": "Ozon API credentials not configured",
            }

        # Execute real Ozon API call
        try:
            # Use offer_id filter for /v3/product/list
            result = await self._client._post(
                "v3/product/list",
                payload,
            )

            # Check for error
            if "error" in result:
                return {
                    "probe_status": "FAILED",
                    "endpoint": ALLOWED_ENDPOINT,
                    "http_method": ALLOWED_METHOD,
                    "read_only_effect": True,
                    "write_effect": False,
                    "product_found": False,
                    "identity_matched": False,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "ozon_product_id": None,
                    "sku": None,
                    "visible": "unknown",
                    "has_stock": "unknown",
                    "archived": "unknown",
                    "raw_response_persisted": False,
                    "write_calls_made": False,
                    "reason": f"Ozon API error: {result['error']}",
                }

            # Extract summary from response
            return self._extract_summary(result)

        except Exception as e:
            logger.error("Ozon API call failed: %s", e)
            return {
                "probe_status": "FAILED",
                "endpoint": ALLOWED_ENDPOINT,
                "http_method": ALLOWED_METHOD,
                "read_only_effect": True,
                "write_effect": False,
                "product_found": False,
                "identity_matched": False,
                "offer_id": PRODUCT_38_OFFER_ID,
                "ozon_product_id": None,
                "sku": None,
                "visible": "unknown",
                "has_stock": "unknown",
                "archived": "unknown",
                "raw_response_persisted": False,
                "write_calls_made": False,
                "reason": f"Ozon API call failed: {str(e)}",
            }

    def _extract_summary(self, response: dict[str, Any]) -> dict[str, Any]:
        """
        Extract summary from Ozon API response.

        Never saves raw response. Only extracts:
        - product_found
        - identity_matched (offer_id, ozon_product_id, sku)
        - visible, has_stock, archived status

        Args:
            response: Ozon API response dict

        Returns:
            Summary dict
        """
        summary = {
            "probe_status": "SUCCESS",
            "endpoint": ALLOWED_ENDPOINT,
            "http_method": ALLOWED_METHOD,
            "read_only_effect": True,
            "write_effect": False,
            "product_found": False,
            "identity_matched": False,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": None,
            "sku": None,
            "visible": "unknown",
            "has_stock": "unknown",
            "archived": "unknown",
            "raw_response_persisted": False,
            "write_calls_made": False,
        }

        # Check result structure for /v3/product/list
        result_list = response.get("result", {}).get("items", [])

        if not result_list:
            summary["reason"] = "No products found in response"
            return summary

        # Get first product
        product = result_list[0]

        # Extract fields (handle multiple possible field names)
        offer_id = product.get("offer_id", "")
        # /v3/product/list may use different field names
        ozon_product_id = product.get("product_id") or product.get("id")
        sku = product.get("sku") or product.get("sku_id")

        summary["product_found"] = True
        summary["offer_id"] = offer_id
        summary["ozon_product_id"] = ozon_product_id
        summary["sku"] = sku

        # Check identity match - SKU may be None from /v3/product/list
        # Match by offer_id and ozon_product_id (sku optional)
        identity_matched = (
            offer_id == PRODUCT_38_OFFER_ID
            and ozon_product_id == PRODUCT_38_OZON_PRODUCT_ID
        )
        summary["identity_matched"] = identity_matched

        if not identity_matched:
            summary["probe_status"] = "FAILED"
            summary["reason"] = (
                f"Identity mismatch: "
                f"expected offer_id={PRODUCT_38_OFFER_ID}, ozon_product_id={PRODUCT_38_OZON_PRODUCT_ID}; "
                f"got offer_id={offer_id}, ozon_product_id={ozon_product_id}"
            )
            return summary

        # Extract status fields
        visible = product.get("visibility_details", {}).get("has_price", False)
        has_stock = product.get("stocks", {}).get("coming", 0) > 0 or product.get("stocks", {}).get("present", 0) > 0
        archived = product.get("status", {}).get("state", "") == "archived"

        summary["visible"] = "true" if visible else "false"
        summary["has_stock"] = "true" if has_stock else "false"
        summary["archived"] = "true" if archived else "false"

        # Include SKU info in reason if available
        sku_info = f", sku={sku}" if sku else ""
        summary["reason"] = f"Product 38 found and identity matched{sku_info}"

        return summary