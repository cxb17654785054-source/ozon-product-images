# -*- coding: utf-8 -*-
from pathlib import Path


JS_PATH = Path("app/static/js/selection-manual.js")
TEMPLATE_PATH = Path("app/templates/selection/manual.html")


def _manual_js() -> str:
    return JS_PATH.read_text(encoding="utf-8")


def _manual_template() -> str:
    return TEMPLATE_PATH.read_text(encoding="utf-8")


def _acceptance_export_block() -> str:
    js = _manual_js()
    start = js.index("async function fetchRealTestOperatorAcceptanceExportPreview")
    end = js.index("async function loadCandidateRepairPlan")
    return js[start:end]


def test_acceptance_export_preview_fetch_is_get_only_to_readonly_endpoint():
    block = _acceptance_export_block()

    assert "fetchRealTestOperatorAcceptanceExportPreview();" in _manual_js()
    assert "function renderRealTestOperatorAcceptanceExportPreview" in block
    assert "/api/listing-preflight/real-test/operator-acceptance/export-preview" in block
    assert "method: 'GET'" in block


def test_acceptance_export_preview_has_container_and_safe_missing_container_skip():
    block = _acceptance_export_block()
    template = _manual_template()

    assert 'id="real-test-operator-acceptance-export-panel"' in template
    assert "real_test_operator_acceptance_export_v1" in template
    assert "real-test-operator-acceptance-export-panel not found" in block
    assert "console.info" in block


def test_acceptance_export_preview_failure_message_is_readonly_unavailable():
    block = _acceptance_export_block()

    assert "真实测试验收包预览暂不可用" in block


def test_acceptance_export_preview_renders_required_readonly_fields():
    block = _acceptance_export_block()

    for expected in [
        "version",
        "mode",
        "final_decision",
        "real_test_authorization_allowed",
        "operator_acceptance_summary",
        "checklist",
        "safety flags",
        "export_manifest",
        "blockers",
        "warnings",
    ]:
        assert expected in block


def test_acceptance_export_preview_does_not_define_execution_controls():
    block = _acceptance_export_block().lower()

    forbidden_tokens = [
        "<button",
        "onclick=",
        "guarded-submit",
        "confirmauthorization",
        "authorize",
        "execute_real",
        "realpublish",
        "updateprice(",
        "updatestock(",
        "importimages(",
        "imageimport(",
        "dbwrite",
        "ozonwrite",
    ]
    for token in forbidden_tokens:
        assert token not in block
