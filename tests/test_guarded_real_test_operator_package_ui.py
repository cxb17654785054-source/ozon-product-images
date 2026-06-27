# -*- coding: utf-8 -*-
"""Static checks for guarded real-test operator package UI feature (B21)."""
from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
MANUAL_JS = BASE_DIR / "app" / "static" / "js" / "selection-manual.js"


def _manual_js() -> str:
    return MANUAL_JS.read_text(encoding="utf-8")


def _get_operator_package_block() -> str:
    """Extract the runGuardedRealTestOperatorPackage function block."""
    js = _manual_js()
    start = js.index("async function runGuardedRealTestOperatorPackage")
    try:
        end = js.index("async function runGuardedRealTestNoopPlan", start + 1)
    except ValueError:
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
    return js[start:end]


class TestGuardedRealTestOperatorPackageButtonExists:
    """Test 1: Button/action exists in JS."""

    def test_button_action_exists(self):
        """Button with data-action='run-guarded-real-test-operator-package' must exist."""
        js = _manual_js()
        assert "data-action=\"run-guarded-real-test-operator-package\"" in js

    def test_button_label_exists(self):
        """Button label '总控包预览' must exist."""
        js = _manual_js()
        assert "总控包预览" in js

    def test_button_has_onclick_handler(self):
        """Button must have onclick='runGuardedRealTestOperatorPackage(index)'."""
        js = _manual_js()
        assert "onclick=\"runGuardedRealTestOperatorPackage(index)\"" in js or "onclick=\"runGuardedRealTestOperatorPackage(${index})\"" in js

    def test_result_panel_id_exists(self):
        """Result panel ID 'guarded-real-test-operator-package-result-${index}' must exist."""
        js = _manual_js()
        assert "guarded-real-test-operator-package-result-${index}" in js


class TestEndpointStringExists:
    """Test 2: Endpoint string exists in JS."""

    def test_endpoint_path_pattern_exists(self):
        """Endpoint path '/api/listing-preflight/from-collected/' must exist."""
        js = _manual_js()
        assert "/api/listing-preflight/from-collected/" in js

    def test_endpoint_suffix_exists(self):
        """Endpoint suffix 'guarded-real-test-operator-package' must exist."""
        js = _manual_js()
        assert "guarded-real-test-operator-package" in js


class TestRequestMethodIsPost:
    """Test 3: Request method is POST."""

    def test_uses_post_method(self):
        """runGuardedRealTestOperatorPackage must use POST method."""
        block = _get_operator_package_block()
        assert "method: 'POST'" in block


class TestDefaultRequestedAction:
    """Test 4: Body includes default requested_action=FULL_REAL_TEST."""

    def test_default_action_in_body(self):
        """Request body must include requested_action: 'FULL_REAL_TEST'."""
        block = _get_operator_package_block()
        assert "requested_action: 'FULL_REAL_TEST'" in block


class TestRendererDisplaysAllFields:
    """Test 5: Renderer displays all required fields."""

    def test_package_status_displayed(self):
        """Renderer must display package_status."""
        block = _get_operator_package_block()
        assert "package_status" in block

    def test_final_decision_displayed(self):
        """Renderer must display final_decision."""
        block = _get_operator_package_block()
        assert "final_decision" in block

    def test_product_identity_displayed(self):
        """Renderer must display product_identity."""
        block = _get_operator_package_block()
        assert "product_identity" in block

    def test_summary_displayed(self):
        """Renderer must display summary."""
        block = _get_operator_package_block()
        assert "summary" in block

    def test_operator_view_displayed(self):
        """Renderer must display operator_view."""
        block = _get_operator_package_block()
        assert "operator_view" in block

    def test_blockers_displayed(self):
        """Renderer must display blockers."""
        block = _get_operator_package_block()
        assert "blockers" in block

    def test_safety_displayed(self):
        """Renderer must display safety."""
        block = _get_operator_package_block()
        assert "safety" in block

    def test_execution_allowed_displayed(self):
        """Renderer must display execution_allowed."""
        block = _get_operator_package_block()
        assert "execution_allowed" in block

    def test_ozon_api_allowed_displayed(self):
        """Renderer must display ozon_api_allowed."""
        block = _get_operator_package_block()
        assert "ozon_api_allowed" in block

    def test_real_write_allowed_displayed(self):
        """Renderer must display real_write_allowed."""
        block = _get_operator_package_block()
        assert "real_write_allowed" in block

    def test_would_call_ozon_displayed(self):
        """Renderer must display would_call_ozon."""
        block = _get_operator_package_block()
        assert "would_call_ozon" in block

    def test_would_create_card_displayed(self):
        """Renderer must display would_create_card."""
        block = _get_operator_package_block()
        assert "would_create_card" in block

    def test_would_publish_displayed(self):
        """Renderer must display would_publish."""
        block = _get_operator_package_block()
        assert "would_publish" in block

    def test_would_update_stock_displayed(self):
        """Renderer must display would_update_stock."""
        block = _get_operator_package_block()
        assert "would_update_stock" in block

    def test_would_update_price_displayed(self):
        """Renderer must display would_update_price."""
        block = _get_operator_package_block()
        assert "would_update_price" in block

    def test_would_import_images_displayed(self):
        """Renderer must display would_import_images."""
        block = _get_operator_package_block()
        assert "would_import_images" in block

    def test_what_is_ready_displayed(self):
        """Renderer must display what_is_ready."""
        block = _get_operator_package_block()
        assert "what_is_ready" in block

    def test_what_is_blocked_displayed(self):
        """Renderer must display what_is_blocked."""
        block = _get_operator_package_block()
        assert "what_is_blocked" in block

    def test_next_forbidden_actions_displayed(self):
        """Renderer must display next_forbidden_actions."""
        block = _get_operator_package_block()
        assert "next_forbidden_actions" in block


class TestNoManualAuthorizationWording:
    """Test 6: No manual authorization wording."""

    def test_no_authorization_required_in_function(self):
        """runGuardedRealTestOperatorPackage must not output authorization_required."""
        block = _get_operator_package_block()
        assert "authorization_required" not in block
        assert "operator_authorization" not in block
        assert "request_operator_authorization" not in block

    def test_no_manual_auth_chinese_terms(self):
        """Block must not contain Chinese manual auth terms."""
        block = _get_operator_package_block()
        assert "人工授权" not in block
        assert "人工确认" not in block
        assert "人工复核" not in block


class TestNoForbiddenEndpoints:
    """Test 7: No forbidden real-write endpoint strings added."""

    def test_no_stock_update_endpoint(self):
        """runGuardedRealTestOperatorPackage must not call stock update endpoint."""
        block = _get_operator_package_block()
        assert "/api/stock" not in block.lower()
        assert "/api/inventory" not in block.lower()
        assert "/update-stock" not in block.lower()

    def test_no_price_update_endpoint(self):
        """runGuardedRealTestOperatorPackage must not call price update endpoint."""
        block = _get_operator_package_block()
        assert "/api/price" not in block.lower()
        assert "/update-price" not in block.lower()

    def test_no_image_import_endpoint(self):
        """runGuardedRealTestOperatorPackage must not call image import endpoint."""
        block = _get_operator_package_block()
        assert "/api/image" not in block.lower()
        assert "/import-image" not in block.lower()

    def test_no_product_publish_endpoint(self):
        """runGuardedRealTestOperatorPackage must not call product publish endpoint."""
        block = _get_operator_package_block()
        assert "/api/publish" not in block.lower() or "guarded-real-test-operator-package" in block

    def test_no_ozon_write_endpoint(self):
        """runGuardedRealTestOperatorPackage must not call Ozon write endpoint."""
        block = _get_operator_package_block()
        assert "/api/ozon/" not in block.lower()


class TestSafetyConfirmation:
    """Test 8: Safety confirmation in UI output."""

    def test_safety_message_displayed(self):
        """Renderer must display safety message about no Ozon/DB calls."""
        block = _get_operator_package_block()
        assert "不会调用 Ozon" in block or "不会写 DB" in block

    def test_no_secret_profile_read(self):
        """runGuardedRealTestOperatorPackage must not read secrets/profile actively."""
        block = _get_operator_package_block()
        # Must not read localStorage actively
        assert "localStorage.getItem" not in block
        # browser_profile_read_allowed is displayed from API response, not read actively
        assert "browser_profile" not in block or "browser_profile_read_allowed" in block
        # Must not read .env files
        assert ".env" not in block


class TestReadOnlyWording:
    """Test 9: Wording makes clear it's read-only."""

    def test_read_only_indicator(self):
        """Renderer must indicate package is read-only."""
        block = _get_operator_package_block()
        assert "只读" in block or "execution_allowed" in block


class TestOperatorViewFields:
    """Test 10: Operator view fields are rendered."""

    def test_next_allowed_action_displayed(self):
        """Renderer must display next_allowed_system_action."""
        block = _get_operator_package_block()
        assert "next_allowed_system_action" in block

    def test_warnings_displayed(self):
        """Renderer must display warnings."""
        block = _get_operator_package_block()
        assert "warnings" in block


class TestProductIdentityFields:
    """Test 11: Product identity fields are rendered."""

    def test_offer_id_displayed(self):
        """Renderer must display offer_id."""
        block = _get_operator_package_block()
        assert "offer_id" in block

    def test_ozon_product_id_displayed(self):
        """Renderer must display ozon_product_id."""
        block = _get_operator_package_block()
        assert "ozon_product_id" in block

    def test_sku_displayed(self):
        """Renderer must display sku."""
        block = _get_operator_package_block()
        assert "sku" in block

    def test_real_state_status_displayed(self):
        """Renderer must display real_state_status."""
        block = _get_operator_package_block()
        assert "real_state_status" in block


class TestSummaryFields:
    """Test 12: Summary fields are rendered."""

    def test_quality_status_displayed(self):
        """Renderer must display quality_status."""
        block = _get_operator_package_block()
        assert "quality_status" in block

    def test_image_status_displayed(self):
        """Renderer must display image_status."""
        block = _get_operator_package_block()
        assert "image_status" in block

    def test_image_gate_status_displayed(self):
        """Renderer must display image_gate_status."""
        block = _get_operator_package_block()
        assert "image_gate_status" in block

    def test_card_publish_status_displayed(self):
        """Renderer must display card_publish_status."""
        block = _get_operator_package_block()
        assert "card_publish_status" in block

    def test_sellable_release_status_displayed(self):
        """Renderer must display sellable_release_status."""
        block = _get_operator_package_block()
        assert "sellable_release_status" in block

    def test_noop_plan_status_displayed(self):
        """Renderer must display noop_plan_status."""
        block = _get_operator_package_block()
        assert "noop_plan_status" in block

    def test_real_execution_readiness_status_displayed(self):
        """Renderer must display real_execution_readiness_status."""
        block = _get_operator_package_block()
        assert "real_execution_readiness_status" in block


class TestSafetyFlagsRendered:
    """Test 13: All safety flags are rendered."""

    def test_db_write_allowed_displayed(self):
        """Renderer must display db_write_allowed."""
        block = _get_operator_package_block()
        assert "db_write_allowed" in block

    def test_network_calls_allowed_displayed(self):
        """Renderer must display network_calls_allowed."""
        block = _get_operator_package_block()
        assert "network_calls_allowed" in block

    def test_provider_calls_allowed_displayed(self):
        """Renderer must display provider_calls_allowed."""
        block = _get_operator_package_block()
        assert "provider_calls_allowed" in block

    def test_secret_read_allowed_displayed(self):
        """Renderer must display secret_read_allowed."""
        block = _get_operator_package_block()
        assert "secret_read_allowed" in block

    def test_browser_profile_read_allowed_displayed(self):
        """Renderer must display browser_profile_read_allowed."""
        block = _get_operator_package_block()
        assert "browser_profile_read_allowed" in block
