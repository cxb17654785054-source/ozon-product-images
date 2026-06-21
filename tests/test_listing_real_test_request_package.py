# -*- coding: utf-8 -*-
"""Tests for listing real-test request contracts.

These contracts are read-only preparation artifacts. They must never enable
real Ozon execution by default.
"""
from __future__ import annotations

from app.services.listing_real_test_request_package import (
    build_image_real_test_readiness_v1,
    build_listing_payload_preview_v1,
    build_single_item_real_test_request_package_v1,
)


def _snapshot(**overrides):
    snapshot = {
        "product_id": "PLATFORM-38",
        "offer_id": "OFFER-38",
        "title": "Kitchen storage rack",
        "description": "Compact storage rack for kitchen counters.",
        "category_id": "17028968",
        "type_id": "95238",
        "attributes": {"color": "white", "material": "plastic"},
        "price": 1990,
        "weight_g": 450,
        "dimensions": {"length": 30, "width": 20, "height": 10},
        "image_readiness": {
            "status": "ready",
            "primary_image": {"url": "https://example.test/main.jpg", "role": "main"},
            "candidates": [
                {"url": "https://example.test/main.jpg", "role": "main"},
                {"url": "https://example.test/detail.jpg", "role": "detail"},
            ],
        },
    }
    snapshot.update(overrides)
    return snapshot


def test_payload_preview_includes_listing_fields():
    preview = build_listing_payload_preview_v1(_snapshot())

    assert preview["version"] == "listing_payload_preview_v1"
    assert preview["read_only"] is True
    assert preview["execution_allowed"] is False
    assert preview["offer_id"] == "OFFER-38"
    assert preview["title"] == "Kitchen storage rack"
    assert preview["description"] == "Compact storage rack for kitchen counters."
    assert preview["category"] == {"category_id": "17028968", "type_id": "95238"}
    assert preview["attributes"] == {"color": "white", "material": "plastic"}
    assert preview["price"] == 1990
    assert preview["weight"] == 450
    assert preview["dimensions"] == {"length": 30, "width": 20, "height": 10}


def test_payload_preview_includes_image_references():
    preview = build_listing_payload_preview_v1(_snapshot())

    assert preview["image_references"]["primary_image"]["url"] == "https://example.test/main.jpg"
    assert len(preview["image_references"]["candidates"]) == 2


def test_payload_preview_does_not_allow_stock_write():
    preview = build_listing_payload_preview_v1(_snapshot())

    assert preview["inventory_policy"] == {
        "stock_write_allowed": False,
        "warehouse_write_allowed": False,
        "stock_value": 0,
        "stock_api_allowed": False,
    }


def test_payload_preview_blocks_ozon_api_execution():
    preview = build_listing_payload_preview_v1(_snapshot())

    assert preview["safety_flags"]["ozon_api_call_allowed"] is False
    assert preview["safety_flags"]["would_publish"] is False
    assert preview["safety_flags"]["db_write_allowed"] is False


def test_real_test_request_package_defaults_to_blocked():
    package = build_single_item_real_test_request_package_v1(_snapshot())

    assert package["version"] == "single_item_real_test_request_package_v1"
    assert package["real_test_allowed"] is False
    assert package["execution_allowed"] is False
    assert package["ozon_api_call_allowed"] is False


def test_real_test_request_package_requires_operator_authorization():
    package = build_single_item_real_test_request_package_v1(_snapshot())

    assert package["operator_authorization_required"] is True
    assert "payload_must_be_shown_before_execution" in package["manual_confirmation_required"]
    assert "stop_immediately_on_failure" in package["manual_confirmation_required"]


def test_single_item_scope_is_enforced():
    package = build_single_item_real_test_request_package_v1(_snapshot())

    assert package["scope"] == "single_item_only"
    assert package["batch_allowed"] is False


def test_batch_real_test_is_forbidden_by_default():
    package = build_single_item_real_test_request_package_v1(_snapshot())

    assert package["batch_allowed"] is False
    assert "batch_forbidden" in package["manual_confirmation_required"]


def test_image_real_test_readiness_defaults_to_no_real_import():
    readiness = build_image_real_test_readiness_v1(_snapshot())

    assert readiness["version"] == "image_real_test_readiness_v1"
    assert readiness["real_image_import_allowed"] is False
    assert readiness["image_import_status"] == "BLOCKED_WAITING_FOR_AUTHORIZATION"
    assert readiness["ozon_picture_import_api_allowed"] is False


def test_image_real_test_readiness_detects_primary_image_reference_from_snapshot():
    readiness = build_image_real_test_readiness_v1(_snapshot())

    assert readiness["has_primary_image"] is True
    assert readiness["has_image_urls"] is True
    assert readiness["has_image_references"] is True
    assert readiness["ozon_payload_image_ready"] is True


def test_image_import_requires_separate_authorization():
    readiness = build_image_real_test_readiness_v1(_snapshot())

    assert readiness["separate_authorization_required"] is True
    assert readiness["real_image_import_allowed"] is False


def test_safety_flags_all_prevent_real_execution():
    preview = build_listing_payload_preview_v1(_snapshot())

    assert preview["safety_flags"] == {
        "ozon_api_call_allowed": False,
        "would_publish": False,
        "would_update_price": False,
        "would_update_stock": False,
        "would_import_images": False,
        "provider_calls_allowed": False,
        "ocr_allowed": False,
        "vision_allowed": False,
        "image_generation_allowed": False,
        "db_write_allowed": False,
    }


def test_allowed_api_candidates_are_listed_but_not_executable():
    package = build_single_item_real_test_request_package_v1(_snapshot())

    assert package["allowed_api_candidates"] == {
        "/v3/product/import": "PENDING_AUTHORIZATION",
        "v1/product/pictures/import": "PENDING_AUTHORIZATION",
    }
    assert package["ozon_api_call_allowed"] is False
    assert package["execution_allowed"] is False


def test_batch_package_cannot_enable_listing_create():
    package = build_single_item_real_test_request_package_v1(_snapshot())

    assert package["batch_allowed"] is False
    assert package["listing_create_allowed"] == "PENDING_AUTHORIZATION"
    assert package["execution_allowed"] is False


def test_no_provider_ocr_vision_image_generation_flags_are_enabled():
    preview = build_listing_payload_preview_v1(_snapshot())
    readiness = build_image_real_test_readiness_v1(_snapshot())

    for key in ("provider_calls_allowed", "ocr_allowed", "vision_allowed", "image_generation_allowed"):
        assert preview["safety_flags"][key] is False
        assert readiness[key] is False
