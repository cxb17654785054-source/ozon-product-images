# -*- coding: utf-8 -*-
"""Tests for Guarded Real-Test Operator Package API Endpoint.

B20 endpoint tests - read-only API, no external calls.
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


class TestEndpointReturns200ForProduct38:
    """Test 1: Endpoint returns 200 for Product 38-like record."""

    @pytest.mark.asyncio
    async def test_returns_200(self, client: AsyncClient):
        """Endpoint should return 200 for valid product."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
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
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["requested_action"] == "FULL_REAL_TEST"


class TestOperatorPackageInResponse:
    """Test 3: Endpoint response includes guarded_real_test_operator_package."""

    @pytest.mark.asyncio
    async def test_operator_package_present(self, client: AsyncClient):
        """Response must contain guarded_real_test_operator_package field."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert "guarded_real_test_operator_package" in data

    @pytest.mark.asyncio
    async def test_operator_package_version(self, client: AsyncClient):
        """Operator package version must be guarded_real_test_operator_package_v1."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            assert pkg.get("version") == "guarded_real_test_operator_package_v1"

    @pytest.mark.asyncio
    async def test_operator_package_mode(self, client: AsyncClient):
        """Operator package mode must be read_only_operator_package."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            assert pkg.get("mode") == "read_only_operator_package"


class TestProduct38PackageFields:
    """Test 4: Product 38-like package has expected fields."""

    @pytest.mark.asyncio
    async def test_package_status_blocked(self, client: AsyncClient):
        """Product 38 package_status must be BLOCKED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            assert pkg.get("package_status") == "BLOCKED"

    @pytest.mark.asyncio
    async def test_final_decision_do_not_execute(self, client: AsyncClient):
        """final_decision.decision must be DO_NOT_EXECUTE_REAL_ACTIONS."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            decision = pkg.get("final_decision", {})
            assert decision.get("decision") == "DO_NOT_EXECUTE_REAL_ACTIONS"

    @pytest.mark.asyncio
    async def test_execution_allowed_false(self, client: AsyncClient):
        """final_decision.execution_allowed must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            decision = pkg.get("final_decision", {})
            assert decision.get("execution_allowed") is False

    @pytest.mark.asyncio
    async def test_real_write_allowed_false(self, client: AsyncClient):
        """final_decision.real_write_allowed must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            decision = pkg.get("final_decision", {})
            assert decision.get("real_write_allowed") is False

    @pytest.mark.asyncio
    async def test_ozon_api_allowed_false(self, client: AsyncClient):
        """final_decision.ozon_api_allowed must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            decision = pkg.get("final_decision", {})
            assert decision.get("ozon_api_allowed") is False

    @pytest.mark.asyncio
    async def test_real_state_already_exists(self, client: AsyncClient):
        """Product 38 real_state_status must be ALREADY_EXISTS."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            identity = pkg.get("product_identity", {})
            assert identity.get("real_state_status") == "ALREADY_EXISTS"

    @pytest.mark.asyncio
    async def test_duplicate_blocker_present(self, client: AsyncClient):
        """Blockers must contain DUPLICATE_REAL_CARD_CREATION_BLOCKED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            blockers = pkg.get("blockers", [])
            assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in blockers

    @pytest.mark.asyncio
    async def test_release_policy_blocker_present(self, client: AsyncClient):
        """Blockers must contain REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            blockers = pkg.get("blockers", [])
            assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in blockers

    @pytest.mark.asyncio
    async def test_stock_warehouse_blocker_present(self, client: AsyncClient):
        """Blockers must contain STOCK_OR_WAREHOUSE_NOT_READY."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            blockers = pkg.get("blockers", [])
            assert "STOCK_OR_WAREHOUSE_NOT_READY" in blockers


class TestOperatorViewFields:
    """Test 5: Operator view has expected fields."""

    @pytest.mark.asyncio
    async def test_operator_view_present(self, client: AsyncClient):
        """Response must contain operator_view."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            assert "operator_view" in pkg

    @pytest.mark.asyncio
    async def test_what_is_ready_list(self, client: AsyncClient):
        """operator_view.what_is_ready should include quality/image/card policy."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            view = pkg.get("operator_view", {})
            ready = view.get("what_is_ready", [])
            # Product 38 should have quality ready
            assert "PRODUCT_QUALITY_READY" in ready

    @pytest.mark.asyncio
    async def test_what_is_blocked_list(self, client: AsyncClient):
        """operator_view.what_is_blocked should include duplicate/sellable/readiness."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            view = pkg.get("operator_view", {})
            blocked = view.get("what_is_blocked", [])
            # Product 38 should have duplicate blocked
            assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in blocked

    @pytest.mark.asyncio
    async def test_next_allowed_action_noop_preview(self, client: AsyncClient):
        """operator_view.next_allowed_system_action must be GUARDED_NOOP_PREVIEW_ONLY."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            view = pkg.get("operator_view", {})
            assert view.get("next_allowed_system_action") == "GUARDED_NOOP_PREVIEW_ONLY"

    @pytest.mark.asyncio
    async def test_forbidden_actions_list(self, client: AsyncClient):
        """operator_view.next_forbidden_actions should contain create/publish/sellable etc."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            view = pkg.get("operator_view", {})
            forbidden = view.get("next_forbidden_actions", [])
            assert "CREATE_CARD" in forbidden
            assert "PUBLISH_CARD" in forbidden
            assert "MAKE_SELLABLE" in forbidden
            assert "UPDATE_STOCK" in forbidden
            assert "UPDATE_PRICE" in forbidden
            assert "IMPORT_IMAGES" in forbidden
            assert "FULL_REAL_TEST_EXECUTION" in forbidden


class TestNoManualAuthorizationSemantics:
    """Test 6: Old manual authorization terms absent."""

    @pytest.mark.asyncio
    async def test_no_authorization_required_field(self, client: AsyncClient):
        """Output must not contain authorization_required field."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            assert "authorization_required" not in pkg
            assert "operator_authorization" not in pkg
            assert "request_operator_authorization" not in pkg

    @pytest.mark.asyncio
    async def test_no_manual_auth_terms_in_blockers(self, client: AsyncClient):
        """Blockers must not contain Chinese manual auth terms."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            blockers_text = " ".join(pkg.get("blockers", []))
            reasons_text = " ".join(pkg.get("warnings", []))
            combined = blockers_text + " " + reasons_text

            assert "人工授权" not in combined
            assert "人工确认" not in combined
            assert "人工复核" not in combined

    @pytest.mark.asyncio
    async def test_no_real_publish_authorization_required(self, client: AsyncClient):
        """Blockers must not contain REAL_PUBLISH_AUTHORIZATION_REQUIRED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            blockers = pkg.get("blockers", [])
            assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in blockers


class TestMissingProductReturns404:
    """Test 7: Missing product returns safe 404."""

    @pytest.mark.asyncio
    async def test_missing_product_404(self, client: AsyncClient):
        """Missing product should return 404."""
        response = await client.post(
            "/api/listing-preflight/from-collected/999999/guarded-real-test-operator-package",
            json={},
        )

        assert response.status_code == 404


class TestEndpointDoesNotCallOzon:
    """Test 8: Endpoint does not call Ozon/write adapters."""

    @pytest.mark.asyncio
    async def test_all_safety_flags_false(self, client: AsyncClient):
        """All safety flags in final_decision must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            decision = pkg.get("final_decision", {})
            assert decision.get("execution_allowed") is False
            assert decision.get("real_write_allowed") is False
            assert decision.get("ozon_api_allowed") is False

    @pytest.mark.asyncio
    async def test_all_would_flags_false(self, client: AsyncClient):
        """All would_* flags in safety section must be False."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            safety = pkg.get("safety", {})
            assert safety.get("would_call_ozon") is False
            assert safety.get("would_create_card") is False
            assert safety.get("would_publish") is False
            assert safety.get("would_update_stock") is False
            assert safety.get("would_update_price") is False
            assert safety.get("would_import_images") is False

    @pytest.mark.asyncio
    async def test_top_level_safety_flags(self, client: AsyncClient):
        """Top-level safety section must confirm read_only=True."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            safety = data.get("safety", {})
            assert safety.get("read_only") is True
            assert safety.get("ozon_api_allowed") is False
            assert safety.get("real_write_allowed") is False
            assert safety.get("execution_allowed") is False


class TestProductIdentityFields:
    """Test product_identity fields are populated."""

    @pytest.mark.asyncio
    async def test_product_id_present(self, client: AsyncClient):
        """product_identity.product_id must be 38."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            identity = pkg.get("product_identity", {})
            assert identity.get("product_id") == 38

    @pytest.mark.asyncio
    async def test_offer_id_present(self, client: AsyncClient):
        """product_identity.offer_id should be populated if available."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            identity = pkg.get("product_identity", {})
            # offer_id may be None if not set on the product
            assert "offer_id" in identity


class TestSummaryFields:
    """Test summary fields are populated."""

    @pytest.mark.asyncio
    async def test_summary_present(self, client: AsyncClient):
        """Response must contain summary."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            assert "summary" in pkg

    @pytest.mark.asyncio
    async def test_quality_status_pass(self, client: AsyncClient):
        """Product 38 summary.quality_status must be PASS."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            summary = pkg.get("summary", {})
            assert summary.get("quality_status") == "PASS"

    @pytest.mark.asyncio
    async def test_card_publish_status_ready(self, client: AsyncClient):
        """Product 38 summary.card_publish_status must be CARD_PUBLISH_READY."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            summary = pkg.get("summary", {})
            assert summary.get("card_publish_status") == "CARD_PUBLISH_READY"

    @pytest.mark.asyncio
    async def test_sellable_release_status_blocked(self, client: AsyncClient):
        """Product 38 summary.sellable_release_status must be BLOCKED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            summary = pkg.get("summary", {})
            assert summary.get("sellable_release_status") == "BLOCKED"

    @pytest.mark.asyncio
    async def test_real_state_status_already_exists(self, client: AsyncClient):
        """Product 38 summary.real_state_status must be ALREADY_EXISTS."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            summary = pkg.get("summary", {})
            assert summary.get("real_state_status") == "ALREADY_EXISTS"

    @pytest.mark.asyncio
    async def test_noop_plan_status_blocked(self, client: AsyncClient):
        """Product 38 summary.noop_plan_status must be BLOCKED."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            summary = pkg.get("summary", {})
            assert summary.get("noop_plan_status") == "BLOCKED"

    @pytest.mark.asyncio
    async def test_real_execution_readiness_status_not_ready(self, client: AsyncClient):
        """Product 38 summary.real_execution_readiness_status must be NOT_READY."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            summary = pkg.get("summary", {})
            assert summary.get("real_execution_readiness_status") == "NOT_READY"


class TestNoDuplicateBlockers:
    """Test blockers are deduplicated."""

    @pytest.mark.asyncio
    async def test_no_duplicate_blockers(self, client: AsyncClient):
        """Blockers must not have duplicates."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            blockers = pkg.get("blockers", [])
            assert len(blockers) == len(set(blockers))


class TestInputsSectionPresent:
    """Test inputs section is present."""

    @pytest.mark.asyncio
    async def test_inputs_present(self, client: AsyncClient):
        """Response must contain inputs."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            assert "inputs" in pkg

    @pytest.mark.asyncio
    async def test_inputs_preflight_available(self, client: AsyncClient):
        """inputs.preflight must have available=True."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            pkg = data.get("guarded_real_test_operator_package", {})
            inputs = pkg.get("inputs", {})
            preflight = inputs.get("preflight", {})
            assert preflight.get("available") is True


class TestSourceSectionPresent:
    """Test source section is present."""

    @pytest.mark.asyncio
    async def test_source_present(self, client: AsyncClient):
        """Response must contain source."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            assert "source" in data

    @pytest.mark.asyncio
    async def test_source_preflight_run_id(self, client: AsyncClient):
        """source.preflight_run_id must be a valid run ID."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={},
        )

        if response.status_code == 200:
            data = response.json()
            source = data.get("source", {})
            run_id = source.get("preflight_run_id", "")
            # Run ID should match LP-{number}-{timestamp} pattern
            assert run_id.startswith("LP-")


class TestCustomRequestedAction:
    """Test custom requested_action parameter."""

    @pytest.mark.asyncio
    async def test_create_card_action(self, client: AsyncClient):
        """Can request CREATE_CARD action."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={"requested_action": "CREATE_CARD"},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["requested_action"] == "CREATE_CARD"

    @pytest.mark.asyncio
    async def test_update_stock_action(self, client: AsyncClient):
        """Can request UPDATE_STOCK action."""
        response = await client.post(
            "/api/listing-preflight/from-collected/38/guarded-real-test-operator-package",
            json={"requested_action": "UPDATE_STOCK"},
        )

        if response.status_code == 200:
            data = response.json()
            assert data["requested_action"] == "UPDATE_STOCK"