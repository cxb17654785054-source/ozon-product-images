# -*- coding: utf-8 -*-
"""Static checks for the read-only product queue view model preview."""
from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
MANUAL_JS = BASE_DIR / "app" / "static" / "js" / "selection-manual.js"


def _manual_js() -> str:
    return MANUAL_JS.read_text(encoding="utf-8")


def _product_queue_view_model_block() -> str:
    js = _manual_js()
    start = js.index("async function fetchProductQueueViewModel")
    end = js.index("async function loadCandidateRepairPlan")
    return js[start:end]


def test_selection_manual_fetches_read_only_product_queue_view_model_endpoint():
    js = _manual_js()
    block = _product_queue_view_model_block()

    assert "fetchProductQueueViewModel();" in js
    assert "/api/listing-preflight/candidate-queue/view-model/latest" in block
    assert "async function fetchProductQueueViewModel" in block
    assert "function renderProductQueueViewModel" in block
    assert "product-queue-view-model-panel" in block


def test_product_queue_view_model_renders_contract_and_empty_state():
    block = _product_queue_view_model_block()

    assert "version=" in block
    assert "read_only=" in block
    assert "summary.total" in block
    assert "summary.blocked" in block
    assert "summary.can_continue" in block
    assert "summary.needs_review" in block
    assert "summary.needs_authorization" in block
    assert "forbidden_actions" in block
    assert "publish_to_ozon" in block
    assert "update_stock" in block
    assert "update_price" in block
    assert "当前暂无只读候选商品" in block


def test_product_queue_view_model_renders_read_only_item_fields():
    block = _product_queue_view_model_block()

    assert "product_id" in block
    assert "display_title" in block
    assert "stage=" in block
    assert "preflight_status=" in block
    assert "image_status=" in block
    assert "authorization_status=" in block
    assert "blocker_count=" in block
    assert "next_action=" in block


def test_product_queue_view_model_has_safe_degradation_paths():
    block = _product_queue_view_model_block()

    assert "console.info" in block
    assert "skipping read-only queue render" in block
    assert "只读队列暂不可用" in block
    assert "catch (error)" in block


def test_product_queue_view_model_block_does_not_add_execution_controls():
    block = _product_queue_view_model_block()
    lowered = block.lower()

    assert "<button" not in lowered
    assert "onclick=" not in lowered
    assert "method: 'post'" not in lowered
    assert 'method: "post"' not in lowered
    assert "method: 'put'" not in lowered
    assert 'method: "put"' not in lowered
    assert "executeRealSubmit" not in block
    assert "confirmRealSubmit" not in block
    assert "confirmDryRun" not in block
    assert "publishToOzon" not in block
    assert "updateStock" not in block
    assert "updatePrice" not in block
