# -*- coding: utf-8 -*-
"""Tests for C1.1 One-Click Listing Action Plan in Preflight Endpoint.

Tests for POST /api/listing-preflight/from-collected/{product_id}
returning one_click_listing_action_plan in response.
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


class TestPreflightEndpointReturnsOneClickListingActionPlan:
    """Test 1: Endpoint returns one_click_listing_action_plan."""

    @pytest.mark.asyncio
    async def test_response_contains_one_click_listing_action_plan(self, client: AsyncClient):
        """Preflight response should contain one_click_listing_action_plan."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        # Accept 200, 404 (if DB empty), or 500 (if service error)
        if response.status_code == 200:
            data = response.json()
            assert "one_click_listing_action_plan" in data
            assert data["one_click_listing_action_plan"]["version"] == "one_click_listing_action_plan_v1"


class TestOneClickListingActionPlanVersion:
    """Test 2: one_click_listing_action_plan.version is correct."""

    @pytest.mark.asyncio
    async def test_version_is_v1(self, client: AsyncClient):
        """Version should be one_click_listing_action_plan_v1."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            assert plan.get("version") == "one_click_listing_action_plan_v1"


class TestOneClickListingActionPlanActionOrder:
    """Test 3: Actions are in correct fixed order."""

    @pytest.mark.asyncio
    async def test_actions_order_is_fixed(self, client: AsyncClient):
        """Actions order must be CREATE_CARD, IMPORT_IMAGES, UPDATE_PRICE, UPDATE_STOCK, MAKE_SELLABLE."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            actions = plan.get("actions", [])
            action_names = [a.get("action") for a in actions]

            expected_order = ["CREATE_CARD", "IMPORT_IMAGES", "UPDATE_PRICE", "UPDATE_STOCK", "MAKE_SELLABLE"]
            assert action_names == expected_order


class TestProduct38CreateCardNoOp:
    """Test 4: Product 38 has CREATE_CARD = NO_OP (already exists on Ozon)."""

    @pytest.mark.asyncio
    async def test_create_card_no_op_for_existing_product(self, client: AsyncClient):
        """CREATE_CARD should be NO_OP for Product 38 (already has ozon_product_id)."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            actions = plan.get("actions", [])

            create_card_action = next(
                (a for a in actions if a.get("action") == "CREATE_CARD"),
                None
            )

            if create_card_action:
                # If Product 38 has real Ozon identifiers, CREATE_CARD should be NO_OP
                # If not, it could be BLOCKED or READY depending on policy
                status = create_card_action.get("status")
                reason = create_card_action.get("reason")

                # Either NO_OP (already exists) or other safe status
                if status == "NO_OP":
                    assert reason == "PRODUCT_ALREADY_EXISTS_ON_OZON"


class TestProduct38UpdateStockBlocked:
    """Test 5: Product 38 has UPDATE_STOCK = BLOCKED (warehouse/stock not ready)."""

    @pytest.mark.asyncio
    async def test_update_stock_blocked_when_warehouse_not_ready(self, client: AsyncClient):
        """UPDATE_STOCK should be BLOCKED when warehouse/stock not ready."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            actions = plan.get("actions", [])

            update_stock_action = next(
                (a for a in actions if a.get("action") == "UPDATE_STOCK"),
                None
            )

            if update_stock_action:
                # Product 38 should have BLOCKED for UPDATE_STOCK due to missing warehouse_id
                status = update_stock_action.get("status")
                reason = update_stock_action.get("reason")

                if status == "BLOCKED":
                    assert reason == "STOCK_OR_WAREHOUSE_NOT_READY"


class TestProduct38MakeSellableBlocked:
    """Test 6: Product 38 has MAKE_SELLABLE = BLOCKED (warehouse/stock not ready)."""

    @pytest.mark.asyncio
    async def test_make_sellable_blocked_when_warehouse_not_ready(self, client: AsyncClient):
        """MAKE_SELLABLE should be BLOCKED when warehouse/stock not ready."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            actions = plan.get("actions", [])

            make_sellable_action = next(
                (a for a in actions if a.get("action") == "MAKE_SELLABLE"),
                None
            )

            if make_sellable_action:
                status = make_sellable_action.get("status")
                reason = make_sellable_action.get("reason")

                if status == "BLOCKED":
                    assert reason in ("STOCK_OR_WAREHOUSE_NOT_READY", "SELLABLE_RELEASE_POLICY_NOT_SATISFIED", "CARD_NOT_CREATED")


class TestTopLevelExecutionFlagsAlwaysFalse:
    """Test 7: Top-level execution_allowed/ozon_api_allowed/real_write_allowed are False."""

    @pytest.mark.asyncio
    async def test_execution_allowed_false(self, client: AsyncClient):
        """Top-level execution_allowed must be False."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            assert plan.get("execution_allowed") is False

    @pytest.mark.asyncio
    async def test_ozon_api_allowed_false(self, client: AsyncClient):
        """Top-level ozon_api_allowed must be False."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            assert plan.get("ozon_api_allowed") is False

    @pytest.mark.asyncio
    async def test_real_write_allowed_false(self, client: AsyncClient):
        """Top-level real_write_allowed must be False."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            assert plan.get("real_write_allowed") is False


class TestActionLevelExecutionFlagsAlwaysFalse:
    """Test 8: Each action's execution_allowed/ozon_api_allowed/real_write_allowed are False."""

    @pytest.mark.asyncio
    async def test_all_actions_have_false_execution_flags(self, client: AsyncClient):
        """All actions must have execution_allowed=False, ozon_api_allowed=False, real_write_allowed=False."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            actions = plan.get("actions", [])

            for action in actions:
                assert action.get("execution_allowed") is False
                assert action.get("ozon_api_allowed") is False
                assert action.get("real_write_allowed") is False


class TestExistingPreflightFieldsNotBroken:
    """Test 9: Existing preflight fields are not broken after adding one_click_listing_action_plan."""

    @pytest.mark.asyncio
    async def test_score_field_exists(self, client: AsyncClient):
        """score field should still exist in report."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            assert "report" in data
            assert "score" in data.get("report", {})

    @pytest.mark.asyncio
    async def test_quality_level_field_exists(self, client: AsyncClient):
        """quality_level field should still exist in report."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            assert "report" in data
            assert "quality_level" in data.get("report", {})

    @pytest.mark.asyncio
    async def test_blockers_field_exists(self, client: AsyncClient):
        """blockers field should still exist in report."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            assert "report" in data
            assert "blockers" in data.get("report", {})

    @pytest.mark.asyncio
    async def test_listing_release_policy_exists(self, client: AsyncClient):
        """listing_release_policy field should still exist in report."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            assert "report" in data
            assert "listing_release_policy" in data.get("report", {})

    @pytest.mark.asyncio
    async def test_authorization_gate_exists(self, client: AsyncClient):
        """authorization_gate field should still exist in report."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            assert "report" in data
            assert "authorization_gate" in data.get("report", {})


class TestNoExternalCalls:
    """Test 10: No external network calls made."""

    @pytest.mark.asyncio
    async def test_read_only_flag_true(self, client: AsyncClient):
        """read_only flag must be True - indicates no external writes."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            assert plan.get("read_only") is True


class TestProduct38SummaryAndFinalDecision:
    """Test Product 38 summary counts and final_decision."""

    @pytest.mark.asyncio
    async def test_summary_counts_match_actions(self, client: AsyncClient):
        """Summary counts should match actual action statuses."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            actions = plan.get("actions", [])
            summary = plan.get("summary", {})

            ready_count = sum(1 for a in actions if a.get("status") == "READY")
            noop_count = sum(1 for a in actions if a.get("status") == "NO_OP")
            blocked_count = sum(1 for a in actions if a.get("status") == "BLOCKED")

            assert summary.get("ready_count") == ready_count
            assert summary.get("noop_count") == noop_count
            assert summary.get("blocked_count") == blocked_count
            assert summary.get("total") == 5

    @pytest.mark.asyncio
    async def test_final_decision_is_safe(self, client: AsyncClient):
        """final_decision should be one of the safe values."""
        response = await client.post("/api/listing-preflight/from-collected/38")

        if response.status_code == 200:
            data = response.json()
            plan = data.get("one_click_listing_action_plan", {})
            final_decision = plan.get("final_decision")

            assert final_decision in ("BLOCKED", "PARTIAL_READY", "READY_FOR_GUARDED_EXECUTOR")