"""Tests for Product Real-State No-Op Contract.

B9 contract builder tests - pure in-memory, no external calls.
"""

import pytest

from app.services.product_real_state_noop import build_product_real_state_noop_contract


class TestProduct38ExistingRealIdentifiers:
    """Test 1: Product 38 existing real identifiers."""

    def test_product_38_already_exists(self):
        """Product 38 with ozon_product_id and sku should emit ALREADY_EXISTS."""
        product_snapshot = {
            "product_id": 38,
            "offer_id": "PLATFORM-38",
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        assert contract["version"] == "product_real_state_noop_contract_v1"
        assert contract["product_identity"]["product_id"] == 38
        assert contract["product_identity"]["offer_id"] == "PLATFORM-38"
        assert contract["product_identity"]["ozon_product_id"] == 5178756010
        assert contract["product_identity"]["sku"] == 4805980873
        assert contract["product_identity"]["has_real_ozon_product"] is True
        assert contract["product_identity"]["has_real_sku"] is True

        assert contract["real_state_status"] == "ALREADY_EXISTS"
        assert contract["real_card_creation_action"] == "NO_OP_ALREADY_EXISTS"
        assert contract["duplicate_card_creation_allowed"] is False
        assert contract["would_create_card"] is False
        assert contract["would_publish"] is False

        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in contract["blockers"]

    def test_product_38_no_duplicate_create(self):
        """Product 38 must not allow duplicate card creation."""
        product_snapshot = {
            "product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        assert contract["duplicate_card_creation_allowed"] is False
        assert contract["would_create_card"] is False
        assert contract["would_publish"] is False

    def test_product_38_safety_flags_all_false(self):
        """Product 38 safety flags must all be False."""
        product_snapshot = {
            "product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        safety = contract["safety"]
        assert safety["read_only"] is True
        assert safety["ozon_api_allowed"] is False
        assert safety["db_write_allowed"] is False
        assert safety["provider_calls_allowed"] is False
        assert safety["network_calls_allowed"] is False
        assert safety["would_create_card"] is False
        assert safety["would_publish"] is False
        assert safety["would_update_stock"] is False
        assert safety["would_update_price"] is False
        assert safety["would_update_warehouse"] is False
        assert safety["would_import_images"] is False


class TestExistingProductWithReleasePolicy:
    """Test 2: Existing product + release policy card ready but sellable false."""

    def test_existing_product_card_ready_sellable_false(self):
        """Existing product with card policy satisfied but sellable false."""
        product_snapshot = {
            "product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        }

        listing_release_policy = {
            "policy_status": "CARD_PUBLISH_READY",
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": False,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
            listing_release_policy_contract=listing_release_policy,
        )

        # Existing product - no duplicate create
        assert contract["real_state_status"] == "ALREADY_EXISTS"
        assert contract["real_card_creation_action"] == "NO_OP_ALREADY_EXISTS"
        assert contract["duplicate_card_creation_allowed"] is False
        assert contract["would_create_card"] is False

        # Sellable blocked
        assert contract["sellable_release_allowed"] is False
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in contract["blockers"]

    def test_existing_product_sellable_false_with_auth_gate(self):
        """Existing product with authorization gate also blocking."""
        product_snapshot = {
            "product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        }

        listing_release_policy = {
            "policy_status": "CARD_PUBLISH_READY",
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": False,
        }

        auth_gate = {
            "authorization_status": "BLOCKED",
            "publish_allowed": False,
            "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
            listing_release_policy_contract=listing_release_policy,
            authorization_gate_snapshot=auth_gate,
        )

        assert contract["sellable_release_allowed"] is False
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in contract["blockers"]


class TestNewProductNoRealIdentifiers:
    """Test 3: New product with no real identifiers and card policy ready."""

    def test_new_product_card_policy_ready(self):
        """New product ready for create check (but still no writes)."""
        product_snapshot = {
            "product_id": 39,
            "offer_id": "PLATFORM-39",
        }

        listing_release_policy = {
            "policy_status": "CARD_PUBLISH_READY",
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": False,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
            listing_release_policy_contract=listing_release_policy,
        )

        assert contract["real_state_status"] == "NOT_CREATED"
        assert contract["real_card_creation_action"] == "READY_FOR_CREATE_CHECK"

        # Still no write flags allowed in no-op contract
        assert contract["would_create_card"] is False
        assert contract["would_publish"] is False
        assert contract["safety"]["ozon_api_allowed"] is False

    def test_new_product_card_policy_not_ready(self):
        """New product blocked when card policy not satisfied."""
        product_snapshot = {
            "product_id": 39,
            "offer_id": "PLATFORM-39",
        }

        listing_release_policy = {
            "policy_status": "BLOCKED",
            "card_publish_policy_satisfied": False,
            "sellable_release_policy_satisfied": False,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
            listing_release_policy_contract=listing_release_policy,
        )

        assert contract["real_state_status"] == "NOT_CREATED"
        assert contract["real_card_creation_action"] == "BLOCKED_CARD_POLICY_NOT_SATISFIED"
        assert "CARD_PUBLISH_POLICY_NOT_SATISFIED" in contract["blockers"]

    def test_new_product_no_policy_contract(self):
        """New product without policy contract defaults to blocked."""
        product_snapshot = {
            "product_id": 39,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        assert contract["real_state_status"] == "NOT_CREATED"
        # No policy contract means card_publish_policy_satisfied defaults to False
        assert contract["real_card_creation_action"] == "BLOCKED_CARD_POLICY_NOT_SATISFIED"


class TestUnknownProductIdentity:
    """Test 4: Unknown/incomplete product identity."""

    def test_missing_product_id(self):
        """Missing product_id results in UNKNOWN state."""
        contract = build_product_real_state_noop_contract(
            product_snapshot=None,
        )

        assert contract["real_state_status"] == "UNKNOWN"
        assert contract["real_card_creation_action"] == "BLOCKED_UNKNOWN_STATE"
        assert "REAL_PRODUCT_STATE_UNKNOWN" in contract["blockers"]

    def test_empty_product_snapshot(self):
        """Empty product snapshot results in UNKNOWN state."""
        contract = build_product_real_state_noop_contract(
            product_snapshot={},
        )

        assert contract["real_state_status"] == "UNKNOWN"
        assert contract["real_card_creation_action"] == "BLOCKED_UNKNOWN_STATE"
        assert "REAL_PRODUCT_STATE_UNKNOWN" in contract["blockers"]

    def test_unknown_state_all_writes_blocked(self):
        """UNKNOWN state must block all writes."""
        contract = build_product_real_state_noop_contract(
            product_snapshot=None,
        )

        assert contract["duplicate_card_creation_allowed"] is False
        assert contract["would_create_card"] is False
        assert contract["would_publish"] is False
        assert contract["sellable_release_allowed"] is False


class TestFullSellableReadyPolicy:
    """Test 5: Full sellable-ready policy."""

    def test_sellable_release_allowed_when_policy_satisfied(self):
        """sellable_release_allowed true only if policy and gate both allow."""
        product_snapshot = {
            "product_id": 39,
        }

        listing_release_policy = {
            "policy_status": "SELLABLE_RELEASE_READY",
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": True,
        }

        auth_gate = {
            "authorization_status": "ALLOWED",
            "publish_allowed": True,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
            listing_release_policy_contract=listing_release_policy,
            authorization_gate_snapshot=auth_gate,
        )

        assert contract["sellable_release_allowed"] is True

        # Still no write flags allowed in this no-op contract
        assert contract["would_publish"] is False
        assert contract["would_create_card"] is False
        assert contract["safety"]["would_publish"] is False

    def test_sellable_blocked_when_auth_gate_denies(self):
        """sellable blocked when authorization gate denies."""
        product_snapshot = {
            "product_id": 39,
        }

        listing_release_policy = {
            "policy_status": "SELLABLE_RELEASE_READY",
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": True,
        }

        auth_gate = {
            "authorization_status": "BLOCKED",
            "publish_allowed": False,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
            listing_release_policy_contract=listing_release_policy,
            authorization_gate_snapshot=auth_gate,
        )

        assert contract["sellable_release_allowed"] is False

    def test_sellable_blocked_when_policy_not_satisfied(self):
        """sellable blocked when release policy not satisfied."""
        product_snapshot = {
            "product_id": 39,
        }

        listing_release_policy = {
            "policy_status": "CARD_PUBLISH_READY",
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": False,
        }

        auth_gate = {
            "authorization_status": "ALLOWED",
            "publish_allowed": True,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
            listing_release_policy_contract=listing_release_policy,
            authorization_gate_snapshot=auth_gate,
        )

        assert contract["sellable_release_allowed"] is False


class TestNoManualAuthorizationSemantics:
    """Test 6: No manual authorization semantics."""

    def test_no_real_publish_authorization_required(self):
        """Output must not contain REAL_PUBLISH_AUTHORIZATION_REQUIRED."""
        product_snapshot = {
            "product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        blockers_text = " ".join(contract["blockers"])
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in blockers_text
        assert "AUTHORIZATION_REQUIRED" not in blockers_text.upper()

    def test_no_operator_authorization_field(self):
        """Output must not contain operator_authorization field."""
        product_snapshot = {
            "product_id": 38,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        assert "operator_authorization" not in contract
        assert "authorization_required" not in contract
        assert "request_operator_authorization" not in contract

    def test_no_manual_authorization_in_warnings(self):
        """Warnings must not mention manual authorization."""
        product_snapshot = {
            "product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        warnings_text = " ".join(contract["warnings"])
        assert "人工授权" not in warnings_text
        assert "人工确认" not in warnings_text
        assert "manual authorization" not in warnings_text.lower()


class TestSafetyPureFunction:
    """Test 7: Safety - all flags false, pure function."""

    def test_all_write_flags_false(self):
        """All write/action flags must be False."""
        product_snapshot = {
            "product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        assert contract["duplicate_card_creation_allowed"] is False
        assert contract["would_create_card"] is False
        assert contract["would_publish"] is False
        assert contract["would_update_stock"] is False
        assert contract["would_update_price"] is False
        assert contract["would_update_warehouse"] is False
        assert contract["would_import_images"] is False

    def test_safety_section_all_false(self):
        """Safety section must have all protective flags False."""
        product_snapshot = {
            "product_id": 38,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        safety = contract["safety"]
        assert safety["read_only"] is True
        assert safety["ozon_api_allowed"] is False
        assert safety["db_write_allowed"] is False
        assert safety["provider_calls_allowed"] is False
        assert safety["network_calls_allowed"] is False

    def test_pure_function_no_external_calls(self):
        """Verify contract is deterministic with same inputs."""
        product_snapshot = {
            "product_id": 38,
            "ozon_product_id": 5178756010,
            "sku": 4805980873,
        }

        contract1 = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )
        contract2 = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
        )

        # Pure function should produce identical output
        assert contract1 == contract2

    def test_contract_version_present(self):
        """Contract must include version identifier."""
        contract = build_product_real_state_noop_contract(
            product_snapshot={"product_id": 38},
        )

        assert "version" in contract
        assert contract["version"] == "product_real_state_noop_contract_v1"

    def test_inputs_summary_present(self):
        """Contract must include inputs summary."""
        product_snapshot = {
            "product_id": 38,
        }
        listing_release_policy = {
            "policy_status": "CARD_PUBLISH_READY",
            "card_publish_policy_satisfied": True,
        }

        contract = build_product_real_state_noop_contract(
            product_snapshot=product_snapshot,
            listing_release_policy_contract=listing_release_policy,
        )

        assert "inputs" in contract
        assert "product_snapshot_summary" in contract["inputs"]
        assert "listing_release_policy_summary" in contract["inputs"]