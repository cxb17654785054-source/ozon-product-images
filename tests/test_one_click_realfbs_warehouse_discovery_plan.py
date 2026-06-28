# -*- coding: utf-8 -*-
"""Tests for C9-K: realFBS / crossborder warehouse discovery plan.

This test module validates:
1. Client ID 对上 ≠ 可以写库存
2. UI 有 realFBS 仓库 ≠ API 已发现 stock_write_warehouse_id
3. /v2/warehouse/list 返回 0 后，不能自动写库存
4. /v2/warehouse/list 返回 0 后，不能自动重试 /v2/products/stocks
5. 1020005009700530 继续不能解封
6. 1020005009688890 也不能自动标记为可写库存 warehouse_id
7. 所有 candidate source 必须是 read-only
8. 未验证 candidate source 不能 stock_write_allowed=true
9. Product 38 可见不能绕过 warehouse blocker
10. forbidden endpoints 必须包含 /v2/products/stocks
11. price/publish/image/product import 必须 forbidden
12. 不允许读取凭据
13. 不允许保存 raw response
14. 不允许真实调用 Ozon
15. 不允许打印完整凭据
16. 输出必须明确 actual_ozon_call_made=false

SAFETY: This test module does NOT:
- Call real Ozon API
- Read credentials
- Write to any endpoint
"""
import pytest

from app.services.one_click_realfbs_warehouse_discovery_plan import (
    VERSION,
    SEMANTIC_STATUS_NEEDS_REALFBS_ENDPOINT,
    STOCK_WRITE_BLOCKER_NO_VERIFIED_WAREHOUSE_ID,
    FORBIDDEN_WRITE_ENDPOINTS,
    build_ui_warehouse_info,
    build_candidate_endpoint_source,
    build_realfbs_warehouse_discovery_plan,
    validate_plan_safety,
)


class TestClientIdMatchesUiNotEqualCanWriteStock:
    """Test 1: Client ID 对上 ≠ 可以写库存."""

    def test_client_id_matches_ui_but_stock_write_not_allowed(self):
        """Test: Client ID matches UI but stock_write_allowed=False."""
        plan = build_realfbs_warehouse_discovery_plan(
            ui_seller_id=4269285,
            api_client_id_verified=4269285,
        )
        assert plan["client_id_matches_ui"] is True
        assert plan["stock_write_allowed"] is False

    def test_client_id_mismatch_also_stock_write_not_allowed(self):
        """Test: Client ID mismatch also stock_write_allowed=False."""
        plan = build_realfbs_warehouse_discovery_plan(
            ui_seller_id=4269285,
            api_client_id_verified=9999999,
        )
        assert plan["client_id_matches_ui"] is False
        assert plan["stock_write_allowed"] is False


class TestUiHasRealfbsNotEqualApiDiscoveredWarehouse:
    """Test 2: UI 有 realFBS 仓库 ≠ API 已发现 stock_write_warehouse_id."""

    def test_ui_has_realfbs_warehouses_but_no_verified_warehouse_id(self):
        """Test: UI has realFBS warehouses but verified_stock_write_warehouse_id=False."""
        plan = build_realfbs_warehouse_discovery_plan()
        ui_warehouses = plan["ui_warehouses"]
        assert len(ui_warehouses) == 2

        # Both UI warehouses must have verified_stock_write_warehouse_id=False
        for wh in ui_warehouses:
            assert wh["warehouse_type"] == "realFBS"
            assert wh["ui_status"] == "ACTIVE"
            assert wh["verified_stock_write_warehouse_id"] is False


class TestWarehouseListZeroNotEqualCanWriteStock:
    """Test 3: /v2/warehouse/list 返回 0 后，不能自动写库存."""

    def test_warehouse_list_zero_stock_write_not_allowed(self):
        """Test: warehouse_count=0 -> stock_write_allowed=False."""
        plan = build_realfbs_warehouse_discovery_plan(
            previous_probe_warehouse_count=0,
        )
        assert plan["previous_probe"]["warehouse_count"] == 0
        assert plan["stock_write_allowed"] is False
        assert plan["semantic_status"] == SEMANTIC_STATUS_NEEDS_REALFBS_ENDPOINT


class TestWarehouseListZeroNotEqualCanRetryStocks:
    """Test 4: /v2/warehouse/list 返回 0 后，不能自动重试 /v2/products/stocks."""

    def test_warehouse_list_zero_no_auto_retry_stocks(self):
        """Test: warehouse_count=0 -> next_step is not retry stocks."""
        plan = build_realfbs_warehouse_discovery_plan(
            previous_probe_warehouse_count=0,
        )
        next_step = plan["next_step"]
        # next_step should be probe, not retry stocks
        assert "retry" not in next_step.lower()
        assert "stocks" not in next_step.lower() or "by-warehouse" in next_step.lower()
        assert "PROBE" in next_step


class TestRejectedWarehouseIdStillBlocked:
    """Test 5: 1020005009700530 继续不能解封."""

    def test_rejected_warehouse_id_1020005009700530_not_verified(self):
        """Test: 1020005009700530 is not verified as stock_write_warehouse_id."""
        ui_warehouses = [
            build_ui_warehouse_info(
                name="陆运",
                ui_page_id=1020005009700530,
                warehouse_type="realFBS",
                ui_status="ACTIVE",
                stock_item_count=1,
            ),
        ]
        plan = build_realfbs_warehouse_discovery_plan(ui_warehouses=ui_warehouses)

        # 1020005009700530 must have verified_stock_write_warehouse_id=False
        for wh in plan["ui_warehouses"]:
            if wh["ui_page_id"] == 1020005009700530:
                assert wh["verified_stock_write_warehouse_id"] is False


class TestOtherWarehouseIdAlsoNotVerified:
    """Test 6: 1020005009688890 也不能自动标记为可写库存 warehouse_id."""

    def test_other_warehouse_id_1020005009688890_not_verified(self):
        """Test: 1020005009688890 is not verified as stock_write_warehouse_id."""
        ui_warehouses = [
            build_ui_warehouse_info(
                name="陆空",
                ui_page_id=1020005009688890,
                warehouse_type="realFBS",
                ui_status="ACTIVE",
                stock_item_count=3,
            ),
        ]
        plan = build_realfbs_warehouse_discovery_plan(ui_warehouses=ui_warehouses)

        # 1020005009688890 must have verified_stock_write_warehouse_id=False
        for wh in plan["ui_warehouses"]:
            if wh["ui_page_id"] == 1020005009688890:
                assert wh["verified_stock_write_warehouse_id"] is False


class TestAllCandidateSourcesMustBeReadOnly:
    """Test 7: 所有 candidate source 必须是 read-only."""

    def test_all_candidate_sources_read_only_effect_true(self):
        """Test: All candidate sources have read_only_effect=True."""
        plan = build_realfbs_warehouse_discovery_plan()
        for source in plan["candidate_sources"]:
            assert source["read_only_effect"] is True

    def test_all_candidate_sources_write_effect_false(self):
        """Test: All candidate sources have write_effect=False."""
        plan = build_realfbs_warehouse_discovery_plan()
        for source in plan["candidate_sources"]:
            assert source["write_effect"] is False


class TestUnverifiedCandidateNotEqualStockWriteAllowed:
    """Test 8: 未验证 candidate source 不能 stock_write_allowed=true."""

    def test_candidate_unknown_endpoint_stock_write_not_allowed(self):
        """Test: Candidate with UNKNOWN endpoint -> stock_write_allowed=False."""
        plan = build_realfbs_warehouse_discovery_plan()
        assert plan["stock_write_allowed"] is False

        # Check UNKNOWN candidate doesn't enable stock_write
        for source in plan["candidate_sources"]:
            if source["endpoint"] == "UNKNOWN":
                assert source["can_provide_stock_write_warehouse_id"] == "UNKNOWN"
                assert plan["stock_write_allowed"] is False


class TestProduct38VisibleNotBypassWarehouseBlocker:
    """Test 9: Product 38 可见不能绕过 warehouse blocker."""

    def test_product_38_visible_does_not_bypass_blocker(self):
        """Test: Product 38 visible does not change warehouse blocker status."""
        plan = build_realfbs_warehouse_discovery_plan()
        # stock_write_blocker should be present
        assert plan["stock_write_blocker"] == STOCK_WRITE_BLOCKER_NO_VERIFIED_WAREHOUSE_ID

        # Semantic rules should include this
        semantic_rules = plan["semantic_rules"]
        assert semantic_rules["product_38_visible_not_bypass_warehouse_blocker"] is True


class TestForbiddenEndpointsContainsStocks:
    """Test 10: forbidden endpoints 必须包含 /v2/products/stocks."""

    def test_forbidden_endpoints_contains_v2_products_stocks(self):
        """Test: forbidden_endpoints contains /v2/products/stocks."""
        plan = build_realfbs_warehouse_discovery_plan()
        forbidden = plan["forbidden_endpoints"]
        assert "/v2/products/stocks" in forbidden


class TestPricePublishImageImportMustBeForbidden:
    """Test 11: price/publish/image/product import 必须 forbidden."""

    def test_forbidden_endpoints_contains_price_endpoint(self):
        """Test: forbidden_endpoints contains price endpoint."""
        plan = build_realfbs_warehouse_discovery_plan()
        forbidden = plan["forbidden_endpoints"]
        assert "/v1/product/import/prices" in forbidden

    def test_forbidden_endpoints_contains_publish_endpoint(self):
        """Test: forbidden_endpoints contains publish/visibility endpoint."""
        plan = build_realfbs_warehouse_discovery_plan()
        forbidden = plan["forbidden_endpoints"]
        # Check visibility/publish-like endpoints
        assert "/v1/product/visibility/set" in forbidden

    def test_forbidden_endpoints_contains_image_endpoint(self):
        """Test: forbidden_endpoints contains image import endpoint."""
        plan = build_realfbs_warehouse_discovery_plan()
        forbidden = plan["forbidden_endpoints"]
        assert "/v1/product/pictures/import" in forbidden

    def test_forbidden_endpoints_contains_product_import(self):
        """Test: forbidden_endpoints contains product import endpoint."""
        plan = build_realfbs_warehouse_discovery_plan()
        forbidden = plan["forbidden_endpoints"]
        assert "/v3/product/import" in forbidden


class TestNoCredentialsRead:
    """Test 12: 不允许读取凭据."""

    def test_no_token_secret_read(self):
        """Test: safety.no_token_secret_read=True."""
        plan = build_realfbs_warehouse_discovery_plan()
        assert plan["safety"]["no_token_secret_read"] is True

    def test_no_browser_profile_read(self):
        """Test: safety.no_browser_profile_read=True."""
        plan = build_realfbs_warehouse_discovery_plan()
        assert plan["safety"]["no_browser_profile_read"] is True


class TestNoRawResponsePersist:
    """Test 13: 不允许保存 raw response."""

    def test_no_raw_response_persist(self):
        """Test: safety.no_raw_response_persist=True."""
        plan = build_realfbs_warehouse_discovery_plan()
        assert plan["safety"]["no_raw_response_persist"] is True


class TestNoRealOzonCall:
    """Test 14: 不允许真实调用 Ozon."""

    def test_actual_ozon_call_made_false(self):
        """Test: actual_ozon_call_made=False."""
        plan = build_realfbs_warehouse_discovery_plan()
        assert plan["actual_ozon_call_made"] is False

    def test_no_ozon_api_call(self):
        """Test: safety.no_ozon_api_call=True."""
        plan = build_realfbs_warehouse_discovery_plan()
        assert plan["safety"]["no_ozon_api_call"] is True


class TestNoFullCredentialsPrint:
    """Test 15: 不允许打印完整凭据."""

    def test_no_credentials_print(self):
        """Test: safety.no_credentials_print=True."""
        plan = build_realfbs_warehouse_discovery_plan()
        assert plan["safety"]["no_credentials_print"] is True


class TestOutputExplicitActualOzonCallMadeFalse:
    """Test 16: 输出必须明确 actual_ozon_call_made=false."""

    def test_output_has_actual_ozon_call_made_field(self):
        """Test: Output has actual_ozon_call_made field."""
        plan = build_realfbs_warehouse_discovery_plan()
        assert "actual_ozon_call_made" in plan
        assert plan["actual_ozon_call_made"] is False


class TestValidatePlanSafety:
    """Test validate_plan_safety function."""

    def test_valid_plan_safety(self):
        """Test: Valid plan passes safety validation."""
        plan = build_realfbs_warehouse_discovery_plan()
        result = validate_plan_safety(plan)
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_write_allowed_true_fails_safety(self):
        """Test: write_allowed=True fails safety."""
        plan = build_realfbs_warehouse_discovery_plan()
        plan["write_allowed"] = True  # Corrupt
        result = validate_plan_safety(plan)
        assert result["valid"] is False
        assert "write_allowed must be False" in result["errors"]

    def test_stock_write_allowed_true_fails_safety(self):
        """Test: stock_write_allowed=True fails safety."""
        plan = build_realfbs_warehouse_discovery_plan()
        plan["stock_write_allowed"] = True  # Corrupt
        result = validate_plan_safety(plan)
        assert result["valid"] is False
        assert "stock_write_allowed must be False" in result["errors"]

    def test_actual_ozon_call_made_true_fails_safety(self):
        """Test: actual_ozon_call_made=True fails safety."""
        plan = build_realfbs_warehouse_discovery_plan()
        plan["actual_ozon_call_made"] = True  # Corrupt
        result = validate_plan_safety(plan)
        assert result["valid"] is False
        assert "actual_ozon_call_made must be False" in result["errors"]

    def test_candidate_write_effect_true_fails_safety(self):
        """Test: Candidate source with write_effect=True fails safety."""
        plan = build_realfbs_warehouse_discovery_plan()
        # Corrupt first candidate source
        plan["candidate_sources"][0]["write_effect"] = True
        result = validate_plan_safety(plan)
        assert result["valid"] is False

    def test_ui_warehouse_verified_true_fails_safety(self):
        """Test: UI warehouse with verified_stock_write_warehouse_id=True fails safety."""
        plan = build_realfbs_warehouse_discovery_plan()
        # Corrupt first UI warehouse
        plan["ui_warehouses"][0]["verified_stock_write_warehouse_id"] = True
        result = validate_plan_safety(plan)
        assert result["valid"] is False

    def test_missing_stocks_in_forbidden_fails_safety(self):
        """Test: Missing /v2/products/stocks in forbidden fails safety."""
        plan = build_realfbs_warehouse_discovery_plan()
        # Remove stocks from forbidden
        plan["forbidden_endpoints"] = [e for e in plan["forbidden_endpoints"] if e != "/v2/products/stocks"]
        result = validate_plan_safety(plan)
        assert result["valid"] is False


class TestBuildUiWarehouseInfo:
    """Test build_ui_warehouse_info function."""

    def test_ui_warehouse_info_has_verified_false(self):
        """Test: UI warehouse info has verified_stock_write_warehouse_id=False."""
        wh = build_ui_warehouse_info(
            name="陆空",
            ui_page_id=1020005009688890,
        )
        assert wh["verified_stock_write_warehouse_id"] is False
        assert wh["ui_page_id"] == 1020005009688890

    def test_ui_warehouse_info_default_realfbs(self):
        """Test: UI warehouse info default type is realFBS."""
        wh = build_ui_warehouse_info(
            name="陆空",
            ui_page_id=1020005009688890,
        )
        assert wh["warehouse_type"] == "realFBS"


class TestBuildCandidateEndpointSource:
    """Test build_candidate_endpoint_source function."""

    def test_candidate_source_read_only(self):
        """Test: Candidate source is read-only."""
        source = build_candidate_endpoint_source(
            source_name="TEST_SOURCE",
            endpoint="/test/endpoint",
            method="POST",
            status="TEST",
        )
        assert source["read_only_effect"] is True
        assert source["write_effect"] is False


class TestPlanVersion:
    """Test plan version."""

    def test_plan_version(self):
        """Test: Plan version is v1."""
        plan = build_realfbs_warehouse_discovery_plan()
        assert plan["version"] == VERSION
        assert VERSION == "one_click_realfbs_warehouse_discovery_plan_v1"