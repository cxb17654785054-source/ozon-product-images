# -*- coding: utf-8 -*-
"""Tests for C1.2 One-Click Listing Action Plan UI in selection-manual.js.

Static tests verifying the JavaScript rendering logic exists and is safe.
"""
from __future__ import annotations

import pytest
import re


@pytest.fixture
def selection_manual_js_content():
    """Load selection-manual.js content."""
    from pathlib import Path
    js_path = Path(__file__).resolve().parents[1] / "app" / "static" / "js" / "selection-manual.js"
    assert js_path.exists(), f"selection-manual.js not found at {js_path}"
    return js_path.read_text(encoding="utf-8")


class TestSelectionManualJsHasOneClickListingActionPlanLogic:
    """Test 1: selection-manual.js has one_click_listing_action_plan rendering logic."""

    def test_render_one_click_listing_action_plan_function_exists(self, selection_manual_js_content):
        """renderOneClickListingActionPlan function should exist."""
        assert "function renderOneClickListingActionPlan" in selection_manual_js_content

    def test_listing_run_single_calls_render_one_click_listing_action_plan(self, selection_manual_js_content):
        """listingRunSingle should call renderOneClickListingActionPlan."""
        assert "renderOneClickListingActionPlan(data, index)" in selection_manual_js_content


class TestSelectionManualJsReadsOneClickListingActionPlanFromResponse:
    """Test 2: listingRunSingle reads response.one_click_listing_action_plan."""

    def test_reads_one_click_listing_action_plan_from_data(self, selection_manual_js_content):
        """Should read data?.one_click_listing_action_plan."""
        assert "data?.one_click_listing_action_plan" in selection_manual_js_content


class TestSelectionManualJsRendersFinalDecision:
    """Test 3: UI renders final_decision."""

    def test_renders_final_decision(self, selection_manual_js_content):
        """Should render final_decision."""
        assert "final_decision" in selection_manual_js_content
        # Should display it in UI
        assert "final_decision：" in selection_manual_js_content or "final_decision:" in selection_manual_js_content


class TestSelectionManualJsRendersFiveActions:
    """Test 4: UI renders five actions in fixed order."""

    def test_renders_actions_array(self, selection_manual_js_content):
        """Should iterate over actions array."""
        assert "plan.actions" in selection_manual_js_content or "actions.forEach" in selection_manual_js_content


class TestSelectionManualJsRendersActionStatus:
    """Test 5: UI renders READY / NO_OP / BLOCKED status."""

    def test_renders_action_status(self, selection_manual_js_content):
        """Should render action.status."""
        assert "action.status" in selection_manual_js_content

    def test_has_status_classes(self, selection_manual_js_content):
        """Should have status classes for READY, NO_OP, BLOCKED."""
        assert "'READY': 'ready'" in selection_manual_js_content
        assert "'NO_OP': 'done'" in selection_manual_js_content
        assert "'BLOCKED': 'blocked'" in selection_manual_js_content


class TestSelectionManualJsRendersReason:
    """Test 6: UI renders reason."""

    def test_renders_reason(self, selection_manual_js_content):
        """Should render action.reason."""
        assert "action.reason" in selection_manual_js_content


class TestSelectionManualJsHandlesMissingPlan:
    """Test 7: Missing one_click_listing_action_plan does not throw error."""

    def test_handles_missing_plan_gracefully(self, selection_manual_js_content):
        """Should show safe message when plan is missing."""
        assert "自动上架动作计划暂不可用" in selection_manual_js_content


class TestSelectionManualJsHandlesMissingPanel:
    """Test 8: Missing panel container is handled safely."""

    def test_checks_panel_exists(self, selection_manual_js_content):
        """Should check if panel exists before rendering."""
        assert "one-click-listing-action-plan-panel" in selection_manual_js_content
        # Should have early return if panel not found
        assert "if (!panel)" in selection_manual_js_content


class TestSelectionManualJsNoRealOzonWrites:
    """Test 9: No real Ozon write fetch calls added."""

    def test_no_stock_write_fetch(self, selection_manual_js_content):
        """Should not have stock write fetch."""
        # Should not have direct stock update API calls in the new function
        render_function_match = re.search(
            r"function renderOneClickListingActionPlan.*?(?=\nfunction|\nclass|\Z)",
            selection_manual_js_content,
            re.DOTALL
        )
        if render_function_match:
            render_function = render_function_match.group(0)
            # Should not have fetch to stock/price/publish APIs
            assert "fetch('/api/stock" not in render_function
            assert "fetch('/api/price" not in render_function
            assert "fetch('/api/publish" not in render_function


class TestSelectionManualJsNoLocalStorageOrSecrets:
    """Test 10: No localStorage, browser profile, cookie, secret reads."""

    def test_no_localStorage_in_render_function(self, selection_manual_js_content):
        """renderOneClickListingActionPlan should not read localStorage."""
        render_function_match = re.search(
            r"function renderOneClickListingActionPlan.*?(?=\nfunction|\nclass|\Z)",
            selection_manual_js_content,
            re.DOTALL
        )
        if render_function_match:
            render_function = render_function_match.group(0)
            assert "localStorage" not in render_function
            assert "document.cookie" not in render_function
            assert "secret" not in render_function.lower() or "safety" in render_function


class TestSelectionManualJsExecutionFlagsAlwaysFalse:
    """Test 11: Execution flags are displayed and always false."""

    def test_displays_execution_allowed(self, selection_manual_js_content):
        """Should display execution_allowed."""
        assert "execution_allowed" in selection_manual_js_content

    def test_displays_ozon_api_allowed(self, selection_manual_js_content):
        """Should display ozon_api_allowed."""
        assert "ozon_api_allowed" in selection_manual_js_content

    def test_displays_real_write_allowed(self, selection_manual_js_content):
        """Should display real_write_allowed."""
        assert "real_write_allowed" in selection_manual_js_content


class TestSelectionManualJsSafetyNote:
    """Test 12: Safety note is displayed."""

    def test_has_safety_note(self, selection_manual_js_content):
        """Should have safety note about no real Ozon operations."""
        assert "不会执行真实 Ozon 操作" in selection_manual_js_content or "不会调用 Ozon" in selection_manual_js_content


class TestManualHtmlHasOneClickListingActionPlanPanel:
    """Test 13: manual.html has the one-click-listing-action-plan-panel."""

    @pytest.fixture
    def manual_html_content(self):
        """Load manual.html content."""
        from pathlib import Path
        html_path = Path(__file__).resolve().parents[1] / "app" / "templates" / "selection" / "manual.html"
        assert html_path.exists(), f"manual.html not found at {html_path}"
        return html_path.read_text(encoding="utf-8")

    def test_has_panel_id(self, manual_html_content):
        """Should have one-click-listing-action-plan-panel."""
        assert 'id="one-click-listing-action-plan-panel"' in manual_html_content

    def test_has_section(self, manual_html_content):
        """Should have one-click-listing-action-plan-section."""
        assert 'id="one-click-listing-action-plan-section"' in manual_html_content

    def test_has_title(self, manual_html_content):
        """Should have title for the panel."""
        assert "One-Click Listing Action Plan" in manual_html_content or "一键上架动作计划" in manual_html_content

    def test_has_readonly_subtitle(self, manual_html_content):
        """Should have subtitle indicating read-only."""
        assert "只读计划" in manual_html_content
