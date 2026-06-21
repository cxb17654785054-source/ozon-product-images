# -*- coding: utf-8 -*-
"""Tests for read-only real-test authorization gates."""
from __future__ import annotations

from app.services.listing_real_test_authorization_gate import (
    build_allowed_api_manifest_v1,
    build_failure_stop_policy_v1,
    build_image_import_authorization_gate_v1,
    build_operator_final_real_test_checklist_v1,
    build_payload_freeze_audit_v1,
    build_real_test_authorization_gate_v1,
    build_response_recording_contract_v1,
)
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


def _package_parts(snapshot=None):
    product = snapshot or _snapshot()
    payload = build_listing_payload_preview_v1(product)
    package = build_single_item_real_test_request_package_v1(product)
    readiness = build_image_real_test_readiness_v1(payload)
    return package, payload, readiness


def test_authorization_gate_defaults_to_blocked():
    package, payload, readiness = _package_parts()

    gate = build_real_test_authorization_gate_v1(package, payload, readiness)

    assert gate["version"] == "real_test_authorization_gate_v1"
    assert gate["read_only"] is True
    assert gate["gate_status"] == "BLOCKED"
    assert gate["authorization_status"] == "NOT_AUTHORIZED"
    assert gate["execution_allowed"] is False
    assert gate["ozon_api_call_allowed"] is False
    assert gate["blocking_reasons"]


def test_operator_authorization_is_required():
    package, payload, readiness = _package_parts()

    gate = build_real_test_authorization_gate_v1(package, payload, readiness)

    assert gate["operator_authorization_required"] is True
    assert "payload_must_be_shown_before_execution" in gate["required_operator_confirmations"]


def test_operator_authorization_does_not_enable_ozon_api_in_this_phase():
    package, payload, readiness = _package_parts()

    gate = build_real_test_authorization_gate_v1(package, payload, readiness, operator_authorization=True)

    assert gate["authorization_status"] == "AUTHORIZATION_RECORDED_ONLY"
    assert gate["gate_status"] == "READY_FOR_MANUAL_REVIEW_ONLY"
    assert gate["execution_allowed"] is False
    assert gate["ozon_api_call_allowed"] is False


def test_single_item_scope_is_enforced():
    package, payload, readiness = _package_parts()

    gate = build_real_test_authorization_gate_v1(package, payload, readiness)

    assert gate["scope"] == "single_item_only"
    assert gate["batch_allowed"] is False


def test_batch_real_test_remains_forbidden():
    package, payload, readiness = _package_parts()

    gate = build_real_test_authorization_gate_v1(package, payload, readiness)

    assert gate["batch_allowed"] is False
    assert "batch_forbidden" in gate["required_operator_confirmations"]


def test_allowed_api_manifest_lists_listing_create_as_pending_only():
    manifest = build_allowed_api_manifest_v1()

    listing_api = manifest["api_candidates"]["/v3/product/import"]
    assert listing_api["purpose"] == "single_item_listing_create"
    assert listing_api["status"] == "PENDING_AUTHORIZATION"
    assert listing_api["call_allowed"] is False


def test_allowed_api_manifest_lists_image_import_as_pending_only():
    manifest = build_allowed_api_manifest_v1()

    image_api = manifest["api_candidates"]["v1/product/pictures/import"]
    assert image_api["purpose"] == "single_item_image_import"
    assert image_api["status"] == "PENDING_AUTHORIZATION"
    assert image_api["call_allowed"] is False


def test_stock_api_is_forbidden():
    manifest = build_allowed_api_manifest_v1()

    assert "stock API" in manifest["forbidden_apis"]


def test_price_update_api_is_forbidden():
    manifest = build_allowed_api_manifest_v1()

    assert "price update API" in manifest["forbidden_apis"]


def test_warehouse_api_is_forbidden():
    manifest = build_allowed_api_manifest_v1()

    assert "warehouse API" in manifest["forbidden_apis"]


def test_payload_freeze_audit_requires_listing_fields():
    payload = build_listing_payload_preview_v1(_snapshot(title=""))

    audit = build_payload_freeze_audit_v1(payload)

    assert audit["payload_ready_for_operator_review"] is False
    assert "title" in audit["missing_sections"]
    assert audit["audit_status"] == "BLOCKED"


def test_payload_freeze_audit_validates_stock_zero_or_omitted():
    payload = build_listing_payload_preview_v1(_snapshot())

    audit = build_payload_freeze_audit_v1(payload)

    assert audit["inventory_policy_valid"] is True
    assert audit["stock_is_zero_or_omitted"] is True
    assert audit["price_present_but_update_api_forbidden"] is True
    assert audit["audit_status"] == "PASSED_FOR_REVIEW"


def test_image_import_authorization_gate_blocks_real_import():
    _, _, readiness = _package_parts()

    gate = build_image_import_authorization_gate_v1(readiness)

    assert gate["version"] == "image_import_authorization_gate_v1"
    assert gate["execution_allowed"] is False
    assert gate["image_import_allowed"] is False
    assert gate["ozon_picture_import_api_allowed"] is False
    assert gate["status"] == "BLOCKED_WAITING_FOR_IMAGE_IMPORT_AUTHORIZATION"


def test_response_recording_contract_requires_request_payload_snapshot():
    contract = build_response_recording_contract_v1()

    assert contract["request_payload_snapshot_required"] is True
    assert contract["response_recording_required"] is True
    assert contract["db_write_allowed"] is False


def test_response_recording_contract_requires_response_body_and_status_code():
    contract = build_response_recording_contract_v1()

    assert contract["status_code_required"] is True
    assert contract["response_body_required"] is True
    assert contract["error_body_required_on_failure"] is True


def test_failure_stop_policy_stops_on_first_failure():
    policy = build_failure_stop_policy_v1()

    assert policy["version"] == "real_test_failure_stop_policy_v1"
    assert policy["stop_on_first_failure"] is True
    assert policy["batch_continue_allowed"] is False


def test_retry_is_forbidden_by_default():
    policy = build_failure_stop_policy_v1()

    assert policy["retry_allowed"] is False
    assert policy["fallback_api_allowed"] is False
    assert policy["image_retry_without_authorization_allowed"] is False


def test_operator_final_checklist_includes_all_mandatory_confirmations():
    checklist = build_operator_final_real_test_checklist_v1()

    assert checklist["version"] == "operator_final_real_test_checklist_v1"
    assert checklist["all_items_required"] is True
    assert set(checklist["checklist_items"]) == {
        "confirm_single_item_only",
        "confirm_stock_zero_or_omitted",
        "confirm_no_batch",
        "confirm_no_stock_api",
        "confirm_no_price_update_api",
        "confirm_allowed_api_manifest_reviewed",
        "confirm_payload_preview_reviewed",
        "confirm_image_import_separate_authorization",
        "confirm_response_recording_required",
        "confirm_stop_on_failure",
        "confirm_no_provider_ocr_vision_generation",
    }


def test_safety_flags_prevent_real_execution():
    package, payload, readiness = _package_parts()

    gate = build_real_test_authorization_gate_v1(package, payload, readiness, operator_authorization=True)

    assert all(value is False for value in gate["safety_flags"].values())
    assert gate["listing_create_allowed"] is False
    assert gate["image_import_allowed"] is False
    assert gate["stock_write_allowed"] is False
    assert gate["price_update_allowed"] is False


def test_dry_run_job_exposes_authorization_previews_if_integrated():
    from app.services.listing_operator_dry_run_job import build_listing_dry_run_job

    job = build_listing_dry_run_job(_snapshot())

    assert job["real_test_authorization_gate"]["version"] == "real_test_authorization_gate_v1"
    assert job["allowed_api_manifest"]["version"] == "allowed_api_manifest_v1"
    assert job["payload_freeze_audit"]["version"] == "payload_freeze_audit_v1"
    assert job["image_import_authorization_gate"]["version"] == "image_import_authorization_gate_v1"
    assert job["response_recording_contract"]["version"] == "real_test_response_recording_contract_v1"
    assert job["failure_stop_policy"]["version"] == "real_test_failure_stop_policy_v1"
    assert job["operator_final_checklist"]["version"] == "operator_final_real_test_checklist_v1"
    assert job["real_test_authorization_gate"]["execution_allowed"] is False
