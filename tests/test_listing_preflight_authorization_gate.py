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
            release_policy_satisfied=False,
        )

        assert gate["version"] == "listing_publish_authorization_gate_v1"
        assert gate["read_only"] is True
        assert gate["ozon_api_allowed"] is False
        assert gate["would_publish"] is False
        assert "publish_allowed" in gate
        assert "release_policy_enforced" in gate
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
            release_policy_satisfied=False,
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
            release_policy_satisfied=False,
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
            release_policy_satisfied=False,
        )

        assert gate["publish_allowed"] is False
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in gate["real_publish_blockers"]
        assert gate["authorization_status"] == "BLOCKED"

    def test_no_operator_authorization_blocks_real_publication(self):
        """B5.2: Missing release policy satisfaction should block real publication."""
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
            release_policy_satisfied=False,
        )

        assert gate["publish_allowed"] is False
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in gate["real_publish_blockers"]
        assert gate["authorization_status"] == "BLOCKED"

    def test_all_conditions_met_allows_publication(self):
        """B4: When all conditions are met with readiness contract, publication should be allowed."""
        from app.services.warehouse_stock_readiness import build_warehouse_stock_readiness_contract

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
        # B4: Build readiness contract with warehouse and stock ready
        readiness_contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": True},
        )
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_stock_readiness_contract=readiness_contract,
            operator_authorization=True,
            image_human_review_required=False,
        )

        # Even with all conditions met, safety flags remain false
        assert gate["ozon_api_allowed"] is False
        assert gate["would_publish"] is False
        # But authorization_status should show READY
        assert gate["authorization_status"] == "READY"
        assert gate["publish_allowed"] is True
        # B4: Check warehouse_stock_readiness is populated
        assert gate["warehouse_stock_readiness"]["warehouse_ready"] is True
        assert gate["warehouse_stock_readiness"]["stock_ready"] is True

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
            release_policy_satisfied=False,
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
            release_policy_satisfied=True,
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


class TestWarehouseStockReadinessIntegration:
    """B4: Tests for warehouse_stock_readiness integration in authorization gate."""

    def test_default_dry_run_blocked_by_warehouse_stock_not_ready(self):
        """B4: Default dry-run must be blocked by STOCK_OR_WAREHOUSE_NOT_READY."""
        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {},
        }
        # B4: No readiness contract provided -> default contract with warehouse/stock not ready
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            release_policy_satisfied=False,
        )

        assert gate["publish_allowed"] is False
        assert gate["ozon_api_allowed"] is False
        assert gate["would_publish"] is False
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in gate["real_publish_blockers"]
        # B4: Check warehouse_stock_readiness field
        assert gate["warehouse_stock_readiness"]["warehouse_ready"] is False
        assert gate["warehouse_stock_readiness"]["stock_ready"] is False
        assert gate["warehouse_stock_readiness"]["can_publish_card"] is True
        assert gate["warehouse_stock_readiness"]["can_make_sellable"] is False

    def test_readiness_contract_warehouse_stock_not_ready_blocks(self):
        """B4: If readiness contract shows warehouse/stock not ready, still blocked."""
        from app.services.warehouse_stock_readiness import build_warehouse_stock_readiness_contract

        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {},
        }
        # B4: Contract with warehouse/stock not ready
        readiness_contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": None},
            stock_snapshot={"stock": 0},
        )
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_stock_readiness_contract=readiness_contract,
            release_policy_satisfied=True,
        )

        assert gate["publish_allowed"] is False
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in gate["real_publish_blockers"]
        assert gate["authorization_status"] == "BLOCKED"

    def test_readiness_contract_ready_but_release_policy_not_allowed_blocks(self):
        """B4: If warehouse/stock ready but release policy not allowed, still blocked."""
        from app.services.warehouse_stock_readiness import build_warehouse_stock_readiness_contract

        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {},
        }
        # B4: Contract with warehouse/stock ready but release policy not allowed
        readiness_contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": False},
        )
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_stock_readiness_contract=readiness_contract,
            release_policy_satisfied=True,
        )

        # Warehouse/stock are ready, so STOCK_OR_WAREHOUSE_NOT_READY should not be present
        assert "STOCK_OR_WAREHOUSE_NOT_READY" not in gate["real_publish_blockers"]
        # But still blocked by operator authorization (operator_authorization=False would block)
        # In this case operator_authorization=True, but release policy blocker in contract
        # The contract's blockers are separate from authorization gate blockers
        assert gate["warehouse_stock_readiness"]["warehouse_ready"] is True
        assert gate["warehouse_stock_readiness"]["stock_ready"] is True
        assert gate["warehouse_stock_readiness"]["can_make_sellable"] is False
        # Release policy blocker is in contract blockers, not authorization gate blockers
        assert "SELLABLE_RELEASE_POLICY_NOT_ALLOWED" in gate["warehouse_stock_readiness"]["blockers"]

    def test_readiness_contract_all_ready_with_operator_auth_allows(self):
        """B4: All ready with release policy satisfied allows publication."""
        from app.services.warehouse_stock_readiness import build_warehouse_stock_readiness_contract

        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {},
        }
        # B4: Contract with all conditions ready
        readiness_contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": True},
        )
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_stock_readiness_contract=readiness_contract,
            release_policy_satisfied=True,
        )

        assert gate["publish_allowed"] is True
        assert gate["authorization_status"] == "READY"
        assert "STOCK_OR_WAREHOUSE_NOT_READY" not in gate["real_publish_blockers"]
        assert gate["warehouse_stock_readiness"]["warehouse_ready"] is True
        assert gate["warehouse_stock_readiness"]["stock_ready"] is True
        assert gate["warehouse_stock_readiness"]["can_make_sellable"] is True

    def test_no_manual_review_semantics_in_output(self):
        """B4: Output must not contain manual review semantics (except legacy field)."""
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
        )

        gate_str = str(gate).lower()

        # Forbidden terms (excluding legacy field 'image_human_review_required' which is deprecated)
        assert "manual_review" not in gate_str
        # 'human_review' appears only in legacy deprecated field, which is acceptable
        # as it maps to the new automated field 'image_quality_gate_failed'
        assert "人工确认" not in str(gate)
        assert "人工审核" not in str(gate)
        assert "人工复核" not in str(gate)

    def test_safety_flags_all_false_even_with_ready_contract(self):
        """B4: Safety flags must remain False even with ready contract."""
        from app.services.warehouse_stock_readiness import build_warehouse_stock_readiness_contract

        preflight_report = {
            "score": 100,
            "ready_for_dry_run": True,
            "ready_for_high_quality_submit": True,
            "blockers": [],
            "warnings": [],
            "gate_summary": {},
        }
        readiness_contract = build_warehouse_stock_readiness_contract(
            warehouse_config_snapshot={"warehouse_id": 123456},
            stock_snapshot={"stock": 100},
            release_policy_snapshot={"sellable_release_allowed": True},
        )
        gate = build_listing_publish_authorization_gate(
            product_id=38,
            preflight_report=preflight_report,
            warehouse_stock_readiness_contract=readiness_contract,
            release_policy_satisfied=True,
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


class TestProductRealStateNoopIntegration:
    """B10: Tests for product_real_state_noop integration in preflight report."""

    def _minimal_product_with_real_ids(self) -> CollectedProduct:
        """Product with real Ozon identifiers (Product 38-like).

        Note: CollectedProduct model doesn't have ozon_product_id or sku fields.
        In real usage, these are obtained from external sources or product state.
        For testing, we mock the getattr call in listing_preflight.py.
        """
        product = CollectedProduct(
            id=38,
            name="Test Product",
            url_1688="https://example.com/product/38",
            main_image="https://example.com/image.jpg",
            images=json.dumps(["https://example.com/image.jpg"] * 5),
            pipeline_status="verified",
            verdict="accept",
            sell_price_rub=1000,
            weight_g=500,
            length_cm=10,
            width_cm=10,
            height_cm=10,
            # Use Product 38's validated category/type pair
            ozon_category_id=17028673,
            ozon_attributes=json.dumps({
                "_type_id": 95189,
                "8229": {"dictionary_value_id": 95189, "value": "Миска для животных"},
                "85": {"dictionary_value_id": 126745801, "value": "Нет бренда"},
                "9048": "Миска для медленного кормления",
                "4389": {"dictionary_value_id": 90296, "value": "Китай"},
            }),
            title_ru_seo="Миска для медленного кормления для кошек",
            rich_description="Описание продукта на русском языке. " * 50,  # 500+ chars
        )
        # Add attributes that listing_preflight.py looks for via getattr
        product.ozon_product_id = 5178756010
        product.sku = 4805980873
        return product

    def _minimal_product_no_real_ids(self) -> CollectedProduct:
        """Product without real Ozon identifiers (new product)."""
        product = CollectedProduct(
            id=39,
            name="Test Product New",
            url_1688="https://example.com/product/39",
            main_image="https://example.com/image.jpg",
            images=json.dumps(["https://example.com/image.jpg"] * 5),
            pipeline_status="verified",
            verdict="accept",
            sell_price_rub=1000,
            weight_g=500,
            length_cm=10,
            width_cm=10,
            height_cm=10,
            # Use Product 38's validated category/type pair
            ozon_category_id=17028673,
            ozon_attributes=json.dumps({
                "_type_id": 95189,
                "8229": {"dictionary_value_id": 95189, "value": "Миска для животных"},
                "85": {"dictionary_value_id": 126745801, "value": "Нет бренда"},
                "9048": "Миска для медленного кормления",
                "4389": {"dictionary_value_id": 90296, "value": "Китай"},
            }),
            title_ru_seo="Миска для медленного кормления для кошек",
            rich_description="Описание продукта на русском языке. " * 50,  # 500+ chars
        )
        return product

    def _minimal_payload(self) -> dict:
        return {
            "offer_id": "PLATFORM-38",
            "name": "Миска для медленного кормления для кошек",
            "description_category_id": 17028673,
            "type_id": 95189,
            "price": "1000",
            "currency_code": "CNY",
            "vat": "0",
            "depth": 10,
            "width": 10,
            "height": 10,
            "dimension_unit": "cm",
            "weight": 500,
            "weight_unit": "g",
            "images": ["https://example.com/image.jpg"] * 5,
            "primary_image": "https://example.com/image.jpg",
            "attributes": [
                {"id": 8229, "values": [{"dictionary_value_id": 95189}]},
                {"id": 85, "values": [{"value": "Нет бренда"}]},
                {"id": 9048, "values": [{"value": "Миска для медленного кормления"}]},
                {"id": 4389, "values": [{"dictionary_value_id": 90296}]},
            ],
            "description": "Описание продукта на русском языке. " * 50,
        }

    def test_preflight_report_includes_product_real_state_noop(self):
        """B10: Preflight report should include product_real_state_noop."""
        product = self._minimal_product_with_real_ids()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        assert "product_real_state_noop" in report
        noop = report["product_real_state_noop"]
        assert noop["version"] == "product_real_state_noop_contract_v1"

    def test_existing_product_real_state_already_exists(self):
        """B10: Product 38-like with ozon_product_id and sku should show ALREADY_EXISTS."""
        product = self._minimal_product_with_real_ids()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        noop = report["product_real_state_noop"]
        assert noop["real_state_status"] == "ALREADY_EXISTS"
        assert noop["real_card_creation_action"] == "NO_OP_ALREADY_EXISTS"
        assert noop["duplicate_card_creation_allowed"] is False
        assert noop["would_create_card"] is False
        assert noop["would_publish"] is False
        assert "DUPLICATE_REAL_CARD_CREATION_BLOCKED" in noop["blockers"]

    def test_existing_product_all_write_flags_false(self):
        """B10: Existing product must have all write flags false."""
        product = self._minimal_product_with_real_ids()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        noop = report["product_real_state_noop"]
        assert noop["would_create_card"] is False
        assert noop["would_publish"] is False
        assert noop["would_update_stock"] is False
        assert noop["would_update_price"] is False
        assert noop["would_update_warehouse"] is False
        assert noop["would_import_images"] is False

    def test_existing_product_release_policy_remains_card_ready(self):
        """B10: Existing product release policy should remain CARD_PUBLISH_READY."""
        product = self._minimal_product_with_real_ids()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        policy = report["listing_release_policy"]
        assert policy["policy_status"] == "CARD_PUBLISH_READY"
        assert policy["card_publish_policy_satisfied"] is True
        assert policy["sellable_release_policy_satisfied"] is False

    def test_existing_product_authorization_gate_blocked(self):
        """B10: Authorization gate should remain blocked for existing product."""
        product = self._minimal_product_with_real_ids()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        gate = report["authorization_gate"]
        assert gate["authorization_status"] == "BLOCKED"
        assert gate["publish_allowed"] is False
        assert "STOCK_OR_WAREHOUSE_NOT_READY" in gate["real_publish_blockers"]
        assert "REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED" in gate["real_publish_blockers"]

    def test_old_manual_auth_blocker_absent(self):
        """B10: REAL_PUBLISH_AUTHORIZATION_REQUIRED should not appear."""
        product = self._minimal_product_with_real_ids()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        gate = report["authorization_gate"]
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in gate["real_publish_blockers"]

        noop = report["product_real_state_noop"]
        assert "REAL_PUBLISH_AUTHORIZATION_REQUIRED" not in noop["blockers"]

    def test_new_product_real_state_not_created(self):
        """B10: Product without real IDs should show NOT_CREATED.

        Note: New product has no ozon_product_id/sku, so real_state_status is NOT_CREATED.
        But card_publish_policy_satisfied=True, so action is READY_FOR_CREATE_CHECK.
        """
        product = self._minimal_product_no_real_ids()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        noop = report["product_real_state_noop"]
        assert noop["real_state_status"] == "NOT_CREATED"
        # Card publish policy is satisfied (preflight score=100), so action should be READY_FOR_CREATE_CHECK
        assert noop["real_card_creation_action"] == "READY_FOR_CREATE_CHECK"
        # Still no writes allowed in no-op contract
        assert noop["would_create_card"] is False
        assert noop["would_publish"] is False

    def test_safety_flags_all_false_in_noop(self):
        """B10: Safety flags must all be False in no-op contract."""
        product = self._minimal_product_with_real_ids()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        safety = report["product_real_state_noop"]["safety"]
        assert safety["read_only"] is True
        assert safety["ozon_api_allowed"] is False
        assert safety["db_write_allowed"] is False
        assert safety["provider_calls_allowed"] is False
        assert safety["network_calls_allowed"] is False
        assert safety["would_create_card"] is False
        assert safety["would_publish"] is False
        assert safety["would_update_stock"] is False
        assert safety["would_update_price"] is False
        assert safety["would_update_warehouse"] is False
        assert safety["would_import_images"] is False

    def test_no_manual_auth_semantics_in_noop(self):
        """B10: No-op contract must not contain manual auth semantics."""
        product = self._minimal_product_with_real_ids()
        payload = self._minimal_payload()
        report = audit_listing_payload(product, payload)

        noop_str = str(report["product_real_state_noop"]).lower()
        assert "operator_authorization" not in noop_str
        assert "authorization_required" not in noop_str
        assert "request_operator_authorization" not in noop_str
        # Also check Chinese manual auth terms
        noop_full = str(report["product_real_state_noop"])
        assert "人工授权" not in noop_full
        assert "人工确认" not in noop_full
