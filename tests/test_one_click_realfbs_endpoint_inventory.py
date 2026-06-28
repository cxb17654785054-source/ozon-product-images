# -*- coding: utf-8 -*-
"""Tests for C9-K.1: realFBS / crossborder read-only endpoint static inventory.

This test module validates:
1. 本模块不能 import OzonAPIClient（除非只是字符串静态盘点，不能实例化）
2. 不能读取 .env / secret / token
3. actual_ozon_call_made=false
4. stock_write_allowed=false
5. UI page ID 1020005009688890 不能标记为 verified stock warehouse_id
6. UI page ID 1020005009700530 不能标记为 verified stock warehouse_id
7. /v2/products/stocks 必须 forbidden
8. price/publish/image/product import 必须 forbidden
9. /v2/product/info/stocks-by-warehouse/fbs 只能标记为 candidate，不能标记 ready
10. Product 38 可见不能绕过 warehouse blocker
11. Client ID 对齐不能绕过 warehouse blocker
12. 不允许保存 raw response
13. 不允许打印完整凭据
14. 库存链路继续 BLOCKED

SAFETY: This test module does NOT:
- Call real Ozon API
- Read credentials
- Write to any endpoint
"""
import pytest

from app.services.one_click_realfbs_endpoint_inventory import (
    VERSION,
    KNOWN_UI_WAREHOUSES,
    INVENTORY_TARGETS,
    FORBIDDEN_WRITE_ENDPOINTS,
    build_endpoint_inventory_entry,
    build_static_endpoint_inventory,
    validate_inventory_safety,
)


class TestNoOzonApiClientImport:
    """Test 1: 本模块不能 import OzonAPIClient."""

    def test_ozon_api_client_not_imported(self):
        """Test: ozon_api_client_imported=False."""
        inventory = build_static_endpoint_inventory()
        assert inventory["ozon_api_client_imported"] is False

    def test_ozon_api_client_not_instantiated(self):
        """Test: ozon_api_client_instantiated=False."""
        inventory = build_static_endpoint_inventory()
        assert inventory["ozon_api_client_instantiated"] is False

    def test_safety_no_ozon_api_client_import(self):
        """Test: safety.no_ozon_api_client_import=True."""
        inventory = build_static_endpoint_inventory()
        assert inventory["safety"]["no_ozon_api_client_import"] is True


class TestNoCredentialsRead:
    """Test 2: 不能读取 .env / secret / token."""

    def test_credentials_read_false(self):
        """Test: credentials_read=False."""
        inventory = build_static_endpoint_inventory()
        assert inventory["credentials_read"] is False

    def test_no_token_secret_read(self):
        """Test: safety.no_token_secret_read=True."""
        inventory = build_static_endpoint_inventory()
        assert inventory["safety"]["no_token_secret_read"] is True


class TestActualOzonCallMadeFalse:
    """Test 3: actual_ozon_call_made=false."""

    def test_actual_ozon_call_made_false(self):
        """Test: actual_ozon_call_made=False."""
        inventory = build_static_endpoint_inventory()
        assert inventory["actual_ozon_call_made"] is False

    def test_safety_no_ozon_api_call(self):
        """Test: safety.no_ozon_api_call=True."""
        inventory = build_static_endpoint_inventory()
        assert inventory["safety"]["no_ozon_api_call"] is True


class TestStockWriteAllowedFalse:
    """Test 4: stock_write_allowed=false."""

    def test_stock_write_allowed_false(self):
        """Test: stock_write_allowed=False."""
        inventory = build_static_endpoint_inventory()
        assert inventory["stock_write_allowed"] is False


class TestUiPageId1020005009688890NotVerified:
    """Test 5: UI page ID 1020005009688890 不能标记为 verified stock warehouse_id."""

    def test_ui_page_id_1020005009688890_not_verified(self):
        """Test: UI page ID 1020005009688890 has verified_stock_write_warehouse_id=False."""
        inventory = build_static_endpoint_inventory()
        for wh in inventory["known_ui_warehouses"]:
            if wh["ui_page_id"] == 1020005009688890:
                assert wh["verified_stock_write_warehouse_id"] is False


class TestUiPageId1020005009700530NotVerified:
    """Test 6: UI page ID 1020005009700530 不能标记为 verified stock warehouse_id."""

    def test_ui_page_id_1020005009700530_not_verified(self):
        """Test: UI page ID 1020005009700530 has verified_stock_write_warehouse_id=False."""
        inventory = build_static_endpoint_inventory()
        for wh in inventory["known_ui_warehouses"]:
            if wh["ui_page_id"] == 1020005009700530:
                assert wh["verified_stock_write_warehouse_id"] is False


class TestV2ProductsStocksForbidden:
    """Test 7: /v2/products/stocks 必须 forbidden."""

    def test_v2_products_stocks_in_forbidden(self):
        """Test: /v2/products/stocks in forbidden_endpoints."""
        inventory = build_static_endpoint_inventory()
        assert "/v2/products/stocks" in inventory["forbidden_endpoints"]

    def test_v2_products_stocks_endpoint_status_forbidden(self):
        """Test: /v2/products/stocks endpoint status is FORBIDDEN_WRITE_ENDPOINT."""
        inventory = build_static_endpoint_inventory()
        for entry in inventory["endpoint_inventory"]:
            if entry["endpoint"] == "/v2/products/stocks":
                assert entry["status"] == "FORBIDDEN_WRITE_ENDPOINT"
                assert entry["write_effect"] is True


class TestPricePublishImageImportForbidden:
    """Test 8: price/publish/image/product import 必须 forbidden."""

    def test_price_endpoint_forbidden(self):
        """Test: price endpoint in forbidden_endpoints."""
        inventory = build_static_endpoint_inventory()
        assert "/v1/product/import/prices" in inventory["forbidden_endpoints"]

    def test_product_import_forbidden(self):
        """Test: product import in forbidden_endpoints."""
        inventory = build_static_endpoint_inventory()
        assert "/v3/product/import" in inventory["forbidden_endpoints"]

    def test_image_import_forbidden(self):
        """Test: image import in forbidden_endpoints."""
        inventory = build_static_endpoint_inventory()
        assert "/v1/product/pictures/import" in inventory["forbidden_endpoints"]


class TestStocksByWarehouseFbsCandidateNotReady:
    """Test 9: /v2/product/info/stocks-by-warehouse/fbs 只能标记为 candidate，不能标记 ready."""

    def test_stocks_by_warehouse_fbs_is_candidate(self):
        """Test: /v2/product/info/stocks-by-warehouse/fbs is candidate, not ready."""
        inventory = build_static_endpoint_inventory()
        for entry in inventory["endpoint_inventory"]:
            if entry["endpoint"] == "/v2/product/info/stocks-by-warehouse/fbs":
                assert "CANDIDATE" in entry["status"]
                assert entry["write_effect"] is False
                assert entry["read_only_effect"] is True

    def test_candidate_next_probe_is_stocks_by_warehouse_fbs(self):
        """Test: candidate_next_probe is /v2/product/info/stocks-by-warehouse/fbs."""
        inventory = build_static_endpoint_inventory()
        assert inventory["candidate_next_probe"]["endpoint"] == "/v2/product/info/stocks-by-warehouse/fbs"
        assert inventory["candidate_next_probe"]["status"] == "NEEDS_PAYLOAD_CONTRACT_CONFIRMATION"


class TestProduct38VisibleNotBypassWarehouseBlocker:
    """Test 10: Product 38 可见不能绕过 warehouse blocker."""

    def test_product_38_visible_not_bypass(self):
        """Test: Product 38 visible does not bypass warehouse blocker."""
        inventory = build_static_endpoint_inventory()
        semantic_rules = inventory["semantic_rules"]
        assert semantic_rules["product_38_visible_not_bypass_warehouse_blocker"] is True


class TestClientIdMatchesNotBypassWarehouseBlocker:
    """Test 11: Client ID 对齐不能绕过 warehouse blocker."""

    def test_client_id_matches_not_bypass(self):
        """Test: Client ID matches does not bypass warehouse blocker."""
        inventory = build_static_endpoint_inventory()
        semantic_rules = inventory["semantic_rules"]
        assert semantic_rules["client_id_matches_not_bypass_warehouse_blocker"] is True


class TestNoRawResponsePersist:
    """Test 12: 不允许保存 raw response."""

    def test_raw_response_persisted_false(self):
        """Test: raw_response_persisted=False."""
        inventory = build_static_endpoint_inventory()
        assert inventory["raw_response_persisted"] is False

    def test_safety_no_raw_response_persist(self):
        """Test: safety.no_raw_response_persist=True."""
        inventory = build_static_endpoint_inventory()
        assert inventory["safety"]["no_raw_response_persist"] is True


class TestNoCredentialsPrint:
    """Test 13: 不允许打印完整凭据."""

    def test_no_credentials_print(self):
        """Test: safety.no_credentials_print=True."""
        inventory = build_static_endpoint_inventory()
        assert inventory["safety"]["no_credentials_print"] is True


class TestInventoryBlocked:
    """Test 14: 库存链路继续 BLOCKED."""

    def test_final_decision_blocked(self):
        """Test: final_decision is BLOCKED."""
        inventory = build_static_endpoint_inventory()
        assert "BLOCKED" in inventory["final_decision"]

    def test_semantic_rules_inventory_blocked(self):
        """Test: semantic_rules.inventory_blocked=True."""
        inventory = build_static_endpoint_inventory()
        assert inventory["semantic_rules"]["inventory_blocked"] is True


class TestValidateInventorySafety:
    """Test validate_inventory_safety function."""

    def test_valid_inventory_safety(self):
        """Test: Valid inventory passes safety validation."""
        inventory = build_static_endpoint_inventory()
        result = validate_inventory_safety(inventory)
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_actual_ozon_call_made_true_fails_safety(self):
        """Test: actual_ozon_call_made=True fails safety."""
        inventory = build_static_endpoint_inventory()
        inventory["actual_ozon_call_made"] = True  # Corrupt
        result = validate_inventory_safety(inventory)
        assert result["valid"] is False
        assert "actual_ozon_call_made must be False" in result["errors"]

    def test_stock_write_allowed_true_fails_safety(self):
        """Test: stock_write_allowed=True fails safety."""
        inventory = build_static_endpoint_inventory()
        inventory["stock_write_allowed"] = True  # Corrupt
        result = validate_inventory_safety(inventory)
        assert result["valid"] is False
        assert "stock_write_allowed must be False" in result["errors"]

    def test_credentials_read_true_fails_safety(self):
        """Test: credentials_read=True fails safety."""
        inventory = build_static_endpoint_inventory()
        inventory["credentials_read"] = True  # Corrupt
        result = validate_inventory_safety(inventory)
        assert result["valid"] is False
        assert "credentials_read must be False" in result["errors"]

    def test_ozon_api_client_imported_true_fails_safety(self):
        """Test: ozon_api_client_imported=True fails safety."""
        inventory = build_static_endpoint_inventory()
        inventory["ozon_api_client_imported"] = True  # Corrupt
        result = validate_inventory_safety(inventory)
        assert result["valid"] is False
        assert "ozon_api_client_imported must be False" in result["errors"]

    def test_ui_warehouse_verified_true_fails_safety(self):
        """Test: UI warehouse with verified_stock_write_warehouse_id=True fails safety."""
        inventory = build_static_endpoint_inventory()
        # Corrupt first UI warehouse
        inventory["known_ui_warehouses"][0]["verified_stock_write_warehouse_id"] = True
        result = validate_inventory_safety(inventory)
        assert result["valid"] is False

    def test_missing_stocks_in_forbidden_fails_safety(self):
        """Test: Missing /v2/products/stocks in forbidden fails safety."""
        inventory = build_static_endpoint_inventory()
        # Remove stocks from forbidden
        inventory["forbidden_endpoints"] = [e for e in inventory["forbidden_endpoints"] if e != "/v2/products/stocks"]
        result = validate_inventory_safety(inventory)
        assert result["valid"] is False


class TestBuildEndpointInventoryEntry:
    """Test build_endpoint_inventory_entry function."""

    def test_endpoint_entry_defaults_read_only(self):
        """Test: Endpoint entry defaults to read-only."""
        entry = build_endpoint_inventory_entry(
            endpoint="/test/endpoint",
        )
        assert entry["read_only_effect"] is True
        assert entry["write_effect"] is False

    def test_endpoint_entry_forbidden_write(self):
        """Test: Forbidden write endpoint has write_effect=True."""
        entry = build_endpoint_inventory_entry(
            endpoint="/v2/products/stocks",
            read_only_effect=False,
            write_effect=True,
            status="FORBIDDEN_WRITE_ENDPOINT",
        )
        assert entry["write_effect"] is True


class TestKnownUiWarehouses:
    """Test known UI warehouses."""

    def test_known_ui_warehouses_count(self):
        """Test: Known UI warehouses count is 2."""
        assert len(KNOWN_UI_WAREHOUSES) == 2

    def test_known_ui_warehouses_both_realfbs(self):
        """Test: Both known UI warehouses are realFBS."""
        for wh in KNOWN_UI_WAREHOUSES:
            assert wh["type"] == "realFBS"

    def test_known_ui_warehouses_both_not_verified(self):
        """Test: Both known UI warehouses have verified_stock_write_warehouse_id=False."""
        inventory = build_static_endpoint_inventory()
        for wh in inventory["known_ui_warehouses"]:
            assert wh["verified_stock_write_warehouse_id"] is False


class TestInventoryTargets:
    """Test inventory targets."""

    def test_inventory_targets_contains_stocks_by_warehouse(self):
        """Test: Inventory targets contains /v2/product/info/stocks-by-warehouse/fbs."""
        assert "/v2/product/info/stocks-by-warehouse/fbs" in INVENTORY_TARGETS

    def test_inventory_targets_contains_v4_product_info_stocks(self):
        """Test: Inventory targets contains /v4/product/info/stocks."""
        assert "/v4/product/info/stocks" in INVENTORY_TARGETS

    def test_inventory_targets_contains_warehouse_list(self):
        """Test: Inventory targets contains /v2/warehouse/list."""
        assert "/v2/warehouse/list" in INVENTORY_TARGETS


class TestInventoryVersion:
    """Test inventory version."""

    def test_inventory_version(self):
        """Test: Inventory version is v1."""
        inventory = build_static_endpoint_inventory()
        assert inventory["version"] == VERSION
        assert VERSION == "one_click_realfbs_endpoint_inventory_v1"