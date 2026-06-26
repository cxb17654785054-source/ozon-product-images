# -*- coding: utf-8 -*-
"""Tests for warehouse/stock readiness contract builder.

These tests verify the warehouse_stock_readiness contract builder:
1. Card publishing is decoupled from stock/warehouse readiness
2. Making sellable requires warehouse + stock + release policy
3. Safety flags are always False
4. No manual review semantics in output
"""
from __future__ import annotations

import pytest

from app.services.warehouse_stock_readiness import build_warehouse_stock_readiness_contract


class TestWarehouseStockReadinessContract:
    """Tests for build_warehouse_stock_readiness_contract function."""

    def test_returns_correct_structure(self):
        """Should return correct contract structure."""
        contract = build_warehouse_stock_readiness_contract()

        assert contract["version"] == "warehouse_stock_readiness_contract_v1"
        assert contract["read_only"] is True
        assert "warehouse_ready" in contract
        assert "stock_ready" in contract
        assert "can_publish_card" in contract
        assert "can_make_sellable" in contract
        assert "blockers" in contract
        assert "warnings" in contract
        assert "details" in contract
        assert "safety" in contract

    def test_no_warehouse_id_stock_zero(self):
        """Case 1: No warehouse_id, stock=0.

        Expected:
        - warehouse_ready=False
        - stock_ready=False
        - can_publish_card=True
        - can_make_sellable=False
        - blockers: WAREHOUSE_ID_MISSING, STOCK_NOT_READY
        """
        contract = build_warehouse_stock_readiness_contract(
            product_snapshot={"ozon_product_id_exists": True},
            warehouse_config_snapshot={"warehouse_id": None},
            stock_snapshot={"stock": 0},
        )

        assert contract["warehouse_ready"] is False
        assert contract["stock_ready"] is False
        assert contract["can_publish_card"] is True
        assert contract["can_make_sellable"] is False
        assert "WAREHOUSE_ID_MISSING" in contract["blockers"]
        assert "STOCK_NOT_READY" in contract["blockers"]
        assert contract["warehouse_id"] is None
        assert contract["stock"] == 0

    def test_has_warehouse_id_stock_zero(self):
        """Case 2: Has warehouse_id, stock=0.

        Expected:
        - warehouse_ready=True
        - stock_ready=False
        - can_publish_card=True
        - can_make_sellable=False
        - blockers: STOCK_NOT_READY
        """
        contract = build_warehouse_stock_readiness_contract(
            product_snapshot={"ozon_product_id_exists": True},
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 0},
        )

        assert contract["warehouse_ready"] is True
        assert contract["stock_ready"] is False
        assert contract["can_publish_card"] is True
        assert contract["can_make_sellable"] is False
        assert "STOCK_NOT_READY" in contract["blockers"]
        assert "WAREHOUSE_ID_MISSING" not in contract["blockers"]
        assert contract["warehouse_id"] == 123456
        assert contract["stock"] == 0

    def test_has_warehouse_stock_positive_but_release_policy_not_allowed(self):
        """Case 3: Has warehouse_id, stock>0, but release policy not allowed.

        Expected:
        - warehouse_ready=True
        - stock_ready=True
        - can_make_sellable=False
        - blockers: SELLABLE_RELEASE_POLICY_NOT_ALLOWED
        """
        contract = build_warehouse_stock_readiness_contract(
            product_snapshot={"ozon_product_id_exists": True},
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": False},
        )

        assert contract["warehouse_ready"] is True
        assert contract["stock_ready"] is True
        assert contract["can_publish_card"] is True
        assert contract["can_make_sellable"] is False
        assert "SELLABLE_RELEASE_POLICY_NOT_ALLOWED" in contract["blockers"]
        assert "WAREHOUSE_ID_MISSING" not in contract["blockers"]
        assert "STOCK_NOT_READY" not in contract["blockers"]
        assert contract["warehouse_id"] == 123456
        assert contract["stock"] == 100

    def test_has_warehouse_stock_positive_release_policy_allowed(self):
        """Case 4: Has warehouse_id, stock>0, release policy allowed.

        Expected:
        - warehouse_ready=True
        - stock_ready=True
        - can_make_sellable=True
        - No warehouse/stock blockers
        """
        contract = build_warehouse_stock_readiness_contract(
            product_snapshot={"ozon_product_id_exists": True},
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": True},
        )

        assert contract["warehouse_ready"] is True
        assert contract["stock_ready"] is True
        assert contract["can_publish_card"] is True
        assert contract["can_make_sellable"] is True
        assert "WAREHOUSE_ID_MISSING" not in contract["blockers"]
        assert "STOCK_NOT_READY" not in contract["blockers"]
        assert "SELLABLE_RELEASE_POLICY_NOT_ALLOWED" not in contract["blockers"]
        assert contract["warehouse_id"] == 123456
        assert contract["stock"] == 100

    def test_safety_flags_always_false(self):
        """Case 5: Safety fields must always be False."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": True},
        )

        safety = contract["safety"]
        assert safety["ozon_api_allowed"] is False
        assert safety["stock_write_allowed"] is False
        assert safety["warehouse_write_allowed"] is False
        assert safety["db_write_allowed"] is False

    def test_safety_flags_false_even_when_sellable(self):
        """Safety flags must be False even when can_make_sellable=True."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": True},
        )

        assert contract["can_make_sellable"] is True
        safety = contract["safety"]
        assert safety["ozon_api_allowed"] is False
        assert safety["stock_write_allowed"] is False
        assert safety["warehouse_write_allowed"] is False
        assert safety["db_write_allowed"] is False

    def test_no_manual_review_semantics_in_output(self):
        """Case 6: Output must not contain manual review semantics."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": None},
            stock_snapshot={"stock": 0},
        )

        # Convert to string to check for forbidden terms
        contract_str = str(contract).lower()

        # Forbidden terms
        assert "manual_review" not in contract_str
        assert "human_review" not in contract_str
        # Check Chinese terms (Unicode)
        assert "人工确认" not in str(contract)
        assert "人工审核" not in str(contract)
        assert "人工复核" not in str(contract)

    def test_empty_snapshots_default_values(self):
        """Empty snapshots should result in default values."""
        contract = build_warehouse_stock_readiness_contract()

        assert contract["warehouse_ready"] is False
        assert contract["stock_ready"] is False
        assert contract["warehouse_id"] is None
        assert contract["stock"] == 0
        assert contract["can_publish_card"] is True
        assert contract["can_make_sellable"] is False
        assert "WAREHOUSE_ID_MISSING" in contract["blockers"]
        assert "STOCK_NOT_READY" in contract["blockers"]

    def test_warehouse_id_zero_treated_as_missing(self):
        """Warehouse ID 0 or negative should be treated as missing."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 0},
            stock_snapshot={"stock": 100},
        )

        assert contract["warehouse_ready"] is False
        assert contract["warehouse_id"] is None
        assert "WAREHOUSE_ID_MISSING" in contract["blockers"]

    def test_warehouse_id_negative_treated_as_missing(self):
        """Negative warehouse ID should be treated as missing."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": -1},
            stock_snapshot={"stock": 100},
        )

        assert contract["warehouse_ready"] is False
        assert contract["warehouse_id"] is None
        assert "WAREHOUSE_ID_MISSING" in contract["blockers"]

    def test_warehouse_id_string_converted(self):
        """Warehouse ID as string should be converted to int."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": "123456"},
            stock_snapshot={"stock": 100},
        )

        assert contract["warehouse_ready"] is True
        assert contract["warehouse_id"] == 123456

    def test_warehouse_id_invalid_string_treated_as_missing(self):
        """Invalid warehouse ID string should be treated as missing."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": "invalid"},
            stock_snapshot={"stock": 100},
        )

        assert contract["warehouse_ready"] is False
        assert contract["warehouse_id"] is None

    def test_stock_string_converted(self):
        """Stock as string should be converted to int."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": "50"},
        )

        assert contract["stock"] == 50
        assert contract["stock_ready"] is True

    def test_stock_negative_treated_as_zero(self):
        """Negative stock should be treated as 0."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": -10},
        )

        assert contract["stock"] == 0
        assert contract["stock_ready"] is False

    def test_stock_zero_allows_card_publish_warning(self):
        """Stock=0 with card publishable should add warning."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 0},
        )

        assert contract["can_publish_card"] is True
        assert "STOCK_ZERO_CARD_PUBLISHABLE" in contract["warnings"]

    def test_read_only_always_true(self):
        """read_only must always be True."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": True},
        )

        assert contract["read_only"] is True

    def test_details_populated_correctly(self):
        """Details should be populated correctly."""
        contract = build_warehouse_stock_readiness_contract(
            product_snapshot={"ozon_product_id_exists": True},
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
        )

        details = contract["details"]
        assert details["warehouse_source"] == "snapshot"
        assert details["stock_source"] == "snapshot"
        assert details["ozon_product_id_exists"] is True
        assert details["stock_zero_allows_card_publish"] is True

    def test_warehouse_id_bool_treated_as_missing(self):
        """Boolean warehouse ID should be treated as missing."""
        # bool is subclass of int, but we want to reject it
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": True},
            stock_snapshot={"stock": 100},
        )

        assert contract["warehouse_ready"] is False
        assert contract["warehouse_id"] is None

    def test_float_warehouse_id_rejected(self):
        """Float warehouse ID should be rejected unless it's a whole number."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123.5},
            stock_snapshot={"stock": 100},
        )

        assert contract["warehouse_ready"] is False
        assert contract["warehouse_id"] is None

        # Whole number float should be accepted
        contract2 = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456.0},
            stock_snapshot={"stock": 100},
        )

        assert contract2["warehouse_ready"] is True
        assert contract2["warehouse_id"] == 123456

    def test_multiple_blockers_accumulate(self):
        """Multiple blockers should accumulate correctly."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": None},
            stock_snapshot={"stock": 0},
        )

        assert len(contract["blockers"]) == 2
        assert "WAREHOUSE_ID_MISSING" in contract["blockers"]
        assert "STOCK_NOT_READY" in contract["blockers"]

    def test_no_blockers_when_all_ready(self):
        """No blockers when warehouse, stock, and policy are all ready."""
        contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": True},
        )

        assert contract["blockers"] == []
