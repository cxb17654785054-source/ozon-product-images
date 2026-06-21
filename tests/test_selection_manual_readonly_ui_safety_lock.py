# -*- coding: utf-8 -*-
"""Safety regression lock for read-only queue and collector preview UI."""
from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
MANUAL_JS = BASE_DIR / "app" / "static" / "js" / "selection-manual.js"
MANUAL_TEMPLATE = BASE_DIR / "app" / "templates" / "selection" / "manual.html"


EXECUTION_KEYWORDS = (
    "publish",
    "submit",
    "import",
    "reimport",
    "updatePrice",
    "updateStock",
    "confirmAuthorization",
    "startPipeline",
    "runPipeline",
    "collectNow",
    "triggerCollection",
    "ozonWrite",
    "dbWrite",
)


def _manual_js() -> str:
    return MANUAL_JS.read_text(encoding="utf-8")


def _manual_template() -> str:
    return MANUAL_TEMPLATE.read_text(encoding="utf-8")


def _between(text: str, start_marker: str, end_marker: str) -> str:
    start = text.index(start_marker)
    end = text.index(end_marker, start)
    return text[start:end]


def _readonly_view_model_blocks() -> str:
    js = _manual_js()
    return "\n".join(
        [
            _between(
                js,
                "async function fetchProductQueueViewModel",
                "async function fetchCollectorReviewPreviewViewModel",
            ),
            _between(
                js,
                "async function fetchCollectorReviewPreviewViewModel",
                "async function loadCandidateRepairPlan",
            ),
        ]
    )


def _readonly_template_snippets() -> str:
    template = _manual_template()
    return _between(template, 'id="collector-review-preview-panel"', 'id="candidate-queue-panel"')


def test_readonly_view_model_renderers_are_present():
    js = _manual_js()
    template = _manual_template()

    assert "/api/listing-preflight/candidate-queue/view-model/latest" in js
    assert "/api/collection/collector-review/view-model/preview" in js
    assert "fetchProductQueueViewModel()" in js
    assert "renderProductQueueViewModel(viewModel)" in js
    assert "fetchCollectorReviewPreviewViewModel()" in js
    assert "renderCollectorReviewPreviewViewModel(viewModel)" in js
    assert "product-queue-view-model-panel not found; skipping read-only queue render" in js
    assert 'id="collector-review-view-model-preview-panel"' in template


def test_collector_review_preview_keeps_short_safety_lock_and_collapsed_details():
    block = _between(
        _manual_js(),
        "async function fetchCollectorReviewPreviewViewModel",
        "async function loadCandidateRepairPlan",
    )

    assert "只读安全锁已开启" in block
    assert "本页面不会发布商品、改价、改库存或写入数据" in block
    assert '<details class="collector-review-technical-details"' in block
    assert "<summary>查看技术详情</summary>" in block
    assert "latest_source_contract" in block
    assert "source_resolver_plan" in block
    assert "source_allowlist_contract" in block
    assert "source_resolver_dry_run_decision" in block


def test_readonly_view_model_blocks_do_not_define_execution_handlers():
    block = _readonly_view_model_blocks()
    lowered = block.lower()

    assert "<button" not in lowered
    assert "onclick=" not in lowered
    assert ".addeventlistener('submit'" not in lowered
    assert '.addeventlistener("submit"' not in lowered
    assert "method: 'post'" not in lowered
    assert 'method: "post"' not in lowered
    assert "method: 'put'" not in lowered
    assert 'method: "put"' not in lowered
    assert "method: 'delete'" not in lowered
    assert 'method: "delete"' not in lowered


def test_readonly_view_model_blocks_do_not_add_dangerous_handler_names():
    block = _readonly_view_model_blocks()

    for keyword in EXECUTION_KEYWORDS:
        if keyword in {"publish", "updateStock", "updatePrice"}:
            # Product queue displays forbidden action labels, but must not define executable handlers.
            assert f"function {keyword}" not in block
            assert f"async function {keyword}" not in block
            assert f"{keyword}()" not in block
            continue
        assert keyword not in block


def test_readonly_template_snippets_do_not_add_execution_controls():
    snippets = _readonly_template_snippets()
    lowered = snippets.lower()

    assert "<button" not in lowered
    assert "onclick=" not in lowered
    for keyword in EXECUTION_KEYWORDS:
        assert keyword.lower() not in lowered
