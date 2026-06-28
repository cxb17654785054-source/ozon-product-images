# -*- coding: utf-8 -*-
"""C8-C.2 One-Click Real Read Probe Ozon Transport (product_id version).

Minimal transport for one-time real Ozon read-only probe.
This transport ONLY allows:
- endpoint: /v3/product/info/list
- http_method: POST
- payload: {"product_id": [5178756010]} (single Product 38)

Core principles:
- One-time use: Only for C8-C.2 single read probe
- Read-only: Only /v3/product/info/list allowed
- Single product: Only Product 38 (product_id=5178756010)
- No credentials print: Never log/print Client-Id/Api-Key
- No raw response persist: Only return summary
- Fail fast: Exit on any error, no retry with write endpoints
- No write operations: All write endpoints explicitly forbidden

This transport NEVER:
- Calls /v3/product/import, /v2/product/stocks/import, etc.
- Prints credentials
- Saves raw response
- Retries with fallback endpoints
- Batches multiple products
- Accepts offer_id payload (must use product_id)
"""
from __future__ import annotations

import logging
from typing import Any

from app.services.ozon_api import OzonAPIClient

logger = logging.getLogger(__name__)

# Product 38 locked identity
PRODUCT_38_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Allowed read-only endpoint
ALLOWED_ENDPOINT = "/v3/product/info/list"
ALLOWED_METHOD = "POST"

# Required authorization phrase for C8-C.2
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C8-C.1 product_id 只读探测"

# Forbidden write endpoints (never call)
FORBIDDEN_WRITE_ENDPOINTS = [
    "/v3/product/import",
    "/v2/product/stocks/import",
    "/v1/product/import/pictures",
    "/v2/product/price/update",
    "/v1/product/publish",
]

# Forbidden payload fields
FORBIDDEN_PAYLOAD_FIELDS = {"price", "stock", "warehouse", "images", "pictures", "publish"}


class OneClickRealReadProbeOzonTransport:
    """
    Minimal transport for one-time real Ozon read-only probe.

    Safety constraints:
    - Only allows /v3/product/info/list
    - Only allows single Product 38 query by product_id
    - Never prints credentials
    - Never saves raw response
    - Never calls write endpoints
    - Rejects offer_id payload (must use product_id)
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
        Execute one-time read-only probe for Product 38 by product_id.

        Safety checks:
        1. endpoint must be /v3/product/info/list
        2. http_method must be POST
        3. payload must only contain single Product 38 product_id
        4. authorization_phrase must match required phrase (C8-C.1)
        5. credentials must be configured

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

        # Check authorization phrase (C8-C.1 version)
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

        # BLOCK: offer_id payload is no longer allowed
        if "offer_id" in payload:
            return make_summary(
                "BLOCKED",
                "offer_id payload is not allowed for C8-C.2, use product_id instead",
            )

        # Check product_id in payload
        product_id_list = payload.get("product_id", [])
        if not isinstance(product_id_list, list):
            return make_summary(
                "BLOCKED",
                f"payload.product_id must be list, got {type(product_id_list).__name__}",
            )

        # Check single product
        if len(product_id_list) != 1:
            return make_summary(
                "BLOCKED",
                f"Only single product allowed, got {len(product_id_list)} product_ids",
            )

        # Check Product 38 identity
        if product_id_list[0] != PRODUCT_38_OZON_PRODUCT_ID:
            return make_summary(
                "BLOCKED",
                f"Only Product 38 (product_id={PRODUCT_38_OZON_PRODUCT_ID}) allowed, got {product_id_list[0]}",
            )

        # Check forbidden payload fields
        for field in FORBIDDEN_PAYLOAD_FIELDS:
            if field in payload:
                return make_summary(
                    "BLOCKED",
                    f"Forbidden field in payload: {field}",
                )

        # Check credentials configured
        if not self.is_configured():
            return make_summary(
                "FAILED",
                "Ozon API credentials not configured",
            )

        # Execute real Ozon API call
        try:
            # Use product_id parameter for /v3/product/info/list
            result = await self._client._post(
                "v3/product/info/list",
                {"product_id": product_id_list},
            )

            # Check for error
            if "error" in result:
                return make_summary(
                    "FAILED",
                    f"Ozon API error: {result['error']}",
                )

            # Extract summary from response
            return self._extract_summary(result)

        except Exception as e:
            logger.error("Ozon API call failed: %s", e)
            return make_summary(
                "FAILED",
                f"Ozon API call failed: {str(e)}",
            )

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

        # Check result structure
        result_list = response.get("result", {}).get("items", [])

        if not result_list:
            summary["reason"] = "No products found in response"
            return summary

        # Get first product
        product = result_list[0]

        # Extract fields
        offer_id = product.get("offer_id", "")
        ozon_product_id = product.get("id")
        sku = product.get("sku")

        summary["product_found"] = True
        summary["ozon_product_id"] = ozon_product_id
        summary["sku"] = sku

        # Check identity match
        identity_matched = (
            ozon_product_id == PRODUCT_38_OZON_PRODUCT_ID
            and sku == PRODUCT_38_SKU
        )
        summary["identity_matched"] = identity_matched

        if not identity_matched:
            summary["probe_status"] = "FAILED"
            summary["reason"] = (
                f"Identity mismatch: "
                f"expected ozon_product_id={PRODUCT_38_OZON_PRODUCT_ID}, sku={PRODUCT_38_SKU}; "
                f"got ozon_product_id={ozon_product_id}, sku={sku}"
            )
            return summary

        # Extract status fields
        visible = product.get("visibility_details", {}).get("has_price", False)
        has_stock = product.get("stocks", {}).get("coming", 0) > 0 or product.get("stocks", {}).get("present", 0) > 0
        archived = product.get("status", {}).get("state", "") == "archived"

        summary["visible"] = "true" if visible else "false"
        summary["has_stock"] = "true" if has_stock else "false"
        summary["archived"] = "true" if archived else "false"

        summary["reason"] = "Product 38 found and identity matched"

        return summary
