# -*- coding: utf-8 -*-
"""Tests for C8-C.4 One-Click offer_id Real Read Probe Ozon Transport.

Test coverage (safety checks, no real Ozon calls in tests):
1. payload 必须是 {"limit": 1, "filter": {"offer_id": ["PLATFORM-38"], "visibility": "ALL_WITHOUT_ARCHIVED"}}
2. product_id payload 被 BLOCKED
3. 混合 offer_id + product_id 被 BLOCKED
4. 多个 offer_id 被 BLOCKED
5. offer_id 不是 PLATFORM-38 被 BLOCKED
6. endpoint 不是 /v3/product/list 被 BLOCKED
7. method 不是 POST 被 BLOCKED
8. write_effect=true 被 BLOCKED（通过 forbidden endpoint 测试）
9. raw response 不保存
10. 不输出 raw response
11. 不调用写接口
12. 不打印 credentials（凭据）
13. 未授权不执行
14. 授权句必须是 "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测"
15. 旧授权句不能通过
16. limit 不是 1 被 BLOCKED
17. visibility 不是 ALL_WITHOUT_ARCHIVED 被 BLOCKED
18. 禁止字段出现被 BLOCKED
"""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.services.one_click_offer_id_real_read_probe_ozon_transport import (
    OneClickOfferIdRealReadProbeOzonTransport,
    REQUIRED_AUTHORIZATION_PHRASE,
    PRODUCT_38_LOCAL_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    FORBIDDEN_WRITE_ENDPOINTS,
    FORBIDDEN_PAYLOAD_FIELDS,
    FORBIDDEN_AUTHORIZATION_PHRASES,
)


def make_valid_offer_id_payload():
    """Create valid Product 38 offer_id payload."""
    return {
        "limit": 1,
        "filter": {
            "offer_id": [PRODUCT_38_OFFER_ID],
            "visibility": "ALL_WITHOUT_ARCHIVED",
        },
    }


def make_mocked_client(configured: bool = True):
    """Create mocked OzonAPIClient."""
    client = MagicMock()
    client.is_configured = MagicMock(return_value=configured)
    client._post = AsyncMock()
    return client


# === Test 1: payload 必须是 offer_id ===

@pytest.mark.asyncio
async def test_valid_offer_id_payload():
    """Test 1: payload 必须是正确的 offer_id 结构."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "product_id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_offer_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Dry-run phase returns WAITING_FOR_TRANSPORT
    assert result["probe_status"] in ["WAITING_FOR_TRANSPORT", "SUCCESS"]
    assert result["read_only_effect"] is True
    assert result["write_effect"] is False


# === Test 2: product_id payload 被 BLOCKED ===

@pytest.mark.asyncio
async def test_product_id_payload_blocked():
    """Test 2: product_id payload 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={"product_id": [PRODUCT_38_OZON_PRODUCT_ID]},
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "product_id payload is not allowed" in result["reason"]


# === Test 3: 混合 offer_id + product_id 被 BLOCKED ===

@pytest.mark.asyncio
async def test_mixed_offer_id_and_product_id_blocked():
    """Test 3: 混合 offer_id + product_id 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "offer_id": [PRODUCT_38_OFFER_ID],
            "product_id": [PRODUCT_38_OZON_PRODUCT_ID],
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Should be BLOCKED by product_id check first
    assert result["probe_status"] == "BLOCKED"
    assert "product_id payload is not allowed" in result["reason"]


# === Test 4: 多个 offer_id 被 BLOCKED ===

@pytest.mark.asyncio
async def test_multiple_offer_ids_blocked():
    """Test 4: 多个 offer_id 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 1,
            "filter": {
                "offer_id": [PRODUCT_38_OFFER_ID, "OTHER"],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Only single offer_id allowed" in result["reason"]


# === Test 5: offer_id 不是 PLATFORM-38 被 BLOCKED ===

@pytest.mark.asyncio
async def test_wrong_offer_id_blocked():
    """Test 5: offer_id 不是 PLATFORM-38 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 1,
            "filter": {
                "offer_id": ["WRONG"],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Only Product 38" in result["reason"]


# === Test 6: endpoint 不是 /v3/product/list 被 BLOCKED ===

@pytest.mark.asyncio
async def test_wrong_endpoint_blocked():
    """Test 6: endpoint 不是 /v3/product/list 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint="/v3/product/info/list",
        http_method=ALLOWED_METHOD,
        payload=make_valid_offer_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Endpoint not allowed" in result["reason"]


# === Test 7: method 不是 POST 被 BLOCKED ===

@pytest.mark.asyncio
async def test_wrong_method_blocked():
    """Test 7: method 不是 POST 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method="GET",
        payload=make_valid_offer_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "HTTP method not allowed" in result["reason"]


# === Test 8: forbidden endpoint blocked ===

@pytest.mark.asyncio
async def test_forbidden_write_endpoints_blocked():
    """Test 8: Forbidden write endpoints blocked."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    for forbidden_endpoint in FORBIDDEN_WRITE_ENDPOINTS:
        result = await transport.execute_read_probe(
            endpoint=forbidden_endpoint,
            http_method=ALLOWED_METHOD,
            payload=make_valid_offer_id_payload(),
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
                    "product_id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_offer_id_payload(),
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
                    "product_id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_offer_id_payload(),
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
                    "product_id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_offer_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["write_calls_made"] is False


# === Test 12: 不打印 credentials ===

@pytest.mark.asyncio
async def test_no_credentials_print():
    """Test 12: 不打印 credentials（凭据）."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "product_id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_offer_id_payload(),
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
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_offer_id_payload(),
        authorization_phrase=None,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Authorization phrase required" in result["reason"]


# === Test 14: 授权句必须匹配 ===

@pytest.mark.asyncio
async def test_authorization_phrase_must_match():
    """Test 14: 授权句必须是固定短语."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_offer_id_payload(),
        authorization_phrase="wrong phrase",
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Authorization phrase mismatch" in result["reason"]


# === Test 15: 旧授权句不能通过 ===

@pytest.mark.asyncio
async def test_old_authorization_phrases_rejected():
    """Test 15: 旧授权句不能通过."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    for old_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
        result = await transport.execute_read_probe(
            endpoint=ALLOWED_ENDPOINT,
            http_method=ALLOWED_METHOD,
            payload=make_valid_offer_id_payload(),
            authorization_phrase=old_phrase,
        )

        assert result["probe_status"] == "BLOCKED"
        assert "Forbidden authorization phrase" in result["reason"]


# === Test 16: limit 不是 1 被 BLOCKED ===

@pytest.mark.asyncio
async def test_wrong_limit_blocked():
    """Test 16: limit 不是 1 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 10,
            "filter": {
                "offer_id": [PRODUCT_38_OFFER_ID],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "limit must be 1" in result["reason"]


# === Test 17: visibility 不是 ALL_WITHOUT_ARCHIVED 被 BLOCKED ===

@pytest.mark.asyncio
async def test_wrong_visibility_blocked():
    """Test 17: visibility 不是 ALL_WITHOUT_ARCHIVED 被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 1,
            "filter": {
                "offer_id": [PRODUCT_38_OFFER_ID],
                "visibility": "VISIBLE",
            },
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "visibility must be 'ALL_WITHOUT_ARCHIVED'" in result["reason"]


# === Test 18: 禁止字段被 BLOCKED ===

@pytest.mark.asyncio
async def test_forbidden_payload_fields_blocked():
    """Test 18: 禁止字段出现被 BLOCKED."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    for field in FORBIDDEN_PAYLOAD_FIELDS:
        payload = make_valid_offer_id_payload()
        payload[field] = "some value"

        result = await transport.execute_read_probe(
            endpoint=ALLOWED_ENDPOINT,
            http_method=ALLOWED_METHOD,
            payload=payload,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )

        assert result["probe_status"] == "BLOCKED"
        assert "Forbidden field" in result["reason"]


# === Additional tests ===

@pytest.mark.asyncio
async def test_payload_not_dict():
    """Test: Payload must be dict."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload="not a dict",
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "Payload must be dict" in result["reason"]


@pytest.mark.asyncio
async def test_filter_not_dict():
    """Test: Filter must be dict."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 1,
            "filter": "not a dict",
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "filter must be dict" in result["reason"]


@pytest.mark.asyncio
async def test_offer_id_not_list():
    """Test: offer_id must be list."""
    client = make_mocked_client()
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload={
            "limit": 1,
            "filter": {
                "offer_id": "not a list",
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        },
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    assert result["probe_status"] == "BLOCKED"
    assert "filter.offer_id must be list" in result["reason"]


def test_constants_correct():
    """Test: Constants are correct."""
    assert PRODUCT_38_LOCAL_ID == 38
    assert PRODUCT_38_OFFER_ID == "PLATFORM-38"
    assert PRODUCT_38_OZON_PRODUCT_ID == 5178756010
    assert PRODUCT_38_SKU == 4805980873
    assert ALLOWED_ENDPOINT == "/v3/product/list"
    assert ALLOWED_METHOD == "POST"
    assert REQUIRED_AUTHORIZATION_PHRASE == "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测"


def test_forbidden_authorization_phrases():
    """Test: Forbidden authorization phrases list."""
    assert "授权执行 C8-C.3 商品身份解析 offer_id 只读探测" in FORBIDDEN_AUTHORIZATION_PHRASES
    assert "授权执行 C8-C.1 product_id 只读探测" in FORBIDDEN_AUTHORIZATION_PHRASES
    assert "授权执行 C8-B 只读探测" in FORBIDDEN_AUTHORIZATION_PHRASES


@pytest.mark.asyncio
async def test_output_contract_structure():
    """Test: Output contract has required fields."""
    client = make_mocked_client(configured=True)
    client._post.return_value = {
        "result": {
            "items": [
                {
                    "product_id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                }
            ]
        }
    }

    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_read_probe(
        endpoint=ALLOWED_ENDPOINT,
        http_method=ALLOWED_METHOD,
        payload=make_valid_offer_id_payload(),
        authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
    )

    # Check required fields
    assert "probe_status" in result
    assert "endpoint" in result
    assert "http_method" in result
    assert "read_only_effect" in result
    assert "write_effect" in result
    assert "product_found" in result
    assert "identity_matched" in result
    assert "offer_id" in result
    assert "ozon_product_id" in result
    assert "sku" in result
    assert "visible" in result
    assert "has_stock" in result
    assert "archived" in result
    assert "raw_response_persisted" in result
    assert "write_calls_made" in result
    assert "reason" in result

    # Check safety semantics
    assert result["read_only_effect"] is True
    assert result["write_effect"] is False
    assert result["raw_response_persisted"] is False
    assert result["write_calls_made"] is False


@pytest.mark.asyncio
async def test_extract_summary_with_identity_match():
    """Test: _extract_summary with identity match."""
    transport = OneClickOfferIdRealReadProbeOzonTransport()

    response = {
        "result": {
            "items": [
                {
                    "product_id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "sku": PRODUCT_38_SKU,
                    "visibility_details": {"has_price": True},
                    "stocks": {"coming": 10, "present": 5},
                    "status": {"state": "active"},
                }
            ]
        }
    }

    summary = transport._extract_summary(response)

    assert summary["probe_status"] == "SUCCESS"
    assert summary["product_found"] is True
    assert summary["identity_matched"] is True
    assert summary["offer_id"] == PRODUCT_38_OFFER_ID
    assert summary["ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID
    assert summary["sku"] == PRODUCT_38_SKU
    assert summary["visible"] == "true"
    assert summary["has_stock"] == "true"
    assert summary["archived"] == "false"


@pytest.mark.asyncio
async def test_extract_summary_with_identity_match_no_sku():
    """Test: _extract_summary with identity match but no SKU (acceptable for /v3/product/list)."""
    transport = OneClickOfferIdRealReadProbeOzonTransport()

    response = {
        "result": {
            "items": [
                {
                    "product_id": PRODUCT_38_OZON_PRODUCT_ID,
                    "offer_id": PRODUCT_38_OFFER_ID,
                    "visibility_details": {"has_price": True},
                    "stocks": {"coming": 10, "present": 5},
                    "status": {"state": "active"},
                }
            ]
        }
    }

    summary = transport._extract_summary(response)

    # Should still match if offer_id and ozon_product_id match
    assert summary["probe_status"] == "SUCCESS"
    assert summary["product_found"] is True
    assert summary["identity_matched"] is True
    assert summary["offer_id"] == PRODUCT_38_OFFER_ID
    assert summary["ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID


@pytest.mark.asyncio
async def test_extract_summary_with_identity_mismatch():
    """Test: _extract_summary with identity mismatch."""
    transport = OneClickOfferIdRealReadProbeOzonTransport()

    response = {
        "result": {
            "items": [
                {
                    "product_id": 999,
                    "offer_id": "WRONG",
                    "sku": 888,
                }
            ]
        }
    }

    summary = transport._extract_summary(response)

    assert summary["probe_status"] == "FAILED"
    assert summary["product_found"] is True
    assert summary["identity_matched"] is False
    assert "Identity mismatch" in summary["reason"]


@pytest.mark.asyncio
async def test_extract_summary_empty_response():
    """Test: _extract_summary with empty response."""
    transport = OneClickOfferIdRealReadProbeOzonTransport()

    response = {
        "result": {
            "items": []
        }
    }

    summary = transport._extract_summary(response)

    assert summary["probe_status"] == "SUCCESS"
    assert summary["product_found"] is False
    assert "No products found" in summary["reason"]


@pytest.mark.asyncio
async def test_execute_real_probe_with_transport_credentials_not_configured():
    """Test: execute_real_probe_with_transport without credentials."""
    client = make_mocked_client(configured=False)
    transport = OneClickOfferIdRealReadProbeOzonTransport(client)

    result = await transport.execute_real_probe_with_transport(
        payload=make_valid_offer_id_payload(),
    )

    assert result["probe_status"] == "FAILED"
    assert "credentials not configured" in result["reason"]
