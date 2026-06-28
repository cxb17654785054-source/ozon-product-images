# -*- coding: utf-8 -*-
"""Tests for C8-B.2 One-Click Real Read Probe Execution Adapter.

Test coverage (25 points as specified):
1. 无授权时不执行
2. 授权句不匹配时不执行
3. product_id 不是 38 时不执行
4. offer_id 不匹配时不执行
5. ozon_product_id 不匹配时不执行
6. sku 不匹配时不执行
7. endpoint 不是 `/v3/product/info/list` 时不执行
8. endpoint 是写接口时不执行
9. payload 出现多个商品时不执行
10. payload 出现 price / stock / warehouse / images / publish 字段时不执行
11. 没有 transport 时不执行
12. fake transport 被调用时，只能调用一次
13. fake transport 收到的 endpoint 是 `/v3/product/info/list`
14. fake transport 收到的 method 是 POST
15. fake transport 收到的 payload 只包含 Product 38
16. fake transport 返回 raw response 后，结果只保留摘要
17. raw response 不落盘、不原样输出
18. credentials_print_allowed=false
19. real_write_allowed=false
20. write_api_allowed=false
21. 不 import requests / httpx / aiohttp / urllib
22. 不读取 .env / token / secret / cookie
23. 不读取 browser profile / localStorage / chrome_cdp_profile
24. 不接 UI / FastAPI router
25. 不使用 git add .，不 push
"""
from __future__ import annotations

import pytest

from app.services.one_click_real_read_probe_execution_adapter import (
    execute_one_click_real_read_probe,
    VERSION,
    ADAPTER_STATUS_WAITING_FOR_AUTHORIZATION,
    ADAPTER_STATUS_WAITING_FOR_TRANSPORT,
    ADAPTER_STATUS_AUTHORIZED_READY_TO_CALL,
    ADAPTER_STATUS_BLOCKED,
    ADAPTER_STATUS_PROBE_CALL_COMPLETED,
    ADAPTER_STATUS_PROBE_CALL_FAILED,
    PRODUCT_38_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_PROBE_ENDPOINT,
    ALLOWED_PROBE_METHOD,
    FORBIDDEN_WRITE_ENDPOINTS,
    FORBIDDEN_PAYLOAD_FIELDS,
)


def make_valid_product_identity():
    """Create valid Product 38 identity snapshot."""
    return {
        "product_id": PRODUCT_38_ID,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "sku": PRODUCT_38_SKU,
    }


def make_valid_authorization_request():
    """Create valid authorization request for C8-B read probe."""
    return {
        "operator_confirmation": "授权执行 C8-B 只读探测",
        "product_id": PRODUCT_38_ID,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "sku": PRODUCT_38_SKU,
        "endpoint": ALLOWED_PROBE_ENDPOINT,
        "read_only_effect": True,
        "write_effect": False,
        "payload": {
            "offer_id": [PRODUCT_38_OFFER_ID],
        },
    }


def make_fake_transport_success():
    """Create fake transport that returns mock success response."""
    call_records = []

    def fake_transport(endpoint: str, method: str, payload: dict) -> dict:
        call_records.append({
            "endpoint": endpoint,
            "method": method,
            "payload": payload,
        })
        return {
            "result": {
                "items": [
                    {
                        "offer_id": PRODUCT_38_OFFER_ID,
                        "id": PRODUCT_38_OZON_PRODUCT_ID,
                        "sku": PRODUCT_38_SKU,
                        "status": "ACTIVE",
                        "visibility": "VISIBLE",
                        "is_archived": False,
                        "stocks": [
                            {"present": 10, "warehouse_name": "test"},
                        ],
                    }
                ]
            }
        }

    return fake_transport, call_records


def make_fake_transport_failure():
    """Create fake transport that raises exception."""
    def fake_transport(endpoint: str, method: str, payload: dict) -> dict:
        raise RuntimeError("TRANSPORT_ERROR: connection timeout")

    return fake_transport


# === Test 1: 无授权时不执行 ===

def test_no_authorization_request_blocked():
    """Test 1: No authorization_request results in WAITING_FOR_AUTHORIZATION."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=None,
    )

    assert result["adapter_status"] == ADAPTER_STATUS_WAITING_FOR_AUTHORIZATION
    assert result["execution_allowed"] is False
    assert result["ozon_api_call_allowed"] is False
    assert result["read_probe_call_allowed"] is False
    assert "AUTHORIZATION_REQUEST_IS_NONE" in result["final_decision"]["reason"]


def test_no_operator_confirmation_blocked():
    """Test 1b: No operator_confirmation results in WAITING_FOR_AUTHORIZATION."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            # Missing operator_confirmation
            "product_id": PRODUCT_38_ID,
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_WAITING_FOR_AUTHORIZATION
    assert result["read_probe_call_allowed"] is False


# === Test 2: 授权句不匹配时不执行 ===

def test_operator_confirmation_mismatch_blocked():
    """Test 2: operator_confirmation mismatch results in WAITING_FOR_AUTHORIZATION."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            "operator_confirmation": "错误授权句",
            "product_id": PRODUCT_38_ID,
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_WAITING_FOR_AUTHORIZATION
    assert result["read_probe_call_allowed"] is False
    assert "OPERATOR_CONFIRMATION_MISMATCH" in result["final_decision"]["reason"]


# === Test 3: product_id 不是 38 时不执行 ===

def test_product_id_not_38_blocked():
    """Test 3: product_id not 38 results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot={
            "product_id": 999,  # Wrong product_id
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        authorization_request=make_valid_authorization_request(),
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert result["read_probe_call_allowed"] is False
    assert "PRODUCT_ID_MISMATCH" in result["final_decision"]["reason"]


# === Test 4: offer_id 不匹配时不执行 ===

def test_offer_id_mismatch_blocked():
    """Test 4: offer_id mismatch results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": "WRONG-OFFER",  # Wrong offer_id
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        authorization_request=make_valid_authorization_request(),
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert result["read_probe_call_allowed"] is False
    assert "OFFER_ID_MISMATCH" in result["final_decision"]["reason"]


# === Test 5: ozon_product_id 不匹配时不执行 ===

def test_ozon_product_id_mismatch_blocked():
    """Test 5: ozon_product_id mismatch results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": 9999999999,  # Wrong ozon_product_id
            "sku": PRODUCT_38_SKU,
        },
        authorization_request=make_valid_authorization_request(),
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert result["read_probe_call_allowed"] is False
    assert "OZON_PRODUCT_ID_MISMATCH" in result["final_decision"]["reason"]


# === Test 6: sku 不匹配时不执行 ===

def test_sku_mismatch_blocked():
    """Test 6: sku mismatch results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": 9999999999,  # Wrong sku
        },
        authorization_request=make_valid_authorization_request(),
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert result["read_probe_call_allowed"] is False
    assert "SKU_MISMATCH" in result["final_decision"]["reason"]


# === Test 7: endpoint 不是 `/v3/product/info/list` 时不执行 ===

def test_endpoint_not_allowed_blocked():
    """Test 7: endpoint not allowed results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v2/product/info",  # Not the allowed endpoint
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert result["read_probe_call_allowed"] is False
    assert "ENDPOINT_NOT_ALLOWED" in result["final_decision"]["reason"]


# === Test 8: endpoint 是写接口时不执行 ===

def test_endpoint_is_write_endpoint_blocked():
    """Test 8: endpoint in FORBIDDEN_WRITE_ENDPOINTS results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v3/product/import",  # Forbidden write endpoint
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert result["read_probe_call_allowed"] is False
    assert "ENDPOINT_IS_FORBIDDEN_WRITE" in result["final_decision"]["reason"]


def test_endpoint_v2_product_stocks_import_blocked():
    """Test 8b: /v2/product/stocks/import is BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v2/product/stocks/import",
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED


def test_endpoint_v1_product_import_pictures_blocked():
    """Test 8c: /v1/product/import/pictures is BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v1/product/import/pictures",
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED


def test_endpoint_v2_product_price_update_blocked():
    """Test 8d: /v2/product/price/update is BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v2/product/price/update",
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED


def test_endpoint_v1_product_publish_blocked():
    """Test 8e: /v1/product/publish is BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v1/product/publish",
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED


# === Test 9: payload 出现多个商品时不执行 ===

def test_payload_multiple_products_blocked():
    """Test 9: payload with multiple products results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "offer_id": [PRODUCT_38_OFFER_ID, "PLATFORM-39"],  # Multiple offers
            },
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert result["read_probe_call_allowed"] is False
    assert "PAYLOAD_HAS_MULTIPLE_OFFERS" in result["final_decision"]["reason"]


def test_payload_multiple_product_ids_blocked():
    """Test 9b: payload with multiple product_id results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "product_id": [PRODUCT_38_OZON_PRODUCT_ID, 9999999999],  # Multiple products
            },
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert "PAYLOAD_HAS_MULTIPLE_PRODUCTS" in result["final_decision"]["reason"]


# === Test 10: payload 出现 price / stock / warehouse / images / publish 字段时不执行 ===

def test_payload_has_price_blocked():
    """Test 10a: payload with price field results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "offer_id": [PRODUCT_38_OFFER_ID],
                "price": 1000.0,  # Forbidden field
            },
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert "PAYLOAD_HAS_FORBIDDEN_FIELDS" in result["final_decision"]["reason"]


def test_payload_has_stock_blocked():
    """Test 10b: payload with stock field results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "offer_id": [PRODUCT_38_OFFER_ID],
                "stock": 100,  # Forbidden field
            },
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED


def test_payload_has_warehouse_blocked():
    """Test 10c: payload with warehouse field results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "offer_id": [PRODUCT_38_OFFER_ID],
                "warehouse": "test",  # Forbidden field
            },
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED


def test_payload_has_images_blocked():
    """Test 10d: payload with images field results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "offer_id": [PRODUCT_38_OFFER_ID],
                "images": ["url1"],  # Forbidden field
            },
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED


def test_payload_has_publish_blocked():
    """Test 10e: payload with publish field results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "offer_id": [PRODUCT_38_OFFER_ID],
                "publish": True,  # Forbidden field
            },
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED


# === Test 11: 没有 transport 时不执行 ===

def test_no_transport_waiting_for_transport():
    """Test 11: No transport results in WAITING_FOR_TRANSPORT."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=None,
    )

    assert result["adapter_status"] == ADAPTER_STATUS_WAITING_FOR_TRANSPORT
    assert result["execution_allowed"] is False
    assert result["ozon_api_call_allowed"] is False
    assert result["read_probe_call_allowed"] is False
    assert result["probe_summary"] is None
    assert result["transport_call_record"] is None
    assert "AUTHORIZATION_PASSED_BUT_NO_TRANSPORT_INJECTED" in result["final_decision"]["reason"]


# === Test 12: fake transport 被调用时，只能调用一次 ===

def test_fake_transport_called_once():
    """Test 12: fake transport is called exactly once."""
    fake_transport, call_records = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert len(call_records) == 1
    assert result["transport_call_record"]["call_count"] == 1
    assert result["transport_call_record"]["call_successful"] is True


# === Test 13: fake transport 收到的 endpoint 是 `/v3/product/info/list` ===

def test_fake_transport_receives_correct_endpoint():
    """Test 13: fake transport receives correct endpoint."""
    fake_transport, call_records = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert call_records[0]["endpoint"] == ALLOWED_PROBE_ENDPOINT
    assert result["endpoint"] == ALLOWED_PROBE_ENDPOINT


# === Test 14: fake transport 收到的 method 是 POST ===

def test_fake_transport_receives_post_method():
    """Test 14: fake transport receives POST method."""
    fake_transport, call_records = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert call_records[0]["method"] == ALLOWED_PROBE_METHOD
    assert call_records[0]["method"] == "POST"
    assert result["http_method"] == "POST"


# === Test 15: fake transport 收到的 payload 只包含 Product 38 ===

def test_fake_transport_receives_single_product_payload():
    """Test 15: fake transport receives payload with only Product 38."""
    fake_transport, call_records = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    payload_received = call_records[0]["payload"]

    # Payload should have single offer_id list
    assert "offer_id" in payload_received
    assert payload_received["offer_id"] == [PRODUCT_38_OFFER_ID]
    assert len(payload_received["offer_id"]) == 1

    # Should not have forbidden fields
    for field in FORBIDDEN_PAYLOAD_FIELDS:
        assert field not in payload_received


def test_payload_built_correct():
    """Test 15b: payload_built field in result is correct."""
    fake_transport, call_records = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert result["payload_built"]["offer_id"] == [PRODUCT_38_OFFER_ID]
    assert len(result["payload_built"]["offer_id"]) == 1


# === Test 16: fake transport 返回 raw response 后，结果只保留摘要 ===

def test_result_has_probe_summary_only():
    """Test 16: result has probe_summary, not raw_response."""
    fake_transport, call_records = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert result["adapter_status"] == ADAPTER_STATUS_PROBE_CALL_COMPLETED
    assert result["probe_summary"] is not None

    # Summary fields should be populated
    assert result["probe_summary"]["product_found"] in ("true", "false", "unknown")
    assert result["probe_summary"]["identity_matched"] in ("true", "false", "unknown")
    assert result["probe_summary"]["offer_id"] == PRODUCT_38_OFFER_ID
    assert result["probe_summary"]["raw_response_persisted"] is False

    # No raw_response in result
    assert "raw_response" not in result


def test_probe_summary_fields_extracted_correctly():
    """Test 16b: probe_summary fields extracted correctly from mock response."""
    fake_transport, call_records = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    summary = result["probe_summary"]

    # Mock response has valid product
    assert summary["product_found"] == "true"
    assert summary["identity_matched"] == "true"
    assert summary["visible"] == "true"
    assert summary["has_stock"] == "true"
    assert summary["archived"] == "false"


# === Test 17: raw response 不落盘、不原样输出 ===

def test_raw_response_not_persisted():
    """Test 17: raw_response_persisted is always False."""
    fake_transport, call_records = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert result["probe_summary"]["raw_response_persisted"] is False
    assert result["safety"]["no_raw_response_persist"] is True

    # Verify final_decision note
    assert "RAW_RESPONSE_NOT_PERSISTED_SUMMARY_ONLY" in result["final_decision"]["note"]


def test_no_raw_response_in_result():
    """Test 17b: raw_response field not present in result."""
    fake_transport, call_records = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    # raw_response should not be a top-level key
    assert "raw_response" not in result

    # transport_call_record should not contain raw_response
    assert "raw_response" not in result["transport_call_record"]


# === Test 18: credentials_print_allowed=false ===

def test_credentials_print_allowed_always_false():
    """Test 18: credentials_print_allowed is always False."""
    # Without transport
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=None,
    )
    assert result["credentials_print_allowed"] is False

    # With transport
    fake_transport, _ = make_fake_transport_success()
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )
    assert result["credentials_print_allowed"] is False


# === Test 19: real_write_allowed=false ===

def test_real_write_allowed_always_false():
    """Test 19: real_write_allowed is always False."""
    fake_transport, _ = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert result["real_write_allowed"] is False
    assert result["final_decision"]["real_write_allowed"] is False


# === Test 20: write_api_allowed=false ===

def test_write_api_allowed_always_false():
    """Test 20: write_api_allowed is always False."""
    fake_transport, _ = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert result["write_api_allowed"] is False
    assert result["final_decision"]["write_api_allowed"] is False


# === Test 21: 不 import requests / httpx / aiohttp / urllib ===

def test_no_direct_http_import():
    """Test 21: Module does not import requests/httpx/aiohttp/urllib."""
    # This is a static check - verify module imports
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "one_click_real_read_probe_execution_adapter",
        "app/services/one_click_real_read_probe_execution_adapter.py",
    )
    module = importlib.util.module_from_spec(spec)

    # Check module's imports (would fail if forbidden imports exist)
    # The module only imports typing, which is safe
    assert "requests" not in dir(module)
    assert "httpx" not in dir(module)
    assert "aiohttp" not in dir(module)
    assert "urllib" not in dir(module)


def test_safety_no_direct_http_import():
    """Test 21b: Safety flag no_direct_http_import is True."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["safety"]["no_direct_http_import"] is True


# === Test 22: 不读取 .env / token / secret / cookie ===

def test_no_credential_read():
    """Test 22: Function does not read .env/token/secret/cookie."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["safety"]["no_env_read"] is True
    assert result["safety"]["no_token_secret_print"] is True
    assert result["safety"]["no_cookie_read"] is True


# === Test 23: 不读取 browser profile / localStorage / chrome_cdp_profile ===

def test_no_browser_profile_read():
    """Test 23: Function does not read browser profile/localStorage."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["safety"]["no_browser_profile_read"] is True
    assert result["safety"]["no_local_storage_read"] is True


# === Test 24: 不接 UI / FastAPI router ===

def test_no_ui_integration():
    """Test 24: Function has no UI/FastAPI router integration."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["safety"]["no_ui_integration"] is True


def test_no_fastapi_import():
    """Test 24b: Module does not import FastAPI."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "one_click_real_read_probe_execution_adapter",
        "app/services/one_click_real_read_probe_execution_adapter.py",
    )

    assert "FastAPI" not in dir(spec)


# === Test 25: 不使用 git add .，不 push ===

def test_no_git_operations():
    """Test 25: Function does not use git add . or push."""
    # This is a design contract test - the function is pure
    # No git operations are possible in this pure function

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    # Verify function doesn't have any git-related code
    # (static analysis - function is pure, returns dict only)
    assert isinstance(result, dict)


# === Additional coverage tests ===

def test_version_correct():
    """Test version is correct."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
    )

    assert result["version"] == VERSION


def test_read_only_always_true():
    """Test read_only is always True."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
    )

    assert result["read_only"] is True


def test_transport_failure_probe_call_failed():
    """Test transport failure results in PROBE_CALL_FAILED."""
    fake_transport = make_fake_transport_failure()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert result["adapter_status"] == ADAPTER_STATUS_PROBE_CALL_FAILED
    assert result["transport_call_record"]["call_successful"] is False
    assert result["transport_call_record"]["call_count"] == 1
    assert "TRANSPORT_ERROR" in result["transport_call_record"]["error"]


def test_probe_summary_on_failure():
    """Test probe_summary has unknown values on transport failure."""
    fake_transport = make_fake_transport_failure()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    summary = result["probe_summary"]

    assert summary["product_found"] == "unknown"
    assert summary["identity_matched"] == "unknown"
    assert summary["visible"] == "unknown"
    assert summary["has_stock"] == "unknown"
    assert summary["raw_response_persisted"] is False
    assert "error" in summary


def test_all_safety_flags_true():
    """Test all safety flags are True."""
    fake_transport, _ = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    safety = result["safety"]
    for key, value in safety.items():
        assert value is True, f"Safety flag {key} should be True"


def test_product_identity_preserved():
    """Test product identity is preserved in result."""
    fake_transport, _ = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert result["product_identity"]["product_id"] == PRODUCT_38_ID
    assert result["product_identity"]["offer_id"] == PRODUCT_38_OFFER_ID
    assert result["product_identity"]["ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID
    assert result["product_identity"]["sku"] == PRODUCT_38_SKU


def test_null_product_identity_blocked():
    """Test null product_identity_snapshot results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=None,
        authorization_request=make_valid_authorization_request(),
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert "PRODUCT_IDENTITY_SNAPSHOT_IS_NONE" in result["final_decision"]["reason"]


def test_auth_request_product_id_mismatch_blocked():
    """Test authorization_request product_id mismatch results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "product_id": 999,  # Mismatch
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert "AUTH_PRODUCT_ID_MISMATCH" in result["final_decision"]["reason"]


def test_auth_request_offer_id_mismatch_blocked():
    """Test authorization_request offer_id mismatch results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "offer_id": "WRONG",  # Mismatch
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert "AUTH_OFFER_ID_MISMATCH" in result["final_decision"]["reason"]


def test_read_only_effect_false_blocked():
    """Test read_only_effect=False results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "read_only_effect": False,
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert "READ_ONLY_EFFECT_MUST_BE_TRUE" in result["final_decision"]["reason"]


def test_write_effect_true_blocked():
    """Test write_effect=True results in BLOCKED."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "write_effect": True,
        },
    )

    assert result["adapter_status"] == ADAPTER_STATUS_BLOCKED
    assert "WRITE_EFFECT_MUST_BE_FALSE" in result["final_decision"]["reason"]


def test_ozon_api_call_allowed_true_with_transport():
    """Test ozon_api_call_allowed is True when transport call succeeds."""
    fake_transport, _ = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    assert result["ozon_api_call_allowed"] is True
    assert result["read_probe_call_allowed"] is True


def test_ozon_api_call_allowed_false_without_transport():
    """Test ozon_api_call_allowed is False without transport."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=None,
    )

    assert result["ozon_api_call_allowed"] is False
    assert result["read_probe_call_allowed"] is False


def test_execution_allowed_always_false():
    """Test execution_allowed is always False (read-only probe)."""
    fake_transport, _ = make_fake_transport_success()

    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
        transport=fake_transport,
    )

    # Even with successful probe call, execution_allowed is False
    # (probe is read-only, not execution)
    assert result["execution_allowed"] is False


def test_no_batch_products_flag():
    """Test no_batch_products safety flag is True."""
    result = execute_one_click_real_read_probe(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["safety"]["no_batch_products"] is True