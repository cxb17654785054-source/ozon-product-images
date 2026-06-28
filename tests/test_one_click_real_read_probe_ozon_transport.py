# -*- coding: utf-8 -*-
"""Tests for C8-C One-Click Real Read Probe Ozon Transport.

Test coverage (safety checks, no real Ozon calls in tests):
1. Authorization phrase must match
2. Endpoint must be /v3/product/info/list
3. HTTP method must be POST
4. Payload must be dict
5. Payload offer_id must be list
6. Payload must be single product
7. Payload must be Product 38
8. Forbidden payload fields blocked
9. Credentials not configured returns FAILED
10. Mocked success response
11. Mocked error response
12. Mocked empty response
13. Mocked identity mismatch
14. Never prints credentials
15. Never saves raw response
16. Never calls write endpoints
"""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.services.one_click_real_read_probe_ozon_transport import (
    OneClickRealReadProbeOzonTransport,
    PRODUCT_38_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    FORBIDDEN_WRITE_ENDPOINTS,
)


def make_valid_payload():
    """Create valid Product 38 payload."""
    return {"offer_id": [PRODUCT_38_OFFER_ID]}


def make_mocked_client(configured: bool = True):
    """Create mocked OzonAPIClient."""
    client = MagicMock()
    client.is_configured = MagicMock(return_value=configured)
    client._post = AsyncMock()
    return client


# === Test 1-4: Authorization and endpoint checks ===

@pytest.mark.asyncio
async def test_authorization_phrase_mismatch():
    """Test 1: Authorization phrase must match."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="wrong phrase",
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Authorization phrase mismatch" in result["reason"]


@pytest.mark.asyncio
async def test_endpoint_not_allowed():
    """Test 2: Endpoint must be /v3/product/info/list."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint="/v3/product/import",
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Endpoint not allowed" in result["reason"]


@pytest.mark.asyncio
async def test_http_method_not_allowed():
    """Test 3: HTTP method must be POST."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method="GET",
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "BLOCKED"
    assert "HTTP method not allowed" in result["reason"]


@pytest.mark.asyncio
async def test_forbidden_endpoint_blocked():
    """Test 4: Forbidden write endpoint blocked."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    for forbidden_endpoint in FORBIDDEN_WRITE_ENDPOINTS:
        # Change endpoint to forbidden one (even though it won't match ALLOWED_ENDPOINT)
        result = await transport.execute_read_probe(
            endpoint=forbidden_endpoint,
            http_method=ALLOWED_METHOD,
            payload=make_valid_payload(),
            authorization_phrase="授权执行 C8-B 只读探测",
        )

        # Should be blocked by endpoint check first (endpoint != ALLOWED_ENDPOINT)
        assert result["probe_status"] == "BLOCKED"


# === Test 5-9: Payload validation ===

@pytest.mark.asyncio
async def test_payload_not_dict():
    """Test 5: Payload must be dict."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload="not a dict",
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Payload must be dict" in result["reason"]


@pytest.mark.asyncio
async def test_payload_offer_id_not_list():
    """Test 6: Payload offer_id must be list."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={"offer_id": "PLATFORM-38"},
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "BLOCKED"
    assert "payload.offer_id must be list" in result["reason"]


@pytest.mark.asyncio
async def test_payload_multiple_products():
    """Test 7: Payload must be single product."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={"offer_id": ["PLATFORM-38", "PLATFORM-39"]},
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Only single product allowed" in result["reason"]


@pytest.mark.asyncio
async def test_payload_wrong_product():
    """Test 8: Payload must be Product 38."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={"offer_id": ["WRONG-PRODUCT"]},
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Only Product 38" in result["reason"]


@pytest.mark.asyncio
async def test_payload_forbidden_fields():
    """Test 9: Forbidden payload fields blocked."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    forbidden_fields = ["price", "stock", "warehouse", "images", "pictures", "publish"]

    for field in forbidden_fields:
        payload = make_valid_payload()
        payload[field] = "some value"

        result = await transport.execute_read_probe(
            endpoint=ALLOWED_ENDPOINT,
            http_method=ALLOWED_METHOD,
            payload=payload,
            authorization_phrase="授权执行 C8-B 只读探测",
        )

        assert result["probe_status"] == "BLOCKED"
        assert "Forbidden field" in result["reason"]


# === Test 10: Credentials check ===

@pytest.mark.asyncio
async def test_credentials_not_configured():
    """Test 10: Credentials not configured returns FAILED."""
    client = make_mocked_client(configured=False)
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "FAILED"
    assert "credentials not configured" in result["reason"]


# === Test 11-14: Mocked Ozon responses ===

@pytest.mark.asyncio
async def test_mocked_success_response():
    """Test 11: Mocked success response."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "sku": PRODUCT_38_SKU,
                    "visibility_details": {"has_price": True},
                    "stocks": {"coming": 10, "present": 5},
                    "status": {"state": "active"},
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "SUCCESS"
    assert result["product_found"] is True
    assert result["identity_matched"] is True
    assert result["ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID
    assert result["sku"] == PRODUCT_38_SKU
    assert result["raw_response_persisted"] is False
    assert result["write_calls_made"] is False


@pytest.mark.asyncio
async def test_mocked_error_response():
    """Test 12: Mocked error response."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {"error": "API error"}

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "FAILED"
    assert "Ozon API error" in result["reason"]


@pytest.mark.asyncio
async def test_mocked_empty_response():
    """Test 13: Mocked empty response."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {"result": {"items": []}}

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "SUCCESS"
    assert result["product_found"] is False
    assert "No products found" in result["reason"]


@pytest.mark.asyncio
async def test_mocked_identity_mismatch():
    """Test 14: Mocked identity mismatch."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "offer_id": "WRONG-OFFER",
                    "id": 999,
                    "sku": 888,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "FAILED"
    assert result["product_found"] is True
    assert result["identity_matched"] is False
    assert "Identity mismatch" in result["reason"]


# === Test 15-16: Safety guarantees ===

@pytest.mark.asyncio
async def test_never_prints_credentials():
    """Test 15: Transport never prints credentials."""
    # This is a design contract test
    # The transport uses OzonAPIClient which handles credentials
    # We verify that transport doesn't expose credentials in output

    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    # Verify no credentials in result
    result_str = str(result)
    assert "Client-Id" not in result_str
    assert "Api-Key" not in result_str
    assert "token" not in result_str.lower()


@pytest.mark.asyncio
async def test_never_saves_raw_response():
    """Test 16: Transport never saves raw response."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    # Verify raw_response_persisted is False
    assert result["raw_response_persisted"] is False

    # Verify no full response body in result
    assert "result" not in result or isinstance(result.get("result"), str)
    assert "items" not in result


# === Additional tests ===

@pytest.mark.asyncio
async def test_mocked_api_call_exception():
    """Test: Ozon API call exception."""
    client = make_mocked_client(configured=True)
    client._post.side_effect = Exception("Network error")

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["probe_status"] == "FAILED"
    assert "Ozon API call failed" in result["reason"]


@pytest.mark.asyncio
async def test_write_calls_made_false():
    """Test: write_calls_made always False."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["write_calls_made"] is False


@pytest.mark.asyncio
async def test_read_only_effect_true():
    """Test: read_only_effect always True."""
    client = make_mocked_client()

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["read_only_effect"] is True


@pytest.mark.asyncio
async def test_write_effect_false():
    """Test: write_effect always False."""
    client = make_mocked_client()

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",
    )

    assert result["write_effect"] is False


def test_constants_correct():
    """Test: Constants are correct."""
    assert PRODUCT_38_ID == 38
    assert PRODUCT_38_OFFER_ID == "PLATFORM-38"
    assert PRODUCT_38_OZON_PRODUCT_ID == 5178756010
    assert PRODUCT_38_SKU == 4805980873
    assert ALLOWED_ENDPOINT == "/v3/product/info/list"
    assert ALLOWED_METHOD == "POST"
    assert "/v3/product/import" in FORBIDDEN_WRITE_ENDPOINTS
    assert "/v2/product/stocks/import" in FORBIDDEN_WRITE_ENDPOINTS


@pytest.mark.asyncio
async def test_no_authorization_phrase():
    """Test: No authorization phrase."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_payload(),
        authorization_phrase=None,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Authorization phrase mismatch" in result["reason"]


@pytest.mark.asyncio
async def test_is_configured():
    """Test: is_configured method."""
    client = make_mocked_client(configured=True)
    transport = OneClickRealReadProbeOzonTransport(client)

    assert transport.is_configured() is True

    client_not_configured = make_mocked_client(configured=False)
    transport_not_configured = OneClickRealReadProbeOzonTransport(client_not_configured)

    assert transport_not_configured.is_configured() is False