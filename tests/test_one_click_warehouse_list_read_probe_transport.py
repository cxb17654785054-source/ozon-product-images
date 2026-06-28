# -*- coding: utf-8 -*-
"""Tests for C9-H Read-Only Warehouse List Probe Transport.

This test module validates:
1. Only /v2/warehouse/list allowed
2. Only POST allowed
3. Only empty payload {} allowed
4. Forbidden payload fields blocked
5. /v2/products/stocks forbidden
6. Price/publish/image/product import forbidden
7. Old authorization phrases blocked
8. Correct authorization makes transport read-only ready
9. raw_response_persisted=False
10. credentials_printed=False
11. No OzonAPIClient import
12. Product 38 visibility doesn't affect authorization

SAFETY: This test module does NOT:
- Call real Ozon API
- Read credentials
- Write to any endpoint
"""
import pytest

from app.services.one_click_warehouse_list_read_probe_transport import (
    VERSION,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    REQUIRED_AUTHORIZATION_PHRASE,
    FORBIDDEN_AUTHORIZATION_PHRASES,
    FORBIDDEN_WRITE_ENDPOINTS,
    FORBIDDEN_PAYLOAD_FIELDS,
    build_warehouse_list_read_probe_transport,
    validate_endpoint_is_allowed,
    validate_payload_is_empty,
    validate_authorization_phrase,
    is_transport_ready_for_call,
    get_required_authorization_phrase,
)


class TestAllowedEndpoint:
    """Test only /v2/warehouse/list is allowed."""

    def test_warehouse_list_endpoint_allowed(self):
        """Test 1: Only /v2/warehouse/list allowed."""
        result = validate_endpoint_is_allowed("/v2/warehouse/list")
        assert result["valid"] is True
        assert result["error"] is None

    def test_other_endpoint_not_allowed(self):
        """Test: Other endpoints are not allowed."""
        result = validate_endpoint_is_allowed("/v3/product/info/list")
        assert result["valid"] is False
        assert result["error"] is not None

    def test_v2_products_stocks_forbidden(self):
        """Test 5: /v2/products/stocks must be forbidden."""
        result = validate_endpoint_is_allowed("/v2/products/stocks")
        assert result["valid"] is False
        assert "forbidden" in result["error"].lower()

    def test_forbidden_write_endpoints_list_complete(self):
        """Test 6: Forbidden write endpoints list contains all expected."""
        expected = [
            "/v2/products/stocks",
            "/v1/product/import/prices",
            "/v5/product/info/prices",
            "/v3/product/import",
            "/v1/product/pictures/import",
            "/v2/product/pictures/import",
            "/v1/product/action/timer/update",
            "/v1/product/visibility/set",
        ]
        for endpoint in expected:
            assert endpoint in FORBIDDEN_WRITE_ENDPOINTS


class TestAllowedMethod:
    """Test only POST is allowed."""

    def test_post_allowed(self):
        """Test 2: Only POST allowed."""
        transport = build_warehouse_list_read_probe_transport(
            method="POST",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["method"] == "POST"

    def test_get_not_allowed(self):
        """Test: GET is not allowed."""
        transport = build_warehouse_list_read_probe_transport(
            method="GET",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"
        assert any("METHOD_NOT_ALLOWED" in r for r in transport["blocked_reasons"])

    def test_put_not_allowed(self):
        """Test: PUT is not allowed."""
        transport = build_warehouse_list_read_probe_transport(
            method="PUT",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["transport_status"] == "BLOCKED"


class TestPayloadValidation:
    """Test payload validation."""

    def test_empty_payload_allowed(self):
        """Test 3: Empty payload {} allowed."""
        result = validate_payload_is_empty({})
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_none_payload_converted_to_empty(self):
        """Test: None payload is converted to empty {}."""
        transport = build_warehouse_list_read_probe_transport(
            payload=None,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["payload"] == {}
        # May still be blocked due to other reasons (endpoint/method)

    def test_stock_field_forbidden(self):
        """Test 4: payload stock field must be blocked."""
        result = validate_payload_is_empty({"stock": 1})
        assert result["valid"] is False
        assert any("stock" in e.lower() for e in result["errors"])

    def test_warehouse_id_field_forbidden(self):
        """Test 4: payload warehouse_id field must be blocked."""
        result = validate_payload_is_empty({"warehouse_id": 123})
        assert result["valid"] is False
        assert any("warehouse_id" in e.lower() for e in result["errors"])

    def test_offer_id_field_forbidden(self):
        """Test 4: payload offer_id field must be blocked."""
        result = validate_payload_is_empty({"offer_id": "PLATFORM-38"})
        assert result["valid"] is False
        assert any("offer_id" in e.lower() for e in result["errors"])

    def test_product_id_field_forbidden(self):
        """Test 4: payload product_id field must be blocked."""
        result = validate_payload_is_empty({"product_id": [5178756010]})
        assert result["valid"] is False
        assert any("product_id" in e.lower() for e in result["errors"])

    def test_price_field_forbidden(self):
        """Test 4: payload price field must be blocked."""
        result = validate_payload_is_empty({"price": 100})
        assert result["valid"] is False
        assert any("price" in e.lower() for e in result["errors"])

    def test_images_field_forbidden(self):
        """Test 4: payload images field must be blocked."""
        result = validate_payload_is_empty({"images": ["url1"]})
        assert result["valid"] is False
        assert any("images" in e.lower() for e in result["errors"])

    def test_forbidden_payload_fields_set_complete(self):
        """Test: Forbidden payload fields set contains all expected."""
        expected = {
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
        for field in expected:
            assert field in FORBIDDEN_PAYLOAD_FIELDS

    def test_payload_with_unknown_field_blocked(self):
        """Test: Payload with any field is blocked."""
        result = validate_payload_is_empty({"unknown_field": "value"})
        assert result["valid"] is False
        # Should be blocked because payload must be empty
        assert any("empty" in e.lower() or "fields" in e.lower() for e in result["errors"])


class TestAuthorizationPhrase:
    """Test authorization phrase validation."""

    def test_correct_authorization_phrase(self):
        """Test: Correct C9-H authorization phrase."""
        result = validate_authorization_phrase(REQUIRED_AUTHORIZATION_PHRASE)
        assert result["valid"] is True
        assert result["status"] == "AUTHORIZED"

    def test_missing_authorization_phrase(self):
        """Test 7: Missing authorization phrase blocked."""
        result = validate_authorization_phrase(None)
        assert result["valid"] is False
        assert result["status"] == "MISSING"

    def test_old_phrase_c9b_blocked(self):
        """Test 7: Old C9-B authorization phrase blocked."""
        old_phrase = "授权执行 C9-B Product 38 stock=1 真实库存写入"
        result = validate_authorization_phrase(old_phrase)
        assert result["valid"] is False
        assert result["status"] == "FORBIDDEN_OLD"

    def test_old_phrase_c8c4_blocked(self):
        """Test 7: Old C8-C.4 authorization phrase blocked."""
        old_phrase = "授权执行 C8-C.4 offer_id 只读探测"
        result = validate_authorization_phrase(old_phrase)
        assert result["valid"] is False
        assert result["status"] == "FORBIDDEN_OLD"

    def test_old_phrase_c8c1_blocked(self):
        """Test 7: Old C8-C.1 authorization phrase blocked."""
        old_phrase = "授权执行 C8-C.1 product_id 只读探测"
        result = validate_authorization_phrase(old_phrase)
        assert result["valid"] is False
        assert result["status"] == "FORBIDDEN_OLD"

    def test_mismatch_authorization_phrase(self):
        """Test 7: Mismatch authorization phrase blocked."""
        result = validate_authorization_phrase("wrong phrase")
        assert result["valid"] is False
        assert result["status"] == "MISMATCH"

    def test_forbidden_authorization_phrases_list_complete(self):
        """Test: Forbidden authorization phrases list contains all expected."""
        expected = [
            "授权执行 C9-B Product 38 stock=1 真实库存写入",
            "授权执行 C8-C.4 offer_id 只读探测",
            "授权执行 C8-C.1 product_id 只读探测",
        ]
        for phrase in expected:
            assert phrase in FORBIDDEN_AUTHORIZATION_PHRASES


class TestTransportReady:
    """Test transport readiness."""

    def test_correct_auth_makes_transport_ready(self):
        """Test 8: Correct authorization makes transport read-only ready."""
        transport = build_warehouse_list_read_probe_transport(
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert transport["authorization_status"] == "AUTHORIZED"
        assert transport["transport_status"] == "READY_FOR_SINGLE_READ_ONLY_CALL"

    def test_wrong_auth_transport_blocked(self):
        """Test: Wrong authorization keeps transport blocked."""
        transport = build_warehouse_list_read_probe_transport(
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase="wrong phrase",
        )
        assert transport["authorization_status"] == "BLOCKED"
        assert transport["transport_status"] == "BLOCKED"

    def test_is_transport_ready_for_call(self):
        """Test: is_transport_ready_for_call function."""
        transport = build_warehouse_list_read_probe_transport(
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert is_transport_ready_for_call(transport) is True

    def test_blocked_transport_not_ready(self):
        """Test: Blocked transport is not ready."""
        transport = build_warehouse_list_read_probe_transport(
            endpoint="/v2/products/stocks",  # Forbidden endpoint
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert is_transport_ready_for_call(transport) is False


class TestSafetyFlags:
    """Test safety flags."""

    def test_raw_response_not_persisted(self):
        """Test 11: raw_response_persisted=False."""
        transport = build_warehouse_list_read_probe_transport()
        assert transport["raw_response_persisted"] is False

    def test_credentials_not_printed(self):
        """Test 12: credentials_printed=False."""
        transport = build_warehouse_list_read_probe_transport()
        assert transport["credentials_printed"] is False

    def test_all_write_flags_false(self):
        """Test: All write flags are False."""
        transport = build_warehouse_list_read_probe_transport()
        assert transport["ozon_write_allowed"] is False
        assert transport["stock_write_allowed"] is False
        assert transport["price_write_allowed"] is False
        assert transport["publish_allowed"] is False
        assert transport["image_import_allowed"] is False
        assert transport["product_import_allowed"] is False


class TestNoRealCall:
    """Test no real Ozon calls are made."""

    def test_build_transport_does_not_call_api(self):
        """Test 14: build_transport does not call real Ozon API."""
        # This test verifies the function is pure (no side effects)
        transport = build_warehouse_list_read_probe_transport()
        # Should succeed without API credentials
        assert transport is not None
        assert transport["version"] == VERSION

    def test_no_api_client_import(self):
        """Test 13: Module does not import OzonAPIClient."""
        import app.services.one_click_warehouse_list_read_probe_transport as module
        import inspect
        source = inspect.getsource(module)
        assert "OzonAPIClient" not in source


class TestProduct38Visibility:
    """Test Product 38 visibility doesn't affect authorization."""

    def test_product_38_visibility_not_in_transport(self):
        """Test 15: Product 38 visibility doesn't affect transport authorization."""
        # Transport doesn't even have product_38_visible field
        transport = build_warehouse_list_read_probe_transport(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        # Transport is about warehouse list, not Product 38 visibility
        assert "product_38_visible" not in transport

    def test_transport_does_not_check_product_38(self):
        """Test: Transport doesn't check Product 38 identity."""
        transport = build_warehouse_list_read_probe_transport(
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        # Transport should be ready regardless of Product 38
        assert transport["transport_status"] == "READY_FOR_SINGLE_READ_ONLY_CALL"


class TestGetRequiredAuthorizationPhrase:
    """Test get_required_authorization_phrase function."""

    def test_get_required_authorization_phrase(self):
        """Test: Get required authorization phrase."""
        phrase = get_required_authorization_phrase()
        assert phrase == REQUIRED_AUTHORIZATION_PHRASE
        assert phrase == "授权执行 C9-H warehouse list 只读探测"


class TestTransportVersion:
    """Test transport version."""

    def test_transport_version(self):
        """Test: Transport version is correct."""
        transport = build_warehouse_list_read_probe_transport()
        assert transport["version"] == VERSION
        assert VERSION == "one_click_warehouse_list_read_probe_transport_v1"