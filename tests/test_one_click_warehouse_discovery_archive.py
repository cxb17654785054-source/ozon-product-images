# -*- coding: utf-8 -*-
"""Tests for C9-H.3: Warehouse Discovery Archive - Real Empty Warehouse Result Blocker.

This test module validates:
1. actual_ozon_call_made=true + warehouse_count=0 archives as REAL_EMPTY_WAREHOUSE_LIST
2. candidate_warehouse_ids=[] means stock_write_allowed=false
3. Product 38 visibility doesn't bypass warehouse blocker
4. 1020005009700530 remains REJECTED_BY_OZON
5. /v2/products/stocks remains forbidden
6. price/publish/image/product import remain forbidden
7. warehouse_count=0 doesn't trigger stock write retry
8. warehouse_count=0 doesn't auto retry /v2/products/stocks
9. raw_response not persisted/returned
10. credentials not printed
11. mock/config-missing cannot impersonate real empty warehouse evidence
12. Only actual_ozon_call_made=true + warehouse_count_evidence=REAL_OZON_RESPONSE is real evidence

SAFETY: This test module does NOT:
- Call real Ozon API
- Read credentials
- Write to any endpoint
- Trigger stock write retry
"""
import pytest

from app.services.one_click_warehouse_discovery_archive import (
    VERSION,
    FORBIDDEN_ENDPOINTS,
    KNOWN_REJECTED_WAREHOUSE_ID,
    KNOWN_REJECTED_STATUS,
    STOCK_WRITE_BLOCKER_NO_REAL_WAREHOUSE_CANDIDATES,
    STOCK_WRITE_BLOCKER_WAREHOUSE_REJECTED_BY_OZON,
    ARCHIVE_STATUS_REAL_EMPTY_WAREHOUSE_LIST,
    ARCHIVE_STATUS_REAL_WAREHOUSE_CANDIDATES_FOUND,
    ARCHIVE_STATUS_MOCK_NOT_REAL_EVIDENCE,
    ARCHIVE_STATUS_CONFIGURATION_MISSING,
    ARCHIVE_STATUS_NOT_EXECUTED,
    build_warehouse_discovery_archive,
    validate_archive_safety,
    is_archive_real_evidence,
    is_stock_write_blocked_by_warehouse,
    get_forbidden_endpoints,
)


class TestArchiveRealEmptyWarehouse:
    """Test real empty warehouse archive."""

    def test_actual_ozon_call_made_true_warehouse_count_0_archives_as_real_empty(self):
        """Test 1: actual_ozon_call_made=true + warehouse_count=0 archives as REAL_EMPTY_WAREHOUSE_LIST."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            probe_status="REAL_SUCCESS",
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_discovery_status="REAL_EMPTY_WAREHOUSE_LIST",
            warehouse_count=0,
        )

        assert archive["archive_status"] == ARCHIVE_STATUS_REAL_EMPTY_WAREHOUSE_LIST
        assert archive["actual_ozon_call_made"] is True
        assert archive["warehouse_count_evidence"] == "REAL_OZON_RESPONSE"
        assert archive["warehouse_count"] == 0

    def test_candidate_warehouse_ids_empty_means_stock_write_allowed_false(self):
        """Test 2: candidate_warehouse_ids=[] means stock_write_allowed=false."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=0,
            candidate_warehouse_ids=[],
        )

        assert archive["stock_write_allowed"] is False
        assert archive["write_allowed"] is False
        assert archive["stock_write_blocker"] == STOCK_WRITE_BLOCKER_NO_REAL_WAREHOUSE_CANDIDATES

    def test_product_38_visible_cannot_bypass_warehouse_blocker(self):
        """Test 3: Product 38 visibility doesn't bypass warehouse blocker."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=0,
            product_38_visible_by_api=True,
        )

        assert archive["product_38_visible_by_api"] is True
        assert archive["product_38_visibility_bypasses_warehouse_blocker"] is False
        assert archive["stock_write_allowed"] is False

    def test_rejected_warehouse_1020005009700530_remains_rejected(self):
        """Test 4: 1020005009700530 remains REJECTED_BY_OZON."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=1,
            candidate_warehouse_ids=[1020005009700530],
            current_failed_warehouse_id=1020005009700530,
        )

        assert archive["current_failed_warehouse_id"] == KNOWN_REJECTED_WAREHOUSE_ID
        assert archive["current_failed_warehouse_id_status"] == KNOWN_REJECTED_STATUS
        assert archive["stock_write_blocker"] == STOCK_WRITE_BLOCKER_WAREHOUSE_REJECTED_BY_OZON


class TestForbiddenEndpoints:
    """Test forbidden endpoints remain blocked."""

    def test_v2_products_stocks_forbidden(self):
        """Test 5: /v2/products/stocks remains forbidden."""
        assert "/v2/products/stocks" in FORBIDDEN_ENDPOINTS

    def test_price_endpoint_forbidden(self):
        """Test 6: price endpoints remain forbidden."""
        assert "/v1/product/import/prices" in FORBIDDEN_ENDPOINTS
        assert "/v5/product/info/prices" in FORBIDDEN_ENDPOINTS

    def test_publish_endpoint_forbidden(self):
        """Test 6: publish/product import endpoints remain forbidden."""
        assert "/v3/product/import" in FORBIDDEN_ENDPOINTS

    def test_image_endpoint_forbidden(self):
        """Test 6: image import endpoints remain forbidden."""
        assert "/v1/product/pictures/import" in FORBIDDEN_ENDPOINTS
        assert "/v2/product/pictures/import" in FORBIDDEN_ENDPOINTS

    def test_get_forbidden_endpoints_returns_all(self):
        """Test: get_forbidden_endpoints returns complete list."""
        endpoints = get_forbidden_endpoints()
        assert "/v2/products/stocks" in endpoints
        assert len(endpoints) == 8


class TestNoRetryTriggered:
    """Test empty warehouse doesn't trigger retry."""

    def test_warehouse_count_0_doesnt_trigger_stock_write_retry(self):
        """Test 7: warehouse_count=0 doesn't trigger stock write retry."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=0,
        )

        assert archive["safety"]["no_retry_triggered"] is True
        assert archive["next_step"] == "SET_UP_OR_FIX_OZON_WAREHOUSE_VISIBILITY_BEFORE_STOCK_WRITE"

    def test_warehouse_count_0_doesnt_auto_retry_v2_products_stocks(self):
        """Test 8: warehouse_count=0 doesn't auto retry /v2/products/stocks."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=0,
        )

        assert "/v2/products/stocks" in archive["forbidden_endpoints"]
        assert archive["safety"]["no_stock_write"] is True


class TestRawResponseAndCredentials:
    """Test raw response and credentials handling."""

    def test_raw_response_not_persisted(self):
        """Test 9: raw_response_persisted=false."""
        archive = build_warehouse_discovery_archive()

        assert archive["raw_response_persisted"] is False
        assert archive["safety"]["no_raw_response_persist"] is True

    def test_raw_response_not_returned(self):
        """Test 9: raw_response_returned=false."""
        archive = build_warehouse_discovery_archive()

        assert archive["raw_response_returned"] is False

    def test_credentials_not_printed(self):
        """Test 10: credentials_printed=false."""
        archive = build_warehouse_discovery_archive()

        assert archive["credentials_printed"] is False
        assert archive["safety"]["no_credentials_print"] is True


class TestEvidenceIntegrity:
    """Test evidence integrity - mock/config-missing cannot impersonate real."""

    def test_mock_cannot_impersonate_real_empty_warehouse(self):
        """Test 11: Mock result cannot impersonate real empty warehouse evidence."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=False,  # Mock!
            probe_status="MOCK_SUCCESS",
            warehouse_count_evidence="MOCK_ONLY_NOT_REAL_EVIDENCE",
            warehouse_count=0,
        )

        assert archive["archive_status"] == ARCHIVE_STATUS_MOCK_NOT_REAL_EVIDENCE
        assert is_archive_real_evidence(archive) is False

    def test_config_missing_cannot_impersonate_real_empty_warehouse(self):
        """Test 11: Config-missing cannot impersonate real empty warehouse evidence."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=False,
            probe_status="CONFIGURATION_MISSING",
            warehouse_count_evidence="NOT_AVAILABLE",
            warehouse_count=0,
        )

        assert archive["archive_status"] == ARCHIVE_STATUS_CONFIGURATION_MISSING
        assert is_archive_real_evidence(archive) is False

    def test_not_executed_cannot_impersonate_real_empty_warehouse(self):
        """Test 11: Not executed cannot impersonate real empty warehouse evidence."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=False,
            probe_status="NOT_EXECUTED",
            warehouse_count_evidence="NOT_AVAILABLE",
            warehouse_count=0,
        )

        assert archive["archive_status"] == ARCHIVE_STATUS_NOT_EXECUTED
        assert is_archive_real_evidence(archive) is False

    def test_only_actual_call_made_with_real_evidence_is_real_evidence(self):
        """Test 12: Only actual_ozon_call_made=true + warehouse_count_evidence=REAL_OZON_RESPONSE is real evidence."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            probe_status="REAL_SUCCESS",
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=3,
        )

        assert archive["archive_status"] == ARCHIVE_STATUS_REAL_WAREHOUSE_CANDIDATES_FOUND
        assert is_archive_real_evidence(archive) is True

    def test_actual_call_made_false_with_real_evidence_string_is_not_real(self):
        """Test 12: actual_ozon_call_made=false even with REAL_OZON_RESPONSE string is not real."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=False,  # NOT real call
            warehouse_count_evidence="REAL_OZON_RESPONSE",  # String but not from real call
        )

        assert is_archive_real_evidence(archive) is False


class TestValidateArchiveSafety:
    """Test validate_archive_safety function."""

    def test_valid_archive_safety(self):
        """Test: Valid archive passes safety validation."""
        archive = build_warehouse_discovery_archive()
        result = validate_archive_safety(archive)

        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_stock_write_allowed_true_fails_safety(self):
        """Test: stock_write_allowed=True fails safety."""
        archive = build_warehouse_discovery_archive()
        archive["stock_write_allowed"] = True  # Corrupt
        result = validate_archive_safety(archive)

        assert result["valid"] is False
        assert "stock_write_allowed must be False" in result["errors"]

    def test_product_38_bypass_true_fails_safety(self):
        """Test: product_38_visibility_bypasses_warehouse_blocker=True fails safety."""
        archive = build_warehouse_discovery_archive()
        archive["product_38_visibility_bypasses_warehouse_blocker"] = True  # Corrupt
        result = validate_archive_safety(archive)

        assert result["valid"] is False


class TestIsStockWriteBlockedByWarehouse:
    """Test is_stock_write_blocked_by_warehouse function."""

    def test_no_real_warehouse_candidates_blocked(self):
        """Test: NO_REAL_WAREHOUSE_CANDIDATES is blocked."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=0,
            candidate_warehouse_ids=[],
        )

        assert archive["stock_write_blocker"] == STOCK_WRITE_BLOCKER_NO_REAL_WAREHOUSE_CANDIDATES
        assert is_stock_write_blocked_by_warehouse(archive) is True

    def test_warehouse_rejected_blocked(self):
        """Test: WAREHOUSE_REJECTED_BY_OZON is blocked."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=1,
            candidate_warehouse_ids=[1020005009700530],
            current_failed_warehouse_id=1020005009700530,
        )

        assert archive["stock_write_blocker"] == STOCK_WRITE_BLOCKER_WAREHOUSE_REJECTED_BY_OZON
        assert is_stock_write_blocked_by_warehouse(archive) is True

    def test_real_candidates_no_rejected_id_has_blocker(self):
        """Test: Real candidates but no rejected ID still has blocker."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=3,
            candidate_warehouse_ids=[123, 456],
        )

        # warehouse_ready=True but stock_write_allowed still False
        assert archive["warehouse_ready"] is True
        assert archive["stock_write_allowed"] is False
        assert is_stock_write_blocked_by_warehouse(archive) is False


class TestArchiveVersion:
    """Test archive version."""

    def test_archive_version(self):
        """Test: Archive version is v1."""
        archive = build_warehouse_discovery_archive()
        assert archive["version"] == VERSION
        assert VERSION == "one_click_warehouse_discovery_archive_v1"


class TestWarehouseReady:
    """Test warehouse_ready flag."""

    def test_empty_warehouse_not_ready(self):
        """Test: Empty warehouse is not ready."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=0,
        )

        assert archive["warehouse_ready"] is False

    def test_mock_warehouse_not_ready(self):
        """Test: Mock warehouse is not ready."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=False,
            probe_status="MOCK_SUCCESS",
            warehouse_count=3,
        )

        assert archive["warehouse_ready"] is False

    def test_rejected_warehouse_not_ready(self):
        """Test: Rejected warehouse is not ready."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=1,
            candidate_warehouse_ids=[1020005009700530],
            current_failed_warehouse_id=1020005009700530,
        )

        assert archive["warehouse_ready"] is False

    def test_real_warehouse_candidates_ready(self):
        """Test: Real warehouse candidates are ready (but still stock_write_allowed=false)."""
        archive = build_warehouse_discovery_archive(
            actual_ozon_call_made=True,
            warehouse_count_evidence="REAL_OZON_RESPONSE",
            warehouse_count=2,
            candidate_warehouse_ids=[123456789, 987654321],
        )

        assert archive["warehouse_ready"] is True
        # BUT stock_write_allowed is still False
        assert archive["stock_write_allowed"] is False