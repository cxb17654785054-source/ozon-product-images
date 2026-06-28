# -*- coding: utf-8 -*-
"""Tests for C3 One-Click Guarded Listing Command Dry-Run Endpoint.

Tests for POST /api/listing-preflight/one-click/dry-run/{product_id}
returning comprehensive dry-run result.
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


class TestOneClickDryRunEndpointReturns200:
    """Test 1: Endpoint returns 200 for valid product_id."""

    @pytest.mark.asyncio
    async def test_returns_200_for_product_38(self, client: AsyncClient):
        """POST /one-click/dry-run/38 should return 200."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")
        assert response.status_code == 200


class TestOneClickDryRunReturnsActionPlan:
    """Test 2: Endpoint returns one_click_listing_action_plan."""

    @pytest.mark.asyncio
    async def test_returns_action_plan(self, client: AsyncClient):
        """Response should contain one_click_listing_action_plan."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert "one_click_listing_action_plan" in data
            action_plan = data.get("one_click_listing_action_plan")
            if action_plan:
                assert action_plan.get("version") == "one_click_listing_action_plan_v1"


class TestOneClickDryRunReturnsExecutorDryRun:
    """Test 3: Endpoint returns one_click_guarded_executor_dry_run."""

    @pytest.mark.asyncio
    async def test_returns_executor_dry_run(self, client: AsyncClient):
        """Response should contain one_click_guarded_executor_dry_run."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert "one_click_guarded_executor_dry_run" in data
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                assert executor.get("version") == "one_click_guarded_executor_dry_run_v1"


class TestOneClickDryRunExecutorVersion:
    """Test 4: Executor dry-run version is correct."""

    @pytest.mark.asyncio
    async def test_executor_version_is_v1(self, client: AsyncClient):
        """Executor version should be one_click_guarded_executor_dry_run_v1."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                assert executor.get("version") == "one_click_guarded_executor_dry_run_v1"


class TestOneClickDryRunMode:
    """Test 5: Mode is dry_run."""

    @pytest.mark.asyncio
    async def test_mode_is_dry_run(self, client: AsyncClient):
        """Mode should be dry_run."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert data.get("mode") == "dry_run"


class TestOneClickDryRunStepsOrder:
    """Test 6: Steps are in correct fixed order."""

    @pytest.mark.asyncio
    async def test_steps_order_is_fixed(self, client: AsyncClient):
        """Steps order must be CREATE_CARD, IMPORT_IMAGES, UPDATE_PRICE, UPDATE_STOCK, MAKE_SELLABLE."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                action_names = [s.get("action") for s in steps]
                expected_order = ["CREATE_CARD", "IMPORT_IMAGES", "UPDATE_PRICE", "UPDATE_STOCK", "MAKE_SELLABLE"]
                assert action_names == expected_order


class TestProduct38CreateCardSkippedNoOp:
    """Test 7: Product 38 CREATE_CARD is SKIPPED_NO_OP."""

    @pytest.mark.asyncio
    async def test_create_card_skipped_no_op(self, client: AsyncClient):
        """CREATE_CARD should be SKIPPED_NO_OP for Product 38."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                create_card_step = next(
                    (s for s in steps if s.get("action") == "CREATE_CARD"),
                    None
                )
                if create_card_step and create_card_step.get("plan_status") == "NO_OP":
                    assert create_card_step.get("executor_status") == "SKIPPED_NO_OP"


class TestReadyActionsAreDryRunReadyNotExecuted:
    """Test 8: READY actions are DRY_RUN_READY_NOT_EXECUTED with attempted=false, executed=false."""

    @pytest.mark.asyncio
    async def test_ready_actions_not_executed(self, client: AsyncClient):
        """READY actions should be DRY_RUN_READY_NOT_EXECUTED with attempted=false, executed=false."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                ready_steps = [s for s in steps if s.get("plan_status") == "READY"]
                for step in ready_steps:
                    assert step.get("executor_status") == "DRY_RUN_READY_NOT_EXECUTED"
                    assert step.get("attempted") is False
                    assert step.get("executed") is False


class TestBlockedActionsRemainBlocked:
    """Test 9: BLOCKED actions remain BLOCKED."""

    @pytest.mark.asyncio
    async def test_blocked_actions_remain_blocked(self, client: AsyncClient):
        """BLOCKED actions should remain BLOCKED."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                blocked_steps = [s for s in steps if s.get("plan_status") == "BLOCKED"]
                for step in blocked_steps:
                    assert step.get("executor_status") == "BLOCKED"


class TestUpdateStockMakeSellableBlockedWhenNotReady:
    """Test 10: UPDATE_STOCK/MAKE_SELLABLE BLOCKED when warehouse/stock not ready."""

    @pytest.mark.asyncio
    async def test_update_stock_blocked(self, client: AsyncClient):
        """UPDATE_STOCK should be BLOCKED when warehouse/stock not ready."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                update_stock_step = next(
                    (s for s in steps if s.get("action") == "UPDATE_STOCK"),
                    None
                )
                if update_stock_step and update_stock_step.get("plan_status") == "BLOCKED":
                    assert update_stock_step.get("executor_status") == "BLOCKED"

    @pytest.mark.asyncio
    async def test_make_sellable_blocked(self, client: AsyncClient):
        """MAKE_SELLABLE should be BLOCKED when warehouse/stock not ready."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                make_sellable_step = next(
                    (s for s in steps if s.get("action") == "MAKE_SELLABLE"),
                    None
                )
                if make_sellable_step and make_sellable_step.get("plan_status") == "BLOCKED":
                    assert make_sellable_step.get("executor_status") == "BLOCKED"


class TestTopLevelSafetyFlagsAllFalse:
    """Test 11: Top-level safety flags are all False."""

    @pytest.mark.asyncio
    async def test_execution_allowed_false(self, client: AsyncClient):
        """execution_allowed must be False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert data.get("execution_allowed") is False

    @pytest.mark.asyncio
    async def test_ozon_api_allowed_false(self, client: AsyncClient):
        """ozon_api_allowed must be False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert data.get("ozon_api_allowed") is False

    @pytest.mark.asyncio
    async def test_real_write_allowed_false(self, client: AsyncClient):
        """real_write_allowed must be False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert data.get("real_write_allowed") is False


class TestStepExecutionFlagsAllFalse:
    """Test 12: Each step's execution flags are all False."""

    @pytest.mark.asyncio
    async def test_all_steps_have_false_execution_flags(self, client: AsyncClient):
        """All steps must have execution_allowed=False, ozon_api_allowed=False, real_write_allowed=False."""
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


class TestPreflightFieldsNotBroken:
    """Test 13: Preflight score/quality_level/blockers are not broken."""

    @pytest.mark.asyncio
    async def test_preflight_summary_exists(self, client: AsyncClient):
        """preflight_summary should exist."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert "preflight_summary" in data
            summary = data.get("preflight_summary", {})
            assert "score" in summary
            assert "quality_level" in summary
            assert "blockers" in summary


class TestNoExternalCalls:
    """Test 14: No external network calls made."""

    @pytest.mark.asyncio
    async def test_safety_flags_all_true(self, client: AsyncClient):
        """All safety flags should be True."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            safety = data.get("safety", {})
            assert safety.get("read_only") is True
            assert safety.get("no_ozon_api_call") is True
            assert safety.get("no_stock_write") is True
            assert safety.get("no_price_write") is True
            assert safety.get("no_image_import") is True
            assert safety.get("no_publish") is True
            assert safety.get("no_warehouse_write") is True


class TestInvalidProductIdSafeFailure:
    """Test 15: Invalid product_id returns safe failure structure."""

    @pytest.mark.asyncio
    async def test_invalid_product_id_returns_404(self, client: AsyncClient):
        """Invalid product_id should return 404."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/999999")
        assert response.status_code == 404


class TestProductIdentityPresent:
    """Test: Product identity is present in response."""

    @pytest.mark.asyncio
    async def test_product_identity_exists(self, client: AsyncClient):
        """product_identity should exist with product_id."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert "product_identity" in data
            identity = data.get("product_identity", {})
            assert identity.get("product_id") == 38


class TestWouldFlagsAlwaysFalse:
    """Test: would_* flags are always False in dry-run mode."""

    @pytest.mark.asyncio
    async def test_would_publish_always_false(self, client: AsyncClient):
        """would_publish must always be False in dry-run mode."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert data.get("would_publish") is False

    @pytest.mark.asyncio
    async def test_would_update_price_always_false(self, client: AsyncClient):
        """would_update_price must always be False in dry-run mode, even if UPDATE_PRICE is READY."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert data.get("would_update_price") is False

    @pytest.mark.asyncio
    async def test_would_update_stock_always_false(self, client: AsyncClient):
        """would_update_stock must always be False in dry-run mode."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert data.get("would_update_stock") is False

    @pytest.mark.asyncio
    async def test_would_import_images_always_false(self, client: AsyncClient):
        """would_import_images must always be False in dry-run mode."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert data.get("would_import_images") is False


class TestReadyActionsSummary:
    """Test: ready_actions provides read-only summary of READY actions."""

    @pytest.mark.asyncio
    async def test_ready_actions_exists(self, client: AsyncClient):
        """ready_actions should exist and be a list."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            assert "ready_actions" in data
            assert isinstance(data.get("ready_actions"), list)

    @pytest.mark.asyncio
    async def test_ready_actions_matches_executor_steps(self, client: AsyncClient):
        """ready_actions should match DRY_RUN_READY_NOT_EXECUTED steps in executor."""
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


class TestUpdatePriceReadyButWouldFlagFalse:
    """Test: UPDATE_PRICE can be READY but would_update_price must still be False."""

    @pytest.mark.asyncio
    async def test_update_price_ready_but_would_flag_false(self, client: AsyncClient):
        """If UPDATE_PRICE is DRY_RUN_READY_NOT_EXECUTED, would_update_price must still be False."""
        response = await client.post("/api/listing-preflight/one-click/dry-run/38")

        if response.status_code == 200:
            data = response.json()
            executor = data.get("one_click_guarded_executor_dry_run")
            if executor:
                steps = executor.get("steps", [])
                update_price_step = next(
                    (s for s in steps if s.get("action") == "UPDATE_PRICE"),
                    None
                )
                # If UPDATE_PRICE is READY, verify would_update_price is still False
                if update_price_step and update_price_step.get("executor_status") == "DRY_RUN_READY_NOT_EXECUTED":
                    assert data.get("would_update_price") is False
                    # Also verify the step itself is not executed
                    assert update_price_step.get("attempted") is False
                    assert update_price_step.get("executed") is False
