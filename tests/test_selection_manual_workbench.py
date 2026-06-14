# -*- coding: utf-8 -*-
"""Static regressions for the manual selection workbench."""
from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
MANUAL_TEMPLATE = BASE_DIR / "app" / "templates" / "selection" / "manual.html"
MANUAL_JS = BASE_DIR / "app" / "static" / "js" / "selection-manual.js"


def test_manual_workbench_exposes_read_only_candidate_queue_panel():
    html = MANUAL_TEMPLATE.read_text(encoding="utf-8")
    js = MANUAL_JS.read_text(encoding="utf-8")

    assert 'id="candidate-queue-panel"' in html
    assert 'id="candidate-queue-body"' in html
    assert "/api/listing-preflight/candidate-queue/latest" in js
    assert "loadCandidateQueue" in js
    assert "renderCandidateQueue" in js
    assert "/api/listing-preflight/candidate-queue/repair-plan/latest" in js
    assert "/api/listing-preflight/candidate-queue/low-review-replacement-plan/latest" in js
    assert "loadCandidateRepairPlan" in js
    assert "loadLowReviewReplacementPlan" in js
    assert "renderCandidateRepairPlan" in js
    assert "renderLowReviewReplacementPlan" in js
    assert "price_write_performed" in js
    assert "stock_write_performed" in js
    assert "blocked_until_real_evidence_is_imported" in js
    assert "/api/listing-preflight/public-review-evidence/validate" in js
    assert "/api/listing-preflight/public-review-evidence/import/" in js
    assert "/api/listing-preflight/public-review-evidence/recheck" in js
    assert "validatePublicReviewEvidence" in js
    assert "importPublicReviewEvidence" in js
    assert "recheckPublicReviewEvidence" in js
    assert "public-review-evidence-panel" in html
    assert "真实 Ozon 样本 JSON" in html
    assert "read_only" in js
    assert "ozon_write_performed" in js
    assert "当前不能自动上架" in js
    assert "collect_review_rating_evidence" in js
    assert "low-review-replacement-plan" in html
    assert "低评论护城河候选补采" in html
    assert "replace_candidate" in js
    assert "/api/listing-preflight/candidate-queue/low-review-refill-package/latest" in js
    assert "loadLowReviewRefillPackage" in js
    assert "renderLowReviewRefillPackage" in js
    assert "low-review-refill-package" in html
    assert "可执行补采包" in html
    assert "persist_public_ozon_review_evidence.py" in js
    assert "/api/listing-preflight/candidate-queue/low-review-collection-brief/latest" in js
    assert "loadLowReviewCollectionBrief" in js
    assert "renderLowReviewCollectionBrief" in js
    assert 'id="low-review-collection-brief"' in html
    assert 'id="low-review-collection-brief-body"' in html
    assert "人工补采清单" in html
    assert "/api/listing-preflight/category-family/operator-fill-brief/latest" in js
    assert "loadCategoryFamilyOperatorFillBrief" in js
    assert "renderCategoryFamilyOperatorFillBrief" in js
    assert 'id="category-family-operator-fill-brief"' in html
    assert 'id="category-family-operator-fill-brief-body"' in html
    assert "类目族映射人工填表" in html
    assert "description_category_has_no_description_type" in js
    assert "17028968/95238" in js
    assert "/api/listing-preflight/category-family/approval-workbook-validation/latest" in js
    assert "loadCategoryFamilyApprovalWorkbookValidation" in js
    assert "renderCategoryFamilyApprovalWorkbookValidation" in js
    assert 'id="category-family-approval-workbook-validation"' in html
    assert 'id="category-family-approval-workbook-validation-body"' in html
    assert "工作簿安全校验" in html
    assert "local_template_write_performed" in js
