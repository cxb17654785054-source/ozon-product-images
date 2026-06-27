"""Tests for Real Execution Readiness Contract.

B15 contract tests - pure in-memory, no external calls.
"""
import pytest

from app.services.real_execution_readiness import build_real_execution_readiness_contract


class TestProduct38FullRealTest:
    """Test 1: Product 38 current state + FULL_REAL_TEST."""

    def test_readiness_status_not_ready(self):
        """Product 38 FULL_REAL_TEST must return NOT_READY."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            preflight_snapshot={
                "product_id": 38,
                "score": 100,
                "quality_level": "HIGH",
            },
            listing_release_policy_contract={
                "policy_status": "CARD_PUBLISH_READY",
                "card_publish_policy_satisfied": True,
                "sellable_release_policy_satisfied": False,
            },
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
                "real_card_creation_action": "NO_OP_ALREADY_EXISTS",
                "duplicate_card_creation_allowed": False,
            },
            authorization_gate_snapshot={
                "authorization_status": "BLOCKED",
                "publish_allowed": False,
                "real_publish_blockers": [
                    "STOCK_OR_WAREHOUSE_NOT_READY",
                    "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED",
                ],
            },
            warehouse_stock_readiness_contract={
                "warehouse_ready": False,
                "stock_ready": False,
            },
        )

        assert contract["readiness_status"] == "NOT_READY"

    def test_execution_allowed_false(self):
        """execution_allowed must be False."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["execution_allowed"] is False

    def test_ozon_api_allowed_false(self):
        """ozon_api_allowed must be False."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["ozon_api_allowed"] is False

    def test_real_write_allowed_false(self):
        """real_write_allowed must be False."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["real_write_allowed"] is False

    def test_all_would_flags_false(self):
        """All would_* flags must be False."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["would_call_ozon"] is False
        assert contract["would_create_card"] is False
        assert contract["would_publish"] is False
        assert contract["would_update_stock"] is False
        assert contract["would_update_price"] is False
        assert contract["would_import_images"] is False

    def test_blockers_contain_duplicate_blocked(self):
        """Blockers must contain DUPLICATE_REAL_CARD_CREATION_BLOCKED."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in contract["blockers"]

    def test_blockers_contain_release_policy_not_satisfied(self):
        """Blockers must contain REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
        )

        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in contract["blockers"]

    def test_blockers_contain_stock_warehouse_not_ready(self):
        """Blockers must contain STOCK_OR_WAREHOUSE_NOT_READY."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            warehouse_stock_readiness_contract={
                "warehouse_ready": False,
                "stock_ready": False,
            },
        )

        assert "STOCK_OR_WAREHOUSE_NOT_READY" in contract["blockers"]

    def test_all_readiness_booleans_false(self):
        """All readiness booleans must be False for Product 38."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            warehouse_stock_readiness_contract={
                "warehouse_ready": False,
                "stock_ready": False,
            },
        )

        assert contract["create_card_ready"] is False
        assert contract["publish_card_ready"] is False
        assert contract["sellable_release_ready"] is False
        assert contract["stock_update_ready"] is False
        assert contract["price_update_ready"] is False
        assert contract["image_import_ready"] is False


class TestExistingProductCreateCard:
    """Test 2: Existing product + CREATE_CARD."""

    def test_not_ready_for_existing_product(self):
        """CREATE_CARD on existing product must not be ready."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["readiness_status"] == "NOT_READY"
        assert contract["create_card_ready"] is False

    def test_duplicate_creation_blocked(self):
        """Blockers must contain DUPLICATE_REAL_CARD_CREATION_BLOCKED."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in contract["blockers"]

    def test_execution_still_not_allowed(self):
        """execution_allowed must still be False."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["execution_allowed"] is False
        assert contract["ozon_api_allowed"] is False


class TestNewProductCardPolicyReady:
    """Test 3: New product + card policy ready."""

    def test_create_card_ready(self):
        """create_card_ready must be True for new product with policy satisfied."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            preflight_snapshot={
                "score": 100,
                "quality_level": "HIGH",
            },
            listing_release_policy_contract={
                "policy_status": "CARD_PUBLISH_READY",
                "card_publish_policy_satisfied": True,
                "sellable_release_policy_satisfied": False,
            },
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
        )

        assert contract["create_card_ready"] is True

    def test_readiness_status_ready_for_guarded_create_card(self):
        """readiness_status must be READY_FOR_GUARDED_CREATE_CARD."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            preflight_snapshot={
                "score": 100,
                "quality_level": "HIGH",
            },
            listing_release_policy_contract={
                "policy_status": "CARD_PUBLISH_READY",
                "card_publish_policy_satisfied": True,
                "sellable_release_policy_satisfied": False,
            },
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
        )

        assert contract["readiness_status"] == "READY_FOR_GUARDED_CREATE_CARD"

    def test_execution_still_not_allowed(self):
        """execution_allowed must still be False even when ready."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            preflight_snapshot={
                "score": 100,
                "quality_level": "HIGH",
            },
            listing_release_policy_contract={
                "card_publish_policy_satisfied": True,
            },
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
        )

        assert contract["execution_allowed"] is False
        assert contract["ozon_api_allowed"] is False

    def test_all_would_flags_false(self):
        """All would_* flags must still be False."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            preflight_snapshot={
                "score": 100,
                "quality_level": "HIGH",
            },
            listing_release_policy_contract={
                "card_publish_policy_satisfied": True,
            },
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
        )

        assert contract["would_call_ozon"] is False
        assert contract["would_create_card"] is False
        assert contract["would_publish"] is False


class TestSellableReadySnapshots:
    """Test 4: Sellable-ready snapshots."""

    def test_sellable_release_ready(self):
        """sellable_release_ready must be True."""
        contract = build_real_execution_readiness_contract(
            requested_action="MAKE_SELLABLE",
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": True,
            },
            authorization_gate_snapshot={
                "publish_allowed": True,
            },
            warehouse_stock_readiness_contract={
                "warehouse_ready": True,
                "stock_ready": True,
            },
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["sellable_release_ready"] is True

    def test_readiness_status_ready_for_guarded_sellable_release(self):
        """readiness_status must be READY_FOR_GUARDED_SELLABLE_RELEASE."""
        contract = build_real_execution_readiness_contract(
            requested_action="MAKE_SELLABLE",
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": True,
            },
            authorization_gate_snapshot={
                "publish_allowed": True,
            },
            warehouse_stock_readiness_contract={
                "warehouse_ready": True,
                "stock_ready": True,
            },
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["readiness_status"] == "READY_FOR_GUARDED_SELLABLE_RELEASE"

    def test_execution_still_not_allowed(self):
        """execution_allowed must still be False even when sellable ready."""
        contract = build_real_execution_readiness_contract(
            requested_action="MAKE_SELLABLE",
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": True,
            },
            authorization_gate_snapshot={
                "publish_allowed": True,
            },
            warehouse_stock_readiness_contract={
                "warehouse_ready": True,
                "stock_ready": True,
            },
        )

        assert contract["execution_allowed"] is False
        assert contract["ozon_api_allowed"] is False

    def test_all_would_flags_false(self):
        """All would_* flags must still be False."""
        contract = build_real_execution_readiness_contract(
            requested_action="MAKE_SELLABLE",
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": True,
            },
            authorization_gate_snapshot={
                "publish_allowed": True,
            },
            warehouse_stock_readiness_contract={
                "warehouse_ready": True,
                "stock_ready": True,
            },
        )

        assert contract["would_call_ozon"] is False
        assert contract["would_publish"] is False
        assert contract["would_update_stock"] is False


class TestGuardedNoopPlanBlocked:
    """Test 5: Guarded no-op plan blocked."""

    def test_readiness_not_ready(self):
        """readiness_status must be NOT_READY when no-op plan is BLOCKED."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            guarded_noop_plan={
                "final_decision": "BLOCKED",
                "blockers": [
                    "DUPLICATE_REAL_CARD_CREATION_BLOCKED",
                    "STOCK_OR_WAREHOUSE_NOT_READY",
                ],
            },
        )

        assert contract["readiness_status"] == "NOT_READY"

    def test_blockers_propagated(self):
        """No-op plan blockers must be propagated."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            guarded_noop_plan={
                "final_decision": "BLOCKED",
                "blockers": [
                    "DUPLICATE_REAL_CARD_CREATION_BLOCKED",
                    "STOCK_OR_WAREHOUSE_NOT_READY",
                ],
            },
        )

        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in contract["blockers"]
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in contract["blockers"]

    def test_blockers_no_duplicates(self):
        """Propagated blockers must be unique."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            guarded_noop_plan={
                "final_decision": "BLOCKED",
                "blockers": [
                    "DUPLICATE_REAL_CARD_CREATION_BLOCKED",
                    "STOCK_OR_WAREHOUSE_NOT_READY",
                    "STOCK_OR_WAREHOUSE_NOT_READY",  # Duplicate
                ],
            },
            warehouse_stock_readiness_contract={
                "warehouse_ready": False,
                "stock_ready": False,
            },
        )

        # Each blocker should appear only once
        assert contract["blockers"].count("STOCK_OR_WAREHOUSE_NOT_READY") == 1

    def test_no_op_decision_propagates_blockers(self):
        """NO_OP decision must also propagate blockers."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            guarded_noop_plan={
                "final_decision": "NO_OP",
                "blockers": ["DUPLICATE_REAL_CARD_CREATION_BLOCKED"],
            },
        )

        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in contract["blockers"]


class TestMissingSnapshots:
    """Test 6: Missing snapshots."""

    def test_missing_snapshots_return_not_ready(self):
        """Missing all snapshots must return NOT_READY."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
        )

        assert contract["readiness_status"] == "NOT_READY"
        assert contract["execution_allowed"] is False

    def test_missing_snapshots_no_exception(self):
        """Missing snapshots must not raise exception."""
        # Should not raise
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
        )

        assert isinstance(contract, dict)
        assert contract["version"] == "real_execution_readiness_contract_v1"

    def test_missing_inputs_marked_unavailable(self):
        """Missing inputs must be marked as unavailable."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
        )

        assert contract["inputs"]["preflight"]["available"] is False
        assert contract["inputs"]["listing_release_policy"]["available"] is False
        assert contract["inputs"]["product_real_state_noop"]["available"] is False
        assert contract["inputs"]["guarded_noop_plan"]["available"] is False
        assert contract["inputs"]["authorization_gate"]["available"] is False
        assert contract["inputs"]["warehouse_stock_readiness"]["available"] is False


class TestNoManualAuthorizationSemantics:
    """Test 7: No manual authorization semantics in output."""

    def test_no_authorization_required_field(self):
        """Output must not contain authorization_required field."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
        )

        assert "authorization_required" not in contract
        assert "operator_authorization" not in contract
        assert "request_operator_authorization" not in contract

    def test_no_manual_auth_terms_in_blockers(self):
        """Blockers/warnings must not contain manual auth terms."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        blockers_text = " ".join(contract.get("blockers", []))
        warnings_text = " ".join(contract.get("warnings", []))
        combined = blockers_text + " " + warnings_text

        assert "人工授权" not in combined
        assert "人工确认" not in combined
        assert "人工复核" not in combined

    def test_no_real_publish_authorization_required(self):
        """Output must not contain REAL_PUBLISH_AUTHORIZATION_REQUIRED."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        blockers_text = " ".join(contract.get("blockers", []))
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in blockers_text


class TestSafetyFlags:
    """Test 8: Safety - all write/network/provider/Ozon flags false."""

    def test_all_safety_flags_false(self):
        """All safety flags must be False."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["execution_allowed"] is False
        assert contract["ozon_api_allowed"] is False
        assert contract["real_write_allowed"] is False
        assert contract["would_call_ozon"] is False
        assert contract["would_create_card"] is False
        assert contract["would_publish"] is False
        assert contract["would_update_stock"] is False
        assert contract["would_update_price"] is False
        assert contract["would_import_images"] is False

    def test_safety_structure_read_only(self):
        """Safety structure must confirm read_only True."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
        )

        assert contract["safety"]["read_only"] is True
        assert contract["safety"]["db_write_allowed"] is False
        assert contract["safety"]["network_calls_allowed"] is False
        assert contract["safety"]["provider_calls_allowed"] is False
        assert contract["safety"]["secret_read_allowed"] is False
        assert contract["safety"]["browser_profile_read_allowed"] is False

    def test_safety_flags_never_enabled_even_when_ready(self):
        """Safety flags must never be enabled even when readiness status is ready."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            preflight_snapshot={
                "score": 100,
                "quality_level": "HIGH",
            },
            listing_release_policy_contract={
                "card_publish_policy_satisfied": True,
            },
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
        )

        # Even though ready for guarded create card
        assert contract["readiness_status"] == "READY_FOR_GUARDED_CREATE_CARD"

        # Safety flags still False
        assert contract["execution_allowed"] is False
        assert contract["ozon_api_allowed"] is False
        assert contract["safety"]["read_only"] is True


class TestSupportedActions:
    """Test all supported requested actions."""

    def test_create_card_action(self):
        """Can request CREATE_CARD action."""
        contract = build_real_execution_readiness_contract(
            requested_action="CREATE_CARD",
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
        )

        assert contract["requested_action"] == "CREATE_CARD"

    def test_publish_card_action(self):
        """Can request PUBLISH_CARD action."""
        contract = build_real_execution_readiness_contract(
            requested_action="PUBLISH_CARD",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
        )

        assert contract["requested_action"] == "PUBLISH_CARD"

    def test_make_sellable_action(self):
        """Can request MAKE_SELLABLE action."""
        contract = build_real_execution_readiness_contract(
            requested_action="MAKE_SELLABLE",
        )

        assert contract["requested_action"] == "MAKE_SELLABLE"

    def test_update_stock_action(self):
        """Can request UPDATE_STOCK action."""
        contract = build_real_execution_readiness_contract(
            requested_action="UPDATE_STOCK",
        )

        assert contract["requested_action"] == "UPDATE_STOCK"

    def test_update_price_action(self):
        """Can request UPDATE_PRICE action."""
        contract = build_real_execution_readiness_contract(
            requested_action="UPDATE_PRICE",
        )

        assert contract["requested_action"] == "UPDATE_PRICE"

    def test_import_images_action(self):
        """Can request IMPORT_IMAGES action."""
        contract = build_real_execution_readiness_contract(
            requested_action="IMPORT_IMAGES",
        )

        assert contract["requested_action"] == "IMPORT_IMAGES"

    def test_full_real_test_action(self):
        """Can request FULL_REAL_TEST action."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
        )

        assert contract["requested_action"] == "FULL_REAL_TEST"


class TestContractVersion:
    """Test contract version."""

    def test_version_field(self):
        """Contract must have version field."""
        contract = build_real_execution_readiness_contract()

        assert contract["version"] == "real_execution_readiness_contract_v1"


class TestDeduplication:
    """Test blocker deduplication."""

    def test_blockers_deduplicated(self):
        """Blockers must be deduplicated."""
        contract = build_real_execution_readiness_contract(
            requested_action="FULL_REAL_TEST",
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
                "real_publish_blockers": [
                    "STOCK_OR_WAREHOUSE_NOT_READY",
                    "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED",
                ],
            },
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            warehouse_stock_readiness_contract={
                "warehouse_ready": False,
                "stock_ready": False,
            },
        )

        # Check no duplicates
        blockers = contract["blockers"]
        for blocker in blockers:
            assert blockers.count(blocker) == 1
