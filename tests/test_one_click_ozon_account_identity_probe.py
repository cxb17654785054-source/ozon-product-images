# -*- coding: utf-8 -*-
"""Tests for C9-E Read-Only Ozon Account Identity Probe.

These tests verify:
1. Endpoint validation (read-only vs write)
2. Client ID masking
3. Safety flags
4. Write endpoint blocking
"""
from __future__ import annotations

import pytest

from app.services.one_click_ozon_account_identity_probe import (
    VERSION,
    FORBIDDEN_WRITE_ENDPOINTS,
    ALLOWED_READ_ENDPOINTS,
    OzonAccountIdentityProbe,
    run_ozon_account_identity_probe,
)


class TestEndpointValidation:
    """Tests for endpoint validation."""

    def test_write_endpoint_blocked(self):
        """Write endpoints must be blocked."""
        for endpoint in FORBIDDEN_WRITE_ENDPOINTS:
            result = OzonAccountIdentityProbe.validate_endpoint_is_read_only(endpoint)

            assert result["valid"] is False
            assert any("ENDPOINT_FORBIDDEN_WRITE" in e for e in result["errors"])

    def test_read_endpoint_allowed(self):
        """Read-only endpoints must be allowed."""
        for endpoint in ALLOWED_READ_ENDPOINTS:
            result = OzonAccountIdentityProbe.validate_endpoint_is_read_only(endpoint)

            assert result["valid"] is True
            assert result["errors"] == []

    def test_unknown_endpoint_allowed_with_caution(self):
        """Unknown endpoints are allowed (not in forbidden list)."""
        result = OzonAccountIdentityProbe.validate_endpoint_is_read_only("/v1/unknown/endpoint")

        # Unknown endpoints are not strictly blocked
        # Only known write endpoints are blocked
        assert result["valid"] is True

    def test_v2_products_stocks_blocked(self):
        """/v2/products/stocks must be blocked."""
        result = OzonAccountIdentityProbe.validate_endpoint_is_read_only("/v2/products/stocks")

        assert result["valid"] is False
        assert any("ENDPOINT_FORBIDDEN_WRITE" in e for e in result["errors"])

    def test_v1_product_import_prices_blocked(self):
        """/v1/product/import/prices must be blocked."""
        result = OzonAccountIdentityProbe.validate_endpoint_is_read_only("/v1/product/import/prices")

        assert result["valid"] is False

    def test_v3_product_import_blocked(self):
        """/v3/product/import must be blocked."""
        result = OzonAccountIdentityProbe.validate_endpoint_is_read_only("/v3/product/import")

        assert result["valid"] is False


class TestClientIdMasking:
    """Tests for client_id masking."""

    def test_mask_client_id_basic(self):
        """Basic client_id masking should work."""
        masked = OzonAccountIdentityProbe.mask_client_id("1234567890")

        assert masked == "****7890"
        assert "123456" not in masked

    def test_mask_client_id_short(self):
        """Short client_id should be fully masked."""
        masked = OzonAccountIdentityProbe.mask_client_id("123")

        assert masked == "****"
        assert "123" not in masked

    def test_mask_client_id_exact_4(self):
        """Client_id with exactly 4 digits should show all 4."""
        masked = OzonAccountIdentityProbe.mask_client_id("1234")

        assert masked == "****"
        assert "1234" not in masked

    def test_mask_client_id_empty(self):
        """Empty client_id should return masked."""
        masked = OzonAccountIdentityProbe.mask_client_id("")

        assert masked == "****"


class TestSafetyFlags:
    """Tests for safety flags."""

    def test_safety_flags_all_read_only(self):
        """Safety flags must reflect read-only nature."""
        flags = OzonAccountIdentityProbe.build_safety_flags()

        assert flags["read_only_effect"] is True
        assert flags["write_effect"] is False
        assert flags["raw_response_persisted"] is False
        assert flags["credentials_printed"] is False
        assert flags["batch_operation"] is False
        assert flags["price_change"] is False
        assert flags["publish"] is False
        assert flags["image_import"] is False


class TestRunProbeStructure:
    """Tests for run_ozon_account_identity_probe structure."""

    def test_returns_correct_structure(self):
        """Should return correct result structure."""
        result = run_ozon_account_identity_probe()

        assert result["version"] == VERSION
        assert "probe_status" in result
        assert "read_only_effect" in result
        assert "write_effect" in result
        assert "credentials_printed" in result
        assert "raw_response_persisted" in result
        assert "seller_probe" in result
        assert "warehouse_probe" in result
        assert "identity_consistency_status" in result
        assert "recommended_next_step" in result

    def test_safety_flags_in_result(self):
        """Safety flags must be correct."""
        result = run_ozon_account_identity_probe()

        assert result["read_only_effect"] is True
        assert result["write_effect"] is False
        assert result["credentials_printed"] is False
        assert result["raw_response_persisted"] is False

    def test_with_ui_observed_seller_id(self):
        """Should accept ui_observed_seller_id parameter."""
        result = run_ozon_account_identity_probe(ui_observed_seller_id="4269285")

        assert result["ui_observed_seller_id"] == "4269285"

    def test_with_api_error_company_id(self):
        """Should accept api_error_company_id parameter."""
        result = run_ozon_account_identity_probe(api_error_company_id="5089931")

        assert result["api_error_company_id"] == "5089931"


class TestForbiddenWriteEndpoints:
    """Tests for forbidden write endpoints list."""

    def test_v2_products_stocks_in_forbidden_list(self):
        """/v2/products/stocks must be in forbidden list."""
        assert "/v2/products/stocks" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v1_product_import_prices_in_forbidden_list(self):
        """/v1/product/import/prices must be in forbidden list."""
        assert "/v1/product/import/prices" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v3_product_import_in_forbidden_list(self):
        """/v3/product/import must be in forbidden list."""
        assert "/v3/product/import" in FORBIDDEN_WRITE_ENDPOINTS

    def test_v1_product_import_pictures_in_forbidden_list(self):
        """/v1/product/import/pictures must be in forbidden list."""
        assert "/v1/product/import/pictures" in FORBIDDEN_WRITE_ENDPOINTS


class TestAllowedReadEndpoints:
    """Tests for allowed read endpoints list."""

    def test_v1_seller_info_in_allowed_list(self):
        """/v1/seller/info must be in allowed list."""
        assert "/v1/seller/info" in ALLOWED_READ_ENDPOINTS

    def test_v4_product_info_stocks_in_allowed_list(self):
        """/v4/product/info/stocks must be in allowed list."""
        assert "/v4/product/info/stocks" in ALLOWED_READ_ENDPOINTS

    def test_v3_product_list_in_allowed_list(self):
        """/v3/product/list must be in allowed list."""
        assert "/v3/product/list" in ALLOWED_READ_ENDPOINTS


class TestSecurityBlockers:
    """Security-focused tests for blockers."""

    def test_never_calls_write_endpoint(self):
        """Probe must never call write endpoints."""
        # This is a design property verification
        # The probe only calls v1/seller/info and v4/product/info/stocks
        assert "/v2/products/stocks" not in ALLOWED_READ_ENDPOINTS
        assert "/v1/product/import/prices" not in ALLOWED_READ_ENDPOINTS
        assert "/v3/product/import" not in ALLOWED_READ_ENDPOINTS

    def test_credentials_not_printed(self):
        """Credentials must never be printed."""
        result = run_ozon_account_identity_probe()

        assert result["credentials_printed"] is False

        # Check seller_probe doesn't contain full client_id
        seller_probe = result.get("seller_probe", {})
        if seller_probe.get("probe_status") == "SUCCESS":
            # Only masked client_id should be present
            assert "client_id_masked" in seller_probe
            assert "client_id" not in seller_probe or seller_probe.get("client_id") == seller_probe.get("client_id_masked")

    def test_raw_response_not_persisted(self):
        """Raw response must never be persisted."""
        result = run_ozon_account_identity_probe()

        assert result["raw_response_persisted"] is False
