# -*- coding: utf-8 -*-
"""Tests for C8-C.2 One-Click Real Read Probe Ozon Transport (product_id version).

Test coverage (safety checks, no real Ozon calls in tests):
1. payload 必须是 {"product_id": [5178756010]}
2. offer_id payload 被 BLOCKED
3. 混合 offer_id + product_id 被 BLOCKED
4. 多个 product_id 被 BLOCKED
5. product_id 不是 5178756010 被 BLOCKED
6. endpoint 不是 /v3/product/info/list 被 BLOCKED
7. method 不是 POST 被 BLOCKED
8. write_effect=true 被 BLOCKED（通过 forbidden endpoint 测试）
9. raw response 不保存
10. 不输出 raw response
11. 不调用写接口
12. 不打印 credentials（凭据）
13. 未授权不执行
14. 授权句必须是 "授权执行 C8-C.1 product_id 只读探测"
15. 旧授权句不能通过
16. fake transport（假传输层）收到的 payload 是 product_id
17. fake transport 只被调用一次
"""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.services.one_click_real_read_probe_ozon_transport import (
    OneClickRealReadProbeOzonTransport,
    REQUIRED_AUTHORIZATION_PHRASE,
    PRODUCT_38_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    FORBIDDEN_WRITE_ENDPOINTS,
)


def make_valid_product_id_payload():
    """Create valid Product 38 product_id payload."""
    return {"product_id": [PRODUCT_38_OZON_PRODUCT_ID]}


def make_mocked_client(configured: bool = True):
    """Create mocked OzonAPIClient."""
    client = MagicMock()
    client.is_configured = MagicMock(return_value=configured)
    client._post = AsyncMock()
    return client


# === Test 1: payload 必须是 product_id ===

@pytest.mark.asyncio
async def test_valid_product_id_payload():
    """Test 1: payload 必须是 {"product_id": [5178756010]}."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "SUCCESS"
    # Verify _post was called with product_id
    client._post.assert_called_once()
    call_args = client._post.call_args
    assert call_args[0][0] == "v3/product/info/list"
    assert call_args[0][1] == {"product_id": [PRODUCT_38_OZON_PRODUCT_ID]}


# === Test 2: offer_id payload 被 BLOCKED ===

@pytest.mark.asyncio
async def test_offer_id_payload_blocked():
    """Test 2: offer_id payload 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={"offer_id": [PRODUCT_38_OFFER_ID]},
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "offer_id payload is not allowed" in result["reason"]


# === Test 3: 混合 offer_id + product_id 被 BLOCKED ===

@pytest.mark.asyncio
async def test_mixed_offer_id_and_product_id_blocked():
    """Test 3: 混合 offer_id + product_id 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "offer_id": [PRODUCT_38_OFFER_ID],
            "product_id": [PRODUCT_38_OZON_PRODUCT_ID],
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Should be BLOCKED by offer_id check first
    assert result["probe_status"] == "BLOCKED"
    assert "offer_id payload is not allowed" in result["reason"]


# === Test 4: 多个 product_id 被 BLOCKED ===

@pytest.mark.asyncio
async def test_multiple_product_ids_blocked():
    """Test 4: 多个 product_id 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={"product_id": [PRODUCT_38_OZON_PRODUCT_ID, 999]},
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Only single product allowed" in result["reason"]


# === Test 5: product_id 不是 5178756010 被 BLOCKED ===

@pytest.mark.asyncio
async def test_wrong_product_id_blocked():
    """Test 5: product_id 不是 5178756010 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={"product_id": [999]},
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Only Product 38" in result["reason"]


# === Test 6: endpoint 不是 /v3/product/info/list 被 BLOCKED ===

@pytest.mark.asyncio
async def test_wrong_endpoint_blocked():
    """Test 6: endpoint 不是 /v3/product/info/list 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint="/v3/product/import",
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Endpoint not allowed" in result["reason"]


# === Test 7: method 不是 POST 被 BLOCKED ===

@pytest.mark.asyncio
async def test_wrong_method_blocked():
    """Test 7: method 不是 POST 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method="GET",
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "HTTP method not allowed" in result["reason"]


# === Test 8: forbidden endpoint blocked ===

@pytest.mark.asyncio
async def test_forbidden_write_endpoints_blocked():
    """Test 8: Forbidden write endpoints blocked."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    for forbidden_endpoint in FORBIDDEN_WRITE_ENDPOINTS:
        result = await transport.execute_read_probe(
            endpoint=forbidden_endpoint,
            http_method=ALLOWED_METHOD,
            payload=make_valid_product_id_payload(),
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )

        assert result["probe_status"] == "BLOCKED"


# === Test 9-10: raw response 不保存/不输出 ===

@pytest.mark.asyncio
async def test_raw_response_not_saved():
    """Test 9: raw response 不保存."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["raw_response_persisted"] is False
    assert "result" not in result or isinstance(result.get("result"), str)
    assert "items" not in result


@pytest.mark.asyncio
async def test_raw_response_not_in_output():
    """Test 10: 不输出 raw response."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    result_str = str(result)
    assert "result" not in result_str or "items" not in result_str


# === Test 11: 不调用写接口 ===

@pytest.mark.asyncio
async def test_no_write_calls():
    """Test 11: 不调用写接口."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["write_calls_made"] is False
    # Verify only one call made
    client._post.assert_called_once()


# === Test 12: 不打印 credentials ===

@pytest.mark.asyncio
async def test_no_credentials_print():
    """Test 12: 不打印 credentials（凭据）."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    result_str = str(result)
    assert "Client-Id" not in result_str
    assert "Api-Key" not in result_str
    assert "token" not in result_str.lower()


# === Test 13: 未授权不执行 ===

@pytest.mark.asyncio
async def test_no_authorization_no_execution():
    """Test 13: 未授权不执行."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=None,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Authorization phrase mismatch" in result["reason"]
    # Verify _post was never called
    client._post.assert_not_called()


# === Test 14: 授权句必须匹配 ===

@pytest.mark.asyncio
async def test_authorization_phrase_must_match():
    """Test 14: 授权句必须是固定短语."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase="wrong phrase",
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Authorization phrase mismatch" in result["reason"]


# === Test 15: 旧授权句不能通过 ===

@pytest.mark.asyncio
async def test_old_authorization_phrase_rejected():
    """Test 15: 旧授权句不能通过."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase="授权执行 C8-B 只读探测",  # Old phrase
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Authorization phrase mismatch" in result["reason"]


# === Test 16: fake transport 收到正确的 product_id ===

@pytest.mark.asyncio
async def test_fake_transport_receives_product_id():
    """Test 16: fake transport（假传输层）收到的 payload 是 product_id."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Verify payload sent to OzonAPIClient
    call_args = client._post.call_args
    assert call_args[0][1] == {"product_id": [PRODUCT_38_OZON_PRODUCT_ID]}


# === Test 17: fake transport 只被调用一次 ===

@pytest.mark.asyncio
async def test_fake_transport_called_once():
    """Test 17: fake transport 只被调用一次."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Verify only one call
    client._post.assert_called_once()


# === Additional tests ===

@pytest.mark.asyncio
async def test_mocked_success_response():
    """Test: Mocked success response."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "SUCCESS"
    assert result["product_found"] is True
    assert result["identity_matched"] is True


@pytest.mark.asyncio
async def test_mocked_error_response():
    """Test: Mocked error response."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {"error": "API error"}

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "FAILED"
    assert "Ozon API error" in result["reason"]


@pytest.mark.asyncio
async def test_mocked_empty_response():
    """Test: Mocked empty response."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {"result": {"items": []}}

    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "SUCCESS"
    assert result["product_found"] is False


@pytest.mark.asyncio
async def test_credentials_not_configured():
    """Test: Credentials not configured returns FAILED."""
    client = make_mocked_client(configured=False)
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_product_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "FAILED"
    assert "credentials not configured" in result["reason"]


@pytest.mark.asyncio
async def test_forbidden_payload_fields():
    """Test: Forbidden payload fields blocked."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    forbidden_fields = ["price", "stock", "warehouse", "images", "pictures", "publish"]

    for field in forbidden_fields:
        payload = make_valid_product_id_payload()
        payload[field] = "some value"

        result = await transport.execute_read_probe(
            endpoint=ALLOWED_ENDPOINT,
            http_method=ALLOWED_METHOD,
            payload=payload,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )

        assert result["probe_status"] == "BLOCKED"
        assert "Forbidden field" in result["reason"]


def test_constants_correct():
    """Test: Constants are correct."""
    assert PRODUCT_38_ID == 38
    assert PRODUCT_38_OFFER_ID == "PLATFORM-38"
    assert PRODUCT_38_OZON_PRODUCT_ID == 5178756010
    assert PRODUCT_38_SKU == 4805980873
    assert ALLOWED_ENDPOINT == "/v3/product/info/list"
    assert ALLOWED_METHOD == "POST"
    assert REQUIRED_AUTHORIZATION_PHRASE == "授权执行 C8-C.1 product_id 只读探测"


@pytest.mark.asyncio
async def test_payload_not_dict():
    """Test: Payload must be dict."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload="not a dict",
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Payload must be dict" in result["reason"]


@pytest.mark.asyncio
async def test_product_id_not_list():
    """Test: product_id must be list."""
    client = make_mocked_client()
    transport = OneClickRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={"product_id": "not a list"},
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "payload.product_id must be list" in result["reason"]