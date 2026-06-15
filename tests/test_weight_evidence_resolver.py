# -*- coding: utf-8 -*-
"""Tests for weight evidence resolver."""
from __future__ import annotations

import pytest
from app.services.weight_evidence_resolver import (
    resolve_weight_evidence,
    WeightCandidate,
    WeightResolution,
)


class TestWeightEvidenceResolver:
    """Test cases for weight evidence resolver."""

    def test_product_38_scenario_650g_660g_auto_resolved(self):
        """Product 38 scenario: 650g + 660g should auto-resolve to 660g."""
        candidates = [
            {
                "value": 650,
                "unit": "g",
                "confidence": 0.90,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重 650g/790g, 净重=650g",
                "source_image": "https://example.com/image1.jpg",
            },
            {
                "value": 660,
                "unit": "g",
                "confidence": 0.95,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重: 660g/830g",
                "source_image": "https://example.com/image2.jpg",
            },
        ]
        result = resolve_weight_evidence(candidates)
        assert result.decision == "auto_resolved"
        assert result.resolved_weight_g == 660
        assert result.reason == "minor_net_weight_conflict_take_max"

    def test_product_38_with_outlier_2500g_excluded(self):
        """Product 38 with 2500g outlier: should still resolve to 660g."""
        candidates = [
            {
                "value": 650,
                "unit": "g",
                "confidence": 0.90,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重 650g/790g, 净重=650g",
                "source_image": "https://example.com/image1.jpg",
            },
            {
                "value": 660,
                "unit": "g",
                "confidence": 0.95,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重: 660g/830g",
                "source_image": "https://example.com/image2.jpg",
            },
            {
                "value": 2500,
                "unit": "g",
                "confidence": 0.80,
                "source_type": "1688_product_pack_info",
                "source_note": "productPackInfo.unitWeight",
                "source_image": "",
            },
        ]
        result = resolve_weight_evidence(candidates)
        assert result.decision == "auto_resolved"
        assert result.resolved_weight_g == 660
        assert 2500 not in [c["value"] for c in result.candidates_used]
        assert "outlier_excluded" in result.warnings

    def test_major_conflict_needs_review(self):
        """Major conflict: 500g vs 1200g should return needs_review."""
        candidates = [
            {
                "value": 500,
                "unit": "g",
                "confidence": 0.90,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重 500g/600g",
                "source_image": "https://example.com/image1.jpg",
            },
            {
                "value": 1200,
                "unit": "g",
                "confidence": 0.95,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重: 1200g/1500g",
                "source_image": "https://example.com/image2.jpg",
            },
        ]
        result = resolve_weight_evidence(candidates)
        assert result.decision == "needs_review"
        assert result.resolved_weight_g is None
        assert "major_net_weight_conflict" in result.reason

    def test_low_confidence_needs_review(self):
        """Low confidence candidate should trigger needs_review."""
        candidates = [
            {
                "value": 650,
                "unit": "g",
                "confidence": 0.90,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重 650g/790g",
                "source_image": "https://example.com/image1.jpg",
            },
            {
                "value": 660,
                "unit": "g",
                "confidence": 0.70,  # Too low
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重: 660g/830g",
                "source_image": "https://example.com/image2.jpg",
            },
        ]
        result = resolve_weight_evidence(candidates)
        assert result.decision == "needs_review"
        assert result.resolved_weight_g is None

    def test_non_net_weight_needs_review(self):
        """Non-net-weight source should trigger needs_review."""
        candidates = [
            {
                "value": 650,
                "unit": "g",
                "confidence": 0.90,
                "source_type": "detail_image_ocr",
                "source_note": "Some text without net weight mention",
                "source_image": "https://example.com/image1.jpg",
            },
        ]
        result = resolve_weight_evidence(candidates)
        assert result.decision == "needs_review"
        assert "no_net_weight_candidates" in result.reason

    def test_only_gross_weight_candidates(self):
        """Only gross weight (毛重) candidates should return needs_review."""
        candidates = [
            {
                "value": 790,
                "unit": "g",
                "confidence": 0.90,
                "source_type": "detail_image_ocr",
                "source_note": "毛重: 790g",  # Gross weight only
                "source_image": "https://example.com/image1.jpg",
            },
        ]
        result = resolve_weight_evidence(candidates)
        assert result.decision == "needs_review"

    def test_single_valid_candidate(self):
        """Single valid candidate should be auto-resolved."""
        candidates = [
            {
                "value": 650,
                "unit": "g",
                "confidence": 0.90,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重 650g/790g, 净重=650g",
                "source_image": "https://example.com/image1.jpg",
            },
        ]
        result = resolve_weight_evidence(candidates)
        assert result.decision == "auto_resolved"
        assert result.resolved_weight_g == 650

    def test_rejected_candidates_tracked(self):
        """Rejected candidates should be tracked in result."""
        candidates = [
            {
                "value": 650,
                "unit": "g",
                "confidence": 0.90,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重 650g/790g, 净重=650g",
                "source_image": "https://example.com/image1.jpg",
            },
            {
                "value": 660,
                "unit": "g",
                "confidence": 0.95,
                "source_type": "detail_image_ocr",
                "source_note": "净重/毛重: 660g/830g",
                "source_image": "https://example.com/image2.jpg",
            },
            {
                "value": 2500,
                "unit": "g",
                "confidence": 0.80,
                "source_type": "1688_product_pack_info",
                "source_note": "productPackInfo.unitWeight",
                "source_image": "",
                "reject_codes": ["conflicting_values_for_product_field"],
            },
        ]
        result = resolve_weight_evidence(candidates)
        # 2500 should be in rejected
        rejected_values = [c["value"] for c in result.rejected_candidates]
        assert 2500 in rejected_values