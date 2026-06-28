# -*- coding: utf-8 -*-
"""Tests for C9-B Guarded Stock Write Ozon Transport.

These tests verify the stock write transport:
1. Authorization gate (exact phrase match)
2. Endpoint whitelist
3. Method whitelist
4. Payload whitelist (offer_id, stock, warehouse_id)
5. warehouse_id_source validation
6. Forbidden phrases blocking
7. Forbidden payload fields blocking
8. Safety flags all False
9. Transport injection pattern
"""
from __future__ import annotations

import pytest

from app.services.one_click_stock_write_ozon_transport import (
    VERSION,
    PRODUCT_38_LOCAL_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_STOCK_VALUE,
    ALLOWED_WAREHOUSE_ID_SOURCE,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    FORBIDDEN_PAYLOAD_FIELDS,
    STATUS_WAITING_FOR_TRANSPORT,
    STATUS_BLOCKED,
    STATUS_READY_FOR_EXECUTION,
    STATUS_EXECUTED,
    REQUIRED_AUTHORIZATION_PHRASE,
    FORBIDDEN_AUTHORIZATION_PHRASES,
    StockWriteOzonTransport,
    build_stock_write_transport_contract,
    build_product_38_stock_write_transport_contract,
    fake_stock_write_transport,
)


class TestAuthorizationPhraseValidation:
    """Tests for authorization phrase validation."""

    def test_valid_authorization_phrase(self):
        """Exact match authorization phrase should pass."""
        result = StockWriteOzonTransport.validate_authorization_phrase(
            REQUIRED_AUTHORIZATION_PHRASE
        )

        assert result["valid"] is True
        assert result["errors"] == []

    def test_no_authorization_blocked(self):
        """Missing authorization should be blocked."""
        result = StockWriteOzonTransport.validate_authorization_phrase(None)

        assert result["valid"] is False
        assert "AUTHORIZATION_MISSING" in result["errors"]

    def test_wrong_authorization_blocked(self):
        """Wrong authorization phrase should be blocked."""
        result = StockWriteOzonTransport.validate_authorization_phrase(
            "错误的授权句"
        )

        assert result["valid"] is False
        assert "AUTHORIZATION_MISMATCH" in result["errors"]

    def test_partial_authorization_blocked(self):
        """Partial authorization phrase should be blocked."""
        partial_phrases = [
            "授权执行 C9-B",
            "Product 38 stock=1",
            "真实库存写入",
        ]

        for phrase in partial_phrases:
            result = StockWriteOzonTransport.validate_authorization_phrase(phrase)

            assert result["valid"] is False
            assert "AUTHORIZATION_MISMATCH" in result["errors"]

    def test_old_authorization_phrases_blocked(self):
        """Old authorization phrases should be blocked."""
        for forbidden_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
            result = StockWriteOzonTransport.validate_authorization_phrase(
                forbidden_phrase
            )

            assert result["valid"] is False
            assert any("AUTHORIZATION_FORBIDDEN" in e for e in result["errors"])

    def test_c8c4_authorization_blocked(self):
        """C8-C.4 authorization phrase should be blocked."""
        result = StockWriteOzonTransport.validate_authorization_phrase(
            "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测"
        )

        assert result["valid"] is False
        assert any("AUTHORIZATION_FORBIDDEN" in e for e in result["errors"])

    def test_c8c3_authorization_blocked(self):
        """C8-C.3 authorization phrase should be blocked."""
        result = StockWriteOzonTransport.validate_authorization_phrase(
            "授权执行 C8-C.3 商品身份解析 offer_id 只读探测"
        )

        assert result["valid"] is False

    def test_vague_authorization_blocked(self):
        """Vague authorization phrases should be blocked."""
        vague_phrases = [
            "授权上架",
            "授权写库存",
            "开始执行",
            "可以写了",
        ]

        for phrase in vague_phrases:
            result = StockWriteOzonTransport.validate_authorization_phrase(phrase)

            assert result["valid"] is False


class TestEndpointValidation:
    """Tests for endpoint validation."""

    def test_valid_endpoint(self):
        """Allowed endpoint should pass."""
        result = StockWriteOzonTransport.validate_endpoint(ALLOWED_ENDPOINT)

        assert result["valid"] is True
        assert result["errors"] == []

    def test_no_endpoint_blocked(self):
        """Missing endpoint should be blocked."""
        result = StockWriteOzonTransport.validate_endpoint(None)

        assert result["valid"] is False
        assert "ENDPOINT_MISSING" in result["errors"]

    def test_wrong_endpoint_blocked(self):
        """Wrong endpoint should be blocked."""
        wrong_endpoints = [
            "/v3/product/list",
            "/v2/product/info",
            "/v2/products/info",
            "/v2/products/prices",
            "/v2/products/import",
            "https://ozon.com/api/stocks",
        ]

        for endpoint in wrong_endpoints:
            result = StockWriteOzonTransport.validate_endpoint(endpoint)

            assert result["valid"] is False
            assert any("ENDPOINT_NOT_ALLOWED" in e for e in result["errors"])


class TestMethodValidation:
    """Tests for HTTP method validation."""

    def test_valid_method_post(self):
        """POST method should pass."""
        result = StockWriteOzonTransport.validate_method("POST")

        assert result["valid"] is True
        assert result["errors"] == []

    def test_valid_method_lowercase(self):
        """Lowercase 'post' should pass."""
        result = StockWriteOzonTransport.validate_method("post")

        assert result["valid"] is True

    def test_no_method_blocked(self):
        """Missing method should be blocked."""
        result = StockWriteOzonTransport.validate_method(None)

        assert result["valid"] is False
        assert "METHOD_MISSING" in result["errors"]

    def test_wrong_method_blocked(self):
        """Wrong methods should be blocked."""
        wrong_methods = ["GET", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"]

        for method in wrong_methods:
            result = StockWriteOzonTransport.validate_method(method)

            assert result["valid"] is False
            assert any("METHOD_NOT_ALLOWED" in e for e in result["errors"])


class TestPayloadValidation:
    """Tests for payload validation."""

    def test_valid_payload(self):
        """Valid payload should pass."""
        payload = {
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "stock": 1,
                    "warehouse_id": 123456,
                }
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is True
        assert result["errors"] == []

    def test_no_payload_blocked(self):
        """Missing payload should be blocked."""
        result = StockWriteOzonTransport.validate_payload(None)

        assert result["valid"] is False
        assert "PAYLOAD_MISSING" in result["errors"]

    def test_payload_not_dict_blocked(self):
        """Payload not dict should be blocked."""
        result = StockWriteOzonTransport.validate_payload("string payload")

        assert result["valid"] is False
        assert any("PAYLOAD_INVALID_TYPE" in e for e in result["errors"])

    def test_no_items_blocked(self):
        """Payload without items should be blocked."""
        payload = {"offer_id": "PLATFORM-38"}

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("ITEMS_INVALID_TYPE" in e for e in result["errors"])

    def test_empty_items_blocked(self):
        """Payload with empty items should be blocked."""
        payload = {"items": []}

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert "ITEMS_EMPTY" in result["errors"]

    def test_multiple_items_blocked(self):
        """Payload with multiple items should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456},
                {"offer_id": "PLATFORM-39", "stock": 1, "warehouse_id": 123456},
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("ITEMS_MULTIPLE" in e for e in result["errors"])

    def test_wrong_offer_id_blocked(self):
        """Payload with wrong offer_id should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-99", "stock": 1, "warehouse_id": 123456}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("OFFER_ID_MISMATCH" in e for e in result["errors"])

    def test_no_stock_blocked(self):
        """Payload without stock should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "warehouse_id": 123456}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert "STOCK_MISSING" in result["errors"]

    def test_stock_zero_blocked(self):
        """Payload with stock=0 should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 0, "warehouse_id": 123456}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("STOCK_NOT_POSITIVE" in e for e in result["errors"])

    def test_stock_negative_blocked(self):
        """Payload with negative stock should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": -1, "warehouse_id": 123456}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("STOCK_NOT_POSITIVE" in e for e in result["errors"])

    def test_stock_greater_than_one_blocked(self):
        """Payload with stock > 1 should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 2, "warehouse_id": 123456}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("STOCK_EXCEEDS_LIMIT" in e for e in result["errors"])

    def test_stock_large_blocked(self):
        """Payload with large stock should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 100, "warehouse_id": 123456}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("STOCK_EXCEEDS_LIMIT" in e for e in result["errors"])

    def test_no_warehouse_id_blocked(self):
        """Payload without warehouse_id should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert "WAREHOUSE_ID_MISSING" in result["errors"]

    def test_warehouse_id_zero_blocked(self):
        """Payload with warehouse_id=0 should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 0}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_NOT_POSITIVE" in e for e in result["errors"])

    def test_warehouse_id_negative_blocked(self):
        """Payload with negative warehouse_id should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": -1}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_NOT_POSITIVE" in e for e in result["errors"])

    def test_warehouse_id_string_blocked(self):
        """Payload with string warehouse_id should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": "abc"}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_INVALID_TYPE" in e for e in result["errors"])

    def test_price_field_blocked(self):
        """Payload with price field should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456, "price": 100}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("FORBIDDEN_FIELD" in e for e in result["errors"])

    def test_publish_field_blocked(self):
        """Payload with publish field should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456, "publish": True}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("FORBIDDEN_FIELD" in e for e in result["errors"])

    def test_image_field_blocked(self):
        """Payload with image field should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456, "image": "url"}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("FORBIDDEN_FIELD" in e for e in result["errors"])

    def test_images_field_blocked(self):
        """Payload with images field should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456, "images": ["url"]}
            ]
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("FORBIDDEN_FIELD" in e for e in result["errors"])

    def test_forbidden_field_at_root_blocked(self):
        """Payload with forbidden field at root level should be blocked."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}
            ],
            "price": 100,  # Forbidden at root
        }

        result = StockWriteOzonTransport.validate_payload(payload)

        assert result["valid"] is False
        assert any("FORBIDDEN_FIELD" in e for e in result["errors"])


class TestWarehouseIdSourceValidation:
    """Tests for warehouse_id_source validation."""

    def test_valid_source(self):
        """manual_operator_input source should pass."""
        result = StockWriteOzonTransport.validate_warehouse_id_source(
            "manual_operator_input"
        )

        assert result["valid"] is True
        assert result["errors"] == []

    def test_no_source_blocked(self):
        """Missing source should be blocked."""
        result = StockWriteOzonTransport.validate_warehouse_id_source(None)

        assert result["valid"] is False
        assert "WAREHOUSE_ID_SOURCE_MISSING" in result["errors"]

    def test_wrong_source_blocked(self):
        """Wrong source should be blocked."""
        wrong_sources = [
            "env_file",
            "secret",
            "token",
            "cookie",
            "browser_profile",
            "local_storage",
            "chrome_cdp_profile",
            "db_scan",
            "auto_detected",
            "unknown",
        ]

        for source in wrong_sources:
            result = StockWriteOzonTransport.validate_warehouse_id_source(source)

            assert result["valid"] is False
            assert any("WAREHOUSE_ID_SOURCE_NOT_ALLOWED" in e for e in result["errors"])


class TestBuildStockWriteTransportContract:
    """Tests for build_stock_write_transport_contract function."""

    def test_returns_correct_structure(self):
        """Should return correct contract structure."""
        contract = build_stock_write_transport_contract()

        assert contract["version"] == VERSION
        assert "status" in contract
        assert "authorization_validation" in contract
        assert "endpoint_validation" in contract
        assert "method_validation" in contract
        assert "payload_validation" in contract
        assert "warehouse_id_source_validation" in contract
        assert "safety" in contract
        assert "blockers" in contract

    def test_no_authorization_blocked(self):
        """No authorization should result in BLOCKED."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=None,
        )

        assert contract["status"] == STATUS_BLOCKED
        assert any("AUTHORIZATION_MISSING" in b for b in contract["blockers"])

    def test_wrong_authorization_blocked(self):
        """Wrong authorization should result in BLOCKED."""
        contract = build_stock_write_transport_contract(
            authorization_phrase="错误的授权句",
        )

        assert contract["status"] == STATUS_BLOCKED
        assert any("AUTHORIZATION_MISMATCH" in b for b in contract["blockers"])

    def test_old_authorization_blocked(self):
        """Old authorization phrases should result in BLOCKED."""
        for forbidden_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
            contract = build_stock_write_transport_contract(
                authorization_phrase=forbidden_phrase,
            )

            assert contract["status"] == STATUS_BLOCKED

    def test_wrong_endpoint_blocked(self):
        """Wrong endpoint should result in BLOCKED."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint="/v3/product/list",
        )

        assert contract["status"] == STATUS_BLOCKED
        assert any("ENDPOINT_NOT_ALLOWED" in b for b in contract["blockers"])

    def test_wrong_method_blocked(self):
        """Wrong method should result in BLOCKED."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method="GET",
        )

        assert contract["status"] == STATUS_BLOCKED
        assert any("METHOD_NOT_ALLOWED" in b for b in contract["blockers"])

    def test_wrong_payload_blocked(self):
        """Wrong payload should result in BLOCKED."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-99", "stock": 1}]},
        )

        assert contract["status"] == STATUS_BLOCKED
        assert any("OFFER_ID_MISMATCH" in b for b in contract["blockers"])

    def test_wrong_warehouse_id_source_blocked(self):
        """Wrong warehouse_id_source should result in BLOCKED."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
            warehouse_id_source="env_file",
        )

        assert contract["status"] == STATUS_BLOCKED
        assert any("WAREHOUSE_ID_SOURCE_NOT_ALLOWED" in b for b in contract["blockers"])

    def test_all_valid_waiting_for_transport(self):
        """All valid without transport should result in WAITING_FOR_TRANSPORT."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
            warehouse_id_source="manual_operator_input",
        )

        assert contract["status"] == STATUS_WAITING_FOR_TRANSPORT
        assert contract["blockers"] == []

    def test_all_valid_with_fake_transport_executed(self):
        """All valid with fake transport should result in EXECUTED."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
            warehouse_id_source="manual_operator_input",
            transport=fake_stock_write_transport,
        )

        assert contract["status"] == STATUS_EXECUTED
        assert contract["execution_result"]["success"] is True
        assert contract["write_call_made"] is True

    def test_safety_flags_all_false(self):
        """All safety flags must be False."""
        contract = build_stock_write_transport_contract()

        safety = contract["safety"]
        assert safety["real_write_allowed"] is False
        assert safety["write_api_allowed"] is False
        assert safety["stock_write_allowed"] is False
        assert safety["price_write_allowed"] is False
        assert safety["warehouse_write_allowed"] is False
        assert safety["publish_allowed"] is False
        assert safety["image_import_allowed"] is False
        assert safety["raw_response_persisted"] is False
        assert safety["credentials_print_allowed"] is False

    def test_safety_flags_false_even_when_executed(self):
        """Safety flags must be False even when executed."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
            warehouse_id_source="manual_operator_input",
            transport=fake_stock_write_transport,
        )

        assert contract["status"] == STATUS_EXECUTED
        safety = contract["safety"]
        for key, value in safety.items():
            assert value is False, f"{key} should be False"

    def test_raw_response_not_persisted(self):
        """raw_response_persisted must be False."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
            warehouse_id_source="manual_operator_input",
            transport=fake_stock_write_transport,
        )

        assert contract["raw_response_persisted"] is False

    def test_credentials_not_printed(self):
        """credentials_printed must be False."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
            warehouse_id_source="manual_operator_input",
            transport=fake_stock_write_transport,
        )

        assert contract["credentials_printed"] is False

    def test_no_real_ozon_call_confirmed(self):
        """no_real_ozon_call must be True."""
        contract = build_stock_write_transport_contract()

        assert contract["no_real_ozon_call"] is True

    def test_no_credentials_read_confirmed(self):
        """no_credentials_read must be True."""
        contract = build_stock_write_transport_contract()

        assert contract["no_credentials_read"] is True


class TestBuildProduct38StockWriteTransportContract:
    """Tests for build_product_38_stock_write_transport_contract function."""

    def test_valid_contract_waiting_for_transport(self):
        """Valid contract without transport should wait."""
        contract = build_product_38_stock_write_transport_contract(
            warehouse_id=123456,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )

        assert contract["status"] == STATUS_WAITING_FOR_TRANSPORT
        assert contract["blockers"] == []

    def test_valid_contract_with_fake_transport_executed(self):
        """Valid contract with fake transport should execute."""
        contract = build_product_38_stock_write_transport_contract(
            warehouse_id=123456,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            transport=fake_stock_write_transport,
        )

        assert contract["status"] == STATUS_EXECUTED
        assert contract["execution_result"]["success"] is True

    def test_no_authorization_blocked(self):
        """No authorization should be blocked."""
        contract = build_product_38_stock_write_transport_contract(
            warehouse_id=123456,
            authorization_phrase=None,
        )

        assert contract["status"] == STATUS_BLOCKED

    def test_invalid_warehouse_id_blocked(self):
        """Invalid warehouse_id should be blocked."""
        contract = build_product_38_stock_write_transport_contract(
            warehouse_id=0,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )

        assert contract["status"] == STATUS_BLOCKED
        assert any("WAREHOUSE_ID_NOT_POSITIVE" in b for b in contract["blockers"])

    def test_payload_has_correct_structure(self):
        """Payload should have correct structure."""
        contract = build_product_38_stock_write_transport_contract(
            warehouse_id=123456,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )

        payload_validation = contract["payload_validation"]
        summary = payload_validation["payload_summary"]
        assert summary["item_offer_id"] == "PLATFORM-38"
        assert summary["item_stock"] == 1
        assert summary["item_warehouse_id"] == 123456


class TestFakeStockWriteTransport:
    """Tests for fake_stock_write_transport function."""

    def test_returns_success(self):
        """Should return success."""
        result = fake_stock_write_transport(
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
        )

        assert result["success"] is True
        assert result["status_code"] == 200
        assert result["fake"] is True

    def test_returns_summary(self):
        """Should return summary."""
        result = fake_stock_write_transport(
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
        )

        summary = result["summary"]
        assert summary["offer_id"] == "PLATFORM-38"
        assert summary["stock"] == 1
        assert summary["warehouse_id"] == 123456


class TestMultipleBlockers:
    """Tests for multiple blockers."""

    def test_multiple_blockers_accumulate(self):
        """Multiple blockers should accumulate."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=None,  # Missing
            endpoint="/v3/product/list",  # Wrong
            method="GET",  # Wrong
        )

        assert contract["status"] == STATUS_BLOCKED
        assert len(contract["blockers"]) >= 3

    def test_all_gates_must_pass(self):
        """All gates must pass before execution."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,  # Valid
            endpoint=ALLOWED_ENDPOINT,  # Valid
            method=ALLOWED_METHOD,  # Valid
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1}]},  # Missing warehouse_id
            warehouse_id_source="manual_operator_input",  # Valid
        )

        assert contract["status"] == STATUS_BLOCKED
        assert any("WAREHOUSE_ID_MISSING" in b for b in contract["blockers"])


class TestSecurityBlockers:
    """Security-focused tests for blockers."""

    def test_forbidden_price_in_payload(self):
        """Price in payload should be blocked."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456, "price": 100}]},
            warehouse_id_source="manual_operator_input",
        )

        assert contract["status"] == STATUS_BLOCKED

    def test_forbidden_publish_in_payload(self):
        """Publish in payload should be blocked."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456, "publish": True}]},
            warehouse_id_source="manual_operator_input",
        )

        assert contract["status"] == STATUS_BLOCKED

    def test_forbidden_image_in_payload(self):
        """Image in payload should be blocked."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456, "image": "url"}]},
            warehouse_id_source="manual_operator_input",
        )

        assert contract["status"] == STATUS_BLOCKED

    def test_multiple_items_blocked(self):
        """Multiple items should be blocked."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [
                {"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456},
                {"offer_id": "PLATFORM-39", "stock": 1, "warehouse_id": 123456},
            ]},
            warehouse_id_source="manual_operator_input",
        )

        assert contract["status"] == STATUS_BLOCKED

    def test_wrong_offer_id_blocked(self):
        """Wrong offer_id should be blocked."""
        contract = build_stock_write_transport_contract(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-99", "stock": 1, "warehouse_id": 123456}]},
            warehouse_id_source="manual_operator_input",
        )

        assert contract["status"] == STATUS_BLOCKED

    def test_stock_not_one_blocked(self):
        """Stock not 1 should be blocked."""
        for stock_value in [0, -1, 2, 100]:
            contract = build_stock_write_transport_contract(
                authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
                endpoint=ALLOWED_ENDPOINT,
                method=ALLOWED_METHOD,
                payload={"items": [{"offer_id": "PLATFORM-38", "stock": stock_value, "warehouse_id": 123456}]},
                warehouse_id_source="manual_operator_input",
            )

            assert contract["status"] == STATUS_BLOCKED

    def test_warehouse_id_not_positive_blocked(self):
        """Warehouse_id not positive should be blocked."""
        for warehouse_value in [0, -1, "abc"]:
            contract = build_stock_write_transport_contract(
                authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
                endpoint=ALLOWED_ENDPOINT,
                method=ALLOWED_METHOD,
                payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": warehouse_value}]},
                warehouse_id_source="manual_operator_input",
            )

            assert contract["status"] == STATUS_BLOCKED

    def test_warehouse_id_source_not_allowed_blocked(self):
        """warehouse_id_source not allowed should be blocked."""
        for source in ["env_file", "auto_detected", "db_scan"]:
            contract = build_stock_write_transport_contract(
                authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
                endpoint=ALLOWED_ENDPOINT,
                method=ALLOWED_METHOD,
                payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
                warehouse_id_source=source,
            )

            assert contract["status"] == STATUS_BLOCKED