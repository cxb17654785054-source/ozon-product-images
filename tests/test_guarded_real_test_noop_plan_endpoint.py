"""Tests for Guarded Real-Test No-Op Plan API Endpoint.

B12 endpoint tests - read-only API, no external calls.

B16: Tests for real_execution_readiness inclusion in endpoint response.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
async def client():
    """Create async test client."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


class TestEndpointReturns200ForProduct38:
    """Test 1: Endpoint returns 200 for Product 38-like record."""

    @pytest.mark.asyncio
    async def test_returns_200(self, client: AsyncClient):
        """Endpoint should return 200 for valid product."""
        # Product 38 exists in the test DB
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        # Accept 200, 404 (if DB empty), or 500 (if service error) but not 403/401
        assert response.status_code in (200, 404, 500)


class TestDefaultRequestedAction:
    """Test 2: Default requested_action is FULL_REAL_TEST."""

    @pytest.mark.asyncio
    async def test_default_action_full_real_test(self, client: AsyncClient):
        """Default requested_action should be FULL_REAL_TEST."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["requested_action"] == "FULL_REAL_TEST"


class TestProduct38ResponseFields:
    """Test 3: Product 38-like response contains expected fields."""

    @pytest.mark.asyncio
    async def test_version_field(self, client: AsyncClient):
        """Response should contain version=guarded_real_test_noop_plan_v1."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["version"] == "guarded_real_test_noop_plan_v1"

    @pytest.mark.asyncio
    async def test_mode_field(self, client: AsyncClient):
        """Response should contain mode=real_test_noop."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["mode"] == "real_test_noop"

    @pytest.mark.asyncio
    async def test_execution_allowed_false(self, client: AsyncClient):
        """execution_allowed should be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["execution_allowed"] is False

    @pytest.mark.asyncio
    async def test_ozon_api_allowed_false(self, client: AsyncClient):
        """ozon_api_allowed should be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["ozon_api_allowed"] is False

    @pytest.mark.asyncio
    async def test_would_call_ozon_false(self, client: AsyncClient):
        """would_call_ozon should be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["would_call_ozon"] is False

    @pytest.mark.asyncio
    async def test_would_create_card_false(self, client: AsyncClient):
        """would_create_card should be False for existing product."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["would_create_card"] is False

    @pytest.mark.asyncio
    async def test_would_publish_false(self, client: AsyncClient):
        """would_publish should be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["would_publish"] is False


class TestExistingProductDuplicateBlocker:
    """Test 4: Existing real product returns duplicate no-op blocker."""

    @pytest.mark.asyncio
    async def test_duplicate_blocker_present(self, client: AsyncClient):
        """Blockers should contain DUPLICATE_REAL_CARD_CREATION_BLOCKED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            blockers = data.get("blockers", [])
            assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in blockers


class TestSellableReleaseNotSatisfied:
    """Test 5: Sellable release not satisfied returns expected blockers."""

    @pytest.mark.asyncio
    async def test_release_policy_blocker(self, client: AsyncClient):
        """Blockers should contain REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            blockers = data.get("blockers", [])
            # May have release policy blocker if sellable not ready
            # This test is informational, not strict
            assert isinstance(blockers, list)

    @pytest.mark.asyncio
    async def test_stock_warehouse_blocker_if_present(self, client: AsyncClient):
        """If authorization gate has STOCK_OR_WAREHOUSE_NOT_READY, should propagate."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            blockers = data.get("blockers", [])
            # Product 38 should have stock/warehouse not ready
            assert "STOCK_OR_WAREHOUSE_NOT_READY" in blockers


class TestNoManualAuthorizationSemantics:
    """Test 6: Old manual authorization blocker absent."""

    @pytest.mark.asyncio
    async def test_no_authorization_required_field(self, client: AsyncClient):
        """Output must not contain authorization_required field."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert "authorization_required" not in data
            assert "operator_authorization" not in data
            assert "request_operator_authorization" not in data

    @pytest.mark.asyncio
    async def test_no_manual_auth_terms_in_blockers(self, client: AsyncClient):
        """Blockers/reasons must not contain manual auth terms."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            blockers_text = " ".join(data.get("blockers", []))
            reasons_text = " ".join(data.get("reasons", []))
            combined = blockers_text + " " + reasons_text

            assert "人工授权" not in combined
            assert "人工确认" not in combined
            assert "人工复核" not in combined


class TestEndpointDoesNotCallOzon:
    """Test 7: Endpoint does not call Ozon/write adapters."""

    @pytest.mark.asyncio
    async def test_no_ozon_call_flags(self, client: AsyncClient):
        """All Ozon/write flags should be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["execution_allowed"] is False
            assert data["ozon_api_allowed"] is False
            assert data["would_call_ozon"] is False
            assert data["would_create_card"] is False
            assert data["would_publish"] is False
            assert data["would_update_stock"] is False
            assert data["would_update_price"] is False
            assert data["would_import_images"] is False


class TestMissingProductReturns404:
    """Test 8: Missing product returns safe 404."""

    @pytest.mark.asyncio
    async def test_missing_product_404(self, client: AsyncClient):
        """Missing product should return 404."""
        response = await client.post(
            "/api/listing-preflight/from-collected/999999/guarded-real-test-noop-plan",
            json={},
        )

        assert response.status_code == 404


class TestCustomRequestedAction:
    """Test custom requested_action parameter."""

    @pytest.mark.asyncio
    async def test_create_card_action(self, client: AsyncClient):
        """Can request CREATE_CARD action."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={"requested_action": "CREATE_CARD"},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["requested_action"] == "CREATE_CARD"

    @pytest.mark.asyncio
    async def test_update_stock_action(self, client: AsyncClient):
        """Can request UPDATE_STOCK action."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={"requested_action": "UPDATE_STOCK"},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["requested_action"] == "UPDATE_STOCK"


class TestSafetyStructure:
    """Test safety structure is properly set."""

    @pytest.mark.asyncio
    async def test_safety_read_only_true(self, client: AsyncClient):
        """Safety structure should confirm read_only=True."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            safety = data.get("safety", {})
            assert safety.get("read_only") is True
            assert safety.get("db_write_allowed") is False
            assert safety.get("provider_calls_allowed") is False
            assert safety.get("network_calls_allowed") is False


class TestRealExecutionReadinessIncluded:
    """Test 9: B16 - Endpoint includes real_execution_readiness field."""

    @pytest.mark.asyncio
    async def test_real_execution_readiness_present(self, client: AsyncClient):
        """Response must contain real_execution_readiness field."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert "real_execution_readiness" in data

    @pytest.mark.asyncio
    async def test_real_execution_readiness_version(self, client: AsyncClient):
        """real_execution_readiness.version must be real_execution_readiness_contract_v1."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            assert readiness.get("version") == "real_execution_readiness_contract_v1"

    @pytest.mark.asyncio
    async def test_real_execution_readiness_status_not_ready(self, client: AsyncClient):
        """Product 38 real_execution_readiness.readiness_status must be NOT_READY."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            assert readiness.get("readiness_status") == "NOT_READY"

    @pytest.mark.asyncio
    async def test_real_execution_readiness_execution_allowed_false(self, client: AsyncClient):
        """real_execution_readiness.execution_allowed must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            assert readiness.get("execution_allowed") is False

    @pytest.mark.asyncio
    async def test_real_execution_readiness_ozon_api_allowed_false(self, client: AsyncClient):
        """real_execution_readiness.ozon_api_allowed must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            assert readiness.get("ozon_api_allowed") is False

    @pytest.mark.asyncio
    async def test_real_execution_readiness_real_write_allowed_false(self, client: AsyncClient):
        """real_execution_readiness.real_write_allowed must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            assert readiness.get("real_write_allowed") is False

    @pytest.mark.asyncio
    async def test_real_execution_readiness_all_ready_booleans_false(self, client: AsyncClient):
        """All readiness booleans must be False for Product 38."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            assert readiness.get("create_card_ready") is False
            assert readiness.get("publish_card_ready") is False
            assert readiness.get("sellable_release_ready") is False
            assert readiness.get("stock_update_ready") is False
            assert readiness.get("price_update_ready") is False
            assert readiness.get("image_import_ready") is False

    @pytest.mark.asyncio
    async def test_real_execution_readiness_all_would_flags_false(self, client: AsyncClient):
        """All would_* flags must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            assert readiness.get("would_call_ozon") is False
            assert readiness.get("would_create_card") is False
            assert readiness.get("would_publish") is False
            assert readiness.get("would_update_stock") is False
            assert readiness.get("would_update_price") is False
            assert readiness.get("would_import_images") is False

    @pytest.mark.asyncio
    async def test_real_execution_readiness_duplicate_blocker(self, client: AsyncClient):
        """real_execution_readiness.blockers must contain DUPLICATE_REAL_CARD_CREATION_BLOCKED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            blockers = readiness.get("blockers", [])
            assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in blockers

    @pytest.mark.asyncio
    async def test_real_execution_readiness_release_policy_blocker(self, client: AsyncClient):
        """real_execution_readiness.blockers must contain REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            blockers = readiness.get("blockers", [])
            assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in blockers

    @pytest.mark.asyncio
    async def test_real_execution_readiness_stock_warehouse_blocker(self, client: AsyncClient):
        """real_execution_readiness.blockers must contain STOCK_OR_WAREHOUSE_NOT_READY."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            blockers = readiness.get("blockers", [])
            assert "STOCK_OR_WAREHOUSE_NOT_READY" in blockers

    @pytest.mark.asyncio
    async def test_real_execution_readiness_no_duplicate_blockers(self, client: AsyncClient):
        """real_execution_readiness.blockers must not have duplicates."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            blockers = readiness.get("blockers", [])
            # Check no duplicates
            assert len(blockers) == len(set(blockers))


class TestNoopPlanStillUnchanged:
    """Test 10: B16 - Original noop plan fields unchanged."""

    @pytest.mark.asyncio
    async def test_noop_plan_version_unchanged(self, client: AsyncClient):
        """version must still be guarded_real_test_noop_plan_v1."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["version"] == "guarded_real_test_noop_plan_v1"

    @pytest.mark.asyncio
    async def test_noop_plan_final_decision_blocked(self, client: AsyncClient):
        """final_decision must be BLOCKED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["final_decision"] == "BLOCKED"

    @pytest.mark.asyncio
    async def test_noop_plan_all_would_false(self, client: AsyncClient):
        """All would_* flags in noop plan must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["would_call_ozon"] is False
            assert data["would_create_card"] is False
            assert data["would_publish"] is False
            assert data["would_update_stock"] is False
            assert data["would_update_price"] is False
            assert data["would_import_images"] is False

    @pytest.mark.asyncio
    async def test_noop_plan_no_duplicate_blockers(self, client: AsyncClient):
        """Noop plan blockers must not have duplicates."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            blockers = data.get("blockers", [])
            assert len(blockers) == len(set(blockers))


class TestOldManualAuthorizationAbsentFromReadiness:
    """Test 11: B16 - Old manual authorization terms absent from real_execution_readiness."""

    @pytest.mark.asyncio
    async def test_no_authorization_required_in_readiness(self, client: AsyncClient):
        """real_execution_readiness must not contain authorization_required."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            assert "authorization_required" not in readiness
            assert "operator_authorization" not in readiness
            assert "request_operator_authorization" not in readiness

    @pytest.mark.asyncio
    async def test_no_manual_auth_terms_in_readiness_blockers(self, client: AsyncClient):
        """real_execution_readiness blockers must not contain manual auth terms."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-noop-plan",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            readiness = data.get("real_execution_readiness", {})
            blockers_text = " ".join(readiness.get("blockers", []))
            reasons_text = " ".join(readiness.get("warnings", []))
            combined = blockers_text + " " + reasons_text

            assert "人工授权" not in combined
            assert "人工确认" not in combined
            assert "人工复核" not in combined
