# -*- coding: utf-8 -*-
"""Tests for C8-B One-Click Real Read Probe Runner.

Test coverage (20 points as specified):
1. 无授权时 BLOCKED
2. product_id 不是 38 时 BLOCKED
3. offer_id 不匹配时 BLOCKED
4. ozon_product_id 不匹配时 BLOCKED
5. sku 不匹配时 BLOCKED
6. endpoint 不在 allowed_read_methods 时 BLOCKED
7. endpoint 是 forbidden_write_methods 时 BLOCKED
8. requested payload 包含多个商品时 BLOCKED
9. requested payload 包含写字段时 BLOCKED
10. credentials_print_allowed=false
11. response_raw_persist_allowed=false
12. execution_allowed 默认 false
13. real_write_allowed=false
14. write_api_allowed=false
15. 只有 explicit authorization 后才允许 read_probe_allowed=true
16. 即使 read_probe_allowed=true，也必须 real_write_allowed=false
17. 不引入 price / stock / image / warehouse / publish 调用
18. 不读取 browser profile / localStorage / cookie
19. 不打印完整 token / secret
20. 不使用 git add .，不 push
"""
from __future__ import annotations

import pytest

from app.services.one_click_real_read_probe_runner import (
    build_one_click_real_read_probe_runner,
    VERSION,
    RUNNER_STATUS_WAITING_FOR_AUTHORIZATION,
    RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED,
    RUNNER_STATUS_REAL_READ_PROBE_AUTHORIZED,
    RUNNER_STATUS_BLOCKED,
    RUNNER_STATUS_INVALID_REQUEST,
    PRODUCT_38_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_READ_PROBE_ENDPOINTS,
    FORBIDDEN_WRITE_ENDPOINTS,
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
        "explicit_authorization": True,
        "operator_confirmation": "授权执行 C8-B 只读探测",
        "product_id": PRODUCT_38_ID,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "sku": PRODUCT_38_SKU,
        "endpoint": "/v3/product/info/list",
        "read_only_effect": True,
        "write_effect": False,
        "payload": {
            "product_id": [PRODUCT_38_ID],
        },
    }


# === Test 1: 无授权时 BLOCKED ===

def test_no_authorization_request_blocked():
    """Test 1: No authorization_request results in WAITING_FOR_AUTHORIZATION."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=None,
    )

    assert result["runner_status"] == RUNNER_STATUS_WAITING_FOR_AUTHORIZATION
    assert result["read_probe_allowed"] is False
    assert result["execution_allowed"] is False
    assert "AUTHORIZATION_REQUEST_IS_NONE" in result["final_decision"]["reason"]


def test_no_explicit_authorization_blocked():
    """Test 1b: No explicit_authorization flag results in WAITING_FOR_AUTHORIZATION."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            "operator_confirmation": "授权执行 C8-B 只读探测",
            # Missing explicit_authorization
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_WAITING_FOR_AUTHORIZATION
    assert result["read_probe_allowed"] is False


def test_explicit_authorization_false_blocked():
    """Test 1c: explicit_authorization=False results in WAITING_FOR_AUTHORIZATION."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            "explicit_authorization": False,
            "operator_confirmation": "授权执行 C8-B 只读探测",
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_WAITING_FOR_AUTHORIZATION
    assert result["read_probe_allowed"] is False


# === Test 2: product_id 不是 38 时 BLOCKED ===

def test_product_id_not_38_blocked():
    """Test 2: product_id not 38 results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot={
            "product_id": 999,  # Wrong product_id
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        authorization_request=make_valid_authorization_request(),
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert result["read_probe_allowed"] is False
    assert "PRODUCT_ID_MISMATCH" in result["final_decision"]["reason"]


# === Test 3: offer_id 不匹配时 BLOCKED ===

def test_offer_id_mismatch_blocked():
    """Test 3: offer_id mismatch results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": "WRONG-OFFER",  # Wrong offer_id
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        authorization_request=make_valid_authorization_request(),
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert result["read_probe_allowed"] is False
    assert "OFFER_ID_MISMATCH" in result["final_decision"]["reason"]


# === Test 4: ozon_product_id 不匹配时 BLOCKED ===

def test_ozon_product_id_mismatch_blocked():
    """Test 4: ozon_product_id mismatch results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": 9999999999,  # Wrong ozon_product_id
            "sku": PRODUCT_38_SKU,
        },
        authorization_request=make_valid_authorization_request(),
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert result["read_probe_allowed"] is False
    assert "OZON_PRODUCT_ID_MISMATCH" in result["final_decision"]["reason"]


# === Test 5: sku 不匹配时 BLOCKED ===

def test_sku_mismatch_blocked():
    """Test 5: sku mismatch results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": 9999999999,  # Wrong sku
        },
        authorization_request=make_valid_authorization_request(),
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert result["read_probe_allowed"] is False
    assert "SKU_MISMATCH" in result["final_decision"]["reason"]


# === Test 6: endpoint 不在 allowed_read_methods 时 BLOCKED ===

def test_endpoint_not_allowed_blocked():
    """Test 6: endpoint not in ALLOWED_READ_PROBE_ENDPOINTS results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v2/product/info/stocks",  # Not in allowed list
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert result["read_probe_allowed"] is False
    assert "ENDPOINT_NOT_ALLOWED" in result["final_decision"]["reason"]


# === Test 7: endpoint 是 forbidden_write_methods 时 BLOCKED ===

def test_forbidden_write_endpoint_blocked():
    """Test 7: endpoint in FORBIDDEN_WRITE_ENDPOINTS results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v3/product/import",  # Forbidden write endpoint
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert result["read_probe_allowed"] is False
    assert "ENDPOINT_IS_FORBIDDEN_WRITE" in result["final_decision"]["reason"]


def test_forbidden_write_endpoint_v2_product_stocks_blocked():
    """Test 7b: /v2/product/stocks/import is BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v2/product/stocks/import",
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED


def test_forbidden_write_endpoint_v1_product_import_pictures_blocked():
    """Test 7c: /v1/product/import/pictures is BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v1/product/import/pictures",
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED


def test_forbidden_write_endpoint_v2_product_price_update_blocked():
    """Test 7d: /v2/product/price/update is BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v2/product/price/update",
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED


def test_forbidden_write_endpoint_v1_product_publish_blocked():
    """Test 7e: /v1/product/publish is BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "endpoint": "/v1/product/publish",
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED


# === Test 8: requested payload 包含多个商品时 BLOCKED ===

def test_payload_multiple_products_blocked():
    """Test 8: payload with multiple product_id values results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "product_id": [38, 39, 40],  # Multiple products
            },
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert result["read_probe_allowed"] is False
    assert "PAYLOAD_HAS_MULTIPLE_PRODUCTS" in result["final_decision"]["reason"]


def test_payload_single_product_not_38_blocked():
    """Test 8b: payload with single product_id not 38 results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "product_id": [39],  # Single product but not 38
            },
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert "PAYLOAD_PRODUCT_ID_NOT_38" in result["final_decision"]["reason"]


# === Test 9: requested payload 包含写字段时 BLOCKED ===

def test_payload_contains_price_blocked():
    """Test 9a: payload with price field results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "product_id": [38],
                "price": 1000.0,  # Forbidden field
            },
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert "PAYLOAD_HAS_FORBIDDEN_FIELDS" in result["final_decision"]["reason"]


def test_payload_contains_stock_blocked():
    """Test 9b: payload with stock field results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "product_id": [38],
                "stock": 100,  # Forbidden field
            },
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED


def test_payload_contains_warehouse_blocked():
    """Test 9c: payload with warehouse field results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "product_id": [38],
                "warehouse": "test-warehouse",  # Forbidden field
            },
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED


def test_payload_contains_images_blocked():
    """Test 9d: payload with images field results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "product_id": [38],
                "images": ["url1", "url2"],  # Forbidden field
            },
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED


def test_payload_contains_pictures_blocked():
    """Test 9e: payload with pictures field results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "product_id": [38],
                "pictures": ["url1"],  # Forbidden field
            },
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED


def test_payload_contains_publish_blocked():
    """Test 9f: payload with publish field results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "payload": {
                "product_id": [38],
                "publish": True,  # Forbidden field
            },
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED


# === Test 10: credentials_print_allowed=false ===

def test_credentials_print_allowed_always_false():
    """Test 10: credentials_print_allowed is always False."""
    # Without authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=None,
    )
    assert result["credentials_print_allowed"] is False

    # With authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )
    assert result["credentials_print_allowed"] is False


# === Test 11: response_raw_persist_allowed=false ===

def test_response_raw_persist_allowed_always_false():
    """Test 11: response_raw_persist_allowed is always False."""
    # Without authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=None,
    )
    assert result["response_raw_persist_allowed"] is False

    # With authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )
    assert result["response_raw_persist_allowed"] is False


# === Test 12: execution_allowed 默认 false ===

def test_execution_allowed_always_false():
    """Test 12: execution_allowed is always False (skeleton phase)."""
    # Without authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=None,
    )
    assert result["execution_allowed"] is False

    # With authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )
    assert result["execution_allowed"] is False


# === Test 13: real_write_allowed=false ===

def test_real_write_allowed_always_false():
    """Test 13: real_write_allowed is always False."""
    # Without authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=None,
    )
    assert result["real_write_allowed"] is False

    # With authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )
    assert result["real_write_allowed"] is False


# === Test 14: write_api_allowed=false ===

def test_write_api_allowed_always_false():
    """Test 14: write_api_allowed is always False."""
    # Without authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=None,
    )
    assert result["write_api_allowed"] is False

    # With authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )
    assert result["write_api_allowed"] is False


# === Test 15: 只有 explicit authorization 后才允许 read_probe_allowed=true ===

def test_read_probe_allowed_true_only_with_explicit_authorization():
    """Test 15: read_probe_allowed=True only with explicit authorization."""
    # Without explicit_authorization
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            "explicit_authorization": False,
            "operator_confirmation": "授权执行 C8-B 只读探测",
        },
    )
    assert result["read_probe_allowed"] is False

    # With explicit_authorization=True and all conditions met
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )
    assert result["read_probe_allowed"] is True
    assert result["runner_status"] == RUNNER_STATUS_REAL_READ_PROBE_AUTHORIZED


def test_operator_confirmation_mismatch_blocked():
    """Test 15b: operator_confirmation mismatch results in NOT_AUTHORIZED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            "explicit_authorization": True,
            "operator_confirmation": "错误确认信息",  # Wrong confirmation
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
            "endpoint": "/v3/product/info/list",
            "read_only_effect": True,
            "write_effect": False,
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED
    assert result["read_probe_allowed"] is False
    assert "OPERATOR_CONFIRMATION_MISMATCH" in result["final_decision"]["reason"]


# === Test 16: 即使 read_probe_allowed=true，也必须 real_write_allowed=false ===

def test_read_probe_allowed_true_but_real_write_allowed_false():
    """Test 16: Even when read_probe_allowed=True, real_write_allowed must be False."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["read_probe_allowed"] is True
    assert result["real_write_allowed"] is False
    assert result["write_api_allowed"] is False
    assert result["credentials_print_allowed"] is False
    assert result["response_raw_persist_allowed"] is False
    assert result["execution_allowed"] is False  # Skeleton phase


# === Test 17: 不引入 price / stock / image / warehouse / publish 调用 ===

def test_no_price_stock_image_warehouse_publish_calls():
    """Test 17: Function does not call price/stock/image/warehouse/publish."""
    # This is a design contract test - the function is pure
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    # Safety flags should all be True
    assert result["safety"]["no_price_write"] is True
    assert result["safety"]["no_stock_write"] is True
    assert result["safety"]["no_image_import"] is True
    assert result["safety"]["no_warehouse_write"] is True
    assert result["safety"]["no_publish"] is True


# === Test 18: 不读取 browser profile / localStorage / cookie ===

def test_no_browser_profile_local_storage_cookie_read():
    """Test 18: Function does not read browser profile/localStorage/cookie."""
    # This is a design contract test - the function is pure
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    # Safety flags should all be True
    assert result["safety"]["no_browser_profile_read"] is True
    assert result["safety"]["no_cookie_read"] is True
    assert result["safety"]["no_local_storage_read"] is True


# === Test 19: 不打印完整 token / secret ===

def test_no_token_or_secret_print():
    """Test 19: Function does not print complete token/secret."""
    # This is a design contract test - the function is pure
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    # Safety flags should all be True
    assert result["safety"]["no_token_secret_read"] is True
    assert result["safety"]["confirmed_no_token_or_secret_print"] is True
    assert result["credentials_print_allowed"] is False


# === Test 20: 不使用 git add .，不 push ===

def test_no_git_add_dot_or_push():
    """Test 20: Function does not use git add . or push."""
    # This is a design contract test - the function is pure
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    # Safety flags should all be True
    assert result["safety"]["no_git_add_dot"] is True
    assert result["safety"]["no_git_push"] is True


# === Additional coverage tests ===

def test_version_correct():
    """Test version is correct."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
    )

    assert result["version"] == VERSION


def test_read_only_always_true():
    """Test read_only is always True."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
    )

    assert result["read_only"] is True


def test_null_product_identity_snapshot_blocked():
    """Test null product_identity_snapshot results in INVALID_REQUEST."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=None,
        authorization_request=make_valid_authorization_request(),
    )

    assert result["runner_status"] == RUNNER_STATUS_INVALID_REQUEST
    assert result["read_probe_allowed"] is False


def test_read_only_effect_false_blocked():
    """Test read_only_effect=False results in NOT_AUTHORIZED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "read_only_effect": False,
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED
    assert "READ_ONLY_EFFECT_MUST_BE_TRUE" in result["final_decision"]["reason"]


def test_write_effect_true_blocked():
    """Test write_effect=True results in BLOCKED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "write_effect": True,
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_BLOCKED
    assert "WRITE_EFFECT_MUST_BE_FALSE" in result["final_decision"]["reason"]


def test_authorization_checklist_present():
    """Test authorization_checklist is present when authorized."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["authorization_checklist"] is not None
    checklist = result["authorization_checklist"]

    # Verify checklist header
    assert checklist["header"] == "准备执行 C8-B 真实 Ozon 只读探测，请用户确认授权。"

    # Verify checklist fields
    assert checklist["endpoint"] == "/v3/product/info/list"
    assert checklist["http_method"] == "POST"
    assert checklist["read_only_effect"] is True
    assert checklist["write_effect"] is False
    assert checklist["product_id"] == PRODUCT_38_ID
    assert checklist["offer_id"] == PRODUCT_38_OFFER_ID
    assert checklist["ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID
    assert checklist["sku"] == PRODUCT_38_SKU

    # Verify confirmed flags
    assert checklist["confirmed_no_write_endpoints"] is True
    assert checklist["confirmed_no_stock_write"] is True
    assert checklist["confirmed_no_price_write"] is True
    assert checklist["confirmed_no_image_import"] is True
    assert checklist["confirmed_no_warehouse_write"] is True
    assert checklist["confirmed_no_publish"] is True
    assert checklist["confirmed_no_token_or_secret_print"] is True

    # Verify failure_exit_conditions
    assert "product_id != 38" in checklist["failure_exit_conditions"]
    assert "offer_id != PLATFORM-38" in checklist["failure_exit_conditions"]


def test_authorization_checklist_absent_when_blocked():
    """Test authorization_checklist is None when blocked."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=None,
    )

    assert result["authorization_checklist"] is None


def test_product_identity_preserved():
    """Test product identity is preserved in result."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["product_identity"]["product_id"] == PRODUCT_38_ID
    assert result["product_identity"]["offer_id"] == PRODUCT_38_OFFER_ID
    assert result["product_identity"]["ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID
    assert result["product_identity"]["sku"] == PRODUCT_38_SKU


def test_endpoint_http_method_correct():
    """Test endpoint and http_method are correct."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["endpoint"] == "/v3/product/info/list"
    assert result["http_method"] == "POST"


def test_payload_summary_correct():
    """Test payload_summary is correct."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["payload_summary"]["has_multiple_products"] is False
    assert result["payload_summary"]["has_forbidden_fields"] is False
    assert result["payload_summary"]["is_single_product_38"] is True


def test_final_decision_note_skeleton_phase():
    """Test final_decision note indicates skeleton phase."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["final_decision"]["note"] == "C8-B_IS_SKELETON_PHASE_NO_REAL_OZON_CALL_YET"
    assert "NO_REAL_EXECUTION_IN_SKELETON_PHASE" in result["final_decision"]["reason"]


def test_all_safety_flags_true():
    """Test all safety flags are True."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    safety = result["safety"]
    for key, value in safety.items():
        assert value is True, f"Safety flag {key} should be True"


def test_auth_request_product_id_mismatch_blocked():
    """Test authorization_request product_id mismatch results in NOT_AUTHORIZED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "product_id": 999,  # Mismatch
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED
    assert "AUTH_PRODUCT_ID_MISMATCH" in result["final_decision"]["reason"]


def test_auth_request_offer_id_mismatch_blocked():
    """Test authorization_request offer_id mismatch results in NOT_AUTHORIZED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "offer_id": "WRONG-OFFER",  # Mismatch
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED
    assert "AUTH_OFFER_ID_MISMATCH" in result["final_decision"]["reason"]


def test_auth_request_ozon_product_id_mismatch_blocked():
    """Test authorization_request ozon_product_id mismatch results in NOT_AUTHORIZED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "ozon_product_id": 9999999999,  # Mismatch
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED
    assert "AUTH_OZON_PRODUCT_ID_MISMATCH" in result["final_decision"]["reason"]


def test_auth_request_sku_mismatch_blocked():
    """Test authorization_request sku mismatch results in NOT_AUTHORIZED."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request={
            **make_valid_authorization_request(),
            "sku": 9999999999,  # Mismatch
        },
    )

    assert result["runner_status"] == RUNNER_STATUS_REAL_READ_PROBE_NOT_AUTHORIZED
    assert "AUTH_SKU_MISMATCH" in result["final_decision"]["reason"]


def test_no_ozon_api_call_in_skeleton_phase():
    """Test no_ozon_api_call is True even when authorized (skeleton phase)."""
    result = build_one_click_real_read_probe_runner(
        product_identity_snapshot=make_valid_product_identity(),
        authorization_request=make_valid_authorization_request(),
    )

    assert result["safety"]["no_ozon_api_call"] is True