# -*- coding: utf-8 -*-
"""Safety regression lock for the manual selection operator page."""
from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
MANUAL_JS = BASE_DIR / "app" / "static" / "js" / "selection-manual.js"
MANUAL_TEMPLATE = BASE_DIR / "app" / "templates" / "selection" / "manual.html"


EXECUTION_KEYWORDS = (
    "executeRealSubmit",
    "confirmRealSubmit",
    "guarded-submit",
    "mode: 'real'",
    'mode: "real"',
    "updatePrice",
    "updateStock",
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
                "async function fetchRealTestOperatorAcceptanceExportPreview",
            ),
        ]
    )


def test_operator_workspace_shell_is_simple_and_safe():
    template = _manual_template()

    assert "状态概览" in template
    assert "Product Queue（商品队列）" in template
    assert "Dry-run（试运行）" in template
    assert "只读安全提示" in template
    assert "不会调用 Ozon API（Ozon 接口）" in template
    assert "不会写入仓库、账号或数据库" in template


def test_readonly_view_model_renderers_are_present():
    js = _manual_js()
    template = _manual_template()

    assert "/api/listing-preflight/candidate-queue/view-model/latest" in js
    assert "/api/collection/collector-review/view-model/preview" in js
    assert "fetchProductQueueViewModel()" in js
    assert "renderProductQueueViewModel(viewModel)" in js
    assert "fetchCollectorReviewPreviewViewModel()" in js
    assert "renderCollectorReviewPreviewViewModel(viewModel)" in js
    assert 'id="product-queue-view-model-panel"' in template
    assert 'id="collector-review-view-model-preview-panel"' in template


def test_readonly_view_model_blocks_do_not_call_write_endpoints():
    block = _readonly_view_model_blocks()
    lowered = block.lower()

    assert "method: 'post'" not in lowered
    assert 'method: "post"' not in lowered
    assert "method: 'put'" not in lowered
    assert 'method: "put"' not in lowered
    assert "method: 'delete'" not in lowered
    assert 'method: "delete"' not in lowered
    assert "guarded-submit" not in lowered


def test_manual_js_does_not_define_real_publish_or_mutation_handlers():
    js = _manual_js()

    for keyword in EXECUTION_KEYWORDS:
        assert keyword not in js


def test_template_does_not_expose_price_stock_or_real_publish_controls():
    template = _manual_template()

    for forbidden_copy in (
        "正式上架到 Ozon",
        "确认上架",
        "执行改价",
        "执行改库存",
        "重新采集",
        "重新导入图片",
        "授权确认",
        "调试执行",
        "运行 pipeline",
    ):
        assert forbidden_copy not in template
