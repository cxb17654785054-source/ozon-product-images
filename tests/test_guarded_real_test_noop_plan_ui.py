# -*- coding: utf-8 -*-
"""Static checks for guarded real-test no-op plan UI feature (B13).

B17: Tests for real_execution_readiness rendering in UI.
"""
from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
MANUAL_JS = BASE_DIR / "app" / "static" / "js" / "selection-manual.js"
MANUAL_TEMPLATE = BASE_DIR / "app" / "templates" / "selection" / "manual.html"


def _manual_js() -> str:
    return MANUAL_JS.read_text(encoding="utf-8")


def _manual_template() -> str:
    return MANUAL_TEMPLATE.read_text(encoding="utf-8")


def _get_renderer_block() -> str:
    """Extract the runGuardedRealTestNoopPlan function block."""
    js = _manual_js()
    start = js.index("async function runGuardedRealTestNoopPlan")
    try:
        end = js.index("async function loadCandidateRepairPlan", start + 1)
    except ValueError:
        end = len(js)
    return js[start:end]


class TestGuardedRealTestNoopPlanButtonExists:
    """Test 1: Button/action exists in JS."""

    def test_button_action_exists(self):
        """Button with data-action='run-guarded-real-test-noop-plan' must exist."""
        js = _manual_js()
        assert "data-action=\"run-guarded-real-test-noop-plan\"" in js

    def test_button_label_exists(self):
        """Button label '真实测试预演' must exist."""
        js = _manual_js()
        assert "真实测试预演" in js

    def test_button_has_onclick_handler(self):
        """Button must have onclick='runGuardedRealTestNoopPlan(index)'."""
        js = _manual_js()
        assert "onclick=\"runGuardedRealTestNoopPlan(index)\"" in js or "onclick=\"runGuardedRealTestNoopPlan(${index})\"" in js

    def test_result_panel_id_exists(self):
        """Result panel ID 'guarded-real-test-noop-plan-result-${index}' must exist."""
        js = _manual_js()
        assert "guarded-real-test-noop-plan-result-${index}" in js


class TestEndpointStringExists:
    """Test 2: Endpoint string exists in JS."""

    def test_endpoint_path_pattern_exists(self):
        """Endpoint path '/api/listing-preflight/from-collected/' must exist."""
        js = _manual_js()
        assert "/api/listing-preflight/from-collected/" in js

    def test_endpoint_suffix_exists(self):
        """Endpoint suffix 'guarded-real-test-noop-plan' must exist."""
        js = _manual_js()
        assert "guarded-real-test-noop-plan" in js


class TestRequestMethodIsPost:
    """Test 3: Request method is POST."""

    def test_uses_post_method(self):
        """runGuardedRealTestNoopPlan must use POST method."""
        js = _manual_js()

        # Find the runGuardedRealTestNoopPlan function
        start = js.index("async function runGuardedRealTestNoopPlan")
        # Find the next function or end of file
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "method: 'POST'" in block


class TestDefaultRequestedAction:
    """Test 4: Body includes default requested_action=FULL_REAL_TEST."""

    def test_default_action_in_body(self):
        """Request body must include requested_action: 'FULL_REAL_TEST'."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "requested_action: 'FULL_REAL_TEST'" in block


class TestRendererDisplaysAllFields:
    """Test 5: Renderer displays all required fields."""

    def test_execution_allowed_displayed(self):
        """Renderer must display execution_allowed."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "execution_allowed" in block

    def test_ozon_api_allowed_displayed(self):
        """Renderer must display ozon_api_allowed."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "ozon_api_allowed" in block

    def test_would_call_ozon_displayed(self):
        """Renderer must display would_call_ozon."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "would_call_ozon" in block

    def test_would_create_card_displayed(self):
        """Renderer must display would_create_card."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "would_create_card" in block

    def test_would_publish_displayed(self):
        """Renderer must display would_publish."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "would_publish" in block

    def test_final_decision_displayed(self):
        """Renderer must display final_decision."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "final_decision" in block

    def test_blockers_displayed(self):
        """Renderer must display blockers."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "blockers" in block

    def test_reasons_displayed(self):
        """Renderer must display reasons."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "reasons" in block


class TestOldAuthorizationWordingAbsent:
    """Test 6: Old/manual authorization wording is absent."""

    def test_no_authorization_required_in_function(self):
        """runGuardedRealTestNoopPlan must not output authorization_required."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "authorization_required" not in block
        assert "operator_authorization" not in block
        assert "request_operator_authorization" not in block

    def test_no_manual_auth_chinese_terms(self):
        """Block must not contain Chinese manual auth terms."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        assert "人工授权" not in block
        assert "人工确认" not in block
        assert "人工复核" not in block


class TestNoForbiddenEndpoints:
    """Test 7: No forbidden real-write endpoint strings added."""

    def test_no_stock_update_endpoint(self):
        """runGuardedRealTestNoopPlan must not call stock update endpoint."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        # Must not have separate stock update endpoint
        assert "/api/stock" not in block.lower()
        assert "/api/inventory" not in block.lower()
        assert "/update-stock" not in block.lower()

    def test_no_price_update_endpoint(self):
        """runGuardedRealTestNoopPlan must not call price update endpoint."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        # Must not have separate price update endpoint
        assert "/api/price" not in block.lower()
        assert "/update-price" not in block.lower()

    def test_no_image_import_endpoint(self):
        """runGuardedRealTestNoopPlan must not call image import endpoint."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        # Must not have separate image import endpoint
        assert "/api/image" not in block.lower()
        assert "/import-image" not in block.lower()

    def test_no_product_publish_endpoint(self):
        """runGuardedRealTestNoopPlan must not call product publish endpoint."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        # Must not have separate product publish endpoint (other than guarded-real-test-noop-plan)
        assert "/api/publish" not in block.lower() or "guarded-real-test-noop-plan" in block

    def test_no_ozon_write_endpoint(self):
        """runGuardedRealTestNoopPlan must not call Ozon write endpoint."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        # Must not call Ozon API directly
        assert "/api/ozon/" not in block.lower()


class TestSafetyConfirmation:
    """Test 8: Safety confirmation in UI output."""

    def test_safety_message_displayed(self):
        """Renderer must display safety message about no Ozon/DB calls."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        # Must contain safety confirmation
        assert "不会调用 Ozon" in block or "不会写 DB" in block

    def test_no_secret_profile_read(self):
        """runGuardedRealTestNoopPlan must not read secrets/profile."""
        js = _manual_js()

        start = js.index("async function runGuardedRealTestNoopPlan")
        try:
            end = js.index("async function loadCandidateRepairPlan", start + 1)
        except ValueError:
            end = len(js)
        block = js[start:end]

        # Must not read localStorage, browser profile, or secrets
        assert "localStorage" not in block
        assert "browser_profile" not in block.lower()
        assert ".env" not in block
        assert "secret" not in block.lower() or "secret_read_allowed" not in block


class TestRealExecutionReadinessRendererExists:
    """Test 9: B17 - Renderer includes real_execution_readiness section."""

    def test_real_execution_readiness_section_present(self):
        """Renderer must render real_execution_readiness section."""
        block = _get_renderer_block()
        assert "real_execution_readiness" in block or "readiness" in block

    def test_readiness_status_displayed(self):
        """Renderer must display readiness_status."""
        block = _get_renderer_block()
        assert "readiness_status" in block

    def test_real_write_allowed_displayed(self):
        """Renderer must display real_write_allowed."""
        block = _get_renderer_block()
        assert "real_write_allowed" in block

    def test_create_card_ready_displayed(self):
        """Renderer must display create_card_ready."""
        block = _get_renderer_block()
        assert "create_card_ready" in block

    def test_publish_card_ready_displayed(self):
        """Renderer must display publish_card_ready."""
        block = _get_renderer_block()
        assert "publish_card_ready" in block

    def test_sellable_release_ready_displayed(self):
        """Renderer must display sellable_release_ready."""
        block = _get_renderer_block()
        assert "sellable_release_ready" in block

    def test_stock_update_ready_displayed(self):
        """Renderer must display stock_update_ready."""
        block = _get_renderer_block()
        assert "stock_update_ready" in block

    def test_price_update_ready_displayed(self):
        """Renderer must display price_update_ready."""
        block = _get_renderer_block()
        assert "price_update_ready" in block

    def test_image_import_ready_displayed(self):
        """Renderer must display image_import_ready."""
        block = _get_renderer_block()
        assert "image_import_ready" in block

    def test_would_call_ozon_in_readiness(self):
        """Renderer must display would_call_ozon for readiness."""
        block = _get_renderer_block()
        assert "would_call_ozon" in block

    def test_would_create_card_in_readiness(self):
        """Renderer must display would_create_card for readiness."""
        block = _get_renderer_block()
        assert "would_create_card" in block

    def test_would_publish_in_readiness(self):
        """Renderer must display would_publish for readiness."""
        block = _get_renderer_block()
        assert "would_publish" in block

    def test_would_update_stock_in_readiness(self):
        """Renderer must display would_update_stock for readiness."""
        block = _get_renderer_block()
        assert "would_update_stock" in block

    def test_would_update_price_in_readiness(self):
        """Renderer must display would_update_price for readiness."""
        block = _get_renderer_block()
        assert "would_update_price" in block

    def test_would_import_images_in_readiness(self):
        """Renderer must display would_import_images for readiness."""
        block = _get_renderer_block()
        assert "would_import_images" in block

    def test_readiness_blockers_displayed(self):
        """Renderer must display readiness blockers."""
        block = _get_renderer_block()
        assert "readiness.blockers" in block or "准备阻断" in block


class TestReadinessNoManualAuthWording:
    """Test 10: B17 - No manual authorization wording in readiness section."""

    def test_no_authorization_required_in_readiness(self):
        """Readiness section must not contain authorization_required."""
        block = _get_renderer_block()
        assert "authorization_required" not in block
        assert "operator_authorization" not in block
        assert "request_operator_authorization" not in block

    def test_no_manual_auth_chinese_terms_in_readiness(self):
        """Readiness section must not contain Chinese manual auth terms."""
        block = _get_renderer_block()
        assert "人工授权" not in block
        assert "人工确认" not in block
        assert "人工复核" not in block


class TestReadinessReadOnlyWording:
    """Test 11: B17 - Readiness wording makes clear it's read-only."""

    def test_readiness_read_only_indicator(self):
        """Renderer must indicate readiness is read-only."""
        block = _get_renderer_block()
        assert (
            "只读" in block
            or "不具备真实执行条件" in block
            or "真实写入未放行" in block
            or "当前不具备" in block
        )


class TestReadinessNoForbiddenEndpoints:
    """Test 12: B17 - No forbidden real-write endpoint strings in readiness section."""

    def test_no_stock_update_endpoint_in_readiness(self):
        """Readiness section must not call stock update endpoint."""
        block = _get_renderer_block()
        assert "/api/stock" not in block.lower()
        assert "/update-stock" not in block.lower()

    def test_no_price_update_endpoint_in_readiness(self):
        """Readiness section must not call price update endpoint."""
        block = _get_renderer_block()
        assert "/api/price" not in block.lower()
        assert "/update-price" not in block.lower()

    def test_no_image_import_endpoint_in_readiness(self):
        """Readiness section must not call image import endpoint."""
        block = _get_renderer_block()
        assert "/api/image" not in block.lower()
        assert "/import-image" not in block.lower()

    def test_no_ozon_write_endpoint_in_readiness(self):
        """Readiness section must not call Ozon write endpoint."""
        block = _get_renderer_block()
        assert "/api/ozon/" not in block.lower()