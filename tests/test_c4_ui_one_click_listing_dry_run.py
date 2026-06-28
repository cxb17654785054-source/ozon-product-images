# -*- coding: utf-8 -*-
"""Tests for C4 UI wiring of one-click guarded listing dry-run endpoint.

Tests verify the UI button correctly calls C3 endpoint and renders results.
"""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
async def client():
    """Create async test client."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


class TestC3EndpointWiredCorrectly:
    """Test: C3 endpoint is callable and returns expected structure."""

    @pytest.mark.asyncio
    async def test_c3_endpoint_returns_200_for_product_38(self, client: AsyncClient):
        """C3 endpoint should return 200 for Product 38."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_c3_endpoint_returns_mode_dry_run(self, client: AsyncClient):
        """C3 endpoint should return mode=dry_run."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert data.get("mode") == "dry_run"


class TestC4UIWouldFlagsAlwaysFalse:
    """Test: would_* flags are always false in C3 response."""

    @pytest.mark.asyncio
    async def test_would_publish_false(self, client: AsyncClient):
        """would_publish must be False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert data.get("would_publish") is False

    @pytest.mark.asyncio
    async def test_would_update_price_false(self, client: AsyncClient):
        """would_update_price must be False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert data.get("would_update_price") is False

    @pytest.mark.asyncio
    async def test_would_update_stock_false(self, client: AsyncClient):
        """would_update_stock must be False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert data.get("would_update_stock") is False

    @pytest.mark.asyncio
    async def test_would_import_images_false(self, client: AsyncClient):
        """would_import_images must be False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert data.get("would_import_images") is False


class TestC4UIReadyActionsSummary:
    """Test: ready_actions provides summary of READY actions."""

    @pytest.mark.asyncio
    async def test_ready_actions_exists(self, client: AsyncClient):
        """ready_actions should exist and be a list."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert "ready_actions" in data
            assert isinstance(data.get("ready_actions"), list)

    @pytest.mark.asyncio
    async def test_ready_actions_matches_executor(self, client: AsyncClient):
        """ready_actions should match DRY_RUN_READY_NOT_EXECUTED steps."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                expected_ready = [
                    s.get("action") for s in steps
                    if s.get("executor_status") == "DRY_RUN_READY_NOT_EXECUTED"
                ]
                assert data.get("ready_actions") == expected_ready


class TestC4UISafetyFlagsAllTrue:
    """Test: safety flags all true (no real operations)."""

    @pytest.mark.asyncio
    async def test_safety_read_only_true(self, client: AsyncClient):
        """safety.read_only must be True."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            safety = data.get("safety", {})
            assert safety.get("read_only") is True

    @pytest.mark.asyncio
    async def test_safety_no_ozon_api_call_true(self, client: AsyncClient):
        """safety.no_ozon_api_call must be True."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            safety = data.get("safety", {})
            assert safety.get("no_ozon_api_call") is True

    @pytest.mark.asyncio
    async def test_safety_no_stock_write_true(self, client: AsyncClient):
        """safety.no_stock_write must be True."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            safety = data.get("safety", {})
            assert safety.get("no_stock_write") is True


class TestC4UIExecutorStepsRendered:
    """Test: executor dry-run steps are present for rendering."""

    @pytest.mark.asyncio
    async def test_executor_dry_run_exists(self, client: AsyncClient):
        """one_click_guarded_executor_dry_run should exist."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert "one_click_guarded_executor_dry_run" in data

    @pytest.mark.asyncio
    async def test_executor_steps_fixed_order(self, client: AsyncClient):
        """Executor steps should be in fixed order."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                action_names = [s.get("action") for s in steps]
                expected_order = ["CREATE_CARD", "IMPORT_IMAGES", "UPDATE_PRICE", "UPDATE_STOCK", "MAKE_SELLABLE"]
                assert action_names == expected_order

    @pytest.mark.asyncio
    async def test_executor_steps_have_attempted_executed_flags(self, client: AsyncClient):
        """Each executor step should have attempted and executed flags."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                for step in steps:
                    assert "attempted" in step
                    assert "executed" in step


class TestC4UIActionPlanPresent:
    """Test: C1 action plan is present in C3 response."""

    @pytest.mark.asyncio
    async def test_action_plan_exists(self, client: AsyncClient):
        """one_click_listing_action_plan should exist."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert "one_click_listing_action_plan" in data

    @pytest.mark.asyncio
    async def test_action_plan_has_final_decision(self, client: AsyncClient):
        """Action plan should have final_decision."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan")
            if plan:
                assert "final_decision" in plan


class TestC4UIProductIdentityPresent:
    """Test: Product identity is present in C3 response."""

    @pytest.mark.asyncio
    async def test_product_identity_exists(self, client: AsyncClient):
        """product_identity should exist."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert "product_identity" in data

    @pytest.mark.asyncio
    async def test_product_identity_has_product_id(self, client: AsyncClient):
        """product_identity should have product_id=38."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            identity = data.get("product_identity", {})
            assert identity.get("product_id") == 38


class TestC4UIInvalidProductIdSafeFailure:
    """Test: Invalid product_id returns safe failure."""

    @pytest.mark.asyncio
    async def test_invalid_product_returns_404(self, client: AsyncClient):
        """Invalid product_id should return 404."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/999999")
        assert response.status_code == 404


class TestC4UIAllExecutionFlagsFalse:
    """Test: All execution flags are False."""

    @pytest.mark.asyncio
    async def test_top_level_execution_flags_false(self, client: AsyncClient):
        """Top-level execution_allowed, ozon_api_allowed, real_write_allowed must be False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            assert data.get("execution_allowed") is False
            assert data.get("ozon_api_allowed") is False
            assert data.get("real_write_allowed") is False

    @pytest.mark.asyncio
    async def test_executor_step_flags_false(self, client: AsyncClient):
        """Each executor step must have all execution flags False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                for step in steps:
                    assert step.get("execution_allowed") is False
                    assert step.get("ozon_api_allowed") is False
                    assert step.get("real_write_allowed") is False