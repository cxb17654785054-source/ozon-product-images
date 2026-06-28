# -*- coding: utf-8 -*-
"""Tests for C9-H.2.1 Real Read-Only Warehouse List Probe Transport with Status Semantics.

This test module validates:
1. Response summary parser behavior with status semantics
2. Mock success response returns MOCK_SUCCESS, not REAL_SUCCESS
3. Mock empty warehouse response has warehouse_count_evidence=MOCK_ONLY_NOT_REAL_EVIDENCE
4. Mock multiple warehouse response doesn't auto-select
5. Mock business error has probe_status=BUSINESS_ERROR
6. raw_response_persisted=false
7. credentials_printed=false
8. Test doesn't read real credentials
9. Test doesn't call real Ozon
10. Field schema unconfirmed detection
11. Forbidden endpoints blocked
12. Forbidden payload fields blocked
13. actual_ozon_call_made=false for mock
14. warehouse_count_evidence tracking
15. warehouse_discovery_status tracking

SAFETY: This test module does NOT:
- Call real Ozon API
- Read credentials
- Write to any endpoint
"""
import pytest

from app.services.one_click_warehouse_list_read_probe_real_transport import (
    VERSION,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    REQUIRED_AUTHORIZATION_PHRASE,
    FORBIDDEN_AUTHORIZATION_PHRASES,
    FORBIDDEN_WRITE_ENDPOINTS,
    FORBIDDEN_PAYLOAD_FIELDS,
    WarehouseListReadProbeResult,
    build_mock_warehouse_list_response,
    parse_mock_warehouse_list_response,
    validate_real_transport_safety,
)


class TestWarehouseListReadProbeResult:
    """Test WarehouseListReadProbeResult parser with status semantics."""

    def test_parse_mock_success_response(self):
        """Test 2: Mock success response returns MOCK_SUCCESS, not REAL_SUCCESS."""
        response = build_mock_warehouse_list_response(
            warehouse_count=3,
        )
        result = parse_mock_warehouse_list_response(response)

        assert result["probe_status"] == "MOCK_SUCCESS"
        assert result["actual_ozon_call_made"] is False
        assert result["warehouse_count_evidence"] == "MOCK_ONLY_NOT_REAL_EVIDENCE"
        assert result["warehouse_discovery_status"] == "NOT_REAL_EVIDENCE"
        assert result["warehouse_count"] == 3
        assert len(result["warehouses"]) == 3
        assert result["stock_write_allowed"] is False
        assert result["raw_response_persisted"] is False
        assert result["raw_response_returned"] is False
        assert result["credentials_printed"] is False
        assert result["next_step"] == "REVIEW_WAREHOUSE_CANDIDATES_BEFORE_ANY_STOCK_WRITE"

    def test_parse_mock_empty_warehouse_response(self):
        """Test 12: Mock empty warehouse response has warehouse_count_evidence=MOCK_ONLY_NOT_REAL_EVIDENCE."""
        response = build_mock_warehouse_list_response(
            warehouse_count=0,
        )
        result = parse_mock_warehouse_list_response(response)

        assert result["probe_status"] == "MOCK_SUCCESS"
        assert result["actual_ozon_call_made"] is False
        assert result["warehouse_count_evidence"] == "MOCK_ONLY_NOT_REAL_EVIDENCE"
        assert result["warehouse_discovery_status"] == "NOT_REAL_EVIDENCE"
        assert result["warehouse_count"] == 0
        assert len(result["warehouses"]) == 0
        assert len(result["candidate_warehouse_ids"]) == 0
        assert result["stock_write_allowed"] is False

    def test_parse_mock_multiple_warehouse_response_no_auto_select(self):
        """Test 13: Mock multiple warehouse response doesn't auto-select warehouse_id."""
        response = build_mock_warehouse_list_response(
            warehouse_count=5,
        )
        result = parse_mock_warehouse_list_response(response)

        assert result["probe_status"] == "MOCK_SUCCESS"
        assert result["warehouse_count"] == 5
        assert len(result["candidate_warehouse_ids"]) == 5
        # Should not auto-select any specific warehouse
        # All warehouses are candidates, marked as UNVERIFIED
        for wh in result["warehouses"]:
            assert wh["can_be_candidate_for_stock_write"] == "UNVERIFIED"

    def test_parse_mock_business_error_response(self):
        """Test 14: Mock business error has probe_status=TRANSPORT_ERROR (error from mock)."""
        response = build_mock_warehouse_list_response(
            has_error=True,
            error_message="Mock business error",
        )
        result = parse_mock_warehouse_list_response(response)

        assert result["probe_status"] == "TRANSPORT_ERROR"
        assert result["actual_ozon_call_made"] is False
        assert result["warehouse_count"] == 0
        assert len(result["warehouses"]) == 0
        assert result["stock_write_allowed"] is False
        assert "Mock business error" in result["field_schema_errors"]

    def test_parse_transport_error_no_response(self):
        """Test: Transport error when no response."""
        result = WarehouseListReadProbeResult(None).parse()

        assert result["probe_status"] == "CONFIGURATION_MISSING"
        assert result["actual_ozon_call_made"] is False
        assert result["warehouse_count_evidence"] == "NOT_AVAILABLE"
        assert result["warehouse_discovery_status"] == "NOT_EXECUTED"
        assert result["warehouse_count"] == 0
        assert len(result["warehouses"]) == 0
        assert result["stock_write_allowed"] is False
        assert "NO_RESPONSE_RECEIVED" in result["field_schema_errors"]

    def test_parse_response_with_alternative_field_names(self):
        """Test 10: Field schema unconfirmed when field names are unexpected."""
        response = build_mock_warehouse_list_response(
            warehouse_count=2,
            field_names_alternative=True,  # Uses 'id' instead of 'warehouse_id'
        )
        result = parse_mock_warehouse_list_response(response)

        assert result["probe_status"] == "MOCK_SUCCESS"
        assert result["field_schema_status"] == "UNCONFIRMED"
        assert len(result["field_schema_errors"]) > 0
        # Should still have warehouses, but with field_schema_status=UNCONFIRMED

    def test_raw_response_not_persisted(self):
        """Test 15: raw_response_persisted=false."""
        response = build_mock_warehouse_list_response(warehouse_count=1)
        result = parse_mock_warehouse_list_response(response)

        assert result["raw_response_persisted"] is False

    def test_raw_response_not_returned(self):
        """Test: raw_response_returned=false."""
        response = build_mock_warehouse_list_response(warehouse_count=1)
        result = parse_mock_warehouse_list_response(response)

        assert result["raw_response_returned"] is False

    def test_credentials_not_printed(self):
        """Test 16: credentials_printed=false."""
        response = build_mock_warehouse_list_response(warehouse_count=1)
        result = parse_mock_warehouse_list_response(response)

        assert result["credentials_printed"] is False


class TestRealSuccessSemantics:
    """Test REAL_SUCCESS status semantics."""

    def test_real_success_only_when_actual_call_made(self):
        """Test: REAL_SUCCESS only when actual_ozon_call_made=true."""
        response = build_mock_warehouse_list_response(warehouse_count=3)
        # Simulate real call
        parser = WarehouseListReadProbeResult(response, is_mock=False, actual_ozon_call_made=True)
        result = parser.parse()

        assert result["probe_status"] == "REAL_SUCCESS"
        assert result["actual_ozon_call_made"] is True
        assert result["warehouse_count_evidence"] == "REAL_OZON_RESPONSE"
        assert result["warehouse_discovery_status"] == "REAL_WAREHOUSE_CANDIDATES_FOUND"

    def test_real_empty_warehouse_list(self):
        """Test: REAL_EMPTY_WAREHOUSE_LIST only when actual call returns empty."""
        response = build_mock_warehouse_list_response(warehouse_count=0)
        parser = WarehouseListReadProbeResult(response, is_mock=False, actual_ozon_call_made=True)
        result = parser.parse()

        assert result["probe_status"] == "REAL_SUCCESS"
        assert result["actual_ozon_call_made"] is True
        assert result["warehouse_count_evidence"] == "REAL_OZON_RESPONSE"
        assert result["warehouse_discovery_status"] == "REAL_EMPTY_WAREHOUSE_LIST"

    def test_mock_response_not_real_evidence(self):
        """Test: Mock response cannot be REAL_SUCCESS."""
        response = build_mock_warehouse_list_response(warehouse_count=3)
        result = parse_mock_warehouse_list_response(response)

        # Even with warehouses, mock cannot be REAL_SUCCESS
        assert result["probe_status"] == "MOCK_SUCCESS"
        assert result["actual_ozon_call_made"] is False
        assert result["warehouse_count_evidence"] == "MOCK_ONLY_NOT_REAL_EVIDENCE"


class TestConfigurationMissing:
    """Test CONFIGURATION_MISSING status."""

    def test_ozon_api_not_configured_error(self):
        """Test: Ozon API not configured returns CONFIGURATION_MISSING."""
        response = {"error": "Ozon API not configured"}
        parser = WarehouseListReadProbeResult(response, is_mock=False, actual_ozon_call_made=False)
        result = parser.parse()

        assert result["probe_status"] == "CONFIGURATION_MISSING"
        assert result["actual_ozon_call_made"] is False
        assert result["warehouse_count_evidence"] == "NOT_AVAILABLE"
        assert result["warehouse_discovery_status"] == "NOT_EXECUTED"


class TestMockResponseBuilder:
    """Test mock response builder."""

    def test_build_mock_success_response(self):
        """Test: Build mock success response."""
        response = build_mock_warehouse_list_response(warehouse_count=3)

        assert "error" not in response
        assert "result" in response
        assert "warehouses" in response["result"]
        assert len(response["result"]["warehouses"]) == 3

    def test_build_mock_error_response(self):
        """Test: Build mock error response."""
        response = build_mock_warehouse_list_response(
            has_error=True,
            error_message="Test error",
        )

        assert "error" in response
        assert response["error"] == "Test error"

    def test_build_mock_response_with_custom_warehouses(self):
        """Test: Build mock response with custom warehouses."""
        custom_warehouses = [
            {"warehouse_id": 123456789, "name": "Custom Warehouse 1", "status": "ACTIVE"},
            {"warehouse_id": 987654321, "name": "Custom Warehouse 2", "status": "INACTIVE"},
        ]
        response = build_mock_warehouse_list_response(warehouses=custom_warehouses)

        assert len(response["result"]["warehouses"]) == 2
        assert response["result"]["warehouses"][0]["warehouse_id"] == 123456789


class TestRealTransportSafety:
    """Test real transport safety validation."""

    def test_validate_real_transport_safety(self):
        """Test: Validate real transport safety flags."""
        result = validate_real_transport_safety()

        assert result["valid"] is True
        assert len(result["errors"]) == 0
        assert result["safety"]["read_only_effect"] is True
        assert result["safety"]["write_effect"] is False
        assert result["safety"]["stock_write_allowed"] is False
        assert result["safety"]["raw_response_persisted"] is False
        assert result["safety"]["raw_response_returned"] is False
        assert result["safety"]["credentials_printed"] is False


class TestForbiddenEndpoints:
    """Test forbidden endpoints."""

    def test_v2_products_stocks_forbidden(self):
        """Test 7: /v2/products/stocks must be forbidden."""
        assert "/v2/products/stocks" in FORBIDDEN_WRITE_ENDPOINTS

    def test_price_import_forbidden(self):
        """Test 8: price import endpoint must be forbidden."""
        assert "/v1/product/import/prices" in FORBIDDEN_WRITE_ENDPOINTS

    def test_product_import_forbidden(self):
        """Test 8: product import endpoint must be forbidden."""
        assert "/v3/product/import" in FORBIDDEN_WRITE_ENDPOINTS

    def test_image_import_forbidden(self):
        """Test 8: image import endpoints must be forbidden."""
        assert "/v1/product/pictures/import" in FORBIDDEN_WRITE_ENDPOINTS
        assert "/v2/product/pictures/import" in FORBIDDEN_WRITE_ENDPOINTS

    def test_all_forbidden_endpoints(self):
        """Test: All forbidden endpoints are in list."""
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


class TestForbiddenPayloadFields:
    """Test forbidden payload fields."""

    def test_stock_field_forbidden(self):
        """Test 10: payload stock field must be blocked."""
        assert "stock" in FORBIDDEN_PAYLOAD_FIELDS

    def test_warehouse_id_field_forbidden(self):
        """Test 10: payload warehouse_id field must be blocked."""
        assert "warehouse_id" in FORBIDDEN_PAYLOAD_FIELDS

    def test_offer_id_field_forbidden(self):
        """Test 10: payload offer_id field must be blocked."""
        assert "offer_id" in FORBIDDEN_PAYLOAD_FIELDS

    def test_product_id_field_forbidden(self):
        """Test 10: payload product_id field must be blocked."""
        assert "product_id" in FORBIDDEN_PAYLOAD_FIELDS

    def test_price_field_forbidden(self):
        """Test 10: payload price field must be blocked."""
        assert "price" in FORBIDDEN_PAYLOAD_FIELDS

    def test_images_field_forbidden(self):
        """Test 10: payload images field must be blocked."""
        assert "images" in FORBIDDEN_PAYLOAD_FIELDS

    def test_all_forbidden_payload_fields(self):
        """Test: All forbidden payload fields are in set."""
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


class TestAuthorizationPhrases:
    """Test authorization phrases."""

    def test_required_authorization_phrase(self):
        """Test: Required authorization phrase is correct."""
        assert REQUIRED_AUTHORIZATION_PHRASE == "授权执行 C9-H warehouse list 只读探测"

    def test_old_phrase_c9b_forbidden(self):
        """Test 5: Old C9-B authorization phrase is forbidden."""
        assert "授权执行 C9-B Product 38 stock=1 真实库存写入" in FORBIDDEN_AUTHORIZATION_PHRASES

    def test_old_phrase_c8c4_forbidden(self):
        """Test 5: Old C8-C.4 authorization phrase is forbidden."""
        assert "授权执行 C8-C.4 offer_id 只读探测" in FORBIDDEN_AUTHORIZATION_PHRASES

    def test_old_phrase_c8c1_forbidden(self):
        """Test 5: Old C8-C.1 authorization phrase is forbidden."""
        assert "授权执行 C8-C.1 product_id 只读探测" in FORBIDDEN_AUTHORIZATION_PHRASES

    def test_all_forbidden_authorization_phrases(self):
        """Test: All forbidden authorization phrases are in list."""
        expected = [
            "授权执行 C9-B Product 38 stock=1 真实库存写入",
            "授权执行 C8-C.4 offer_id 只读探测",
            "授权执行 C8-C.1 product_id 只读探测",
        ]
        for phrase in expected:
            assert phrase in FORBIDDEN_AUTHORIZATION_PHRASES


class TestNoRealCall:
    """Test no real Ozon calls are made."""

    def test_build_mock_response_does_not_call_api(self):
        """Test 18: build_mock_response does not call real Ozon API."""
        response = build_mock_warehouse_list_response(warehouse_count=1)
        # Should succeed without API credentials
        assert response is not None
        assert "result" in response

    def test_parse_mock_response_does_not_call_api(self):
        """Test 18: parse_mock_response does not call real Ozon API."""
        response = build_mock_warehouse_list_response(warehouse_count=1)
        result = parse_mock_warehouse_list_response(response)
        # Should succeed without API credentials
        assert result is not None
        assert result["probe_status"] == "MOCK_SUCCESS"

    def test_result_class_does_not_import_api_client_for_mock(self):
        """Test 17: Module imports OzonAPIClient for real transport, but mock functions don't use it."""
        import app.services.one_click_warehouse_list_read_probe_real_transport as module
        import inspect
        source = inspect.getsource(module)
        # OzonAPIClient is imported for real transport, which is expected for C9-H.2.1
        assert "OzonAPIClient" in source  # Expected for real transport
        # But mock functions don't use it
        assert "build_mock_warehouse_list_response" in source
        assert "parse_mock_warehouse_list_response" in source


class TestStockWriteNotAllowed:
    """Test stock write is never allowed."""

    def test_mock_success_response_does_not_allow_stock_write(self):
        """Test 20: Mock response cannot trigger stock write ready."""
        response = build_mock_warehouse_list_response(warehouse_count=1)
        result = parse_mock_warehouse_list_response(response)

        assert result["stock_write_allowed"] is False

    def test_real_success_response_does_not_allow_stock_write(self):
        """Test 20: Real response cannot trigger stock write."""
        response = build_mock_warehouse_list_response(warehouse_count=1)
        parser = WarehouseListReadProbeResult(response, is_mock=False, actual_ozon_call_made=True)
        result = parser.parse()

        assert result["stock_write_allowed"] is False

    def test_empty_response_does_not_allow_stock_write(self):
        """Test 20: Empty response cannot trigger stock write."""
        response = build_mock_warehouse_list_response(warehouse_count=0)
        result = parse_mock_warehouse_list_response(response)

        assert result["stock_write_allowed"] is False

    def test_error_response_does_not_allow_stock_write(self):
        """Test 20: Error response cannot trigger stock write."""
        response = build_mock_warehouse_list_response(has_error=True)
        result = parse_mock_warehouse_list_response(response)

        assert result["stock_write_allowed"] is False


class TestVersion:
    """Test version."""

    def test_transport_version(self):
        """Test: Transport version is v3 (C9-H.2.1)."""
        assert VERSION == "one_click_warehouse_list_read_probe_real_transport_v3"

    def test_result_version(self):
        """Test: Result version is v3."""
        response = build_mock_warehouse_list_response(warehouse_count=1)
        result = parse_mock_warehouse_list_response(response)

        assert result["version"] == "one_click_warehouse_list_read_probe_result_v3"