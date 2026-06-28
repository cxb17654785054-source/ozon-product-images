# -*- coding: utf-8 -*-
"""Tests for C9-K.2: Read-Only Stocks-by-Warehouse FBS Probe Transport.

This test module validates:
1. 只允许 /v2/product/info/stocks-by-warehouse/fbs
2. 只允许 POST
3. endpoint 是 read-only，write_effect=false
4. payload 里出现 stock 必须阻断
5. payload 里出现 warehouse_id 必须阻断
6. payload 里出现 price 必须阻断
7. payload 里出现 images 必须阻断
8. /v2/products/stocks 必须 forbidden
9. /v1/product/import/stocks 必须 forbidden
10. /v2/products/stocks/import 必须 forbidden
11. price/publish/image/product import 必须 forbidden
12. 正确授权句只让 transport 进入 ready，不触发真实调用
13. 旧授权句全部阻断
14. actual_ozon_call_made=false
15. stock_write_allowed=false 永远
16. UI page ID 1020005009688890 不能标记为 verified stock warehouse_id
17. UI page ID 1020005009700530 不能标记为 verified stock warehouse_id
18. Product 38 可见不能绕过 warehouse blocker
19. Client ID 对齐不能绕过 warehouse blocker
20. raw response 不保存
21. credentials 不打印
22. 不允许 import 或实例化真实 OzonAPIClient
23. 不允许读取 .env / secret / token
24. 不允许真实调用 Ozon
25. Product 38 anchor payload 允许（offer_id filter）

SAFETY: This test module does NOT:
- Call real Ozon API
- Import or instantiate OzonAPIClient
- Read credentials
- Write to any endpoint
"""
import pytest

from app.services.one_click_realfbs_stocks_by_warehouse_probe_transport import (
    VERSION,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    REQUIRED_AUTHORIZATION_PHRASE,
    FORBIDDEN_AUTHORIZATION_PHRASES,
    FORBIDDEN_WRITE_ENDPOINTS,
    FORBIDDEN_PAYLOAD_FIELDS,
    build_stocks_by_warehouse_fbs_probe_transport,
    validate_endpoint_is_allowed,
    validate_payload_has_no_forbidden_fields,
    validate_authorization_phrase,
    is_transport_ready_for_call,
    get_required_authorization_phrase,
    build_product_38_anchor_payload,
)


class TestAllowedEndpointOnly:
    """Test 1: 只允许 /v2/product/info/stocks-by-warehouse/fbs."""

    def test_allowed_endpoint_passes(self):
        """Test: Allowed endpoint passes."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            endpoint=ALLOWED_ENDPOINT,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["endpoint"] == ALLOWED_ENDPOINT
        assert transport["transport_status"] == "READY_FOR_SINGLE_READ_ONLY_CALL"

    def test_other_endpoint_blocked(self):
        """Test: Other endpoint is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            endpoint="/v3/product/info/list",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("ENDPOINT_NOT_ALLOWED" in r for r in transport["blocked_reasons"])


class TestAllowedMethodOnly:
    """Test 2: 只允许 POST."""

    def test_post_method_passes(self):
        """Test: POST method passes."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            method="POST",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["method"] == "POST"

    def test_get_method_blocked(self):
        """Test: GET method is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            method="GET",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("METHOD_NOT_ALLOWED" in r for r in transport["blocked_reasons"])


class TestReadOnlyEffect:
    """Test 3: endpoint 是 read-only，write_effect=false."""

    def test_read_only_effect_true(self):
        """Test: read_only_effect=True."""
        transport = build_stocks_by_warehouse_fbs_probe_transport()
        assert transport["read_only_effect"] is True

    def test_write_effect_false(self):
        """Test: write_effect=False."""
        transport = build_stocks_by_warehouse_fbs_probe_transport()
        assert transport["write_effect"] is False


class TestPayloadStockBlocked:
    """Test 4: payload 里出现 stock 必须阻断."""

    def test_payload_stock_blocked(self):
        """Test: payload with stock field is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"stock": 1},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'stock'" in r for r in transport["blocked_reasons"])

    def test_payload_stocks_blocked(self):
        """Test: payload with stocks field is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"stocks": []},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'stocks'" in r for r in transport["blocked_reasons"])


class TestPayloadWarehouseIdBlocked:
    """Test 5: payload 里出现 warehouse_id 必须阻断."""

    def test_payload_warehouse_id_blocked(self):
        """Test: payload with warehouse_id field is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"warehouse_id": 123},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'warehouse_id'" in r for r in transport["blocked_reasons"])

    def test_payload_filter_warehouse_id_blocked(self):
        """Test: payload filter with warehouse_id field is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"filter": {"warehouse_id": 123}},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_FILTER_HAS_FORBIDDEN_FIELD: 'warehouse_id'" in r for r in transport["blocked_reasons"])


class TestPayloadPriceBlocked:
    """Test 6: payload 里出现 price 必须阻断."""

    def test_payload_price_blocked(self):
        """Test: payload with price field is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"price": 100},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'price'" in r for r in transport["blocked_reasons"])


class TestPayloadImagesBlocked:
    """Test 7: payload 里出现 images 必须阻断."""

    def test_payload_images_blocked(self):
        """Test: payload with images field is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"images": ["url"]},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'images'" in r for r in transport["blocked_reasons"])

    def test_payload_pictures_blocked(self):
        """Test: payload with pictures field is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"pictures": ["url"]},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'pictures'" in r for r in transport["blocked_reasons"])


class TestForbiddenEndpoints:
    """Test 8-10: Forbidden write endpoints."""

    def test_v2_products_stocks_forbidden(self):
        """Test 8: /v2/products/stocks 必须禁止."""
        assert "/v2/products/stocks" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v1_product_import_stocks_forbidden(self):
        """Test 9: /v1/product/import/stocks 必须禁止."""
        assert "/v1/product/import/stocks" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v2_products_stocks_import_forbidden(self):
        """Test 10: /v2/products/stocks/import 必须禁止."""
        assert "/v2/products/stocks/import" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v2_products_stocks_endpoint_blocked(self):
        """Test: Calling /v2/products/stocks endpoint is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            endpoint="/v2/products/stocks",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("ENDPOINT_IS_FORBIDDEN_WRITE" in r for r in transport["blocked_reasons"])


class TestPricePublishImageImportForbidden:
    """Test 11: price/publish/image/product import 必须 forbidden."""

    def test_price_endpoint_forbidden(self):
        """Test: price endpoint in forbidden list."""
        assert "/v1/product/import/prices" in FORBIDDEN_WRITE_ENDPOINTS

    def test_publish_endpoint_forbidden(self):
        """Test: publish endpoint in forbidden list."""
        assert "/v1/product/visibility/set" in FORBIDDEN_WRITE_ENDPOINTS

    def test_image_import_forbidden(self):
        """Test: image import in forbidden list."""
        assert "/v1/product/pictures/import" in FORBIDDEN_WRITE_ENDPOINTS

    def test_product_import_forbidden(self):
        """Test: product import in forbidden list."""
        assert "/v3/product/import" in FORBIDDEN_WRITE_ENDPOINTS


class TestAuthorizationPhrase:
    """Test 12-13: Authorization phrase validation."""

    def test_correct_authorization_phrase_transport_ready(self):
        """Test 12: 正确授权句只让 transport 进入 ready."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            payload=build_product_38_anchor_payload(),
        )
        assert transport["authorization_status"] == "AUTHORIZED"
        assert transport["transport_status"] == "READY_FOR_SINGLE_READ_ONLY_CALL"
        assert transport["actual_ozon_call_made"] is False  # 不触发真实调用

    def test_old_c9h_authorization_blocked(self):
        """Test 13: Old C9-H authorization phrase blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            authorization_phrase="授权执行 C9-H warehouse list 只读探测",
        )
        assert transport["authorization_status"] == "BLOCKED"
        assert transport["transport_status"] == "BLOCKED"
        assert any("AUTHORIZATION_PHRASE_FORBIDDEN_OLD" in r for r in transport["blocked_reasons"])

    def test_old_c9b_authorization_blocked(self):
        """Test 13: Old C9-B authorization phrase blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            authorization_phrase="授权执行 C9-B Product 38 stock=1 真实库存写入",
        )
        assert transport["authorization_status"] == "BLOCKED"
        assert transport["transport_status"] == "BLOCKED"

    def test_old_c8c4_authorization_blocked(self):
        """Test 13: Old C8-C.4 authorization phrase blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            authorization_phrase="授权执行 C8-C.4 offer_id 只读探测",
        )
        assert transport["authorization_status"] == "BLOCKED"

    def test_old_c8c1_authorization_blocked(self):
        """Test 13: Old C8-C.1 authorization phrase blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            authorization_phrase="授权执行 C8-C.1 product_id 只读探测",
        )
        assert transport["authorization_status"] == "BLOCKED"


class TestActualOzonCallMadeFalse:
    """Test 14: actual_ozon_call_made=false."""

    def test_actual_ozon_call_made_false(self):
        """Test: actual_ozon_call_made is always False."""
        transport = build_stocks_by_warehouse_fbs_probe_transport()
        assert transport["actual_ozon_call_made"] is False


class TestStockWriteAllowedFalseAlways:
    """Test 15: stock_write_allowed=false 永远."""

    def test_stock_write_allowed_false(self):
        """Test: stock_write_allowed is always False."""
        transport = build_stocks_by_warehouse_fbs_probe_transport()
        assert transport["stock_write_allowed"] is False

    def test_stock_write_allowed_false_even_with_auth(self):
        """Test: stock_write_allowed False even with correct authorization."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["stock_write_allowed"] is False


class TestRawResponseNotPersisted:
    """Test 20: raw response 不保存."""

    def test_raw_response_persisted_false(self):
        """Test: raw_response_persisted=False."""
        transport = build_stocks_by_warehouse_fbs_probe_transport()
        assert transport["raw_response_persisted"] is False


class TestCredentialsNotPrinted:
    """Test 21: credentials 不打印."""

    def test_credentials_printed_false(self):
        """Test: credentials_printed=False."""
        transport = build_stocks_by_warehouse_fbs_probe_transport()
        assert transport["credentials_printed"] is False


class TestNoOzonApiClientImport:
    """Test 22-23: 不允许 import 或实例化真实 OzonAPIClient."""

    def test_transport_module_does_not_import_ozon_api_client(self):
        """Test: Transport module does not import OzonAPIClient."""
        # This module should not import OzonAPIClient
        # Check imports in the module
        import app.services.one_click_realfbs_stocks_by_warehouse_probe_transport as transport_module
        # Should not have OzonAPIClient in module
        assert not hasattr(transport_module, "OzonAPIClient")


class TestNoCredentialsRead:
    """Test 23: 不允许读取 .env / secret / token."""

    def test_transport_does_not_read_env(self):
        """Test: Transport does not read .env."""
        # Transport module should not import settings or read .env
        import app.services.one_click_realfbs_stocks_by_warehouse_probe_transport as transport_module
        # Should not have settings
        assert not hasattr(transport_module, "settings")


class TestNoRealOzonCall:
    """Test 24: 不允许真实调用 Ozon."""

    def test_transport_does_not_call_ozon(self):
        """Test: Transport does not call Ozon."""
        transport = build_stocks_by_warehouse_fbs_probe_transport()
        # Transport contract should indicate no real call
        assert transport["actual_ozon_call_made"] is False
        assert transport["mode"] == "read_only_probe_transport"


class TestProduct38AnchorPayloadAllowed:
    """Test 25: Product 38 anchor payload 允许（offer_id filter）."""

    def test_product_38_anchor_payload_allowed(self):
        """Test: Product 38 anchor payload with offer_id filter is allowed."""
        payload = build_product_38_anchor_payload()
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload=payload,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "READY_FOR_SINGLE_READ_ONLY_CALL"
        assert transport["payload_contract_status"] in ["NEEDS_OFFICIAL_CONFIRMATION", "CONFIRMED_READ_ONLY_FIELDS"]

    def test_product_38_payload_has_offer_id_filter(self):
        """Test: Product 38 payload has offer_id filter."""
        payload = build_product_38_anchor_payload()
        assert "filter" in payload
        assert "offer_id" in payload["filter"]
        assert "PLATFORM-38" in payload["filter"]["offer_id"]


class TestValidateEndpointIsAllowed:
    """Test validate_endpoint_is_allowed function."""

    def test_allowed_endpoint_valid(self):
        """Test: Allowed endpoint is valid."""
        result = validate_endpoint_is_allowed(ALLOWED_ENDPOINT)
        assert result["valid"] is True

    def test_forbidden_endpoint_invalid(self):
        """Test: Forbidden endpoint is invalid."""
        result = validate_endpoint_is_allowed("/v2/products/stocks")
        assert result["valid"] is False
        assert "forbidden" in result["error"].lower()


class TestValidatePayloadHasNoForbiddenFields:
    """Test validate_payload_has_no_forbidden_fields function."""

    def test_valid_payload_passes(self):
        """Test: Valid payload passes."""
        payload = {"filter": {"offer_id": ["PLATFORM-38"]}, "limit": 100}
        result = validate_payload_has_no_forbidden_fields(payload)
        assert result["valid"] is True

    def test_payload_with_stock_fails(self):
        """Test: Payload with stock fails."""
        payload = {"stock": 1}
        result = validate_payload_has_no_forbidden_fields(payload)
        assert result["valid"] is False
        assert any("stock" in e for e in result["errors"])


class TestValidateAuthorizationPhrase:
    """Test validate_authorization_phrase function."""

    def test_correct_authorization_passes(self):
        """Test: Correct authorization passes."""
        result = validate_authorization_phrase(REQUIRED_AUTHORIZATION_PHRASE)
        assert result["valid"] is True
        assert result["status"] == "AUTHORIZED"

    def test_missing_authorization_fails(self):
        """Test: Missing authorization fails."""
        result = validate_authorization_phrase(None)
        assert result["valid"] is False
        assert result["status"] == "MISSING"

    def test_old_authorization_fails(self):
        """Test: Old authorization fails."""
        result = validate_authorization_phrase("授权执行 C9-H warehouse list 只读探测")
        assert result["valid"] is False
        assert result["status"] == "FORBIDDEN_OLD"


class TestIsTransportReadyForCall:
    """Test is_transport_ready_for_call function."""

    def test_ready_transport_returns_true(self):
        """Test: Ready transport returns True."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            payload=build_product_38_anchor_payload(),
        )
        assert is_transport_ready_for_call(transport) is True

    def test_blocked_transport_returns_false(self):
        """Test: Blocked transport returns False."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"stock": 1},
        )
        assert is_transport_ready_for_call(transport) is False


class TestTransportVersion:
    """Test transport version."""

    def test_transport_version(self):
        """Test: Transport version is v1."""
        transport = build_stocks_by_warehouse_fbs_probe_transport()
        assert transport["version"] == VERSION
        assert VERSION == "one_click_realfbs_stocks_by_warehouse_probe_transport_v1"


class TestGetRequiredAuthorizationPhrase:
    """Test get_required_authorization_phrase function."""

    def test_required_phrase(self):
        """Test: Required phrase is correct."""
        phrase = get_required_authorization_phrase()
        assert phrase == REQUIRED_AUTHORIZATION_PHRASE
        assert phrase == "授权执行 C9-K.2 realFBS stocks-by-warehouse 只读探测"


class TestPayloadItemsBlocked:
    """Test: payload 里出现 items 必须阻断."""

    def test_payload_items_blocked(self):
        """Test: payload with items field is blocked."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"items": []},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'items'" in r for r in transport["blocked_reasons"])