# -*- coding: utf-8 -*-
"""Tests for P2 authorization gate integration in listing_preflight.

The authorization gate determines whether a product is allowed to proceed
to real Ozon publication, even if dry-run passes.

Key requirements:
1. IMAGES_NEED_HUMAN_REVIEW must BLOCK real publication (warning in dry-run is OK)
2. Stock/warehouse not ready must BLOCK real publication
3. No explicit real-publish authorization must BLOCK real publication
4. All safety flags must remain false
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.models.collected_product import CollectedProduct
from app.services.listing_preflight import (
    audit_listing_payload,
    build_listing_publish_authorization_gate,
    _listing_image_package_preview_for_preflight,
)


class TestBuildListingPublishAuthorizationGate:
    """Tests for build_listing_publish_authorization_gate function."""

    def test_returns_correct_structure(self):
        """Should return correct authorization gate structure."""
        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {
                "image_package_preview": True,
                "detail_image_ocr_queue": True,
            },
        }
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_ready=False,
            stock_ready=False,
            operator_authorization=False,
        )

        assert gate["version"] == "listing_publish_authorization_gate_v1"
        assert gate["read_only"] is True
        assert gate["ozon_api_allowed"] is False
        assert gate["would_publish"] is False
        assert "publish_allowed" in gate
        assert "authorization_required" in gate
        assert "authorization_status" in gate
        assert "real_publish_blockers" in gate

    def test_blockers_from_preflight_report_propagate_to_real_publish_blockers(self):
        """Base preflight blockers should propagate to real_publish_blockers."""
        preflight_report = {
            "score": 50,
            "ready_for_dry_run": False,
            "ready_for_high_quality_submit": False,
            "blockers": ["MISSING_REQUIRED_ATTRIBUTE", "CATEGORY_NOT_VERIFIED"],
            "warnings": [],
            "gate_summary": {},
        }
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_ready=False,
            stock_ready=False,
            operator_authorization=False,
        )

        assert gate["publish_allowed"] is False
        assert "MISSING_REQUIRED_ATTRIBUTE" in gate["real_publish_blockers"]
        assert "CATEGORY_NOT_VERIFIED" in gate["real_publish_blockers"]
        assert gate["authorization_status"] == "BLOCKED"

    def test_ocr_risk_detected_blocks_real_publication(self):
        """A2.2: IMAGE_QUALITY_GATE_NOT_PASSED should block real publication when OCR risk detected."""
        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": ["图片包预览显示 1 张图片检测到风险文字"],
            "gate_summary": {
                "image_package_preview": True,  # Gate passed for dry-run
            },
            "checks": [
                {
                    "code": "image_package_preview_gate",
                    "status": "WARN",
                    "detail": "图片包预览显示 1 张图片检测到风险文字",
                }
            ],
        }
        # A2.2: Use image_quality_gate_failed parameter for OCR risk
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_ready=False,
            stock_ready=False,
            operator_authorization=False,
            image_quality_gate_failed=True,
        )

        assert gate["publish_allowed"] is False
        # A2.2: Check blocker code for OCR risk
        assert "IMAGE_QUALITY_GATE_NOT_PASSED" in gate["real_publish_blockers"]
        assert gate["authorization_status"] == "BLOCKED"
        # Verify legacy blocker code is NOT present
        assert "IMAGE_HUMAN_REVIEW_REQUIRED" not in gate["real_publish_blockers"]

    def test_stock_or_warehouse_not_ready_blocks_real_publication(self):
        """Missing stock/warehouse should block real publication."""
        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {},
        }
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_ready=False,
            stock_ready=False,
            operator_authorization=False,
        )

        assert gate["publish_allowed"] is False
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in gate["real_publish_blockers"]
        assert gate["authorization_status"] == "BLOCKED"

    def test_no_operator_authorization_blocks_real_publication(self):
        """Missing operator authorization should block real publication."""
        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {},
        }
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_ready=True,
            stock_ready=True,
            operator_authorization=False,
        )

        assert gate["publish_allowed"] is False
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" in gate["real_publish_blockers"]
        assert gate["authorization_status"] == "BLOCKED"

    def test_all_conditions_met_allows_publication(self):
        """When all conditions are met, publication should be allowed (but still blocked by design)."""
        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {
                "image_package_preview": True,
                "detail_image_ocr_queue": True,
            },
        }
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_ready=True,
            stock_ready=True,
            operator_authorization=True,
            image_human_review_required=False,
        )

        # Even with all conditions met, safety flags remain false
        assert gate["ozon_api_allowed"] is False
        assert gate["would_publish"] is False
        # But authorization_status should show READY
        assert gate["authorization_status"] == "READY"
        assert gate["publish_allowed"] is True

    def test_high_score_with_blockers_still_blocked(self):
        """Even with score=100 and blockers=[], missing conditions should block."""
        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {},
        }
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_ready=False,
            stock_ready=False,
            operator_authorization=False,
        )

        assert gate["publish_allowed"] is False
        assert len(gate["real_publish_blockers"]) > 0

    def test_safety_flags_all_false(self):
        """All safety flags must remain false."""
        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {},
        }
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_ready=True,
            stock_ready=True,
            operator_authorization=True,
        )

        safety = gate["safety_flags"]
        assert safety["ozon_api_allowed"] is False
        assert safety["would_publish"] is False
        assert safety["ozon_write_performed"] is False
        assert safety["stock_write_performed"] is False
        assert safety["price_write_performed"] is False
        assert safety["warehouse_write_performed"] is False
        assert safety["provider_calls_allowed"] is False
        assert safety["db_write_allowed"] is False


class TestAuthorizationGateIntegration:
    """Tests for authorization gate integration in preflight report."""

    def _minimal_product(self) -> CollectedProduct:
        return CollectedProduct(
            id=38,
            name="Test Product",
            url_1688="https://example.com/product/38",
            main_image="https://example.com/image.jpg",
            images=json.dumps(["https://example.com/image.jpg"]),
            pipeline_status="verified",
            verdict="accept",
            sell_price_rub=1000,
            weight_g=500,
            length_cm=10,
            width_cm=10,
            height_cm=10,
            ozon_category_id=17030819,
            ozon_attributes=json.dumps({"_type_id": 92946497, "85": "Нет бренда"}),
        )

    def _minimal_payload(self) -> dict:
        return {
            "offer_id": "PLATFORM-38",
            "name": "Тестовый продукт",
            "description_category_id": 17030819,
            "type_id": 92946497,
            "price": "1000",
            "currency_code": "CNY",
            "vat": "0",
            "depth": 10,
            "width": 10,
            "height": 10,
            "dimension_unit": "cm",
            "weight": 500,
            "weight_unit": "g",
            "images": ["https://example.com/image.jpg"],
            "primary_image": "https://example.com/image.jpg",
            "attributes": [{"id": 85, "values": [{"value": "Нет бренда"}]}],
            "description": "Описание продукта на русском языке.",
        }

    def test_audit_listing_payload_includes_authorization_gate(self):
        """audit_listing_payload should include authorization_gate in report."""
        product = self._minimal_product()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        assert "authorization_gate" in report
        gate = report["authorization_gate"]
        assert gate["version"] == "listing_publish_authorization_gate_v1"
        assert gate["read_only"] is True
        assert gate["ozon_api_allowed"] is False
        assert gate["would_publish"] is False

    def test_authorization_gate_shows_blocked_for_missing_warehouse(self):
        """Authorization gate should show BLOCKED when warehouse not ready."""
        product = self._minimal_product()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        gate = report["authorization_gate"]
        assert gate["authorization_status"] == "BLOCKED"
        assert gate["publish_allowed"] is False
        # Should have multiple blockers including warehouse/stock
        assert len(gate["real_publish_blockers"]) > 0

    def test_authorization_gate_propagates_image_human_review_requirement(self):
        """A1.1: Authorization gate should propagate image quality gate failure."""
        product = self._minimal_product()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        gate = report["authorization_gate"]
        # A2.2: Product 38 has no OCR risk, so should NOT have IMAGE_QUALITY_GATE_NOT_PASSED blocker
        report_preview, _ = _listing_image_package_preview_for_preflight(38)
        if report_preview.get("listing_image_package_preview_risk_flags"):
            # A2.2: Check for OCR risk flag only
            risk_flags = report_preview["listing_image_package_preview_risk_flags"]
            if "IMAGE_OCR_RISK_DETECTED" in risk_flags:
                # Should propagate to new blocker code
                assert "IMAGE_QUALITY_GATE_NOT_PASSED" in gate["real_publish_blockers"]
            else:
                # No OCR risk - no image quality blocker
                assert "IMAGE_QUALITY_GATE_NOT_PASSED" not in gate["real_publish_blockers"]
            # Legacy blocker code should NOT be present
            assert "IMAGE_HUMAN_REVIEW_REQUIRED" not in gate["real_publish_blockers"]
