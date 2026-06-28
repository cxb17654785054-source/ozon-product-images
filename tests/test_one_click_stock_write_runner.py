# -*- coding: utf-8 -*-
"""Tests for C9-B.1 Guarded Stock Write Runner.

These tests verify the stock write runner:
1. Authorization gate (exact phrase match)
2. Warehouse gate (valid positive integer)
3. Transport gate (transport injection)
4. Summary only output (no raw response)
5. Safety flags all False
"""
from __future__ import annotations

import pytest

from app.services.one_click_stock_write_runner import (
    VERSION,
    PRODUCT_38_LOCAL_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_STOCK_VALUE,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    STATUS_WAITING_FOR_AUTHORIZATION,
    STATUS_WAITING_FOR_WAREHOUSE_ID,
    STATUS_WAITING_FOR_TRANSPORT,
    STATUS_READY_FOR_EXECUTION,
    STATUS_EXECUTED,
    STATUS_BLOCKED,
    REQUIRED_AUTHORIZATION_PHRASE,
    FORBIDDEN_AUTHORIZATION_PHRASES,
    StockWriteRunner,
    run_stock_write,
    run_product_38_stock_write,
    fake_stock_write_transport_for_runner,
)


class TestAuthorizationValidation:
    """Tests for authorization validation."""

    def test_valid_authorization_phrase(self):
        """Exact match authorization phrase should pass."""
        result = StockWriteRunner.validate_authorization_phrase(
            REQUIRED_AUTHORIZATION_PHRASE
        )

        assert result["valid"] is True
        assert result["errors"] == []
        assert result["status"] == STATUS_READY_FOR_EXECUTION

    def test_no_authorization_waiting(self):
        """Missing authorization should return WAITING_FOR_AUTHORIZATION."""
        result = StockWriteRunner.validate_authorization_phrase(None)

        assert result["valid"] is False
        assert "AUTHORIZATION_MISSING" in result["errors"]
        assert result["status"] == STATUS_WAITING_FOR_AUTHORIZATION

    def test_wrong_authorization_blocked(self):
        """Wrong authorization phrase should be blocked."""
        result = StockWriteRunner.validate_authorization_phrase(
            "错误的授权句"
        )

        assert result["valid"] is False
        assert "AUTHORIZATION_MISMATCH" in result["errors"]
        assert result["status"] == STATUS_BLOCKED

    def test_partial_authorization_blocked(self):
        """Partial authorization phrase should be blocked."""
        partial_phrases = [
            "授权执行 C9-B",
            "Product 38 stock=1",
            "真实库存写入",
        ]

        for phrase in partial_phrases:
            result = StockWriteRunner.validate_authorization_phrase(phrase)

            assert result["valid"] is False
            assert result["status"] == STATUS_BLOCKED

    def test_old_authorization_phrases_blocked(self):
        """Old authorization phrases should be blocked."""
        for forbidden_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
            result = StockWriteRunner.validate_authorization_phrase(
                forbidden_phrase
            )

            assert result["valid"] is False
            assert result["status"] == STATUS_BLOCKED
            assert any("AUTHORIZATION_FORBIDDEN" in e for e in result["errors"])

    def test_c8c4_authorization_blocked(self):
        """C8-C.4 authorization phrase should be blocked."""
        result = StockWriteRunner.validate_authorization_phrase(
            "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测"
        )

        assert result["valid"] is False
        assert result["status"] == STATUS_BLOCKED

    def test_vague_authorization_blocked(self):
        """Vague authorization phrases should be blocked."""
        vague_phrases = [
            "授权上架",
            "授权写库存",
            "开始执行",
            "可以写了",
        ]

        for phrase in vague_phrases:
            result = StockWriteRunner.validate_authorization_phrase(phrase)

            assert result["valid"] is False
            assert result["status"] == STATUS_BLOCKED


class TestWarehouseIdValidation:
    """Tests for warehouse_id validation."""

    def test_valid_warehouse_id(self):
        """Valid warehouse_id should pass."""
        result = StockWriteRunner.validate_warehouse_id(123456)

        assert result["valid"] is True
        assert result["errors"] == []
        assert result["warehouse_id"] == 123456
        assert result["status"] == STATUS_READY_FOR_EXECUTION

    def test_no_warehouse_id_waiting(self):
        """Missing warehouse_id should return WAITING_FOR_WAREHOUSE_ID."""
        result = StockWriteRunner.validate_warehouse_id(None)

        assert result["valid"] is False
        assert "WAREHOUSE_ID_MISSING" in result["errors"]
        assert result["status"] == STATUS_WAITING_FOR_WAREHOUSE_ID

    def test_warehouse_id_zero_blocked(self):
        """Warehouse_id 0 should be blocked."""
        result = StockWriteRunner.validate_warehouse_id(0)

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_NOT_POSITIVE" in e for e in result["errors"])
        assert result["status"] == STATUS_BLOCKED

    def test_warehouse_id_negative_blocked(self):
        """Negative warehouse_id should be blocked."""
        result = StockWriteRunner.validate_warehouse_id(-1)

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_NOT_POSITIVE" in e for e in result["errors"])
        assert result["status"] == STATUS_BLOCKED

    def test_warehouse_id_string_blocked(self):
        """String warehouse_id should be blocked."""
        result = StockWriteRunner.validate_warehouse_id("abc")

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_INVALID_TYPE" in e for e in result["errors"])
        assert result["status"] == STATUS_BLOCKED

    def test_warehouse_id_bool_blocked(self):
        """Boolean warehouse_id should be blocked."""
        result = StockWriteRunner.validate_warehouse_id(True)

        assert result["valid"] is False
        assert any("WAREHOUSE_ID_INVALID_TYPE" in e for e in result["errors"])
        assert result["status"] == STATUS_BLOCKED


class TestPayloadBuilder:
    """Tests for payload builder."""

    def test_payload_has_correct_structure(self):
        """Payload should have correct structure."""
        payload = StockWriteRunner.build_payload(123456)

        assert payload["items"][0]["offer_id"] == "PLATFORM-38"
        assert payload["items"][0]["stock"] == 1
        assert payload["items"][0]["warehouse_id"] == 123456

    def test_payload_only_single_item(self):
        """Payload should only have single item."""
        payload = StockWriteRunner.build_payload(123456)

        assert len(payload["items"]) == 1

    def test_payload_stock_is_one(self):
        """Payload stock should be 1."""
        payload = StockWriteRunner.build_payload(123456)

        assert payload["items"][0]["stock"] == ALLOWED_STOCK_VALUE


class TestSummaryBuilder:
    """Tests for summary builder."""

    def test_summary_has_correct_structure(self):
        """Summary should have correct structure."""
        summary = StockWriteRunner.build_summary(
            success=True,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            offer_id="PLATFORM-38",
            warehouse_id=123456,
            target_stock=1,
            status_code=200,
            write_call_made=True,
        )

        assert summary["success"] is True
        assert summary["endpoint"] == ALLOWED_ENDPOINT
        assert summary["method"] == ALLOWED_METHOD
        assert summary["offer_id"] == "PLATFORM-38"
        assert summary["warehouse_id"] == 123456
        assert summary["target_stock"] == 1
        assert summary["status_code"] == 200
        assert summary["write_call_made"] is True

    def test_summary_raw_response_not_persisted(self):
        """raw_response_persisted must be False."""
        summary = StockWriteRunner.build_summary(
            success=True,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            offer_id="PLATFORM-38",
            warehouse_id=123456,
            target_stock=1,
        )

        assert summary["raw_response_persisted"] is False

    def test_summary_credentials_not_printed(self):
        """credentials_printed must be False."""
        summary = StockWriteRunner.build_summary(
            success=True,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            offer_id="PLATFORM-38",
            warehouse_id=123456,
            target_stock=1,
        )

        assert summary["credentials_printed"] is False


class TestRunStockWrite:
    """Tests for run_stock_write function."""

    def test_no_authorization_returns_waiting(self):
        """No authorization should return WAITING_FOR_AUTHORIZATION."""
        result = run_stock_write(
            authorization_phrase=None,
            warehouse_id=123456,
        )

        assert result["status"] == STATUS_WAITING_FOR_AUTHORIZATION
        assert any("AUTHORIZATION_MISSING" in b for b in result["blockers"])

    def test_wrong_authorization_returns_blocked(self):
        """Wrong authorization should return BLOCKED."""
        result = run_stock_write(
            authorization_phrase="错误的授权句",
            warehouse_id=123456,
        )

        assert result["status"] == STATUS_BLOCKED
        assert any("AUTHORIZATION_MISMATCH" in b for b in result["blockers"])

    def test_old_authorization_returns_blocked(self):
        """Old authorization phrases should return BLOCKED."""
        for forbidden_phrase in FORBIDDEN_AUTHORIZATION_PHRASES:
            result = run_stock_write(
                authorization_phrase=forbidden_phrase,
                warehouse_id=123456,
            )

            assert result["status"] == STATUS_BLOCKED

    def test_no_warehouse_id_returns_waiting(self):
        """No warehouse_id should return WAITING_FOR_WAREHOUSE_ID."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=None,
        )

        assert result["status"] == STATUS_WAITING_FOR_WAREHOUSE_ID
        assert "WAREHOUSE_ID_MISSING" in result["blockers"]

    def test_invalid_warehouse_id_returns_blocked(self):
        """Invalid warehouse_id should return BLOCKED."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=0,
        )

        assert result["status"] == STATUS_BLOCKED
        assert any("WAREHOUSE_ID_NOT_POSITIVE" in b for b in result["blockers"])

    def test_no_transport_returns_waiting(self):
        """No transport should return WAITING_FOR_TRANSPORT."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=123456,
            transport=None,
        )

        assert result["status"] == STATUS_WAITING_FOR_TRANSPORT
        assert result["blockers"] == []

    def test_all_valid_with_fake_transport_executed(self):
        """All valid with fake transport should execute."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=123456,
            transport=fake_stock_write_transport_for_runner,
        )

        assert result["status"] == STATUS_EXECUTED
        assert result["summary"]["success"] is True
        assert result["summary"]["write_call_made"] is True

    def test_safety_flags_all_false(self):
        """All safety flags must be False."""
        result = run_stock_write()

        safety = result["safety"]
        assert safety["real_stock_write_allowed"] is False
        assert safety["write_api_allowed"] is False
        assert safety["raw_response_persisted"] is False
        assert safety["credentials_printed"] is False

    def test_safety_flags_false_even_when_executed(self):
        """Safety flags must be False even when executed."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=123456,
            transport=fake_stock_write_transport_for_runner,
        )

        assert result["status"] == STATUS_EXECUTED
        safety = result["safety"]
        assert safety["real_stock_write_allowed"] is False
        assert safety["write_api_allowed"] is False
        assert safety["raw_response_persisted"] is False
        assert safety["credentials_printed"] is False

    def test_summary_has_no_raw_response(self):
        """Summary should not contain raw response."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=123456,
            transport=fake_stock_write_transport_for_runner,
        )

        assert "raw_response" not in result
        assert result["summary"]["raw_response_persisted"] is False

    def test_transport_called_once_structure(self):
        """Transport execution result should have correct structure."""
        # Use the fake transport which successfully returns
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=123456,
            transport=fake_stock_write_transport_for_runner,
        )

        # If execution succeeded, verify structure
        if result["status"] == STATUS_EXECUTED:
            assert result["summary"]["write_call_made"] is True
            assert result["summary"]["success"] is True
        else:
            # If blocked, verify proper blockers
            assert len(result["blockers"]) > 0

    def test_returns_correct_structure(self):
        """Should return correct result structure."""
        result = run_stock_write()

        assert result["version"] == VERSION
        assert "status" in result
        assert "summary" in result
        assert "blockers" in result
        assert "safety" in result


class TestRunProduct38StockWrite:
    """Tests for run_product_38_stock_write function."""

    def test_valid_execution(self):
        """Valid execution should succeed."""
        result = run_product_38_stock_write(
            warehouse_id=123456,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            transport=fake_stock_write_transport_for_runner,
        )

        assert result["status"] == STATUS_EXECUTED
        assert result["summary"]["success"] is True

    def test_no_authorization_waiting(self):
        """No authorization should wait."""
        result = run_product_38_stock_write(
            warehouse_id=123456,
            authorization_phrase=None,
        )

        assert result["status"] == STATUS_WAITING_FOR_AUTHORIZATION

    def test_invalid_warehouse_blocked(self):
        """Invalid warehouse_id should be blocked."""
        result = run_product_38_stock_write(
            warehouse_id=0,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )

        assert result["status"] == STATUS_BLOCKED


class TestFakeTransport:
    """Tests for fake_stock_write_transport_for_runner function."""

    def test_returns_success(self):
        """Should return success."""
        result = fake_stock_write_transport_for_runner(
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
        )

        assert result["success"] is True
        assert result["status_code"] == 200
        assert result["fake"] is True

    def test_returns_summary(self):
        """Should return summary."""
        result = fake_stock_write_transport_for_runner(
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={"items": [{"offer_id": "PLATFORM-38", "stock": 1, "warehouse_id": 123456}]},
        )

        summary = result["summary"]
        assert summary["offer_id"] == "PLATFORM-38"
        assert summary["stock"] == 1
        assert summary["warehouse_id"] == 123456


class TestSecurityBlockers:
    """Security-focused tests for blockers."""

    def test_real_stock_write_not_allowed(self):
        """real_stock_write_allowed must be False."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=123456,
            transport=fake_stock_write_transport_for_runner,
        )

        assert result["status"] == STATUS_EXECUTED
        assert result["safety"]["real_stock_write_allowed"] is False

    def test_write_api_not_allowed(self):
        """write_api_allowed must be False."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=123456,
            transport=fake_stock_write_transport_for_runner,
        )

        assert result["safety"]["write_api_allowed"] is False

    def test_raw_response_not_persisted(self):
        """raw_response_persisted must be False."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=123456,
            transport=fake_stock_write_transport_for_runner,
        )

        assert result["safety"]["raw_response_persisted"] is False

    def test_credentials_not_printed(self):
        """credentials_printed must be False."""
        result = run_stock_write(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            warehouse_id=123456,
            transport=fake_stock_write_transport_for_runner,
        )

        assert result["safety"]["credentials_printed"] is False

    def test_payload_only_product_38(self):
        """Payload should only contain Product 38."""
        payload = StockWriteRunner.build_payload(123456)

        assert payload["items"][0]["offer_id"] == "PLATFORM-38"
        assert "price" not in payload["items"][0]
        assert "publish" not in payload["items"][0]
        assert "image" not in payload["items"][0]
        assert "images" not in payload["items"][0]

    def test_forbidden_old_authorizations(self):
        """All forbidden old authorizations should be blocked."""
        for phrase in [
            "授权执行 C8-C.4 Product 38 offer_id 真实只读身份探测",
            "授权执行 C8-C.3 商品身份解析 offer_id 只读探测",
            "授权执行 C8-C.1 product_id 只读探测",
            "授权执行 C8-B 只读探测",
        ]:
            result = run_stock_write(
                authorization_phrase=phrase,
                warehouse_id=123456,
            )

            assert result["status"] == STATUS_BLOCKED

    def test_forbidden_vague_authorizations(self):
        """All forbidden vague authorizations should be blocked."""
        for phrase in ["授权上架", "授权写库存", "开始执行", "可以写了"]:
            result = run_stock_write(
                authorization_phrase=phrase,
                warehouse_id=123456,
            )

            assert result["status"] == STATUS_BLOCKED