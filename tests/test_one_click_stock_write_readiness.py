# -*- coding: utf-8 -*-
"""Tests for C9-A Stock Write Readiness + Dry-Run Contract.

These tests verify the stock write readiness contract:
1. Product 38 identity lock
2. Warehouse validation
3. Stock validation (must be exactly 1)
4. Payload safety validation
5. All safety flags are False
6. Authorization gate for C9-B
"""
from __future__ import annotations

import pytest

from app.services.one_click_stock_write_readiness import (
    VERSION,
    PRODUCT_38_LOCAL_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_STOCK_VALUE,
    ALLOWED_WAREHOUSE_ID_SOURCES,
    FORBIDDEN_WAREHOUSE_ID_SOURCES,
    NEXT_AUTHORIZATION_PHRASE,
    STATUS_BLOCKED,
    STATUS_READY_FOR_AUTHORIZED_STOCK_WRITE,
    StockWriteReadinessContract,
    build_stock_write_readiness_contract,
    build_product_38_stock_write_readiness_manual_warehouse,
)


class TestStockWriteReadinessContract:
    """Tests for StockWriteReadinessContract class."""

    # === validate_product_identity ===

    def test_validate_product_identity_valid(self):
        """Valid Product 38 identity should pass."""
        result = StockWriteReadinessContract.validate_product_identity(
            local_product_id=38,
            offer_id="PLATFORM-38",
            ozon_product_id=5178756010,
            known_local_sku=4805980873,
        )

        assert result["valid"] is True
        assert result["errors"] == []
        assert result["warnings"] == []
        assert result["identity_locked"] is True

    def test_validate_product_identity_wrong_local_product_id(self):
        """Wrong local_product_id should fail."""
        result = StockWriteReadinessContract.validate_product_identity(
            local_product_id=99,  # Wrong
            offer_id="PLATFORM-38",
            ozon_product_id=5178756010,
            known_local_sku=4805980873,
        )

        assert result["valid"] is False
        assert len(result["errors"]) == 1
        assert "local_product_id mismatch" in result["errors"][0]
        assert result["identity_locked"] is False

    def test_validate_product_identity_wrong_offer_id(self):
        """Wrong offer_id should fail."""
        result = StockWriteReadinessContract.validate_product_identity(
            local_product_id=38,
            offer_id="PLATFORM-99",  # Wrong
            ozon_product_id=5178756010,
            known_local_sku=4805980873,
        )

        assert result["valid"] is False
        assert len(result["errors"]) == 1
        assert "offer_id mismatch" in result["errors"][0]

    def test_validate_product_identity_wrong_ozon_product_id(self):
        """Wrong ozon_product_id should fail."""
        result = StockWriteReadinessContract.validate_product_identity(
            local_product_id=38,
            offer_id="PLATFORM-38",
            ozon_product_id=9999999999,  # Wrong
            known_local_sku=4805980873,
        )

        assert result["valid"] is False
        assert len(result["errors"]) == 1
        assert "ozon_product_id mismatch" in result["errors"][0]

    def test_validate_product_identity_wrong_sku_warning(self):
        """Wrong SKU should be a warning, not error."""
        result = StockWriteReadinessContract.validate_product_identity(
            local_product_id=38,
            offer_id="PLATFORM-38",
            ozon_product_id=5178756010,
            known_local_sku=9999999999,  # Wrong
        )

        # SKU mismatch is warning, not error
        assert result["valid"] is True
        assert result["errors"] == []
        assert len(result["warnings"]) == 1
        assert "SKU mismatch" in result["warnings"][0]
        assert result["identity_locked"] is True

    def test_validate_product_identity_multiple_errors(self):
        """Multiple identity errors should accumulate."""
        result = StockWriteReadinessContract.validate_product_identity(
            local_product_id=99,  # Wrong
            offer_id="PLATFORM-99",  # Wrong
            ozon_product_id=9999999999,  # Wrong
            known_local_sku=4805980873,
        )

        assert result["valid"] is False
        assert len(result["errors"]) == 3

    # === validate_warehouse_id ===

    def test_validate_warehouse_id_valid_with_manual_source(self):
        """Valid warehouse_id with manual_operator_input source should pass."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            123456,
            warehouse_id_source="manual_operator_input",
        )

        assert result["valid"] is True
        assert result["errors"] == []
        assert result["warehouse_ready"] is True
        assert result["warehouse_id"] == 123456
        assert result["warehouse_id_source"] == "manual_operator_input"

    def test_validate_warehouse_id_missing_source_blocked(self):
        """Missing warehouse_id_source should be blocked."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            123456,
            warehouse_id_source=None,
        )

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_SOURCE_MISSING" in e for e in result["errors"])

    def test_validate_warehouse_id_forbidden_source_blocked(self):
        """Forbidden warehouse_id_source should be blocked."""
        for forbidden_source in FORBIDDEN_WAREHOUSE_ID_SOURCES:
            result = StockWriteReadinessContract.validate_warehouse_id(
                123456,
                warehouse_id_source=forbidden_source,
            )

            assert result["valid"] is False
            assert any("WAREHOUSE_ID_SOURCE" in e for e in result["errors"])

    def test_validate_warehouse_id_unknown_source_blocked(self):
        """Unknown warehouse_id_source should be blocked."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            123456,
            warehouse_id_source="random_unknown_source",
        )

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_SOURCE_NOT_ALLOWED" in e for e in result["errors"])

    def test_validate_warehouse_id_missing_value(self):
        """Missing warehouse_id should fail with WAREHOUSE_ID_MISSING."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            None,
            warehouse_id_source="manual_operator_input",
        )

        assert result["valid"] is False
        assert "WAREHOUSE_ID_MISSING" in result["errors"]
        assert result["warehouse_ready"] is False
        assert result["warehouse_id"] is None

    def test_validate_warehouse_id_missing_both(self):
        """Missing both warehouse_id and source should fail."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            None,
            warehouse_id_source=None,
        )

        assert result["valid"] is False
        assert "WAREHOUSE_ID_MISSING" in result["errors"]
        assert any("WAREHOUSE_ID_SOURCE_MISSING" in e for e in result["errors"])

    def test_validate_warehouse_id_zero_blocked(self):
        """Warehouse ID 0 should fail."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            0,
            warehouse_id_source="manual_operator_input",
        )

        assert result["valid"] is False
        assert result["warehouse_ready"] is False
        assert result["warehouse_id"] is None

    def test_validate_warehouse_id_negative_blocked(self):
        """Negative warehouse_id should fail."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            -1,
            warehouse_id_source="manual_operator_input",
        )

        assert result["valid"] is False
        assert result["warehouse_ready"] is False
        assert result["warehouse_id"] is None

    def test_validate_warehouse_id_string_value_blocked(self):
        """String warehouse_id value should fail."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            "invalid",
            warehouse_id_source="manual_operator_input",
        )

        assert result["valid"] is False
        assert result["warehouse_id"] is None

    def test_validate_warehouse_id_env_source_blocked(self):
        """warehouse_id_source from env_file should be blocked."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            123456,
            warehouse_id_source="env_file",
        )

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_SOURCE_FORBIDDEN" in e for e in result["errors"])

    def test_validate_warehouse_id_db_scan_source_blocked(self):
        """warehouse_id_source from db_scan should be blocked."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            123456,
            warehouse_id_source="db_scan",
        )

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_SOURCE_FORBIDDEN" in e for e in result["errors"])

    def test_validate_warehouse_id_auto_detected_source_blocked(self):
        """warehouse_id_source from auto_detected should be blocked."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            123456,
            warehouse_id_source="auto_detected",
        )

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_SOURCE_FORBIDDEN" in e for e in result["errors"])

    def test_validate_warehouse_id_valid(self):
        """Valid warehouse_id with allowed source should pass."""
        result = StockWriteReadinessContract.validate_warehouse_id(
            123456,
            warehouse_id_source="manual_operator_input",
        )

        assert result["valid"] is True
        assert result["errors"] == []
        assert result["warehouse_ready"] is True
        assert result["warehouse_id"] == 123456

    # === validate_stock_value ===

    def test_validate_stock_value_valid(self):
        """Stock value 1 should pass."""
        result = StockWriteReadinessContract.validate_stock_value(1)

        assert result["valid"] is True
        assert result["errors"] == []
        assert result["stock_ready"] is True
        assert result["stock"] == 1

    def test_validate_stock_value_zero(self):
        """Stock value 0 should fail."""
        result = StockWriteReadinessContract.validate_stock_value(0)

        assert result["valid"] is False
        assert result["stock_ready"] is False

    def test_validate_stock_value_negative(self):
        """Negative stock value should fail."""
        result = StockWriteReadinessContract.validate_stock_value(-1)

        assert result["valid"] is False
        assert result["stock_ready"] is False

    def test_validate_stock_value_greater_than_one(self):
        """Stock value > 1 should fail."""
        result = StockWriteReadinessContract.validate_stock_value(2)

        assert result["valid"] is False
        assert result["stock_ready"] is False
        assert "stock must be exactly 1" in result["errors"][0]

    def test_validate_stock_value_large(self):
        """Large stock value should fail."""
        result = StockWriteReadinessContract.validate_stock_value(100)

        assert result["valid"] is False
        assert result["stock_ready"] is False

    # === validate_payload_for_stock_write ===

    def test_validate_payload_valid(self):
        """Valid payload should pass."""
        payload = {
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "stock": 1,
                }
            ],
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is True
        assert result["errors"] == []

    def test_validate_payload_forbidden_price(self):
        """Payload with price field should fail."""
        payload = {
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "stock": 1,
                    "price": 100,  # Forbidden
                }
            ],
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is False
        assert any("price" in e for e in result["errors"])

    def test_validate_payload_forbidden_publish(self):
        """Payload with publish field should fail."""
        payload = {
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "stock": 1,
                    "publish": True,  # Forbidden
                }
            ],
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is False
        assert any("publish" in e for e in result["errors"])

    def test_validate_payload_forbidden_image(self):
        """Payload with image field should fail."""
        payload = {
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "stock": 1,
                    "image": "url",  # Forbidden
                }
            ],
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is False
        assert any("image" in e for e in result["errors"])

    def test_validate_payload_forbidden_images(self):
        """Payload with images field should fail."""
        payload = {
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "stock": 1,
                    "images": ["url"],  # Forbidden
                }
            ],
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is False
        assert any("images" in e for e in result["errors"])

    def test_validate_payload_multiple_items(self):
        """Payload with multiple items should fail."""
        payload = {
            "items": [
                {"offer_id": "PLATFORM-38", "stock": 1},
                {"offer_id": "PLATFORM-39", "stock": 1},
            ],
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is False
        assert any("exactly 1 item" in e for e in result["errors"])

    def test_validate_payload_empty_items(self):
        """Payload with empty items should fail."""
        payload = {
            "items": [],
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is False
        assert any("at least 1 item" in e for e in result["errors"])

    def test_validate_payload_wrong_offer_id(self):
        """Payload with wrong offer_id should fail."""
        payload = {
            "items": [
                {
                    "offer_id": "PLATFORM-99",  # Wrong
                    "stock": 1,
                }
            ],
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is False
        assert any("offer_id" in e for e in result["errors"])

    def test_validate_payload_wrong_stock(self):
        """Payload with wrong stock should fail."""
        payload = {
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "stock": 99,  # Wrong
                }
            ],
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is False
        assert any("stock must be 1" in e for e in result["errors"])

    def test_validate_payload_forbidden_warehouse_id(self):
        """Payload with warehouse_id field should fail."""
        payload = {
            "items": [
                {
                    "offer_id": "PLATFORM-38",
                    "stock": 1,
                }
            ],
            "warehouse_id": 123456,  # Forbidden
        }

        result = StockWriteReadinessContract.validate_payload_for_stock_write(payload)

        assert result["valid"] is False
        assert any("warehouse_id" in e for e in result["errors"])

    # === build_safety_flags ===

    def test_build_safety_flags_all_false(self):
        """All safety flags must be False."""
        safety = StockWriteReadinessContract.build_safety_flags()

        assert safety["execution_allowed"] is False
        assert safety["real_write_allowed"] is False
        assert safety["write_api_allowed"] is False
        assert safety["stock_write_allowed"] is False
        assert safety["price_write_allowed"] is False
        assert safety["warehouse_write_allowed"] is False
        assert safety["publish_allowed"] is False
        assert safety["image_import_allowed"] is False
        assert safety["raw_response_persisted"] is False
        assert safety["credentials_print_allowed"] is False


class TestBuildStockWriteReadinessContract:
    """Tests for build_stock_write_readiness_contract function."""

    def test_returns_correct_structure(self):
        """Should return correct contract structure."""
        contract = build_stock_write_readiness_contract(
            warehouse_id_source="manual_operator_input",
        )

        assert contract["version"] == VERSION
        assert contract["mode"] == "dry_run"
        assert "local_product_id" in contract
        assert "offer_id" in contract
        assert "ozon_product_id" in contract
        assert "known_local_sku" in contract
        assert "warehouse_ready" in contract
        assert "stock_ready" in contract
        assert "stock_write_endpoint" in contract
        assert "stock_write_payload_preview" in contract
        assert "safety" in contract
        assert "blockers" in contract
        assert "warnings" in contract
        assert "final_decision" in contract

    def test_missing_warehouse_id_blocked(self):
        """Missing warehouse_id should result in BLOCKED."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=None,
            warehouse_id_source="manual_operator_input",
        )

        assert contract["warehouse_ready"] is False
        assert "WAREHOUSE_ID_MISSING" in contract["blockers"]
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_missing_warehouse_id_source_blocked(self):
        """Missing warehouse_id_source should result in BLOCKED."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source=None,
        )

        assert contract["warehouse_ready"] is False
        assert any("WAREHOUSE_ID_SOURCE_MISSING" in b for b in contract["blockers"])
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_forbidden_warehouse_id_source_blocked(self):
        """Forbidden warehouse_id_source should result in BLOCKED."""
        for forbidden_source in FORBIDDEN_WAREHOUSE_ID_SOURCES:
            contract = build_stock_write_readiness_contract(
                warehouse_id=123456,
                warehouse_id_source=forbidden_source,
            )

            assert contract["warehouse_ready"] is False
            assert any("WAREHOUSE_ID_SOURCE" in b for b in contract["blockers"])
            assert contract["final_decision"] == STATUS_BLOCKED

    def test_valid_warehouse_id_with_manual_source_ready(self):
        """Valid warehouse_id with manual_operator_input should result in warehouse_ready=True."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
        )

        assert contract["warehouse_ready"] is True
        assert contract["warehouse_id"] == 123456
        assert contract["warehouse_id_source"] == "manual_operator_input"
        assert "WAREHOUSE_ID_MISSING" not in contract["blockers"]

    def test_wrong_product_id_blocked(self):
        """Wrong local_product_id should result in BLOCKED."""
        contract = build_stock_write_readiness_contract(
            local_product_id=99,  # Wrong
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
        )

        assert contract["identity_locked"] is False
        assert contract["final_decision"] == STATUS_BLOCKED
        assert any("local_product_id mismatch" in b for b in contract["blockers"])

    def test_wrong_offer_id_blocked(self):
        """Wrong offer_id should result in BLOCKED."""
        contract = build_stock_write_readiness_contract(
            offer_id="PLATFORM-99",  # Wrong
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
        )

        assert contract["final_decision"] == STATUS_BLOCKED
        assert any("offer_id mismatch" in b for b in contract["blockers"])

    def test_wrong_ozon_product_id_blocked(self):
        """Wrong ozon_product_id should result in BLOCKED."""
        contract = build_stock_write_readiness_contract(
            ozon_product_id=9999999999,  # Wrong
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
        )

        assert contract["final_decision"] == STATUS_BLOCKED
        assert any("ozon_product_id mismatch" in b for b in contract["blockers"])

    def test_wrong_sku_warning(self):
        """Wrong SKU should result in warning, not blocked."""
        contract = build_stock_write_readiness_contract(
            known_local_sku=9999999999,  # Wrong
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
        )

        # SKU mismatch is warning, not blocker
        assert contract["identity_locked"] is True
        assert len(contract["warnings"]) == 1
        assert "SKU mismatch" in contract["warnings"][0]
        # With valid warehouse, should be ready
        assert contract["final_decision"] == STATUS_READY_FOR_AUTHORIZED_STOCK_WRITE

    def test_stock_not_one_blocked(self):
        """Stock not equal to 1 should be blocked."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
            stock=2,  # Wrong
        )

        assert contract["stock_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED
        assert any("stock must be exactly 1" in b for b in contract["blockers"])

    def test_stock_zero_blocked(self):
        """Stock 0 should be blocked."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
            stock=0,
        )

        assert contract["stock_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_stock_negative_blocked(self):
        """Negative stock should be blocked."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
            stock=-1,
        )

        assert contract["stock_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_all_valid_ready_for_authorized_write(self):
        """All valid should result in READY_FOR_AUTHORIZED_STOCK_WRITE."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
            stock=1,
        )

        assert contract["warehouse_ready"] is True
        assert contract["stock_ready"] is True
        assert contract["identity_locked"] is True
        assert contract["warehouse_id_source"] == "manual_operator_input"
        assert contract["final_decision"] == STATUS_READY_FOR_AUTHORIZED_STOCK_WRITE
        assert contract["blockers"] == []

    def test_safety_flags_all_false(self):
        """All safety flags must be False."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
        )

        assert contract["real_stock_write_allowed"] is False
        assert contract["write_api_allowed"] is False
        assert contract["execution_allowed"] is False

        safety = contract["safety"]
        assert safety["execution_allowed"] is False
        assert safety["real_write_allowed"] is False
        assert safety["write_api_allowed"] is False
        assert safety["stock_write_allowed"] is False
        assert safety["price_write_allowed"] is False
        assert safety["warehouse_write_allowed"] is False
        assert safety["publish_allowed"] is False
        assert safety["image_import_allowed"] is False
        assert safety["raw_response_persisted"] is False
        assert safety["credentials_print_allowed"] is False

    def test_authorization_required_true(self):
        """Authorization should always be required."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
        )

        assert contract["authorization_required"] is True
        assert contract["next_authorization_phrase"] == NEXT_AUTHORIZATION_PHRASE

    def test_read_only_flags(self):
        """Read-only flags should be True."""
        contract = build_stock_write_readiness_contract()

        assert contract["read_only"] is True
        assert contract["no_real_ozon_call"] is True
        assert contract["no_credentials_read"] is True
        assert contract["no_raw_response_save"] is True

    def test_payload_preview_correct(self):
        """Payload preview should be correct."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
        )

        preview = contract["stock_write_payload_preview"]
        assert preview["items"][0]["offer_id"] == "PLATFORM-38"
        assert preview["items"][0]["stock"] == 1

    def test_endpoint_name_only(self):
        """Endpoint should be name only, no real call."""
        contract = build_stock_write_readiness_contract()

        assert contract["stock_write_endpoint"] == "/v2/products/stocks"

    def test_env_source_blocked(self):
        """warehouse_id_source from env_file should be blocked."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="env_file",
        )

        assert contract["warehouse_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_auto_detected_source_blocked(self):
        """warehouse_id_source from auto_detected should be blocked."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="auto_detected",
        )

        assert contract["warehouse_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED


class TestBuildProduct38StockWriteReadinessManualWarehouse:
    """Tests for build_product_38_stock_write_readiness_manual_warehouse function."""

    def test_product_38_identity_locked(self):
        """Product 38 identity should be locked."""
        contract = build_product_38_stock_write_readiness_manual_warehouse(
            warehouse_id=123456,
        )

        assert contract["local_product_id"] == 38
        assert contract["offer_id"] == "PLATFORM-38"
        assert contract["ozon_product_id"] == 5178756010
        assert contract["known_local_sku"] == 4805980873
        assert contract["identity_locked"] is True

    def test_warehouse_source_is_manual_operator_input(self):
        """warehouse_id_source should be manual_operator_input."""
        contract = build_product_38_stock_write_readiness_manual_warehouse(
            warehouse_id=123456,
        )

        assert contract["warehouse_id_source"] == "manual_operator_input"

    def test_default_stock_is_one(self):
        """Default stock should be 1."""
        contract = build_product_38_stock_write_readiness_manual_warehouse(
            warehouse_id=123456,
        )

        assert contract["target_stock"] == 1
        assert contract["stock_ready"] is True

    def test_valid_warehouse_id_ready(self):
        """Valid warehouse_id should result in READY_FOR_AUTHORIZED_STOCK_WRITE."""
        contract = build_product_38_stock_write_readiness_manual_warehouse(
            warehouse_id=123456,
        )

        assert contract["warehouse_ready"] is True
        assert contract["warehouse_id"] == 123456
        assert contract["final_decision"] == STATUS_READY_FOR_AUTHORIZED_STOCK_WRITE

    def test_invalid_warehouse_id_blocked(self):
        """Invalid warehouse_id should result in BLOCKED."""
        contract = build_product_38_stock_write_readiness_manual_warehouse(
            warehouse_id=0,
        )

        assert contract["warehouse_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_stock_not_one_blocked(self):
        """Stock not equal to 1 should be blocked."""
        contract = build_product_38_stock_write_readiness_manual_warehouse(
            warehouse_id=123456,
            stock=2,
        )

        assert contract["stock_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_safety_flags_all_false(self):
        """All safety flags must be False even when ready."""
        contract = build_product_38_stock_write_readiness_manual_warehouse(
            warehouse_id=123456,
        )

        assert contract["final_decision"] == STATUS_READY_FOR_AUTHORIZED_STOCK_WRITE
        assert contract["real_stock_write_allowed"] is False
        assert contract["write_api_allowed"] is False
        assert contract["execution_allowed"] is False

        safety = contract["safety"]
        for key, value in safety.items():
            assert value is False, f"{key} should be False"

    def test_sellable_ready_after_stock_write(self):
        """sellable_ready_after_stock_write should be True when all valid."""
        contract = build_product_38_stock_write_readiness_manual_warehouse(
            warehouse_id=123456,
        )

        assert contract["sellable_ready_after_stock_write"] is True


class TestSecurityBlockers:
    """Security-focused tests for blockers."""

    def test_raw_response_not_persisted(self):
        """Raw response should never be persisted."""
        contract = build_stock_write_readiness_contract(
            warehouse_id_source="manual_operator_input",
        )

        assert contract["no_raw_response_save"] is True
        assert contract["safety"]["raw_response_persisted"] is False

    def test_no_credentials_print(self):
        """Credentials should never be printed."""
        contract = build_stock_write_readiness_contract(
            warehouse_id_source="manual_operator_input",
        )

        assert contract["safety"]["credentials_print_allowed"] is False

    def test_no_publish(self):
        """Publish should never be allowed."""
        contract = build_stock_write_readiness_contract(
            warehouse_id_source="manual_operator_input",
        )

        assert contract["safety"]["publish_allowed"] is False

    def test_no_image_import(self):
        """Image import should never be allowed."""
        contract = build_stock_write_readiness_contract(
            warehouse_id_source="manual_operator_input",
        )

        assert contract["safety"]["image_import_allowed"] is False

    def test_no_price_write(self):
        """Price write should never be allowed."""
        contract = build_stock_write_readiness_contract(
            warehouse_id_source="manual_operator_input",
        )

        assert contract["safety"]["price_write_allowed"] is False

    def test_no_warehouse_write(self):
        """Warehouse write should never be allowed."""
        contract = build_stock_write_readiness_contract(
            warehouse_id_source="manual_operator_input",
        )

        assert contract["safety"]["warehouse_write_allowed"] is False

    def test_all_safety_flags_false_even_when_ready(self):
        """All safety flags must be False even when ready for authorized write."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=123456,
            warehouse_id_source="manual_operator_input",
            stock=1,
        )

        assert contract["final_decision"] == STATUS_READY_FOR_AUTHORIZED_STOCK_WRITE
        assert contract["real_stock_write_allowed"] is False
        assert contract["write_api_allowed"] is False
        assert contract["execution_allowed"] is False

        safety = contract["safety"]
        for key, value in safety.items():
            assert value is False, f"{key} should be False"

    def test_no_real_ozon_call_confirmed(self):
        """No real Ozon call should be confirmed."""
        contract = build_stock_write_readiness_contract(
            warehouse_id_source="manual_operator_input",
        )

        assert contract["no_real_ozon_call"] is True

    def test_no_credentials_read_confirmed(self):
        """No credentials read should be confirmed."""
        contract = build_stock_write_readiness_contract(
            warehouse_id_source="manual_operator_input",
        )

        assert contract["no_credentials_read"] is True

    def test_warehouse_id_zero_blocked(self):
        """warehouse_id=0 should be blocked."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=0,
            warehouse_id_source="manual_operator_input",
        )

        assert contract["warehouse_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_warehouse_id_negative_blocked(self):
        """warehouse_id=-1 should be blocked."""
        contract = build_stock_write_readiness_contract(
            warehouse_id=-1,
            warehouse_id_source="manual_operator_input",
        )

        assert contract["warehouse_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_warehouse_id_string_blocked(self):
        """warehouse_id='abc' should be blocked."""
        contract = build_stock_write_readiness_contract(
            warehouse_id="abc",
            warehouse_id_source="manual_operator_input",
        )

        assert contract["warehouse_ready"] is False
        assert contract["final_decision"] == STATUS_BLOCKED

    def test_all_safety_flags_false_even_with_valid_warehouse(self):
        """All safety flags must be False with valid warehouse_id=123456."""
        contract = build_product_38_stock_write_readiness_manual_warehouse(
            warehouse_id=123456,
        )

        # Should be ready
        assert contract["final_decision"] == STATUS_READY_FOR_AUTHORIZED_STOCK_WRITE

        # But all safety flags must still be False
        assert contract["real_stock_write_allowed"] is False
        assert contract["write_api_allowed"] is False
        assert contract["execution_allowed"] is False
        assert contract["safety"]["stock_write_allowed"] is False
        assert contract["safety"]["price_write_allowed"] is False
        assert contract["safety"]["publish_allowed"] is False
        assert contract["safety"]["image_import_allowed"] is False
        assert contract["safety"]["raw_response_persisted"] is False
        assert contract["safety"]["credentials_print_allowed"] is False
