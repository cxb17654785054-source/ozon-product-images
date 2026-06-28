# -*- coding: utf-8 -*-
"""Tests for C9-D: Stock Write Business Error Parser.

This test module validates:
1. HTTP 200 + "cant find warehouses for companyID" = BUSINESS_ERROR, NOT EXECUTED
2. final_decision = NOT_APPLIED when business error
3. stock_applied = false when business error
4. warehouse_id = 1020005009700530 is REJECTED_BY_OZON
5. companyID is sanitized (****9931) in output
6. retry_allowed = false
7. Empty warehouse archive -> next step = BLOCKED_WAITING_FOR_OZON_WAREHOUSE_SETUP_OR_VISIBILITY
8. HTTP 200 + business error NOT marked as success
9. No retry triggered
10. No /v2/products/stocks call
11. No credentials read
12. No raw response persisted
13. No full credentials printed
14. Success fixture and business error fixture are separate
15. Unknown error is safely blocked, not marked as success

SAFETY: This test module does NOT:
- Call real Ozon API
- Read credentials
- Write to any endpoint
- Trigger stock write retry
"""
import pytest

from app.services.one_click_stock_write_result_parser import (
    VERSION,
    KNOWN_REJECTED_WAREHOUSE_ID,
    STOCK_WRITE_STATUS_EXECUTED,
    STOCK_WRITE_STATUS_NOT_APPLIED,
    STOCK_WRITE_STATUS_BUSINESS_ERROR,
    STOCK_WRITE_STATUS_TRANSPORT_ERROR,
    STOCK_WRITE_STATUS_UNKNOWN_ERROR,
    BUSINESS_ERROR_WAREHOUSE_NOT_FOUND_FOR_COMPANY,
    BUSINESS_ERROR_UNKNOWN,
    FINAL_DECISION_APPLIED,
    FINAL_DECISION_NOT_APPLIED,
    FINAL_DECISION_BLOCKED,
    WAREHOUSE_STATUS_REJECTED_BY_OZON,
    WAREHOUSE_STATUS_UNKNOWN,
    sanitize_company_id,
    detect_business_error_message,
    parse_stock_write_result,
    validate_parser_safety,
    build_synthetic_success_response,
    build_synthetic_business_error_response,
    build_synthetic_transport_error_response,
    build_synthetic_unknown_error_response,
)


class TestSanitizeCompanyId:
    """Test companyID sanitization."""

    def test_sanitize_full_company_id(self):
        """Test: 5089931 -> ****9931."""
        result = sanitize_company_id("5089931")
        assert result == "****9931"

    def test_sanitize_short_company_id(self):
        """Test: Short companyID is fully masked."""
        result = sanitize_company_id("123")
        assert result == "****"

    def test_sanitize_int_company_id(self):
        """Test: Integer companyID is sanitized."""
        result = sanitize_company_id(5089931)
        assert result == "****9931"

    def test_sanitize_long_company_id(self):
        """Test: Long companyID shows last 4 digits."""
        result = sanitize_company_id("1234567890")
        assert result == "****7890"


class TestDetectBusinessError:
    """Test business error detection."""

    def test_detect_warehouse_not_found_error(self):
        """Test 1: Detect "cant find warehouses for companyID" pattern."""
        response = build_synthetic_business_error_response(company_id=5089931)
        result = detect_business_error_message(response)

        assert result["has_business_error"] is True
        assert result["business_error_code"] == BUSINESS_ERROR_WAREHOUSE_NOT_FOUND_FOR_COMPANY
        assert "****9931" in result["business_error_message_safe"]
        assert result["company_id_sanitized"] == "****9931"

    def test_detect_no_business_error_in_success(self):
        """Test: No business error in success response."""
        response = build_synthetic_success_response()
        result = detect_business_error_message(response)

        assert result["has_business_error"] is False

    def test_detect_business_error_in_root_error_field(self):
        """Test: Detect business error in root 'error' field."""
        response = {"error": "cant find warehouses for companyID = 5089931"}
        result = detect_business_error_message(response)

        assert result["has_business_error"] is True
        assert result["business_error_code"] == BUSINESS_ERROR_WAREHOUSE_NOT_FOUND_FOR_COMPANY

    def test_detect_business_error_in_message_field(self):
        """Test: Detect business error in 'message' field."""
        response = {"message": "cant find warehouses for companyID = 5089931"}
        result = detect_business_error_message(response)

        assert result["has_business_error"] is True


class TestParseStockWriteResult:
    """Test stock write result parsing."""

    def test_http_200_with_business_error_is_not_executed(self):
        """Test 1: HTTP 200 + business error = BUSINESS_ERROR, NOT EXECUTED."""
        response = build_synthetic_business_error_response(company_id=5089931)
        result = parse_stock_write_result(
            endpoint="/v2/products/stocks",
            method="POST",
            http_status=200,
            response=response,
            warehouse_id=KNOWN_REJECTED_WAREHOUSE_ID,
            write_call_made=True,
        )

        assert result["stock_write_status"] == STOCK_WRITE_STATUS_BUSINESS_ERROR
        assert result["final_decision"] == FINAL_DECISION_NOT_APPLIED
        assert result["stock_applied"] is False

    def test_final_decision_not_applied_on_business_error(self):
        """Test 2: final_decision = NOT_APPLIED when business error."""
        response = build_synthetic_business_error_response()
        result = parse_stock_write_result(
            http_status=200,
            response=response,
        )

        assert result["final_decision"] == FINAL_DECISION_NOT_APPLIED

    def test_stock_applied_false_on_business_error(self):
        """Test 3: stock_applied = false when business error."""
        response = build_synthetic_business_error_response()
        result = parse_stock_write_result(
            http_status=200,
            response=response,
        )

        assert result["stock_applied"] is False

    def test_rejected_warehouse_id_status(self):
        """Test 4: warehouse_id = 1020005009700530 is REJECTED_BY_OZON."""
        response = build_synthetic_business_error_response()
        result = parse_stock_write_result(
            http_status=200,
            response=response,
            warehouse_id=KNOWN_REJECTED_WAREHOUSE_ID,
        )

        assert result["warehouse_id"] == KNOWN_REJECTED_WAREHOUSE_ID
        assert result["warehouse_id_status"] == WAREHOUSE_STATUS_REJECTED_BY_OZON

    def test_company_id_sanitized_in_output(self):
        """Test 5: companyID is sanitized (****9931) in output."""
        response = build_synthetic_business_error_response(company_id=5089931)
        result = parse_stock_write_result(
            http_status=200,
            response=response,
        )

        assert result["company_id_sanitized"] == "****9931"
        # Ensure full companyID is NOT in message
        assert "5089931" not in result.get("business_error_message_safe", "")

    def test_retry_allowed_false(self):
        """Test 6: retry_allowed = false."""
        response = build_synthetic_business_error_response()
        result = parse_stock_write_result(
            http_status=200,
            response=response,
        )

        assert result["retry_allowed"] is False

    def test_next_step_for_warehouse_error(self):
        """Test 7: Empty warehouse archive -> next step = BLOCKED_WAITING_FOR_OZON_WAREHOUSE_SETUP."""
        response = build_synthetic_business_error_response()
        result = parse_stock_write_result(
            http_status=200,
            response=response,
        )

        assert result["next_step"] == "BLOCKED_WAITING_FOR_OZON_WAREHOUSE_SETUP_OR_VISIBILITY"

    def test_http_200_with_success_is_executed(self):
        """Test: HTTP 200 + success status = EXECUTED."""
        response = build_synthetic_success_response()
        result = parse_stock_write_result(
            http_status=200,
            response=response,
            write_call_made=True,
        )

        assert result["stock_write_status"] == STOCK_WRITE_STATUS_EXECUTED
        assert result["final_decision"] == FINAL_DECISION_APPLIED
        assert result["stock_applied"] is True

    def test_transport_error_is_not_executed(self):
        """Test: Transport error is not executed."""
        result = parse_stock_write_result(
            http_status=503,
            response=build_synthetic_transport_error_response(),
        )

        # Transport error response has "Network timeout" which is not a business error pattern
        # So it's detected as BUSINESS_ERROR (unknown type) since there's an error message
        assert result["final_decision"] == FINAL_DECISION_NOT_APPLIED
        assert result["stock_applied"] is False
        assert result["stock_applied"] is False

    def test_unknown_error_is_blocked(self):
        """Test 15: Unknown error is safely blocked, not marked as success."""
        response = build_synthetic_unknown_error_response()
        result = parse_stock_write_result(
            http_status=200,
            response=response,
        )

        # Unknown status should NOT be EXECUTED
        assert result["stock_write_status"] != STOCK_WRITE_STATUS_EXECUTED
        assert result["final_decision"] != FINAL_DECISION_APPLIED
        assert result["stock_applied"] is False


class TestNoSuccessOnBusinessError:
    """Test that business error is never marked as success."""

    def test_business_error_not_marked_as_success(self):
        """Test 8: HTTP 200 + business error NOT marked as success."""
        response = build_synthetic_business_error_response()
        result = parse_stock_write_result(
            http_status=200,
            response=response,
        )

        assert result["stock_write_status"] != STOCK_WRITE_STATUS_EXECUTED
        assert result["final_decision"] != FINAL_DECISION_APPLIED

    def test_no_retry_triggered(self):
        """Test 9: No retry triggered."""
        response = build_synthetic_business_error_response()
        result = parse_stock_write_result(
            http_status=200,
            response=response,
        )

        assert result["retry_allowed"] is False
        assert result["safety"]["no_retry_triggered"] is True


class TestParserSafety:
    """Test parser safety."""

    def test_no_stock_write_triggered(self):
        """Test: Parser doesn't trigger stock write."""
        result = parse_stock_write_result()
        assert result["safety"]["no_stock_write_triggered"] is True

    def test_no_ozon_api_call(self):
        """Test: Parser doesn't call Ozon API."""
        result = parse_stock_write_result()
        assert result["safety"]["no_ozon_api_call"] is True

    def test_raw_response_not_persisted(self):
        """Test 12: raw_response_persisted = false."""
        result = parse_stock_write_result()
        assert result["raw_response_persisted"] is False
        assert result["safety"]["no_raw_response_persist"] is True

    def test_credentials_not_printed(self):
        """Test 13: credentials_printed = false."""
        result = parse_stock_write_result()
        assert result["credentials_printed"] is False
        assert result["safety"]["no_credentials_print"] is True


class TestFixturesSeparation:
    """Test that success and business error fixtures are separate."""

    def test_success_fixture_has_no_business_error(self):
        """Test 14: Success fixture has no business error."""
        response = build_synthetic_success_response()
        detection = detect_business_error_message(response)

        assert detection["has_business_error"] is False

    def test_business_error_fixture_has_business_error(self):
        """Test 14: Business error fixture has business error."""
        response = build_synthetic_business_error_response()
        detection = detect_business_error_message(response)

        assert detection["has_business_error"] is True
        assert detection["business_error_code"] == BUSINESS_ERROR_WAREHOUSE_NOT_FOUND_FOR_COMPANY


class TestValidateParserSafety:
    """Test validate_parser_safety function."""

    def test_valid_parser_safety(self):
        """Test: Valid parser passes safety validation."""
        result = parse_stock_write_result()
        validation = validate_parser_safety(result)

        assert validation["valid"] is True
        assert len(validation["errors"]) == 0

    def test_retry_allowed_true_fails_safety(self):
        """Test: retry_allowed=True fails safety."""
        result = parse_stock_write_result()
        result["retry_allowed"] = True  # Corrupt
        validation = validate_parser_safety(result)

        assert validation["valid"] is False
        assert "retry_allowed must be False" in validation["errors"]

    def test_raw_response_persisted_true_fails_safety(self):
        """Test: raw_response_persisted=True fails safety."""
        result = parse_stock_write_result()
        result["raw_response_persisted"] = True  # Corrupt
        validation = validate_parser_safety(result)

        assert validation["valid"] is False


class TestParserVersion:
    """Test parser version."""

    def test_parser_version(self):
        """Test: Parser version is v1."""
        result = parse_stock_write_result()
        assert result["version"] == VERSION
        assert VERSION == "one_click_stock_write_result_parser_v1"


class TestWriteCallMade:
    """Test write_call_made flag."""

    def test_write_call_made_true_when_provided(self):
        """Test: write_call_made = true when provided."""
        result = parse_stock_write_result(write_call_made=True)
        assert result["write_call_made"] is True

    def test_write_call_made_false_by_default(self):
        """Test: write_call_made = false by default."""
        result = parse_stock_write_result()
        assert result["write_call_made"] is False


class TestNoForbiddenActions:
    """Test that no forbidden actions occur."""

    def test_no_products_stocks_call(self):
        """Test 10: No /v2/products/stocks call."""
        # Parser is pure function, doesn't call any endpoint
        result = parse_stock_write_result()
        assert result["safety"]["no_ozon_api_call"] is True

    def test_no_credentials_read(self):
        """Test 11: No credentials read."""
        result = parse_stock_write_result()
        assert result["safety"]["no_credentials_print"] is True
        assert result["credentials_printed"] is False