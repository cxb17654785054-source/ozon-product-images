# -*- coding: utf-8 -*-
"""Tests for C9-G Read-Only Warehouse ID Discovery Plan.

This test module validates:
1. /v2/products/stocks is forbidden
2. price/publish/image/product import are forbidden
3. All candidate sources are read-only
4. warehouse_list_count=0 does not trigger stock write
5. Product 38 visibility does not bypass warehouse blocker
6. Failed warehouse_id is marked as REJECTED/UNVERIFIED
7. raw_response_persisted=False
8. credentials_printed=False
9. final_decision is blocked
10. /v4/product/info/stocks is marked unreliable
11. /v2/warehouse/list is highest priority
12. /v2/product/info/stocks-by-warehouse/fbs is conditional only
13. No real Ozon calls
14. No reading of env/secret/cookie/browser profile

SAFETY: This test module does NOT:
- Call real Ozon API
- Read credentials
- Write to any endpoint
"""
import pytest

from app.services.one_click_warehouse_id_discovery_plan import (
    FORBIDDEN_ENDPOINTS,
    CANDIDATE_SOURCES,
    VERSION,
    build_product_38_warehouse_id_discovery_plan,
    validate_candidate_source_is_read_only,
    validate_endpoint_not_forbidden,
    get_highest_priority_candidate,
    is_warehouse_list_v2_highest_priority,
    validate_plan_safety,
)


class TestForbiddenEndpoints:
    """Test forbidden endpoints are blocked."""

    def test_v2_products_stocks_is_forbidden(self):
        """Test 1: /v2/products/stocks must be forbidden."""
        result = validate_endpoint_not_forbidden("/v2/products/stocks")
        assert result["valid"] is False
        assert "forbidden" in result["error"].lower()

    def test_price_import_is_forbidden(self):
        """Test 2: /v1/product/import/prices must be forbidden."""
        result = validate_endpoint_not_forbidden("/v1/product/import/prices")
        assert result["valid"] is False

    def test_v5_product_info_prices_is_forbidden(self):
        """Test: /v5/product/info/prices must be forbidden."""
        result = validate_endpoint_not_forbidden("/v5/product/info/prices")
        assert result["valid"] is False

    def test_v3_product_import_is_forbidden(self):
        """Test 2: /v3/product/import must be forbidden."""
        result = validate_endpoint_not_forbidden("/v3/product/import")
        assert result["valid"] is False

    def test_picture_import_is_forbidden(self):
        """Test 2: /v1/product/pictures/import must be forbidden."""
        result = validate_endpoint_not_forbidden("/v1/product/pictures/import")
        assert result["valid"] is False

    def test_v2_picture_import_is_forbidden(self):
        """Test 2: /v2/product/pictures/import must be forbidden."""
        result = validate_endpoint_not_forbidden("/v2/product/pictures/import")
        assert result["valid"] is False

    def test_action_timer_is_forbidden(self):
        """Test: /v1/product/action/timer/update must be forbidden."""
        result = validate_endpoint_not_forbidden("/v1/product/action/timer/update")
        assert result["valid"] is False

    def test_visibility_set_is_forbidden(self):
        """Test: /v1/product/visibility/set must be forbidden."""
        result = validate_endpoint_not_forbidden("/v1/product/visibility/set")
        assert result["valid"] is False

    def test_forbidden_endpoints_list_complete(self):
        """Test forbidden endpoints list contains all expected endpoints."""
        expected = [
            "/v2/products/stocks",
            "/v1/product/import/prices",
            "/v5/product/info/prices",
            "/v3/product/import",
            "/v1/product/pictures/import",
            "/v2/product/pictures/import",
            "/v1/product/action/timer/update",
            "/v1/product/visibility/set",
        ]
        for endpoint in expected:
            assert endpoint in FORBIDDEN_ENDPOINTS


class TestCandidateSourcesReadOnly:
    """Test all candidate sources are read-only."""

    def test_all_candidate_sources_are_read_only(self):
        """Test 3: All candidate sources must have read_only_effect=True and write_effect=False."""
        for source in CANDIDATE_SOURCES:
            assert source["read_only_effect"] is True, f"{source['source_name']} must have read_only_effect=True"
            assert source["write_effect"] is False, f"{source['source_name']} must have write_effect=False"

    def test_validate_candidate_source_read_only_pass(self):
        """Test validation passes for read-only source."""
        source = {
            "source_name": "TEST_SOURCE",
            "read_only_effect": True,
            "write_effect": False,
        }
        result = validate_candidate_source_is_read_only(source)
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_validate_candidate_source_write_effect_fails(self):
        """Test validation fails for source with write_effect=True."""
        source = {
            "source_name": "TEST_SOURCE",
            "read_only_effect": True,
            "write_effect": True,  # This should fail
        }
        result = validate_candidate_source_is_read_only(source)
        assert result["valid"] is False
        assert "write_effect must be False" in result["errors"]

    def test_candidate_source_not_ready_without_warehouse_id_proof(self):
        """Test 4: Candidate source cannot be marked ready if it can't prove warehouse_id for stock write."""
        # /v4/product/info/stocks should have can_provide_stock_write_warehouse_id=False
        product_info_stocks = None
        for source in CANDIDATE_SOURCES:
            if source["endpoint"] == "/v4/product/info/stocks":
                product_info_stocks = source
                break

        assert product_info_stocks is not None
        assert product_info_stocks["can_provide_stock_write_warehouse_id"] is False


class TestWarehouseListCount:
    """Test warehouse_list_count behavior."""

    def test_warehouse_list_count_zero_does_not_trigger_write(self):
        """Test 5: warehouse_list_count=0 does not trigger stock write."""
        plan = build_product_38_warehouse_id_discovery_plan(
            warehouse_list_count=0,
        )
        assert plan["stock_write_allowed"] is False
        assert plan["write_allowed"] is False
        assert plan["warehouse_discovery_status"] == "NEEDS_CORRECT_READ_ONLY_ENDPOINT"

    def test_warehouse_list_count_positive_still_blocked(self):
        """Test: Even with warehouses, plan is still blocked."""
        plan = build_product_38_warehouse_id_discovery_plan(
            warehouse_list_count=5,
        )
        # Plan is always blocked - it's a plan, not execution
        assert plan["stock_write_allowed"] is False
        assert plan["write_allowed"] is False
        assert "BLOCKED" in plan["final_decision"]


class TestProduct38Visibility:
    """Test Product 38 visibility behavior."""

    def test_product_38_visible_does_not_bypass_warehouse_blocker(self):
        """Test 6: Product 38 visible cannot bypass warehouse blocker."""
        plan = build_product_38_warehouse_id_discovery_plan(
            product_38_visible_by_api=True,
            warehouse_list_count=0,
        )
        assert plan["product_38_visible_by_api"] is True
        assert plan["stock_write_allowed"] is False
        assert plan["write_allowed"] is False
        assert "BLOCKED" in plan["final_decision"]

    def test_product_38_not_visible_still_blocked(self):
        """Test: Product 38 not visible is still blocked."""
        plan = build_product_38_warehouse_id_discovery_plan(
            product_38_visible_by_api=False,
        )
        assert plan["product_38_visible_by_api"] is False
        assert plan["stock_write_allowed"] is False
        assert "BLOCKED" in plan["final_decision"]


class TestFailedWarehouseId:
    """Test failed warehouse_id handling."""

    def test_failed_warehouse_id_marked_rejected(self):
        """Test 7: 1020005009700530 must be marked as REJECTED_BY_OZON or UNVERIFIED_FOR_STOCK_WRITE."""
        plan = build_product_38_warehouse_id_discovery_plan(
            current_failed_warehouse_id=1020005009700530,
            current_failed_reason="WAREHOUSE_NOT_FOUND_FOR_COMPANY",
        )
        assert plan["current_failed_warehouse_id"] == 1020005009700530
        assert plan["current_failed_warehouse_id_status"] in ["REJECTED_BY_OZON", "UNVERIFIED_FOR_STOCK_WRITE"]
        assert plan["current_failed_reason"] == "WAREHOUSE_NOT_FOUND_FOR_COMPANY"

    def test_failed_warehouse_id_rejected_for_company_not_found(self):
        """Test: WAREHOUSE_NOT_FOUND_FOR_COMPANY maps to REJECTED_BY_OZON."""
        plan = build_product_38_warehouse_id_discovery_plan(
            current_failed_reason="WAREHOUSE_NOT_FOUND_FOR_COMPANY",
        )
        assert plan["current_failed_warehouse_id_status"] == "REJECTED_BY_OZON"

    def test_failed_warehouse_id_unverified_for_other_reasons(self):
        """Test: Other failure reasons map to UNVERIFIED_FOR_STOCK_WRITE."""
        plan = build_product_38_warehouse_id_discovery_plan(
            current_failed_reason="UNKNOWN_ERROR",
        )
        assert plan["current_failed_warehouse_id_status"] == "UNVERIFIED_FOR_STOCK_WRITE"


class TestSafetyFlags:
    """Test safety flags."""

    def test_raw_response_not_persisted(self):
        """Test 8: raw_response_persisted=False."""
        plan = build_product_38_warehouse_id_discovery_plan()
        assert plan["raw_response_persisted"] is False

    def test_credentials_not_printed(self):
        """Test 9: credentials_printed=False."""
        plan = build_product_38_warehouse_id_discovery_plan()
        assert plan["credentials_printed"] is False

    def test_write_allowed_false(self):
        """Test: write_allowed is always False."""
        plan = build_product_38_warehouse_id_discovery_plan()
        assert plan["write_allowed"] is False

    def test_stock_write_allowed_false(self):
        """Test: stock_write_allowed is always False."""
        plan = build_product_38_warehouse_id_discovery_plan()
        assert plan["stock_write_allowed"] is False


class TestFinalDecision:
    """Test final decision."""

    def test_final_decision_is_blocked(self):
        """Test 10: final_decision must be blocked, not READY_FOR_STOCK_WRITE."""
        plan = build_product_38_warehouse_id_discovery_plan()
        assert "READY_FOR_STOCK_WRITE" not in plan["final_decision"]
        assert "BLOCKED" in plan["final_decision"]

    def test_final_decision_waiting_for_discovery(self):
        """Test: final_decision is BLOCKED_WAITING_FOR_READ_ONLY_WAREHOUSE_DISCOVERY."""
        plan = build_product_38_warehouse_id_discovery_plan()
        assert plan["final_decision"] == "BLOCKED_WAITING_FOR_READ_ONLY_WAREHOUSE_DISCOVERY"


class TestProductInfoStocksV4:
    """Test /v4/product/info/stocks handling."""

    def test_product_info_stocks_marked_unreliable(self):
        """Test 11: /v4/product/info/stocks must be marked as unreliable/not authoritative."""
        product_info_stocks = None
        for source in CANDIDATE_SOURCES:
            if source["endpoint"] == "/v4/product/info/stocks":
                product_info_stocks = source
                break

        assert product_info_stocks is not None
        assert "LOW" in product_info_stocks["confidence"] or "UNRELIABLE" in product_info_stocks["confidence"]
        assert product_info_stocks["can_provide_stock_write_warehouse_id"] is False


class TestWarehouseListV2:
    """Test /v2/warehouse/list handling."""

    def test_warehouse_list_v2_is_highest_priority(self):
        """Test 12: /v2/warehouse/list must be highest priority candidate."""
        assert is_warehouse_list_v2_highest_priority() is True

    def test_warehouse_list_v2_first_in_sorted_list(self):
        """Test: /v2/warehouse/list is first when sorted by priority."""
        highest = get_highest_priority_candidate()
        assert highest["endpoint"] == "/v2/warehouse/list"

    def test_warehouse_list_v2_can_provide_warehouse_id(self):
        """Test: /v2/warehouse/list can provide stock write warehouse_id."""
        warehouse_list = None
        for source in CANDIDATE_SOURCES:
            if source["endpoint"] == "/v2/warehouse/list":
                warehouse_list = source
                break

        assert warehouse_list is not None
        assert warehouse_list["can_provide_stock_write_warehouse_id"] is True
        assert warehouse_list["confidence"] == "HIGH"


class TestFbsStocksByWarehouse:
    """Test /v2/product/info/stocks-by-warehouse/fbs handling."""

    def test_fbs_stocks_by_warehouse_is_conditional(self):
        """Test 13: /v2/product/info/stocks-by-warehouse/fbs is conditional, cannot trigger stock write alone."""
        fbs_stocks = None
        for source in CANDIDATE_SOURCES:
            if source["endpoint"] == "/v2/product/info/stocks-by-warehouse/fbs":
                fbs_stocks = source
                break

        assert fbs_stocks is not None
        assert fbs_stocks["can_provide_stock_write_warehouse_id"] == "CONDITIONAL"
        assert fbs_stocks["confidence"] == "MEDIUM"

    def test_fbs_stocks_by_warehouse_is_second_priority(self):
        """Test: FBS stocks by warehouse is second priority."""
        sorted_sources = sorted(CANDIDATE_SOURCES, key=lambda x: x["priority"])
        assert sorted_sources[1]["endpoint"] == "/v2/product/info/stocks-by-warehouse/fbs"


class TestNoRealCalls:
    """Test no real Ozon calls are made."""

    def test_build_plan_does_not_call_api(self):
        """Test 14: build_plan does not call real Ozon API."""
        # This test verifies the function is pure (no side effects)
        # If it tried to call API, it would need API credentials
        # which should fail in test environment
        plan = build_product_38_warehouse_id_discovery_plan()
        # Should succeed without API credentials
        assert plan is not None
        assert plan["version"] == VERSION

    def test_no_api_client_import(self):
        """Test: Module does not import OzonAPIClient."""
        import app.services.one_click_warehouse_id_discovery_plan as module
        # Check that OzonAPIClient is not used in the module
        # This is a static check - the module should not have
        # "from app.services.ozon_api import OzonAPIClient"
        import inspect
        source = inspect.getsource(module)
        assert "OzonAPIClient" not in source


class TestPlanSafetyValidation:
    """Test plan safety validation."""

    def test_validate_plan_safety_pass(self):
        """Test: Valid plan passes safety validation."""
        plan = build_product_38_warehouse_id_discovery_plan()
        result = validate_plan_safety(plan)
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_validate_plan_safety_fails_on_write_allowed(self):
        """Test: Plan with write_allowed=True fails validation."""
        plan = build_product_38_warehouse_id_discovery_plan()
        plan["write_allowed"] = True  # Corrupt the plan
        result = validate_plan_safety(plan)
        assert result["valid"] is False
        assert "write_allowed must be False" in result["errors"]

    def test_validate_plan_safety_fails_on_stock_write_allowed(self):
        """Test: Plan with stock_write_allowed=True fails validation."""
        plan = build_product_38_warehouse_id_discovery_plan()
        plan["stock_write_allowed"] = True  # Corrupt the plan
        result = validate_plan_safety(plan)
        assert result["valid"] is False
        assert "stock_write_allowed must be False" in result["errors"]


class TestProduct38Identity:
    """Test Product 38 identity constants."""

    def test_product_38_constants(self):
        """Test: Product 38 identity constants are correct."""
        plan = build_product_38_warehouse_id_discovery_plan()
        assert plan["product_38_local_id"] == 38
        assert plan["product_38_offer_id"] == "PLATFORM-38"
        assert plan["product_38_ozon_product_id"] == 5178756010
        assert plan["product_38_sku"] == 4805980873


class TestNextStep:
    """Test next step recommendation."""

    def test_next_step_is_warehouse_list_v2_probe(self):
        """Test: next_step is PREPARE_READ_ONLY_WAREHOUSE_LIST_V2_PROBE."""
        plan = build_product_38_warehouse_id_discovery_plan()
        assert plan["next_step"] == "PREPARE_READ_ONLY_WAREHOUSE_LIST_V2_PROBE"
