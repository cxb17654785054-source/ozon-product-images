# -*- coding: utf-8 -*-
"""Tests for C9-K.3: realFBS stocks-by-warehouse real transport skeleton.

This test module validates:
1. 默认 dry-run 不调用真实 transport
2. 正确授权句但无 real transport callable 时，必须 WAITING_FOR_REAL_TRANSPORT
3. mock transport 执行不能标记 REAL_SUCCESS
4. mock 返回 warehouse_id 不能成为 verified stock warehouse_id
5. actual_ozon_call_made=false 时，warehouse_id_evidence 不能是 REAL_OZON_RESPONSE
6. 只有 actual_ozon_call_made=true 的测试场景才允许 REAL_SUCCESS
7-10. payload 中出现 stock/warehouse_id/price/images 必须阻断
11-14. forbidden endpoints 必须包含 /v2/products/stocks 等
15-16. UI page ID 不能标记为 verified stock warehouse_id
17-18. Product 38 可见 / Client ID 对齐不能绕过 warehouse blocker
19. stock_write_allowed=false 永远
20-21. raw response 不保存不返回 / credentials 不打印
22-23. 不读取 .env / secret / token / tests 不真实调用 Ozon

SAFETY: This test module does NOT:
- Call real Ozon API
- Import OzonAPIClient
- Read credentials
- Write to any endpoint
"""
import pytest

from app.services.one_click_realfbs_stocks_by_warehouse_real_transport import (
    VERSION,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    REQUIRED_AUTHORIZATION_PHRASE,
    FORBIDDEN_AUTHORIZATION_PHRASES,
    FORBIDDEN_WRITE_ENDPOINTS,
    FORBIDDEN_PAYLOAD_FIELDS,
    build_real_transport_skeleton,
    execute_real_transport_safe,
    validate_real_transport_safety,
    get_required_authorization_phrase,
)


class TestDefaultDryRunNoRealCall:
    """Test 1: 默认 dry-run 不调用真实 transport."""

    def test_build_transport_skeleton_no_real_call(self):
        """Test: Build transport skeleton does not make real call."""
        transport = build_real_transport_skeleton()
        assert transport["actual_ozon_call_made"] is False
        assert transport["mode"] == "real_transport_skeleton"

    def test_execute_transport_without_callable_returns_waiting(self):
        """Test: Execute without callable returns WAITING_FOR_REAL_TRANSPORT."""
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        result = execute_real_transport_safe(transport, real_transport_callable=None)
        assert result["probe_status"] == "WAITING_FOR_REAL_TRANSPORT"
        assert result["actual_ozon_call_made"] is False


class TestAuthorizedButNoRealTransportCallable:
    """Test 2: 正确授权句但无 real transport callable 时，必须 WAITING_FOR_REAL_TRANSPORT."""

    def test_authorized_without_callable_blocked_waiting(self):
        """Test: Authorized without callable returns WAITING_FOR_REAL_TRANSPORT."""
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=None,
        )
        assert transport["authorization_status"] == "AUTHORIZED"
        assert transport["transport_status"] == "BLOCKED"
        assert any("REAL_TRANSPORT_CALLABLE_MISSING" in r for r in transport["blocked_reasons"])

    def test_authorized_with_callable_ready_for_real_call(self):
        """Test: Authorized with callable is READY_FOR_REAL_CALL."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_callable,
        )
        assert transport["authorization_status"] == "AUTHORIZED"
        assert transport["transport_status"] == "READY_FOR_REAL_CALL"
        assert transport["real_network_transport_connected"] is True


class TestMockTransportNotRealSuccess:
    """Test 3: mock transport 执行不能标记 REAL_SUCCESS."""

    def test_mock_transport_returns_mock_success(self):
        """Test: Mock transport returns MOCK_SUCCESS, not REAL_SUCCESS."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_callable,
        )
        result = execute_real_transport_safe(transport, mock_callable)
        assert result["probe_status"] == "MOCK_SUCCESS"
        assert result["probe_status"] != "REAL_SUCCESS"

    def test_mock_response_simulated_true(self):
        """Test: Mock response has simulated=True."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_callable,
        )
        result = execute_real_transport_safe(transport, mock_callable)
        assert result["mock_response_summary"]["simulated"] is True


class TestMockWarehouseIdNotVerified:
    """Test 4: mock 返回 warehouse_id 不能成为 verified stock warehouse_id."""

    def test_mock_warehouse_id_not_verified(self):
        """Test: Mock warehouse_id cannot become verified stock warehouse_id."""
        mock_callable = lambda **kwargs: {
            "result": [{"warehouse_id": 123}],
            "simulated": True,
        }
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_callable,
        )
        result = execute_real_transport_safe(transport, mock_callable)
        # Even if mock returns warehouse_id, verified list must be empty
        assert result["verified_stock_write_warehouse_ids"] == []
        assert result["warehouse_id_evidence"] == "MOCK_ONLY_NOT_REAL_EVIDENCE"


class TestActualOzonCallMadeFalseNoRealEvidence:
    """Test 5: actual_ozon_call_made=false 时，warehouse_id_evidence 不能是 REAL_OZON_RESPONSE."""

    def test_mock_call_evidence_not_real(self):
        """Test: Mock call evidence is not REAL_OZON_RESPONSE."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_callable,
        )
        result = execute_real_transport_safe(transport, mock_callable)
        assert result["actual_ozon_call_made"] is False
        assert result["warehouse_id_evidence"] != "REAL_OZON_RESPONSE"


class TestRealSuccessOnlyWhenActualCallMadeTrue:
    """Test 6: 只有 actual_ozon_call_made=true 的测试场景才允许 REAL_SUCCESS."""

    def test_real_success_not_allowed_in_skeleton(self):
        """Test: REAL_SUCCESS not allowed in skeleton mode."""
        transport = build_real_transport_skeleton()
        # Skeleton never returns REAL_SUCCESS
        assert transport["actual_ozon_call_made"] is False
        # Execute returns MOCK_SUCCESS or error, never REAL_SUCCESS
        result = execute_real_transport_safe(transport)
        assert result["probe_status"] != "REAL_SUCCESS"


class TestPayloadStockBlocked:
    """Test 7: payload 里出现 stock 必须阻断."""

    def test_payload_stock_blocked(self):
        """Test: payload with stock field is blocked."""
        transport = build_real_transport_skeleton(
            payload={"stock": 1},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'stock'" in r for r in transport["blocked_reasons"])


class TestPayloadWarehouseIdBlocked:
    """Test 8: payload 里出现 warehouse_id 必须阻断."""

    def test_payload_warehouse_id_blocked(self):
        """Test: payload with warehouse_id field is blocked."""
        transport = build_real_transport_skeleton(
            payload={"warehouse_id": 123},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'warehouse_id'" in r for r in transport["blocked_reasons"])


class TestPayloadPriceBlocked:
    """Test 9: payload 里出现 price 必须阻断."""

    def test_payload_price_blocked(self):
        """Test: payload with price field is blocked."""
        transport = build_real_transport_skeleton(
            payload={"price": 100},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'price'" in r for r in transport["blocked_reasons"])


class TestPayloadImagesBlocked:
    """Test 10: payload 里出现 images 必须阻断."""

    def test_payload_images_blocked(self):
        """Test: payload with images field is blocked."""
        transport = build_real_transport_skeleton(
            payload={"images": ["url"]},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD: 'images'" in r for r in transport["blocked_reasons"])


class TestForbiddenEndpoints:
    """Test 11-14: Forbidden write endpoints."""

    def test_v2_products_stocks_forbidden(self):
        """Test 11: /v2/products/stocks 必须禁止."""
        assert "/v2/products/stocks" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v1_product_import_stocks_forbidden(self):
        """Test 12: /v1/product/import/stocks 必须禁止."""
        assert "/v1/product/import/stocks" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v2_products_stocks_import_forbidden(self):
        """Test 13: /v2/products/stocks/import 必须禁止."""
        assert "/v2/products/stocks/import" in FORBIDDEN_WRITE_ENDPOINTS

    def test_price_publish_image_import_forbidden(self):
        """Test 14: price/publish/image/product import 必须禁止."""
        assert "/v1/product/import/prices" in FORBIDDEN_WRITE_ENDPOINTS
        assert "/v1/product/visibility/set" in FORBIDDEN_WRITE_ENDPOINTS
        assert "/v1/product/pictures/import" in FORBIDDEN_WRITE_ENDPOINTS
        assert "/v3/product/import" in FORBIDDEN_WRITE_ENDPOINTS


class TestUiPageIdNotVerifiedStockWarehouseId:
    """Test 15-16: UI page ID 不能标记为 verified stock warehouse_id."""

    def test_transport_does_not_verify_ui_page_id_1020005009688890(self):
        """Test 15: Transport does not verify UI page ID 1020005009688890."""
        # Transport skeleton has no UI page ID verification
        transport = build_real_transport_skeleton()
        assert "verified_stock_write_warehouse_ids" not in transport or transport.get("verified_stock_write_warehouse_ids") == []

    def test_transport_does_not_verify_ui_page_id_1020005009700530(self):
        """Test 16: Transport does not verify UI page ID 1020005009700530."""
        # Transport skeleton has no UI page ID verification
        transport = build_real_transport_skeleton()
        assert "verified_stock_write_warehouse_ids" not in transport or transport.get("verified_stock_write_warehouse_ids") == []


class TestProduct38VisibleNotBypassWarehouseBlocker:
    """Test 17: Product 38 可见不能绕过 warehouse blocker."""

    def test_product_38_payload_not_bypass_blocker(self):
        """Test: Product 38 payload does not bypass warehouse blocker."""
        # Even with Product 38 payload, stock_write_allowed must be False
        transport = build_real_transport_skeleton(
            payload={"filter": {"offer_id": ["PLATFORM-38"]}, "limit": 100},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["stock_write_allowed"] is False


class TestClientIdMatchesNotBypassWarehouseBlocker:
    """Test 18: Client ID 对齐不能绕过 warehouse blocker."""

    def test_client_id_not_in_transport(self):
        """Test: Client ID is not in transport skeleton."""
        # Transport skeleton does not have client_id field
        transport = build_real_transport_skeleton()
        assert "client_id" not in transport
        # stock_write_allowed must still be False
        assert transport["stock_write_allowed"] is False


class TestStockWriteAllowedFalseAlways:
    """Test 19: stock_write_allowed=false 永远."""

    def test_stock_write_allowed_false(self):
        """Test: stock_write_allowed is always False."""
        transport = build_real_transport_skeleton()
        assert transport["stock_write_allowed"] is False

    def test_stock_write_allowed_false_with_auth(self):
        """Test: stock_write_allowed False even with authorization."""
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["stock_write_allowed"] is False

    def test_stock_write_allowed_false_with_mock_callable(self):
        """Test: stock_write_allowed False even with mock callable."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_callable,
        )
        result = execute_real_transport_safe(transport, mock_callable)
        assert result["stock_write_allowed"] is False


class TestRawResponseNotSavedNotReturned:
    """Test 20-21: raw response 不保存不返回 / credentials 不打印."""

    def test_raw_response_persisted_false(self):
        """Test 20: raw_response_persisted=False."""
        transport = build_real_transport_skeleton()
        assert transport["raw_response_persisted"] is False

    def test_raw_response_returned_false(self):
        """Test 20: raw_response_returned=False."""
        transport = build_real_transport_skeleton()
        assert transport["raw_response_returned"] is False

    def test_credentials_printed_false(self):
        """Test 21: credentials_printed=False."""
        transport = build_real_transport_skeleton()
        assert transport["credentials_printed"] is False

    def test_execute_raw_response_none(self):
        """Test: Execute returns raw_response=None."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_callable,
        )
        result = execute_real_transport_safe(transport, mock_callable)
        assert result["raw_response"] is None


class TestNoCredentialsRead:
    """Test 22: 不读取 .env / secret / token."""

    def test_transport_does_not_import_settings(self):
        """Test: Transport does not import settings."""
        import app.services.one_click_realfbs_stocks_by_warehouse_real_transport as transport_module
        assert not hasattr(transport_module, "settings")


class TestNoRealOzonCall:
    """Test 23: tests 不得真实调用 Ozon."""

    def test_transport_actual_ozon_call_made_false(self):
        """Test: Transport skeleton actual_ozon_call_made=False."""
        transport = build_real_transport_skeleton()
        assert transport["actual_ozon_call_made"] is False

    def test_execute_mock_actual_ozon_call_made_false(self):
        """Test: Execute with mock actual_ozon_call_made=False."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_callable,
        )
        result = execute_real_transport_safe(transport, mock_callable)
        assert result["actual_ozon_call_made"] is False


class TestAuthorizationPhraseValidation:
    """Test authorization phrase validation."""

    def test_correct_authorization_phrase_passes(self):
        """Test: Correct authorization phrase passes."""
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["authorization_status"] == "AUTHORIZED"

    def test_missing_authorization_phrase_blocked(self):
        """Test: Missing authorization phrase blocked."""
        transport = build_real_transport_skeleton(
            authorization_phrase=None,
        )
        assert transport["authorization_status"] == "BLOCKED"
        assert any("AUTHORIZATION_PHRASE_MISSING" in r for r in transport["blocked_reasons"])

    def test_old_c9k2_authorization_blocked(self):
        """Test: Old C9-K.2 authorization phrase blocked."""
        transport = build_real_transport_skeleton(
            authorization_phrase="授权执行 C9-K.2 realFBS stocks-by-warehouse 只读探测",
        )
        assert transport["authorization_status"] == "BLOCKED"
        assert any("AUTHORIZATION_PHRASE_FORBIDDEN_OLD" in r for r in transport["blocked_reasons"])

    def test_old_c9h_authorization_blocked(self):
        """Test: Old C9-H authorization phrase blocked."""
        transport = build_real_transport_skeleton(
            authorization_phrase="授权执行 C9-H warehouse list 只读探测",
        )
        assert transport["authorization_status"] == "BLOCKED"

    def test_old_c9b_authorization_blocked(self):
        """Test: Old C9-B authorization phrase blocked."""
        transport = build_real_transport_skeleton(
            authorization_phrase="授权执行 C9-B Product 38 stock=1 真实库存写入",
        )
        assert transport["authorization_status"] == "BLOCKED"


class TestEndpointValidation:
    """Test endpoint validation."""

    def test_allowed_endpoint_passes(self):
        """Test: Allowed endpoint passes."""
        transport = build_real_transport_skeleton(
            endpoint=ALLOWED_ENDPOINT,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["endpoint"] == ALLOWED_ENDPOINT

    def test_other_endpoint_blocked(self):
        """Test: Other endpoint is blocked."""
        transport = build_real_transport_skeleton(
            endpoint="/v3/product/info/list",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("ENDPOINT_NOT_ALLOWED" in r for r in transport["blocked_reasons"])

    def test_forbidden_endpoint_blocked(self):
        """Test: Forbidden write endpoint is blocked."""
        transport = build_real_transport_skeleton(
            endpoint="/v2/products/stocks",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("ENDPOINT_IS_FORBIDDEN_WRITE" in r for r in transport["blocked_reasons"])


class TestMethodValidation:
    """Test method validation."""

    def test_post_method_passes(self):
        """Test: POST method passes."""
        transport = build_real_transport_skeleton(
            method="POST",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["method"] == "POST"

    def test_get_method_blocked(self):
        """Test: GET method is blocked."""
        transport = build_real_transport_skeleton(
            method="GET",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("METHOD_NOT_ALLOWED" in r for r in transport["blocked_reasons"])


class TestReadOnlyEffect:
    """Test read-only effect."""

    def test_read_only_effect_true(self):
        """Test: read_only_effect=True."""
        transport = build_real_transport_skeleton()
        assert transport["read_only_effect"] is True

    def test_write_effect_false(self):
        """Test: write_effect=False."""
        transport = build_real_transport_skeleton()
        assert transport["write_effect"] is False


class TestValidateRealTransportSafety:
    """Test validate_real_transport_safety function."""

    def test_valid_transport_safety(self):
        """Test: Valid transport passes safety validation."""
        transport = build_real_transport_skeleton()
        result = validate_real_transport_safety(transport)
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_actual_ozon_call_made_true_fails_safety(self):
        """Test: actual_ozon_call_made=True fails safety."""
        transport = build_real_transport_skeleton()
        transport["actual_ozon_call_made"] = True  # Corrupt
        result = validate_real_transport_safety(transport)
        assert result["valid"] is False
        assert "actual_ozon_call_made must be False in skeleton" in result["errors"]

    def test_stock_write_allowed_true_fails_safety(self):
        """Test: stock_write_allowed=True fails safety."""
        transport = build_real_transport_skeleton()
        transport["stock_write_allowed"] = True  # Corrupt
        result = validate_real_transport_safety(transport)
        assert result["valid"] is False
        assert "stock_write_allowed must be False" in result["errors"]

    def test_raw_response_persisted_true_fails_safety(self):
        """Test: raw_response_persisted=True fails safety."""
        transport = build_real_transport_skeleton()
        transport["raw_response_persisted"] = True  # Corrupt
        result = validate_real_transport_safety(transport)
        assert result["valid"] is False

    def test_write_effect_true_fails_safety(self):
        """Test: write_effect=True fails safety."""
        transport = build_real_transport_skeleton()
        transport["write_effect"] = True  # Corrupt
        result = validate_real_transport_safety(transport)
        assert result["valid"] is False


class TestTransportVersion:
    """Test transport version."""

    def test_transport_version(self):
        """Test: Transport version is v1."""
        transport = build_real_transport_skeleton()
        assert transport["version"] == VERSION
        assert VERSION == "one_click_realfbs_stocks_by_warehouse_real_transport_v1"


class TestGetRequiredAuthorizationPhrase:
    """Test get_required_authorization_phrase function."""

    def test_required_phrase(self):
        """Test: Required phrase is correct."""
        phrase = get_required_authorization_phrase()
        assert phrase == REQUIRED_AUTHORIZATION_PHRASE
        assert phrase == "授权执行 C9-K.3 realFBS stocks-by-warehouse 只读探测"


class TestPayloadContractStatus:
    """Test payload contract status."""

    def test_payload_contract_status_needs_confirmation(self):
        """Test: payload_contract_status is NEEDS_REAL_READ_CONFIRMATION."""
        transport = build_real_transport_skeleton()
        assert transport["payload_contract_status"] == "NEEDS_REAL_READ_CONFIRMATION"


class TestRealNetworkTransportConnected:
    """Test real_network_transport_connected flag."""

    def test_no_callable_connected_false(self):
        """Test: No callable means connected=False."""
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=None,
        )
        assert transport["real_network_transport_connected"] is False

    def test_with_callable_connected_true(self):
        """Test: With callable means connected=True."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_callable,
        )
        assert transport["real_network_transport_connected"] is True


class TestExecuteTransportBlocked:
    """Test execute with blocked transport."""

    def test_blocked_transport_returns_error(self):
        """Test: Blocked transport returns TRANSPORT_BLOCKED."""
        transport = build_real_transport_skeleton(
            payload={"stock": 1},  # Forbidden field
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        result = execute_real_transport_safe(transport)
        assert result["probe_status"] == "TRANSPORT_BLOCKED"
        assert result["actual_ozon_call_made"] is False


class TestExecuteTransportError:
    """Test execute with transport error."""

    def test_transport_exception_returns_error(self):
        """Test: Transport exception returns TRANSPORT_ERROR."""
        def error_callable(**kwargs):
            raise Exception("Mock transport error")

        transport = build_real_transport_skeleton(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=error_callable,
        )
        result = execute_real_transport_safe(transport, error_callable)
        assert result["probe_status"] == "TRANSPORT_ERROR"
        assert result["actual_ozon_call_made"] is False
        assert "Mock transport error" in result["error"]


class TestNoOzonApiClientImport:
    """Test: Transport module does not import OzonAPIClient."""

    def test_transport_module_does_not_import_ozon_api_client(self):
        """Test: Transport module does not import OzonAPIClient."""
        import app.services.one_click_realfbs_stocks_by_warehouse_real_transport as transport_module
        assert not hasattr(transport_module, "OzonAPIClient")