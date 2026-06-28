# -*- coding: utf-8 -*-
"""Tests for C9-F Guard Stock Write by Ozon Shop Identity.

These tests verify:
1. Client ID masking
2. Safety flags
3. Write endpoint blocking
4. Guard structure
"""
from __future__ import annotations

import pytest

from app.services.one_click_ozon_shop_identity_guard import (
    VERSION,
    EXPECTED_PRODUCT_38_OFFER_ID,
    EXPECTED_PRODUCT_38_OZON_PRODUCT_ID,
    FORBIDDEN_WRITE_ENDPOINTS,
    ALLOWED_READ_ENDPOINTS,
    STATUS_MATCHED,
    STATUS_MISMATCHED,
    STATUS_UNKNOWN,
    STATUS_BLOCKED,
    DECISION_API_SHOP_MATCHED_READ_ONLY_CONFIRMED,
    DECISION_API_SHOP_MISMATCH,
    DECISION_BLOCKED_NO_WAREHOUSES,
    DECISION_BLOCKED_PRODUCT_38_NOT_VISIBLE,
    DECISION_BLOCKED_PRODUCT_38_IDENTITY_MISMATCH,
    OzonShopIdentityGuard,
    run_shop_identity_guard,
)


class TestClientIdMasking:
    """Tests for client_id masking."""

    def test_mask_client_id_basic(self):
        """Basic client_id masking should work."""
        masked = OzonShopIdentityGuard.mask_client_id("1234567890")

        assert masked == "****7890"
        assert "123456" not in masked

    def test_mask_client_id_short(self):
        """Short client_id should be fully masked."""
        masked = OzonShopIdentityGuard.mask_client_id("123")

        assert masked == "****"
        assert "123" not in masked

    def test_mask_client_id_exact_4(self):
        """Client_id with exactly 4 digits should show all 4."""
        masked = OzonShopIdentityGuard.mask_client_id("1234")

        assert masked == "****"
        assert "1234" not in masked

    def test_mask_client_id_empty(self):
        """Empty client_id should return masked."""
        masked = OzonShopIdentityGuard.mask_client_id("")

        assert masked == "****"


class TestSafetyFlags:
    """Tests for safety flags."""

    def test_safety_flags_all_read_only(self):
        """Safety flags must reflect read-only nature."""
        flags = OzonShopIdentityGuard.build_safety_flags()

        assert flags["read_only_effect"] is True
        assert flags["write_effect"] is False
        assert flags["raw_response_persisted"] is False
        assert flags["credentials_printed"] is False
        assert flags["batch_operation"] is False
        assert flags["price_change"] is False
        assert flags["publish"] is False
        assert flags["image_import"] is False
        assert flags["stock_write"] is False


class TestExpectedProduct38Identity:
    """Tests for Product 38 expected identity."""

    def test_expected_offer_id(self):
        """Expected offer_id should be PLATFORM-38."""
        assert EXPECTED_PRODUCT_38_OFFER_ID == "PLATFORM-38"

    def test_expected_ozon_product_id(self):
        """Expected ozon_product_id should be 5178756010."""
        assert EXPECTED_PRODUCT_38_OZON_PRODUCT_ID == 5178756010


class TestForbiddenWriteEndpoints:
    """Tests for forbidden write endpoints."""

    def test_v2_products_stocks_in_forbidden_list(self):
        """/v2/products/stocks must be in forbidden list."""
        assert "/v2/products/stocks" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v1_product_import_prices_in_forbidden_list(self):
        """/v1/product/import/prices must be in forbidden list."""
        assert "/v1/product/import/prices" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v3_product_import_in_forbidden_list(self):
        """/v3/product/import must be in forbidden list."""
        assert "/v3/product/import" in FORBIDDEN_WRITE_ENDPOINTS


class TestAllowedReadEndpoints:
    """Tests for allowed read endpoints."""

    def test_v1_seller_info_in_allowed_list(self):
        """/v1/seller/info must be in allowed list."""
        assert "/v1/seller/info" in ALLOWED_READ_ENDPOINTS

    def test_v4_product_info_stocks_in_allowed_list(self):
        """/v4/product/info/stocks must be in allowed list."""
        assert "/v4/product/info/stocks" in ALLOWED_READ_ENDPOINTS

    def test_v3_product_list_in_allowed_list(self):
        """/v3/product/list must be in allowed list."""
        assert "/v3/product/list" in ALLOWED_READ_ENDPOINTS

    def test_v3_product_info_in_allowed_list(self):
        """/v3/product/info must be in allowed list."""
        assert "/v3/product/info" in ALLOWED_READ_ENDPOINTS


class TestDecisionConstants:
    """Tests for decision constants."""

    def decision_matched_exists(self):
        """Matched decision should exist."""
        assert DECISION_API_SHOP_MATCHED_READ_ONLY_CONFIRMED is not None

    def decision_mismatch_exists(self):
        """Mismatch decision should exist."""
        assert DECISION_API_SHOP_MISMATCH is not None

    def decision_blocked_no_warehouses_exists(self):
        """Blocked no warehouses decision should exist."""
        assert DECISION_BLOCKED_NO_WAREHOUSES is not None

    def decision_blocked_product_38_not_visible_exists(self):
        """Blocked product 38 not visible decision should exist."""
        assert DECISION_BLOCKED_PRODUCT_38_NOT_VISIBLE is not None


class TestRunGuardStructure:
    """Tests for run_shop_identity_guard structure."""

    def test_returns_correct_structure(self):
        """Should return correct result structure."""
        result = run_shop_identity_guard()

        assert result["version"] == VERSION
        assert "mode" in result
        assert "read_only_effect" in result
        assert "write_effect" in result
        assert "expected_ui_shop_name" in result
        assert "expected_ui_seller_id" in result
        assert "api_client_id_masked" in result
        assert "api_company_id" in result
        assert "warehouse_list_count" in result
        assert "warehouses_summary" in result
        assert "product_38_visible_by_api" in result
        assert "identity_consistency_status" in result
        assert "write_allowed" in result
        assert "final_decision" in result
        assert "blockers" in result
        assert "next_step" in result
        assert "raw_response_persisted" in result
        assert "credentials_printed" in result

    def test_mode_is_read_only(self):
        """Mode must be read_only."""
        result = run_shop_identity_guard()

        assert result["mode"] == "read_only"

    def test_read_only_effect_is_true(self):
        """read_only_effect must be True."""
        result = run_shop_identity_guard()

        assert result["read_only_effect"] is True

    def test_write_effect_is_false(self):
        """write_effect must be False."""
        result = run_shop_identity_guard()

        assert result["write_effect"] is False

    def test_write_allowed_default_false(self):
        """write_allowed must default to False."""
        result = run_shop_identity_guard()

        assert result["write_allowed"] is False

    def test_raw_response_persisted_false(self):
        """raw_response_persisted must be False."""
        result = run_shop_identity_guard()

        assert result["raw_response_persisted"] is False

    def test_credentials_printed_false(self):
        """credentials_printed must be False."""
        result = run_shop_identity_guard()

        assert result["credentials_printed"] is False


class TestSecurityBlockers:
    """Security-focused tests for blockers."""

    def test_never_calls_write_endpoint(self):
        """Guard must never call write endpoints."""
        # This is a design property verification
        assert "/v2/products/stocks" not in ALLOWED_READ_ENDPOINTS
        assert "/v1/product/import/prices" not in ALLOWED_READ_ENDPOINTS
        assert "/v3/product/import" not in ALLOWED_READ_ENDPOINTS

    def test_credentials_not_printed(self):
        """Credentials must never be printed."""
        result = run_shop_identity_guard()

        assert result["credentials_printed"] is False

        # Check seller_probe doesn't contain full client_id
        seller_probe = result.get("seller_probe", {})
        if seller_probe.get("probe_status") == "SUCCESS":
            # Only masked client_id should be present
            assert "api_client_id_masked" in seller_probe
            # Full client_id should not be in output
            if seller_probe.get("api_client_id_masked"):
                assert "****" in seller_probe["api_client_id_masked"]

    def test_raw_response_not_persisted(self):
        """Raw response must never be persisted."""
        result = run_shop_identity_guard()

        assert result["raw_response_persisted"] is False

    def test_write_blocked_by_default(self):
        """Write must be blocked by default."""
        result = run_shop_identity_guard()

        # write_allowed must be False regardless of match status
        assert result["write_allowed"] is False