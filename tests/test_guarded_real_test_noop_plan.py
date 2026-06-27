"""Tests for Guarded Real-Test No-Op Execution Plan.

B11 plan builder tests - pure in-memory, no external calls.
"""

import pytest

from app.services.guarded_real_test_noop_plan import build_guarded_real_test_noop_plan


class TestProduct38FullRealTest:
    """Test 1: Product 38 current state + FULL_REAL_TEST."""

    def test_final_decision_no_op_or_blocked(self):
        """Product 38 FULL_REAL_TEST should return NO_OP or BLOCKED."""
        plan = build_guarded_real_test_noop_plan(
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
                "blockers": ["DUPLICATE_REAL_CARD_CREATION_BLOCKED"],
            },
            authorization_gate_snapshot={
                "authorization_status": "BLOCKED",
                "publish_allowed": False,
                "real_publish_blockers": [
                    "STOCK_OR_WAREHOUSE_NOT_READY",
                    "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED",
                ],
            },
            requested_action="FULL_REAL_TEST",
        )

        # Should be NO_OP or BLOCKED, not ready for execution
        assert plan["final_decision"] in ("NO_OP", "BLOCKED")

    def test_execution_allowed_false(self):
        """execution_allowed must be False."""
        plan = build_guarded_real_test_noop_plan(
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
            },
            requested_action="FULL_REAL_TEST",
        )

        assert plan["execution_allowed"] is False

    def test_ozon_api_allowed_false(self):
        """ozon_api_allowed must be False."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
            },
            requested_action="FULL_REAL_TEST",
        )

        assert plan["ozon_api_allowed"] is False

    def test_would_call_ozon_false(self):
        """would_call_ozon must be False."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="FULL_REAL_TEST",
        )

        assert plan["would_call_ozon"] is False

    def test_would_create_card_false(self):
        """would_create_card must be False for existing product."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="FULL_REAL_TEST",
        )

        assert plan["would_create_card"] is False

    def test_would_publish_false(self):
        """would_publish must be False."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="FULL_REAL_TEST",
        )

        assert plan["would_publish"] is False

    def test_blockers_contain_duplicate_blocked(self):
        """Blockers must contain DUPLICATE_REAL_CARD_CREATION_BLOCKED."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
                "blockers": ["DUPLICATE_REAL_CARD_CREATION_BLOCKED"],
            },
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
                "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
            },
            requested_action="FULL_REAL_TEST",
        )

        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in plan["blockers"]

    def test_blockers_contain_release_policy_not_satisfied(self):
        """Blockers must contain REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED."""
        plan = build_guarded_real_test_noop_plan(
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
            },
            requested_action="FULL_REAL_TEST",
        )

        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in plan["blockers"]

    def test_blockers_contain_stock_warehouse_not_ready(self):
        """Blockers must contain STOCK_OR_WAREHOUSE_NOT_READY."""
        plan = build_guarded_real_test_noop_plan(
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
                "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
            },
            requested_action="FULL_REAL_TEST",
        )

        assert "STOCK_OR_WAREHOUSE_NOT_READY" in plan["blockers"]

    def test_blockers_are_unique(self):
        """Blockers must be unique (no duplicates)."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
                "blockers": ["DUPLICATE_REAL_CARD_CREATION_BLOCKED"],
            },
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
                "real_publish_blockers": [
                    "STOCK_OR_WAREHOUSE_NOT_READY",
                    "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED",
                ],
            },
            requested_action="FULL_REAL_TEST",
        )

        # Check that each blocker appears only once
        blockers = plan["blockers"]
        assert blockers.count("DUPLICATE_REAL_CARD_CREATION_BLOCKED") == 1
        assert blockers.count("REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED") == 1
        assert blockers.count("STOCK_OR_WAREHOUSE_NOT_READY") == 1

    def test_reasons_are_unique(self):
        """Reasons must be unique (no duplicates)."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
                "blockers": ["DUPLICATE_REAL_CARD_CREATION_BLOCKED"],
            },
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
                "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
            },
            requested_action="FULL_REAL_TEST",
        )

        # Check that each reason appears only once
        reasons = plan["reasons"]
        for reason in reasons:
            assert reasons.count(reason) == 1


class TestExistingProductCreateCard:
    """Test 2: Existing product + CREATE_CARD."""

    def test_final_decision_no_op(self):
        """CREATE_CARD on existing product should return NO_OP."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="CREATE_CARD",
        )

        assert plan["final_decision"] == "NO_OP"

    def test_duplicate_creation_blocked(self):
        """Blockers should contain DUPLICATE_REAL_CARD_CREATION_BLOCKED."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="CREATE_CARD",
        )

        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in plan["blockers"]

    def test_no_ozon_call(self):
        """would_call_ozon must be False."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="CREATE_CARD",
        )

        assert plan["would_call_ozon"] is False


class TestExistingProductUpdateStock:
    """Test 3: Existing product + UPDATE_STOCK."""

    def test_blocked_or_no_op(self):
        """UPDATE_STOCK should be blocked or no-op when sellable release not satisfied."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
                "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
            },
            requested_action="UPDATE_STOCK",
        )

        assert plan["final_decision"] in ("NO_OP", "BLOCKED")

    def test_no_stock_call(self):
        """would_update_stock must be False."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            requested_action="UPDATE_STOCK",
        )

        assert plan["would_update_stock"] is False

    def test_release_policy_blocker(self):
        """Should include REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED blocker."""
        plan = build_guarded_real_test_noop_plan(
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            requested_action="UPDATE_STOCK",
        )

        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in plan["blockers"]

    def test_stock_warehouse_blocker(self):
        """Should include STOCK_OR_WAREHOUSE_NOT_READY blocker when present."""
        plan = build_guarded_real_test_noop_plan(
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            authorization_gate_snapshot={
                "publish_allowed": False,
                "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
            },
            requested_action="UPDATE_STOCK",
        )

        assert "STOCK_OR_WAREHOUSE_NOT_READY" in plan["blockers"]


class TestNewProductCardPolicyReady:
    """Test 4: New product + card policy ready."""

    def test_final_decision_ready_for_future(self):
        """NOT_CREATED + card policy ready should return READY_FOR_FUTURE_GUARDED_EXECUTION."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
            listing_release_policy_contract={
                "card_publish_policy_satisfied": True,
                "sellable_release_policy_satisfied": False,
            },
            requested_action="CREATE_CARD",
        )

        assert plan["final_decision"] == "READY_FOR_FUTURE_GUARDED_EXECUTION"

    def test_execution_allowed_false(self):
        """execution_allowed must still be False for READY_FOR_FUTURE_GUARDED_EXECUTION."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
            listing_release_policy_contract={
                "card_publish_policy_satisfied": True,
            },
            requested_action="CREATE_CARD",
        )

        assert plan["execution_allowed"] is False

    def test_ozon_api_allowed_false(self):
        """ozon_api_allowed must still be False."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
            listing_release_policy_contract={
                "card_publish_policy_satisfied": True,
            },
            requested_action="CREATE_CARD",
        )

        assert plan["ozon_api_allowed"] is False

    def test_would_create_card_false(self):
        """would_create_card must be False - B11 never authorizes writes."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "NOT_CREATED",
            },
            listing_release_policy_contract={
                "card_publish_policy_satisfied": True,
            },
            requested_action="CREATE_CARD",
        )

        assert plan["would_create_card"] is False


class TestUnknownState:
    """Test 5: Unknown state."""

    def test_final_decision_blocked(self):
        """UNKNOWN state should return BLOCKED."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "UNKNOWN",
            },
            requested_action="CREATE_CARD",
        )

        assert plan["final_decision"] == "BLOCKED"

    def test_blocker_contains_unknown_state(self):
        """Blockers must contain REAL_PRODUCT_STATE_UNKNOWN."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "UNKNOWN",
            },
            requested_action="CREATE_CARD",
        )

        assert "REAL_PRODUCT_STATE_UNKNOWN" in plan["blockers"]


class TestAuthorizationGateBlocked:
    """Test 6: Authorization gate blocked."""

    def test_no_execution(self):
        """Authorization gate blocked should result in no execution."""
        plan = build_guarded_real_test_noop_plan(
            authorization_gate_snapshot={
                "publish_allowed": False,
                "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
            },
            requested_action="FULL_REAL_TEST",
        )

        assert plan["execution_allowed"] is False
        assert plan["ozon_api_allowed"] is False

    def test_blockers_propagated(self):
        """Authorization gate blockers should be propagated."""
        plan = build_guarded_real_test_noop_plan(
            authorization_gate_snapshot={
                "publish_allowed": False,
                "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY", "OTHER_BLOCKER"],
            },
            requested_action="FULL_REAL_TEST",
        )

        assert "STOCK_OR_WAREHOUSE_NOT_READY" in plan["blockers"]
        assert "OTHER_BLOCKER" in plan["blockers"]


class TestNoManualAuthorizationSemantics:
    """Test 7: No manual authorization semantics in output."""

    def test_no_authorization_required_field(self):
        """Output must not contain authorization_required field."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="CREATE_CARD",
        )

        assert "authorization_required" not in plan
        assert "operator_authorization" not in plan
        assert "request_operator_authorization" not in plan

    def test_no_manual_auth_terms_in_blockers(self):
        """Blockers must not contain manual auth terms."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="CREATE_CARD",
        )

        blockers_text = " ".join(plan.get("blockers", []))
        reasons_text = " ".join(plan.get("reasons", []))
        combined = blockers_text + " " + reasons_text

        assert "人工授权" not in combined
        assert "人工确认" not in combined
        assert "人工复核" not in combined


class TestSafetyFlags:
    """Test 8: Safety - all write/network/provider/Ozon flags false."""

    def test_all_safety_flags_false(self):
        """All safety flags must be False."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="FULL_REAL_TEST",
        )

        assert plan["execution_allowed"] is False
        assert plan["ozon_api_allowed"] is False
        assert plan["would_call_ozon"] is False
        assert plan["would_create_card"] is False
        assert plan["would_publish"] is False
        assert plan["would_make_sellable"] is False
        assert plan["would_update_stock"] is False
        assert plan["would_update_price"] is False
        assert plan["would_import_images"] is False

    def test_safety_structure_read_only(self):
        """Safety structure must confirm read_only True."""
        plan = build_guarded_real_test_noop_plan(requested_action="FULL_REAL_TEST")

        assert plan["safety"]["read_only"] is True
        assert plan["safety"]["db_write_allowed"] is False
        assert plan["safety"]["provider_calls_allowed"] is False
        assert plan["safety"]["network_calls_allowed"] is False
        assert plan["safety"]["secret_read_allowed"] is False
        assert plan["safety"]["browser_profile_read_allowed"] is False


class TestSupportedActions:
    """Test all supported requested actions."""

    def test_create_card_action(self):
        """CREATE_CARD action should be supported."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="CREATE_CARD",
        )

        assert plan["requested_action"] == "CREATE_CARD"
        assert plan["version"] == "guarded_real_test_noop_plan_v1"

    def test_publish_card_action(self):
        """PUBLISH_CARD action should be supported."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="PUBLISH_CARD",
        )

        assert plan["requested_action"] == "PUBLISH_CARD"

    def test_make_sellable_action(self):
        """MAKE_SELLABLE action should be supported."""
        plan = build_guarded_real_test_noop_plan(
            listing_release_policy_contract={
                "sellable_release_policy_satisfied": False,
            },
            requested_action="MAKE_SELLABLE",
        )

        assert plan["requested_action"] == "MAKE_SELLABLE"

    def test_update_stock_action(self):
        """UPDATE_STOCK action should be supported."""
        plan = build_guarded_real_test_noop_plan(requested_action="UPDATE_STOCK")

        assert plan["requested_action"] == "UPDATE_STOCK"

    def test_update_price_action(self):
        """UPDATE_PRICE action should be supported."""
        plan = build_guarded_real_test_noop_plan(requested_action="UPDATE_PRICE")

        assert plan["requested_action"] == "UPDATE_PRICE"

    def test_import_images_action(self):
        """IMPORT_IMAGES action should be supported."""
        plan = build_guarded_real_test_noop_plan(requested_action="IMPORT_IMAGES")

        assert plan["requested_action"] == "IMPORT_IMAGES"

    def test_full_real_test_action(self):
        """FULL_REAL_TEST action should be supported."""
        plan = build_guarded_real_test_noop_plan(requested_action="FULL_REAL_TEST")

        assert plan["requested_action"] == "FULL_REAL_TEST"


class TestInputsSummary:
    """Test inputs summary is populated correctly."""

    def test_preflight_summary(self):
        """Preflight summary should be populated."""
        plan = build_guarded_real_test_noop_plan(
            preflight_snapshot={
                "product_id": 38,
                "score": 100,
                "quality_level": "HIGH",
            },
            requested_action="CREATE_CARD",
        )

        assert plan["inputs"]["preflight"]["available"] is True
        assert plan["inputs"]["preflight"]["product_id"] == 38
        assert plan["inputs"]["preflight"]["score"] == 100

    def test_listing_release_policy_summary(self):
        """Listing release policy summary should be populated."""
        plan = build_guarded_real_test_noop_plan(
            listing_release_policy_contract={
                "policy_status": "CARD_PUBLISH_READY",
                "card_publish_policy_satisfied": True,
                "sellable_release_policy_satisfied": False,
            },
            requested_action="CREATE_CARD",
        )

        assert plan["inputs"]["listing_release_policy"]["available"] is True
        assert plan["inputs"]["listing_release_policy"]["card_publish_policy_satisfied"] is True

    def test_product_real_state_noop_summary(self):
        """Product real state no-op summary should be populated."""
        plan = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
                "real_card_creation_action": "NO_OP_ALREADY_EXISTS",
            },
            requested_action="CREATE_CARD",
        )

        assert plan["inputs"]["product_real_state_noop"]["available"] is True
        assert plan["inputs"]["product_real_state_noop"]["real_state_status"] == "ALREADY_EXISTS"

    def test_authorization_gate_summary(self):
        """Authorization gate summary should be populated."""
        plan = build_guarded_real_test_noop_plan(
            authorization_gate_snapshot={
                "authorization_status": "BLOCKED",
                "publish_allowed": False,
                "real_publish_blockers": ["STOCK_OR_WAREHOUSE_NOT_READY"],
            },
            requested_action="CREATE_CARD",
        )

        assert plan["inputs"]["authorization_gate"]["available"] is True
        assert plan["inputs"]["authorization_gate"]["publish_allowed"] is False

    def test_missing_inputs_show_not_available(self):
        """Missing inputs should show available=False."""
        plan = build_guarded_real_test_noop_plan(requested_action="CREATE_CARD")

        assert plan["inputs"]["preflight"]["available"] is False
        assert plan["inputs"]["listing_release_policy"]["available"] is False
        assert plan["inputs"]["product_real_state_noop"]["available"] is False
        assert plan["inputs"]["authorization_gate"]["available"] is False


class TestPureFunction:
    """Test that the function is pure with no side effects."""

    def test_deterministic_output(self):
        """Same inputs should produce same output."""
        plan1 = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="CREATE_CARD",
        )

        plan2 = build_guarded_real_test_noop_plan(
            product_real_state_noop_contract={
                "real_state_status": "ALREADY_EXISTS",
            },
            requested_action="CREATE_CARD",
        )

        assert plan1 == plan2

    def test_no_network_calls(self):
        """Function should never make network calls."""
        # This is a pure function - no network involved
        plan = build_guarded_real_test_noop_plan(requested_action="FULL_REAL_TEST")

        assert plan["safety"]["network_calls_allowed"] is False

    def test_no_db_calls(self):
        """Function should never make DB calls."""
        # Pure function - no DB involved
        plan = build_guarded_real_test_noop_plan(requested_action="FULL_REAL_TEST")

        assert plan["safety"]["db_write_allowed"] is False
