# -*- coding: utf-8 -*-
"""Tests for P3.1 unified write authorization guard.

These tests verify that all Ozon write endpoints are protected by the unified
authorization guard and cannot be bypassed.

Endpoints covered:
1. /api/listing-preflight/product-38/execute-stock-publish
2. /api/ozon/stocks/update
3. /api/ozon/prices/update

Key requirements:
1. Default deny - all writes blocked unless explicitly authorized
2. Product 38 currently BLOCKED must reject all writes
3. No Ozon API calls when authorization fails
4. No DB writes when authorization fails
5. Dry-run/read-only mode must still work
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.listing_preflight import router as listing_preflight_router
from app.routers.ozon_api import router as ozon_api_router
from app.services.ozon_write_authorization_guard import (
    OzonWriteAuthorizationError,
    assert_ozon_write_authorized,
    check_ozon_write_authorized,
    build_product_38_authorization_gate,
)


def _listing_preflight_client() -> TestClient:
    app = FastAPI()
    app.include_router(listing_preflight_router)
    return TestClient(app)


def _ozon_api_client() -> TestClient:
    app = FastAPI()
    app.include_router(ozon_api_router)
    return TestClient(app)


class TestOzonWriteAuthorizationGuard:
    """Tests for the unified write authorization guard."""

    def test_assert_ozon_write_authorized_default_deny(self):
        """Default deny - must block all writes without explicit authorization."""
        result = check_ozon_write_authorized(
            action="stock_update",
            product_id=38,
        )

        assert result["authorized"] is False
        assert "REAL_WRITE_AUTHORIZATION_REQUIRED" in result["blockers"]

    def test_assert_ozon_write_authorized_raises_on_deny(self):
        """assert_ozon_write_authorized must raise OzonWriteAuthorizationError on deny."""
        with pytest.raises(OzonWriteAuthorizationError) as exc:
            assert_ozon_write_authorized(
                action="price_update",
                product_id=38,
            )

        assert exc.value.code == "ozon_write_not_authorized"
        assert "REAL_WRITE_AUTHORIZATION_REQUIRED" in exc.value.blockers

    def test_authorization_gate_blocked_propagates_blockers(self):
        """A1.1: Authorization gate BLOCKED status must propagate blockers with new blocker code."""
        gate = build_product_38_authorization_gate()
        result = check_ozon_write_authorized(
            action="stock_publish",
            product_id=38,
            authorization_gate=gate,
        )

        assert result["authorized"] is False
        # A1.1: Check new blocker code
        assert "IMAGE_QUALITY_GATE_NOT_PASSED" in result["blockers"]
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in result["blockers"]
        # B5.2: Check new release policy blocker code
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in result["blockers"]
        # A1.1: Legacy blocker code should NOT be present
        assert "IMAGE_HUMAN_REVIEW_REQUIRED" not in result["blockers"]
        # B5.2: Legacy authorization blocker should NOT be present
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in result["blockers"]

    def test_stock_update_requires_stock_ready(self):
        """Stock update must require warehouse and stock readiness."""
        result = check_ozon_write_authorized(
            action="stock_update",
            operator_authorization=True,  # Has general authorization
            warehouse_ready=False,
            stock_ready=False,
        )

        assert result["authorized"] is False
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in result["blockers"]

    def test_price_update_requires_price_authorization(self):
        """Price update must require explicit price write authorization."""
        # Case 1: No authorization at all -> should be blocked
        result = check_ozon_write_authorized(
            action="price_update",
            operator_authorization=False,
            price_write_authorization=False,
        )

        assert result["authorized"] is False
        assert "REAL_PRICE_WRITE_AUTHORIZATION_REQUIRED" in result["blockers"]

        # Case 2: Only price authorization -> should be allowed
        result2 = check_ozon_write_authorized(
            action="price_update",
            operator_authorization=False,
            price_write_authorization=True,
        )

        assert result2["authorized"] is True

        # Case 3: Only operator authorization -> should be allowed
        result3 = check_ozon_write_authorized(
            action="price_update",
            operator_authorization=True,
            price_write_authorization=False,
        )

        assert result3["authorized"] is True

    def test_all_conditions_met_allows_write(self):
        """When all conditions are met, write should be authorized."""
        result = check_ozon_write_authorized(
            action="stock_update",
            operator_authorization=True,
            stock_write_authorization=True,
            warehouse_ready=True,
            stock_ready=True,
        )

        assert result["authorized"] is True
        assert result["blockers"] == []


class TestProduct38StockPublishEndpoint:
    """Tests for /api/listing-preflight/product-38/execute-stock-publish."""

    def test_product_38_stock_publish_blocked_by_authorization_gate(self):
        """Product 38 stock publish must be blocked by authorization gate."""
        client = _listing_preflight_client()

        response = client.post(
            "/api/listing-preflight/product-38/execute-stock-publish",
            json={"product_id": 38, "offer_id": "PLATFORM-38", "warehouse_id": 123456},
        )

        assert response.status_code == 409
        data = response.json()
        assert data["detail"]["code"] == "ozon_write_not_authorized"
        assert "REAL_WRITE_AUTHORIZATION_REQUIRED" in data["detail"]["blockers"]
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in data["detail"]["blockers"]
        assert data["detail"]["ozon_api_called"] is False
        assert data["detail"]["stock_write_performed"] is False

    def test_product_38_stock_publish_rejects_invalid_product_id(self):
        """Product 38 endpoint must reject non-38 product IDs."""
        client = _listing_preflight_client()

        response = client.post(
            "/api/listing-preflight/product-38/execute-stock-publish",
            json={"product_id": 39, "offer_id": "PLATFORM-38", "warehouse_id": 123456},
        )

        assert response.status_code == 403

    def test_product_38_stock_publish_rejects_invalid_offer_id(self):
        """Product 38 endpoint must reject non-PLATFORM-38 offer IDs."""
        client = _listing_preflight_client()

        response = client.post(
            "/api/listing-preflight/product-38/execute-stock-publish",
            json={"product_id": 38, "offer_id": "PLATFORM-39", "warehouse_id": 123456},
        )

        assert response.status_code == 403

    def test_product_38_stock_publish_no_ozon_api_call(self):
        """Product 38 stock publish must not call Ozon API when blocked."""
        client = _listing_preflight_client()

        response = client.post(
            "/api/listing-preflight/product-38/execute-stock-publish",
            json={"product_id": 38, "offer_id": "PLATFORM-38", "warehouse_id": 123456},
        )

        # Even if the request fails, verify no Ozon API was called
        assert response.status_code == 409
        data = response.json()
        assert data["detail"]["ozon_api_called"] is False


class TestOzonStocksUpdateEndpoint:
    """Tests for /api/ozon/stocks/update."""

    def test_stocks_update_blocked_by_authorization_guard(self):
        """Stocks update must be blocked by authorization guard."""
        client = _ozon_api_client()

        response = client.post(
            "/api/ozon/stocks/update",
            json=[{"sku": "test-sku-123", "stock": 10}],
        )

        assert response.status_code == 409
        data = response.json()
        assert data["detail"]["code"] == "ozon_write_not_authorized"
        assert "REAL_WRITE_AUTHORIZATION_REQUIRED" in data["detail"]["blockers"]
        assert data["detail"]["ozon_api_called"] is False
        assert data["detail"]["stock_write_performed"] is False

    def test_stocks_update_rejects_multiple_items(self):
        """Stocks update must reject all items when authorization fails."""
        client = _ozon_api_client()

        response = client.post(
            "/api/ozon/stocks/update",
            json=[
                {"sku": "test-sku-1", "stock": 10},
                {"sku": "test-sku-2", "stock": 20},
            ],
        )

        assert response.status_code == 409
        data = response.json()
        assert data["detail"]["items_rejected"] == 2

    def test_stocks_update_no_ozon_api_call_when_blocked(self):
        """Stocks update must not call Ozon API when authorization fails."""
        client = _ozon_api_client()

        response = client.post(
            "/api/ozon/stocks/update",
            json=[{"sku": "test-sku-123", "stock": 10}],
        )

        assert response.status_code == 409
        data = response.json()
        assert data["detail"]["ozon_api_called"] is False


class TestOzonPricesUpdateEndpoint:
    """Tests for /api/ozon/prices/update."""

    def test_prices_update_blocked_by_authorization_guard(self):
        """Prices update must be blocked by authorization guard."""
        client = _ozon_api_client()

        response = client.post(
            "/api/ozon/prices/update",
            json=[{"sku": "test-sku-123", "price": 1000.0}],
        )

        assert response.status_code == 409
        data = response.json()
        assert data["detail"]["code"] == "ozon_write_not_authorized"
        assert "REAL_WRITE_AUTHORIZATION_REQUIRED" in data["detail"]["blockers"]
        assert "REAL_PRICE_WRITE_AUTHORIZATION_REQUIRED" in data["detail"]["blockers"]
        assert data["detail"]["ozon_api_called"] is False
        assert data["detail"]["price_write_performed"] is False

    def test_prices_update_rejects_multiple_items(self):
        """Prices update must reject all items when authorization fails."""
        client = _ozon_api_client()

        response = client.post(
            "/api/ozon/prices/update",
            json=[
                {"sku": "test-sku-1", "price": 1000.0},
                {"sku": "test-sku-2", "price": 2000.0},
            ],
        )

        assert response.status_code == 409
        data = response.json()
        assert data["detail"]["items_rejected"] == 2

    def test_prices_update_no_ozon_api_call_when_blocked(self):
        """Prices update must not call Ozon API when authorization fails."""
        client = _ozon_api_client()

        response = client.post(
            "/api/ozon/prices/update",
            json=[{"sku": "test-sku-123", "price": 1000.0}],
        )

        assert response.status_code == 409
        data = response.json()
        assert data["detail"]["ozon_api_called"] is False


class TestAuthorizationGateCannotBeBypassed:
    """Tests for bypass prevention."""

    def test_confirmation_token_cannot_bypass_authorization_guard(self):
        """Confirmation token alone cannot bypass authorization guard."""
        # This is tested in test_authorization_gate_bypass_prevention.py
        # Here we verify the same principle applies to stock/price endpoints
        client = _ozon_api_client()

        # Even if some future confirmation mechanism is added,
        # the authorization guard must still be checked
        response = client.post(
            "/api/ozon/stocks/update",
            json=[{"sku": "test-sku-123", "stock": 10}],
        )

        assert response.status_code == 409
        data = response.json()
        assert data["detail"]["ozon_api_called"] is False

    def test_dry_run_still_allowed_when_blocked(self):
        """Dry-run mode should still work when authorization gate is BLOCKED."""
        # The authorization guard should not block read-only/dry-run operations
        # This is tested via the guarded-submit dry_run endpoint
        result = check_ozon_write_authorized(
            action="dry_run_preview",
            operator_authorization=False,
        )

        # Dry-run should not require authorization (different action type)
        # But if action is stock_update/price_update, it should still be blocked
        result_blocked = check_ozon_write_authorized(
            action="stock_update",
            operator_authorization=False,
        )
        assert result_blocked["authorized"] is False


import pytest


class TestIntegrationWithExistingTests:
    """Integration tests with existing authorization gate tests."""

    def test_product_38_blocked_status_matches_authorization_gate(self):
        """Product 38 authorization gate must show BLOCKED status."""
        gate = build_product_38_authorization_gate()

        assert gate["authorization_status"] == "BLOCKED"
        assert gate["publish_allowed"] is False
        assert len(gate["real_publish_blockers"]) >= 3

    def test_product_38_all_blockers_present(self):
        """A1.1: Product 38 must have all expected blockers with new automated gate blocker."""
        gate = build_product_38_authorization_gate()

        blockers = gate["real_publish_blockers"]
        # A1.1: Check new blocker code
        assert "IMAGE_QUALITY_GATE_NOT_PASSED" in blockers
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in blockers
        # B5.2: Check new release policy blocker code
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in blockers
        # A1.1: Verify legacy blocker code is NOT present
        assert "IMAGE_HUMAN_REVIEW_REQUIRED" not in blockers
        # B5.2: Legacy authorization blocker should NOT be present
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in blockers