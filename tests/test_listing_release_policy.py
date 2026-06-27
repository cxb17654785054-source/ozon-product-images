# -*- coding: utf-8 -*-
"""Tests for listing release policy contract builder.

These tests verify:
1. Card publish vs sellable release separation
2. Quality and image policy enforcement
3. Warehouse/stock policy for sellable release
4. No manual authorization semantics
5. Safety guarantees (read-only, no external calls)
"""
from __future__ import annotations

import pytest

from app.services.listing_release_policy import build_listing_release_policy_contract


def _high_quality_preflight() -> dict:
    """Return a passing high-quality preflight snapshot."""
    return {
        "score": 100,
        "quality_level": "HIGH",
        "blockers": [],
        "ready_for_high_quality_submit": True,
    }


def _passing_image_gate() -> dict:
    """Return a passing image gate snapshot."""
    return {
        "image_quality_gate_failed": False,
        "blockers": [],
    }


def _warehouse_stock_ready_contract() -> dict:
    """Return a warehouse/stock readiness contract with ready state."""
    return {
        "version": "warehouse_stock_readiness_contract_v1",
        "warehouse_ready": True,
        "stock_ready": True,
        "stock": 100,
        "can_publish_card": True,
        "can_make_sellable": True,
        "blockers": [],
    }


def _warehouse_stock_missing_contract() -> dict:
    """Return a warehouse/stock readiness contract with missing warehouse/stock."""
    return {
        "version": "warehouse_stock_readiness_contract_v1",
        "warehouse_ready": False,
        "stock_ready": False,
        "stock": 0,
        "can_publish_card": True,
        "can_make_sellable": False,
        "blockers": ["WAREHOUSE_ID_MISSING", "STOCK_NOT_READY"],
    }


def _failed_preflow() -> dict:
    """Return a failed preflight snapshot."""
    return {
        "score": 50,
        "quality_level": "LOW",
        "blockers": ["MISSING_REQUIRED_ATTRIBUTES"],
        "ready_for_high_quality_submit": False,
    }


def _failed_image_gate() -> dict:
    """Return a failed image gate snapshot."""
    return {
        "image_quality_gate_failed": True,
        "blockers": ["IMAGE_QUALITY_GATE_NOT_PASSED"],
    }


class TestCardPublishVsSellableRelease:
    """Tests for card publish vs sellable release separation."""

    def test_card_publish_ready_when_quality_image_pass_warehouse_missing(self):
        """Card publish should be ready when quality+image pass, even with warehouse/stock missing."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_missing_contract(),
        )

        assert result["card_publish_policy_satisfied"] is True
        assert result["sellable_release_policy_satisfied"] is False
        assert result["policy_status"] == "CARD_PUBLISH_READY"
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in result["blockers"]
        assert "SELLABLE_RELEASE_WAREHOUSE_STOCK_NOT_READY" in result["blockers"]

    def test_sellable_release_ready_when_all_policies_satisfied(self):
        """Sellable release should be ready when all policies are satisfied."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        assert result["card_publish_policy_satisfied"] is True
        assert result["sellable_release_policy_satisfied"] is True
        assert result["policy_status"] == "SELLABLE_RELEASE_READY"
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" not in result["blockers"]

    def test_stock_zero_allows_card_publish(self):
        """stock=0 should still allow card publish readiness."""
        warehouse_contract = {
            "version": "warehouse_stock_readiness_contract_v1",
            "warehouse_ready": True,  # Has warehouse
            "stock_ready": False,  # But stock=0
            "stock": 0,
            "can_publish_card": True,
            "can_make_sellable": False,
            "blockers": ["STOCK_NOT_READY"],
        }

        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=warehouse_contract,
        )

        # Card publish should still be ready
        assert result["card_publish_policy_satisfied"] is True
        # Sellable release should be blocked
        assert result["sellable_release_policy_satisfied"] is False
        assert result["policy_status"] == "CARD_PUBLISH_READY"


class TestQualityPolicy:
    """Tests for quality policy enforcement."""

    def test_quality_failed_blocks_card_publish(self):
        """Failed quality policy should block card publish."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_failed_preflow(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        assert result["quality_policy_satisfied"] is False
        assert result["card_publish_policy_satisfied"] is False
        assert result["sellable_release_policy_satisfied"] is False
        assert "QUALITY_POLICY_NOT_SATISFIED" in result["blockers"]

    def test_quality_level_not_high_blocks(self):
        """Quality level not HIGH should block."""
        preflight = {
            "score": 100,
            "quality_level": "MEDIUM",  # Not HIGH
            "blockers": [],
            "ready_for_high_quality_submit": True,
        }

        result = build_listing_release_policy_contract(
            preflight_snapshot=preflight,
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        assert result["quality_policy_satisfied"] is False
        assert "QUALITY_POLICY_NOT_SATISFIED" in result["blockers"]

    def test_preflight_blockers_block_quality(self):
        """Preflight blockers should block quality policy."""
        preflight = {
            "score": 100,
            "quality_level": "HIGH",
            "blockers": ["MISSING_REQUIRED_ATTRIBUTES"],
            "ready_for_high_quality_submit": True,
        }

        result = build_listing_release_policy_contract(
            preflight_snapshot=preflight,
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        assert result["quality_policy_satisfied"] is False
        assert "QUALITY_POLICY_NOT_SATISFIED" in result["blockers"]


class TestImagePolicy:
    """Tests for image policy enforcement."""

    def test_image_failed_blocks_card_publish(self):
        """Failed image policy should block card publish."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_failed_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        assert result["image_policy_satisfied"] is False
        assert result["card_publish_policy_satisfied"] is False
        assert result["sellable_release_policy_satisfied"] is False
        assert "IMAGE_POLICY_NOT_SATISFIED" in result["blockers"]

    def test_image_human_review_required_blocks(self):
        """IMAGE_HUMAN_REVIEW_REQUIRED blocker should block image policy."""
        image_gate = {
            "image_quality_gate_failed": True,
            "blockers": ["IMAGE_HUMAN_REVIEW_REQUIRED"],
        }

        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=image_gate,
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        assert result["image_policy_satisfied"] is False
        assert "IMAGE_POLICY_NOT_SATISFIED" in result["blockers"]


class TestNoManualAuthorizationSemantics:
    """Tests to ensure no manual authorization semantics."""

    def test_no_real_publish_authorization_required(self):
        """Output must not contain REAL_PUBLISH_AUTHORIZATION_REQUIRED."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_missing_contract(),
        )

        # Should have blockers, but NOT the old authorization blocker
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in result["blockers"]
        # Should have the new release policy blocker
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in result["blockers"]

    def test_no_operator_authorization_field(self):
        """Output must not contain operator_authorization field."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        # These fields should NOT exist in the output
        assert "operator_authorization" not in result
        assert "authorization_required" not in result
        assert "request_operator_authorization" not in result

    def test_output_serializes_cleanly(self):
        """Output should be JSON-serializable with no manual auth semantics."""
        import json

        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        # Should serialize without error
        serialized = json.dumps(result, ensure_ascii=False)
        deserialized = json.loads(serialized)

        # Check no manual auth strings in serialized output
        assert "operator_authorization" not in serialized
        assert "authorization_required" not in serialized
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in serialized


class TestSafety:
    """Tests for safety guarantees."""

    def test_all_safety_flags_false(self):
        """All safety flags should be False by design."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        safety = result["safety"]
        assert safety["read_only"] is True
        assert safety["ozon_api_allowed"] is False
        assert safety["would_publish"] is False
        assert safety["would_update_stock"] is False
        assert safety["would_update_price"] is False
        assert safety["would_write_db"] is False
        assert safety["provider_calls_allowed"] is False

    def test_builder_is_pure_function(self):
        """Builder should be a pure function with no side effects."""
        # Call multiple times with same inputs
        preflight = _high_quality_preflight()
        image = _passing_image_gate()
        warehouse = _warehouse_stock_ready_contract()

        result1 = build_listing_release_policy_contract(
            preflight_snapshot=preflight,
            image_gate_snapshot=image,
            warehouse_stock_readiness_contract=warehouse,
        )

        result2 = build_listing_release_policy_contract(
            preflight_snapshot=preflight,
            image_gate_snapshot=image,
            warehouse_stock_readiness_contract=warehouse,
        )

        # Results should be identical
        assert result1 == result2


class TestMissingSnapshots:
    """Tests for missing snapshot handling."""

    def test_missing_preflight_defaults_to_blocked(self):
        """Missing preflight should default to blocked with automatic blocker."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=None,  # Missing
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        assert result["quality_policy_satisfied"] is False
        assert result["card_publish_policy_satisfied"] is False
        assert "QUALITY_POLICY_NOT_SATISFIED" in result["blockers"]
        assert result["inputs"]["preflight"] == {"source": "missing"}

    def test_missing_image_gate_defaults_to_blocked(self):
        """Missing image gate should default to blocked with automatic blocker."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=None,  # Missing
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
        )

        assert result["image_policy_satisfied"] is False
        assert result["card_publish_policy_satisfied"] is False
        assert "IMAGE_POLICY_NOT_SATISFIED" in result["blockers"]
        assert result["inputs"]["image_gate"] == {"source": "missing"}

    def test_missing_warehouse_stock_defaults_to_card_publishable(self):
        """Missing warehouse/stock should still allow card publish if quality/image pass."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=None,  # Missing
        )

        # Card publish should be ready (defaults to can_publish_card=True)
        assert result["card_publish_policy_satisfied"] is True
        # Sellable release should be blocked
        assert result["sellable_release_policy_satisfied"] is False
        assert "SELLABLE_RELEASE_WAREHOUSE_STOCK_NOT_READY" in result["blockers"]

    def test_all_snapshots_missing(self):
        """All snapshots missing should result in fully blocked state."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=None,
            image_gate_snapshot=None,
            warehouse_stock_readiness_contract=None,
            execution_policy_snapshot=None,
        )

        assert result["policy_status"] == "BLOCKED"
        assert result["card_publish_policy_satisfied"] is False
        assert result["sellable_release_policy_satisfied"] is False
        assert "QUALITY_POLICY_NOT_SATISFIED" in result["blockers"]
        assert "IMAGE_POLICY_NOT_SATISFIED" in result["blockers"]

    def test_missing_snapshots_no_exception(self):
        """Missing snapshots should not raise exceptions."""
        # This should not raise
        result = build_listing_release_policy_contract()
        assert result is not None
        assert result["policy_status"] == "BLOCKED"


class TestExecutionPolicy:
    """Tests for execution policy integration."""

    def test_sellable_release_allowed_from_execution_policy(self):
        """Execution policy can allow sellable release."""
        execution_policy = {
            "sellable_release_allowed": True,
        }

        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
            execution_policy_snapshot=execution_policy,
        )

        assert result["sellable_release_policy_satisfied"] is True
        assert result["policy_status"] == "SELLABLE_RELEASE_READY"

    def test_sellable_release_blocked_by_execution_policy(self):
        """Execution policy can block sellable release."""
        execution_policy = {
            "sellable_release_allowed": False,
        }

        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_ready_contract(),
            execution_policy_snapshot=execution_policy,
        )

        assert result["sellable_release_policy_satisfied"] is False


class TestWarnings:
    """Tests for warning messages."""

    def test_warning_when_card_publish_ready_but_sellable_blocked(self):
        """Should warn when card publish is ready but sellable is blocked."""
        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=_warehouse_stock_missing_contract(),
        )

        assert "CARD_PUBLISH_READY_BUT_SELLABLE_RELEASE_BLOCKED" in result["warnings"]

    def test_warning_when_stock_zero_card_publishable(self):
        """Should warn when stock=0 but card is publishable."""
        warehouse_contract = {
            "warehouse_ready": False,
            "stock_ready": False,
            "stock": 0,
            "can_publish_card": True,
            "can_make_sellable": False,
            "blockers": [],
        }

        result = build_listing_release_policy_contract(
            preflight_snapshot=_high_quality_preflight(),
            image_gate_snapshot=_passing_image_gate(),
            warehouse_stock_readiness_contract=warehouse_contract,
        )

        assert "STOCK_ZERO_CARD_PUBLISHABLE" in result["warnings"]
