# -*- coding: utf-8 -*-
"""Static checks for the operator-friendly manual selection page."""
from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
MANUAL_JS = BASE_DIR / "app" / "static" / "js" / "selection-manual.js"
MANUAL_TEMPLATE = BASE_DIR / "app" / "templates" / "selection" / "manual.html"


def _manual_js() -> str:
    return MANUAL_JS.read_text(encoding="utf-8")


def _manual_template() -> str:
    return MANUAL_TEMPLATE.read_text(encoding="utf-8")


def _product_queue_view_model_block() -> str:
    js = _manual_js()
    start = js.index("async function fetchProductQueueViewModel")
    end = js.index("async function fetchCollectorReviewPreviewViewModel")
    return js[start:end]


def test_template_exposes_operator_flow_entry_points():
    template = _manual_template()

    assert "1688 URL（1688 商品链接）入口" in template
    assert "Product Queue（商品队列）" in template
    assert "Collector Review（采集审核）" in template
    assert "Manual Image Selection（手动选图）" in template
    assert "Listing Preflight Preview（上架前检查预览）" in template
    assert "Dry-run（试运行）" in template
    assert "Export Preview（导出预览）" in template
    assert 'id="product-queue-view-model-panel"' in template
    assert 'id="collector-review-view-model-preview-panel"' in template
    assert 'id="operator-1688-url-input"' in template


def test_template_shows_product_38_ready_for_stock_only_context():
    template = _manual_template()

    assert "Product 38 / PLATFORM-38" in template
    assert "READY_FOR_STOCK_ONLY" in template
    assert "仓库未设置，库存不写入" in template
    assert "本轮跳过库存" in template
    assert "不会发布、不会改价、不会改库存" in template


def test_product_queue_view_model_renders_product_38_and_step_buttons():
    block = _product_queue_view_model_block()

    assert "PRODUCT_38_STOCK_ONLY_ITEM" in block
    assert "ensureProduct38QueueItem" in block
    assert "READY_FOR_STOCK_ONLY" in block
    assert "采集审核" in block
    assert "手动选图" in block
    assert "上架前检查" in block
    assert "只读试运行" in block
    assert 'data-action="open-collector-review"' in block
    assert 'data-action="open-manual-image-selection"' in block
    assert 'data-action="open-listing-preflight-preview"' in block
    assert 'data-action="run-readonly-dry-run"' in block
    assert "商品队列" in block


def test_product_queue_view_model_keeps_only_local_readonly_behavior():
    js = _manual_js()
    block = _product_queue_view_model_block()
    lowered = js.lower()

    assert "/api/listing-preflight/candidate-queue/view-model/latest" in block
    assert "generateLocalCollectionPreview" in js
    assert "本轮只读 UI 演练，不访问 1688" in js
    assert "不会调用 Ozon API" in js
    assert "/api/listing-preflight/product-38/execute-stock-publish" in js
    assert lowered.count("method: 'post'") == 1
    assert 'method: "post"' not in lowered
    assert "method: 'put'" not in lowered
    assert 'method: "put"' not in lowered
    assert "method: 'delete'" not in lowered
    assert 'method: "delete"' not in lowered
    assert "guarded-submit" not in lowered
    assert "batch_publish" in js
    assert "create_product_card" in js
    assert "import_images" in js
    assert "update_price" in js


def test_template_does_not_expose_real_write_controls():
    template = _manual_template()

    for forbidden_copy in (
        "正式上架到 Ozon",
        "确认上架",
        "执行改价",
        "执行改库存",
        "重新导入图片",
        "授权确认",
        "运行 pipeline",
    ):
        assert forbidden_copy not in template


def test_product_38_real_stock_publish_ui_action_is_narrow():
    js = _manual_js()
    block = _product_queue_view_model_block()

    assert 'data-action="execute-product-38-stock-publish"' in block
    assert "真实发布：补库存上线" in block
    assert "warehouse_id" in block
    assert "Product 38 / PLATFORM-38" in block
    assert "/api/listing-preflight/product-38/execute-stock-publish" in js
    assert "product_id: 38" in js
    assert "offer_id: 'PLATFORM-38'" in js
    assert "不批量，不改价，不重建商品卡，不重新导图" in js
