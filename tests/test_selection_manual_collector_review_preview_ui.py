# -*- coding: utf-8 -*-
"""Static checks for the read-only collector review preview UI."""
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
    end = js.index("async function loadCandidateRepairPlan")
    return js[start:end]


def test_selection_manual_fetches_collector_review_preview_endpoint():
    js = _manual_js()
    block = _collector_review_preview_block()

    assert "fetchCollectorReviewPreviewViewModel();" in js
    assert "/api/collection/collector-review/view-model/preview" in block
    assert "async function fetchCollectorReviewPreviewViewModel" in block
    assert "function renderCollectorReviewPreviewViewModel" in block
    assert "collector-review-view-model-preview-panel" in block


def test_collector_review_preview_renders_read_only_contract_sections():
    block = _collector_review_preview_block()

    assert "raw collection" in block
    assert "normalized facts" in block
    assert "source evidence" in block
    assert "blockers" in block
    assert "latest_source_contract" in block
    assert "最新数据源契约" in block
    assert "最新数据源契约暂不可用" in block
    assert "最新采集数据源未接入" in block
    assert "仅预览 / 空状态兜底" in block
    assert "最新采集数据源尚未接入，当前只展示预览数据" in block
    assert "当前仅展示采集审核预览" in block
    assert "不会读取数据库、data 目录或产物文件" in block
    assert "不会触发采集、流水线或 Ozon 写入" in block
    assert "允许" in block
    assert "禁止" in block
    for field in (
        "source_status",
        "fallback_mode",
        "reason",
        "db_read_allowed",
        "artifact_read_allowed",
        "data_dir_read_allowed",
        "pipeline_entry_allowed",
        "provider_calls_allowed",
        "ozon_write_allowed",
    ):
        assert field in block
    for raw_value in (
        "NO_SOURCE_AVAILABLE",
        "PREVIEW_ONLY_OR_EMPTY",
        "latest source not connected yet",
    ):
        assert raw_value in block
    assert "safety contract" in block
    assert "read_only=" in block
    assert "execution_allowed=" in block
    assert "ozon_write_allowed=" in block
    assert "db_write_allowed=" in block
    assert "pipeline_entry_allowed=" in block


def test_collector_review_preview_defaults_to_operator_summary():
    block = _collector_review_preview_block()

    for visible_copy in (
        "当前状态",
        "当前采集审核",
        "当前采集审核：等待只读数据源启用",
        "阻断原因",
        "下一步建议",
        "只读安全锁已开启",
        "当前还没有启用只读数据源",
        "不会读取数据库、data 目录或产物文件",
        "不会触发采集、流水线或 Ozon 写入",
        "等待管理员启用只读来源",
        "或返回商品队列，先处理已有可审核商品",
        "本页面当前只用于查看状态，不会执行任何写操作",
        "本页面不会发布商品、改价、改库存或写入数据",
    ):
        assert visible_copy in block


def test_collector_review_preview_moves_technical_fields_into_collapsed_details():
    block = _collector_review_preview_block()

    assert '<details class="collector-review-technical-details"' in block
    assert "<summary>查看技术详情</summary>" in block
    assert " open" not in block.split('<details class="collector-review-technical-details"', 1)[1].split(">", 1)[0]
    for technical_field in (
        "latest_source_contract",
        "source_resolver_plan",
        "source_allowlist_contract",
        "source_resolver_dry_run_decision",
    ):
        assert technical_field in block


def test_collector_review_preview_renders_source_resolver_plan_copy():
    block = _collector_review_preview_block()

    assert "source_resolver_plan" in block
    assert "数据源解析器方案" in block
    assert "数据源解析器方案暂不可用" in block
    for field in (
        "resolver_status",
        "next_allowed_step",
        "source_resolution_allowed",
        "db_read_allowed",
        "artifact_read_allowed",
        "data_dir_read_allowed",
        "planned_source_kinds",
        "forbidden_sources",
    ):
        assert field in block
    for readable_copy in (
        "解析器仅处于计划中",
        "下一步只能定义允许读取范围",
        "当前不会解析真实数据源",
        "禁止读取数据库",
        "禁止读取产物文件",
        "禁止读取 data 目录",
        "内存预览数据",
        "显式允许的只读产物",
    ):
        assert readable_copy in block
    for empty_state_copy in (
        "当前仅展示解析器设计方案",
        "尚未启用真实数据源解析",
        "不会读取数据库、data 目录或产物文件",
        "不会触发采集、流水线或 Ozon 写入",
    ):
        assert empty_state_copy in block


def test_collector_review_preview_renders_source_allowlist_contract_copy():
    block = _collector_review_preview_block()

    assert "source_allowlist_contract" in block
    assert "数据源允许读取清单" in block
    assert "允许读取清单已定义但未启用" in block
    assert "当前禁止读取真实数据源" in block
    for field in (
        "allowlist_status",
        "read_only",
        "source_read_allowed",
        "db_read_allowed",
        "artifact_read_allowed",
        "data_dir_read_allowed",
        "allowed_source_kinds",
        "allowed_paths",
        "allowed_tables",
        "forbidden_sources",
    ):
        assert field in block
    for empty_state_copy in (
        "当前仅展示允许读取规则",
        "尚未启用真实数据源读取",
        "不会读取数据库、data 目录或产物文件",
        "不会触发采集、流水线或 Ozon 写入",
    ):
        assert empty_state_copy in block


def test_collector_review_preview_renders_source_resolver_dry_run_decision_copy():
    block = _collector_review_preview_block()

    assert "source_resolver_dry_run_decision" in block
    assert "解析器空跑决策" in block
    assert "等待启用允许读取清单，当前阻断" in block
    assert "本次不会读取任何来源" in block
    assert "本次不会写入任何数据" in block
    for field in (
        "decision",
        "source_resolution_allowed",
        "would_read_sources",
        "would_write",
        "next_step",
    ):
        assert field in block
    assert "解析器当前只做空跑判断" in block


def test_collector_review_preview_has_safe_degradation_and_error_copy():
    block = _collector_review_preview_block()

    assert "console.info" in block
    assert "skipping read-only collector review render" in block
    assert "采集审核预览暂不可用" in block
    assert "catch (error)" in block


def test_collector_review_preview_template_has_read_only_container():
    template = _manual_template()

    assert 'id="collector-review-preview-panel"' in template
    assert 'id="collector-review-view-model-preview-panel"' in template
    assert "collector_review_view_model_v1" in template
    assert "read-only preview" in template


def test_collector_review_preview_block_does_not_add_execution_controls():
    block = _collector_review_preview_block()
    lowered = block.lower()

    assert "<button" not in lowered
    assert "onclick=" not in lowered
    assert "method: 'post'" not in lowered
    assert 'method: "post"' not in lowered
    assert "method: 'put'" not in lowered
    assert 'method: "put"' not in lowered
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
