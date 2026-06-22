# -*- coding: utf-8 -*-
"""Static checks for the collector review preview in the operator page."""
from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
MANUAL_JS = BASE_DIR / "app" / "static" / "js" / "selection-manual.js"
MANUAL_TEMPLATE = BASE_DIR / "app" / "templates" / "selection" / "manual.html"


def _manual_js() -> str:
    return MANUAL_JS.read_text(encoding="utf-8")


def _manual_template() -> str:
    return MANUAL_TEMPLATE.read_text(encoding="utf-8")


def _collector_review_preview_block() -> str:
    js = _manual_js()
    start = js.index("async function fetchCollectorReviewPreviewViewModel")
    end = js.index("async function fetchRealTestOperatorAcceptanceExportPreview")
    return js[start:end]


def test_collector_review_preview_endpoint_is_still_read_only():
    js = _manual_js()
    block = _collector_review_preview_block()

    assert "fetchCollectorReviewPreviewViewModel();" in js
    assert "/api/collection/collector-review/view-model/preview" in block
    assert "renderCollectorReviewPreviewViewModel" in block
    assert "collector-review-view-model-preview-panel" in block


def test_collector_review_preview_is_visible_operator_step():
    template = _manual_template()
    block = _collector_review_preview_block()

    assert 'id="collector-review"' in template
    assert "Collector Review（采集审核）" in template
    assert 'id="collector-review-view-model-preview-panel"' in template
    assert "没有数据时显示明确空状态" in template
    assert '<details class="collector-review-technical-details">' in block
    assert "<summary>查看采集审核详情</summary>" in block
    details_opening = block.split('<details class="collector-review-technical-details"', 1)[1].split(">", 1)[0]
    assert "open" not in details_opening


def test_collector_review_preview_keeps_technical_fields_inside_details():
    block = _collector_review_preview_block()

    for technical_field in (
        "latest_source_contract",
        "source_resolver_plan",
        "source_allowlist_contract",
        "source_resolver_dry_run_decision",
    ):
        assert technical_field in block
    assert "raw collection" in block
    assert "normalized facts" in block
    assert "source evidence" in block


def test_collector_review_preview_block_does_not_add_execution_controls():
    block = _collector_review_preview_block()
    lowered = block.lower()

    assert "<button" not in lowered
    assert "onclick=" not in lowered
    for forbidden in (
        "publish",
        "submit",
        "import",
        "reimport",
        "updateprice",
        "updatestock",
        "confirmauthorization",
        "pipeline start",
        "pipeline_start",
        "startpipeline",
    ):
        assert forbidden not in lowered
