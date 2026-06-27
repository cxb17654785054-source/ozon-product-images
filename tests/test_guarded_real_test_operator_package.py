# -*- coding: utf-8 -*-
"""Tests for Guarded Real-Test Operator Package (B19)."""
from __future__ import annotations

import pytest

from app.services.guarded_real_test_operator_package import build_guarded_real_test_operator_package


def _product_38_snapshot():
    return {
        "product_id": 38,
        "offer_id": "PLATFORM-38",
        "ozon_product_id": "5178756010",
        "sku": "4805980873",
    }


def _product_38_preflight():
    return {
        "product_id": 38,
        "score": 100,
        "quality_level": "HIGH",
        "blockers": [],
    }


def _product_38_listing_release_policy():
    return {
        "version": "listing_release_policy_contract_v1",
        "policy_status": "CARD_PUBLISH_READY",
        "card_publish_policy_satisfied": True,
        "sellable_release_policy_satisfied": False,
        "blockers": [],
    }


def _product_38_real_state_noop():
    return {
        "version": "product_real_state_noop_contract_v1",
        "real_state_status": "ALREADY_EXISTS",
        "real_card_creation_action": "NO_OP_ALREADY_EXISTS",
        "duplicate_card_creation_allowed": False,
        "blockers": [],
    }


def _product_38_authorization_gate():
    return {
        "version": "listing_publish_authorization_gate_v1",
        "authorization_status": "BLOCKED",
        "publish_allowed": False,
        "real_publish_blockers": [
            "STOCK_OR_WAREHOUSE_NOT_READY",
            "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED",
        ],
    }


def _product_38_noop_plan():
    return {
        "version": "guarded_real_test_noop_plan_v1",
        "mode": "real_test_noop",
        "requested_action": "FULL_REAL_TEST",
        "final_decision": "BLOCKED",
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "would_call_ozon": False,
        "would_create_card": False,
        "would_publish": False,
        "would_update_stock": False,
        "would_update_price": False,
        "would_import_images": False,
        "blockers": [
            "DUPLICATE_REAL_CARD_CREATION_BLOCKED",
            "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED",
            "STOCK_OR_WAREHOUSE_NOT_READY",
        ],
        "reasons": [
            "PRODUCT_ALREADY_EXISTS_ON_OZON",
            "CARD_ALREADY_EXISTS_NO_OP",
            "SELLABLE_RELEASE_POLICY_NOT_SATISFIED_NO_OP",
            "AUTHORIZATION_GATE_BLOCKED",
        ],
    }


def _product_38_real_execution_readiness():
    return {
        "version": "real_execution_readiness_contract_v1",
        "requested_action": "FULL_REAL_TEST",
        "readiness_status": "NOT_READY",
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
        "create_card_ready": False,
        "publish_card_ready": False,
        "sellable_release_ready": False,
        "stock_update_ready": False,
        "price_update_ready": False,
        "image_import_ready": False,
        "would_call_ozon": False,
        "would_create_card": False,
        "would_publish": False,
        "would_update_stock": False,
        "would_update_price": False,
        "would_import_images": False,
        "blockers": [
            "DUPLICATE_REAL_CARD_CREATION_BLOCKED",
            "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED",
            "STOCK_OR_WAREHOUSE_NOT_READY",
        ],
    }


class TestProduct38CurrentState:
    """Test 1: Product 38 current state produces expected package."""

    def test_package_status_blocked(self):
        """Package status must be BLOCKED for Product 38."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["package_status"] == "BLOCKED"

    def test_final_decision_do_not_execute(self):
        """Final decision must be DO_NOT_EXECUTE_REAL_ACTIONS."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["final_decision"]["decision"] == "DO_NOT_EXECUTE_REAL_ACTIONS"

    def test_execution_allowed_false(self):
        """execution_allowed must be False."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["final_decision"]["execution_allowed"] is False

    def test_real_write_allowed_false(self):
        """real_write_allowed must be False."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["final_decision"]["real_write_allowed"] is False

    def test_ozon_api_allowed_false(self):
        """ozon_api_allowed must be False."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["final_decision"]["ozon_api_allowed"] is False

    def test_product_identity_real_state(self):
        """product_identity.real_state_status must be ALREADY_EXISTS."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["product_identity"]["real_state_status"] == "ALREADY_EXISTS"

    def test_summary_quality_pass(self):
        """summary.quality_status must be PASS."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["summary"]["quality_status"] == "PASS"

    def test_summary_card_publish_ready(self):
        """summary.card_publish_status must be CARD_PUBLISH_READY."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["summary"]["card_publish_status"] == "CARD_PUBLISH_READY"

    def test_summary_sellable_release_blocked(self):
        """summary.sellable_release_status must be BLOCKED."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["summary"]["sellable_release_status"] == "BLOCKED"

    def test_summary_noop_plan_blocked(self):
        """summary.noop_plan_status must be BLOCKED."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["summary"]["noop_plan_status"] == "BLOCKED"

    def test_summary_readiness_not_ready(self):
        """summary.real_execution_readiness_status must be NOT_READY."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["summary"]["real_execution_readiness_status"] == "NOT_READY"

    def test_blockers_contain_duplicate(self):
        """Blockers must contain DUPLICATE_REAL_CARD_CREATION_BLOCKED."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in package["blockers"]

    def test_blockers_contain_release_policy(self):
        """Blockers must contain REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in package["blockers"]

    def test_blockers_contain_stock_warehouse(self):
        """Blockers must contain STOCK_OR_WAREHOUSE_NOT_READY."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in package["blockers"]

    def test_operator_view_what_is_ready(self):
        """what_is_ready must contain PRODUCT_QUALITY_READY and CARD_PUBLISH_POLICY_READY."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        ready = package["operator_view"]["what_is_ready"]
        assert "PRODUCT_QUALITY_READY" in ready
        assert "CARD_PUBLISH_POLICY_READY" in ready

    def test_operator_view_what_is_blocked(self):
        """what_is_blocked must contain SELLABLE_RELEASE_NOT_READY and REAL_EXECUTION_NOT_READY."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        blocked = package["operator_view"]["what_is_blocked"]
        assert "SELLABLE_RELEASE_NOT_READY" in blocked
        assert "REAL_EXECUTION_NOT_READY" in blocked

    def test_operator_view_next_allowed_noop_preview(self):
        """next_allowed_system_action must be GUARDED_NOOP_PREVIEW_ONLY."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package["operator_view"]["next_allowed_system_action"] == "GUARDED_NOOP_PREVIEW_ONLY"

    def test_operator_view_forbidden_actions(self):
        """next_forbidden_actions must contain all real actions."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        forbidden = package["operator_view"]["next_forbidden_actions"]
        assert "CREATE_CARD" in forbidden
        assert "PUBLISH_CARD" in forbidden
        assert "MAKE_SELLABLE" in forbidden
        assert "UPDATE_STOCK" in forbidden
        assert "UPDATE_PRICE" in forbidden
        assert "IMPORT_IMAGES" in forbidden
        assert "FULL_REAL_TEST_EXECUTION" in forbidden


class TestMissingInputs:
    """Test 2: Missing inputs produce safe blocked state."""

    def test_no_inputs_blocked(self):
        """No inputs must produce BLOCKED package."""
        package = build_guarded_real_test_operator_package()
        assert package["package_status"] == "BLOCKED"
        assert package["final_decision"]["decision"] == "DO_NOT_EXECUTE_REAL_ACTIONS"

    def test_no_inputs_no_exception(self):
        """No inputs must not raise exception."""
        package = build_guarded_real_test_operator_package()
        assert isinstance(package, dict)
        assert "version" in package

    def test_missing_real_execution_readiness_blocked(self):
        """Missing real execution readiness must produce BLOCKED."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=None,  # Missing
        )
        assert package["package_status"] == "BLOCKED"


class TestFutureNewProductCardReady:
    """Test 3: Future new product with card-ready, readiness for guarded create-card."""

    def _new_product_preflight(self):
        return {
            "product_id": 99,
            "score": 95,
            "quality_level": "HIGH",
            "blockers": [],
        }

    def _new_product_listing_release_policy(self):
        return {
            "version": "listing_release_policy_contract_v1",
            "policy_status": "CARD_PUBLISH_READY",
            "card_publish_policy_satisfied": True,
            "sellable_release_policy_satisfied": False,
        }

    def _new_product_real_state_noop(self):
        return {
            "version": "product_real_state_noop_contract_v1",
            "real_state_status": "NOT_CREATED",
            "real_card_creation_action": "CREATE_CARD",
            "duplicate_card_creation_allowed": False,
        }

    def _new_product_authorization_gate(self):
        return {
            "version": "listing_publish_authorization_gate_v1",
            "authorization_status": "READY_FOR_CARD",
            "publish_allowed": False,
            "real_publish_blockers": [],
        }

    def _new_product_noop_plan(self):
        return {
            "version": "guarded_real_test_noop_plan_v1",
            "final_decision": "READY_FOR_FUTURE_GUARDED_EXECUTION",
            "blockers": [],
        }

    def _new_product_real_execution_readiness(self):
        return {
            "version": "real_execution_readiness_contract_v1",
            "readiness_status": "READY_FOR_GUARDED_CREATE_CARD",
            "execution_allowed": False,
            "blockers": [],
        }

    def test_package_status_ready_for_future(self):
        """Package status must be READY_FOR_FUTURE_GUARDED_EXECUTION."""
        package = build_guarded_real_test_operator_package(
            product_snapshot={"product_id": 99},
            preflight_snapshot=self._new_product_preflight(),
            listing_release_policy_contract=self._new_product_listing_release_policy(),
            product_real_state_noop_contract=self._new_product_real_state_noop(),
            authorization_gate_snapshot=self._new_product_authorization_gate(),
            guarded_noop_plan=self._new_product_noop_plan(),
            real_execution_readiness_contract=self._new_product_real_execution_readiness(),
        )
        assert package["package_status"] == "READY_FOR_FUTURE_GUARDED_EXECUTION"

    def test_still_no_execution_allowed(self):
        """Even in READY state, execution_allowed must be False."""
        package = build_guarded_real_test_operator_package(
            product_snapshot={"product_id": 99},
            preflight_snapshot=self._new_product_preflight(),
            listing_release_policy_contract=self._new_product_listing_release_policy(),
            product_real_state_noop_contract=self._new_product_real_state_noop(),
            authorization_gate_snapshot=self._new_product_authorization_gate(),
            guarded_noop_plan=self._new_product_noop_plan(),
            real_execution_readiness_contract=self._new_product_real_execution_readiness(),
        )
        assert package["final_decision"]["execution_allowed"] is False

    def test_still_no_real_write_allowed(self):
        """real_write_allowed must be False even in READY state."""
        package = build_guarded_real_test_operator_package(
            product_snapshot={"product_id": 99},
            preflight_snapshot=self._new_product_preflight(),
            listing_release_policy_contract=self._new_product_listing_release_policy(),
            product_real_state_noop_contract=self._new_product_real_state_noop(),
            authorization_gate_snapshot=self._new_product_authorization_gate(),
            guarded_noop_plan=self._new_product_noop_plan(),
            real_execution_readiness_contract=self._new_product_real_execution_readiness(),
        )
        assert package["final_decision"]["real_write_allowed"] is False


class TestSellableNotReady:
    """Test 4: Sellable not ready blocks real execution."""

    def test_sellable_not_ready_blocked(self):
        """Sellable release not ready must block execution."""
        listing_policy = _product_38_listing_release_policy()
        listing_policy["sellable_release_policy_satisfied"] = False

        package = build_guarded_real_test_operator_package(
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=listing_policy,
        )
        assert package["package_status"] == "BLOCKED"
        assert "SELLABLE_RELEASE_NOT_READY" in package["operator_view"]["what_is_blocked"]


class TestProductAlreadyExists:
    """Test 5: Product already exists blocks create/publish."""

    def test_create_publish_forbidden(self):
        """Product already exists must forbid create/publish."""
        package = build_guarded_real_test_operator_package(
            product_real_state_noop_contract=_product_38_real_state_noop(),
        )
        assert "CREATE_CARD" in package["operator_view"]["next_forbidden_actions"]
        assert "PUBLISH_CARD" in package["operator_view"]["next_forbidden_actions"]

    def test_duplicate_blocker_present(self):
        """DUPLICATE_REAL_CARD_CREATION_BLOCKED must be in blockers."""
        package = build_guarded_real_test_operator_package(
            product_real_state_noop_contract=_product_38_real_state_noop(),
        )
        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in package["blockers"]


class TestDeduplicatedBlockers:
    """Test 6: Blockers are de-duplicated."""

    def test_no_duplicate_blockers(self):
        """Blockers must not contain duplicates."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        blockers = package["blockers"]
        assert len(blockers) == len(set(blockers))

    def test_stable_order(self):
        """Blockers must have stable order (first occurrence wins)."""
        package1 = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        package2 = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        assert package1["blockers"] == package2["blockers"]


class TestNoManualAuthorizationSemantics:
    """Test 7: No manual authorization semantics in output."""

    def test_no_authorization_required(self):
        """Output must not contain authorization_required."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        package_str = str(package)
        assert "authorization_required" not in package_str
        assert "operator_authorization" not in package_str
        assert "request_operator_authorization" not in package_str

    def test_no_manual_auth_chinese_terms(self):
        """Output must not contain Chinese manual auth terms."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        package_str = str(package)
        assert "人工授权" not in package_str
        assert "人工确认" not in package_str
        assert "人工复核" not in package_str

    def test_no_real_publish_authorization_required(self):
        """Output must not contain REAL_PUBLISH_AUTHORIZATION_REQUIRED."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        package_str = str(package)
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in package_str


class TestSafetyFlags:
    """Test 8: All safety flags are False."""

    def test_all_safety_flags_false(self):
        """All safety flags must be False."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        safety = package["safety"]
        assert safety["read_only"] is True
        assert safety["execution_allowed"] is False
        assert safety["ozon_api_allowed"] is False
        assert safety["real_write_allowed"] is False
        assert safety["db_write_allowed"] is False
        assert safety["network_calls_allowed"] is False
        assert safety["provider_calls_allowed"] is False
        assert safety["secret_read_allowed"] is False
        assert safety["browser_profile_read_allowed"] is False
        assert safety["would_call_ozon"] is False
        assert safety["would_create_card"] is False
        assert safety["would_publish"] is False
        assert safety["would_update_stock"] is False
        assert safety["would_update_price"] is False
        assert safety["would_import_images"] is False


class TestVersionField:
    """Test version field is correct."""

    def test_version_field(self):
        """Version must be guarded_real_test_operator_package_v1."""
        package = build_guarded_real_test_operator_package()
        assert package["version"] == "guarded_real_test_operator_package_v1"


class TestModeField:
    """Test mode field is correct."""

    def test_mode_field(self):
        """Mode must be read_only_operator_package."""
        package = build_guarded_real_test_operator_package()
        assert package["mode"] == "read_only_operator_package"


class TestInputsSummaries:
    """Test inputs summaries are populated."""

    def test_inputs_summaries_populated(self):
        """Inputs summaries must be populated when contracts provided."""
        package = build_guarded_real_test_operator_package(
            product_snapshot=_product_38_snapshot(),
            preflight_snapshot=_product_38_preflight(),
            listing_release_policy_contract=_product_38_listing_release_policy(),
            product_real_state_noop_contract=_product_38_real_state_noop(),
            authorization_gate_snapshot=_product_38_authorization_gate(),
            guarded_noop_plan=_product_38_noop_plan(),
            real_execution_readiness_contract=_product_38_real_execution_readiness(),
        )
        inputs = package["inputs"]
        assert inputs["preflight"]["available"] is True
        assert inputs["listing_release_policy"]["available"] is True
        assert inputs["product_real_state_noop"]["available"] is True
        assert inputs["authorization_gate"]["available"] is True
        assert inputs["guarded_noop_plan"]["available"] is True
        assert inputs["real_execution_readiness"]["available"] is True
