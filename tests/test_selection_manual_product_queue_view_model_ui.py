# -*- coding: utf-8 -*-
"""Static checks for the simplified listing operator workspace."""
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
    end = js.index("async function loadCandidateRepairPlan")
    return js[start:end]


def test_template_defaults_to_listing_operator_workspace():
    template = _manual_template()

    assert "Ozon 上架工作台" in template
    assert 'id="product-queue-view-model-panel"' in template
    assert 'id="listing-run-log"' in template
    assert "运行日志" in template
    assert "当前模式：dry-run（空跑）" in template


def test_product_queue_view_model_renders_operator_controls_and_statuses():
    block = _product_queue_view_model_block()

    assert "renderProductQueueViewModel" in block
    assert "上架" in block
    assert "批量上架" in block
    assert "运行日志" in block
    for status in ("可上架", "不可上架", "等待数据", "上架中", "已完成", "失败"):
        assert status in block
    assert "dry-run completed（空跑完成）" in block
    assert "blocked（已阻断）" in block


def test_product_queue_view_model_hides_technical_contract_by_default():
    block = _product_queue_view_model_block()

    assert "<summary>查看详情</summary>" in block
    assert "operator-product-details" in block
    assert "JSON.stringify" in block
    assert 'details class="operator-product-details"' in block
    details_opening = block.split('details class="operator-product-details"', 1)[1].split(">", 1)[0]
    assert "open" not in details_opening
    assert "主要问题" in block
    assert "slice(0, 3)" in block


def test_product_queue_view_model_keeps_only_local_dry_run_behavior():
    block = _product_queue_view_model_block()
    lowered = block.lower()

    assert "/api/listing-preflight/candidate-queue/view-model/latest" in block
    assert "appendListingRunLog" in block
    assert "不会调用 Ozon 写接口" in block
    assert "method: 'post'" not in lowered
    assert 'method: "post"' not in lowered
    assert "method: 'put'" not in lowered
    assert 'method: "put"' not in lowered
    assert "method: 'delete'" not in lowered
    assert 'method: "delete"' not in lowered
    assert "guarded-submit" not in lowered


def test_main_workspace_does_not_expose_forbidden_primary_buttons():
    template = _manual_template()

    for forbidden_copy in ("改价", "改库存", "重新采集", "重新导入图片", "授权确认", "调试执行", "运行 pipeline"):
        assert forbidden_copy not in template


def test_listing_actions_render_local_dry_run_job_results():
    block = _product_queue_view_model_block()

    assert "buildListingDryRunJobFromSnapshot" in block
    assert "buildBatchListingDryRunJobFromSnapshots" in block
    assert "image_readiness_check" in block
    assert "payload_preview" in block
    assert "renderListingDryRunLogs(job)" in block
