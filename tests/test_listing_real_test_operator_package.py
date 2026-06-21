# -*- coding: utf-8 -*-
"""Tests for the single-item real-test operator review package.

The package is a read-only human review artifact. It must not become an
executor or unlock Ozon API calls.
"""
from __future__ import annotations

from app.services.listing_operator_dry_run_job import (
    build_batch_listing_dry_run_job,
    build_listing_dry_run_job,
)
from app.services.listing_real_test_operator_package import (
    build_single_item_real_test_operator_review_package_v1,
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


def _package(snapshot=None):
    job = build_listing_dry_run_job(snapshot or _snapshot())
    return build_single_item_real_test_operator_review_package_v1(job)


def test_operator_package_defaults_to_read_only():
    package = _package()

    assert package["version"] == "single_item_real_test_operator_review_package_v1"
    assert package["read_only"] is True
    assert package["execution_allowed"] is False


def test_operator_package_does_not_allow_ozon_api_calls():
    assert _package()["ozon_api_call_allowed"] is False


def test_operator_package_does_not_allow_real_publish():
    assert _package()["real_publish_allowed"] is False


def test_operator_package_does_not_allow_image_import():
    assert _package()["real_image_import_allowed"] is False


def test_operator_package_forbids_stock_write():
    assert _package()["stock_write_allowed"] is False


def test_operator_package_forbids_price_update():
    assert _package()["price_update_allowed"] is False


def test_operator_package_forbids_batch():
    assert _package()["batch_allowed"] is False


def test_operator_summary_includes_product_identity():
    summary = _package()["operator_summary"]

    assert summary["version"] == "operator_real_test_summary_v1"
    assert summary["product_identity"]["offer_id"] == "OFFER-38"
    assert summary["product_identity"]["title"] == "Kitchen storage rack"
    assert summary["product_identity"]["category"] == {"category_id": "17028968", "type_id": "95238"}


def test_operator_summary_lists_what_will_be_tested():
    tested = _package()["operator_summary"]["what_will_be_tested"]

    assert tested == [
        "single item only",
        "listing create candidate only",
        "image import candidate only",
    ]


def test_operator_summary_lists_forbidden_actions():
    forbidden = _package()["operator_summary"]["what_is_forbidden"]

    assert "batch" in forbidden
    assert "stock write" in forbidden
    assert "price update API" in forbidden
    assert "warehouse/account API" in forbidden
    assert "provider/OCR/vision/image generation" in forbidden


def test_payload_review_requires_payload_preview():
    package = build_single_item_real_test_operator_review_package_v1({})

    assert package["payload_review"]["payload_present"] is False
    assert package["payload_review"]["payload_status"] == "BLOCKED"
    assert package["package_status"] == "BLOCKED_FOR_REVIEW"


def test_payload_review_validates_stock_zero_or_omitted():
    review = _package()["payload_review"]

    assert review["version"] == "operator_payload_review_v1"
    assert review["stock_zero_or_omitted"] is True
    assert review["price_update_api_allowed"] is False


def test_authorization_review_preserves_blocked_gate():
    review = _package()["authorization_review"]

    assert review["version"] == "operator_authorization_review_v1"
    assert review["gate_status"] == "BLOCKED"
    assert review["authorization_status"] == "NOT_AUTHORIZED"


def test_authorization_review_does_not_convert_authorization_into_execution_permission():
    job = build_listing_dry_run_job(_snapshot())
    job["real_test_authorization_gate"]["gate_status"] = "READY_FOR_MANUAL_REVIEW_ONLY"
    job["real_test_authorization_gate"]["authorization_status"] = "AUTHORIZATION_RECORDED_ONLY"

    review = build_single_item_real_test_operator_review_package_v1(job)["authorization_review"]

    assert review["execution_allowed"] is False
    assert review["ozon_api_call_allowed"] is False
    assert review["review_status"] == "READY_FOR_OPERATOR_REVIEW"


def test_image_review_requires_separate_image_import_authorization():
    review = _package()["image_review"]

    assert review["version"] == "operator_image_review_v1"
    assert review["separate_image_import_authorization_required"] is True
    assert review["image_import_allowed"] is False
    assert review["ozon_picture_import_api_allowed"] is False


def test_api_manifest_review_keeps_candidate_apis_pending_only():
    review = _package()["api_manifest_review"]

    assert review["version"] == "operator_api_manifest_review_v1"
    assert review["all_candidate_apis_pending_only"] is True
    assert review["any_api_call_allowed"] is False


def test_stock_api_remains_forbidden():
    assert _package()["api_manifest_review"]["stock_api_forbidden"] is True


def test_price_update_api_remains_forbidden():
    assert _package()["api_manifest_review"]["price_update_api_forbidden"] is True


def test_response_recording_review_requires_payload_snapshot_status_code_response_body():
    review = _package()["response_recording_review"]

    assert review["version"] == "operator_response_recording_review_v1"
    assert review["request_payload_snapshot_required"] is True
    assert review["status_code_required"] is True
    assert review["response_body_required"] is True
    assert review["error_body_required_on_failure"] is True
    assert review["db_write_allowed"] is False


def test_failure_policy_review_stops_on_first_failure():
    review = _package()["failure_policy_review"]

    assert review["version"] == "operator_failure_policy_review_v1"
    assert review["stop_on_first_failure"] is True
    assert review["retry_allowed"] is False
    assert review["batch_continue_allowed"] is False


def test_checklist_review_requires_all_mandatory_items():
    review = _package()["checklist_review"]

    assert review["version"] == "operator_checklist_review_v1"
    assert review["checklist_present"] is True
    assert review["all_items_required"] is True
    assert review["missing_checklist_items"] == []
    assert review["checklist_status"] == "READY_FOR_OPERATOR_CHECK"


def test_final_decision_is_ready_for_operator_review_only_not_execution():
    decision = _package()["final_decision"]

    assert decision["version"] == "operator_package_final_decision_v1"
    assert decision["decision"] == "READY_FOR_OPERATOR_REVIEW_ONLY"
    assert decision["real_test_allowed"] is False
    assert decision["execution_allowed"] is False
    assert decision["listing_create_allowed"] is False


def test_missing_critical_sections_make_package_blocked_for_review():
    job = build_listing_dry_run_job(_snapshot())
    job.pop("payload_freeze_audit")

    package = build_single_item_real_test_operator_review_package_v1(job)

    assert package["package_status"] == "BLOCKED_FOR_REVIEW"
    assert package["final_decision"]["decision"] == "BLOCKED_FOR_REVIEW"


def test_dry_run_job_exposes_operator_review_package_if_integrated():
    job = build_listing_dry_run_job(_snapshot())

    assert job["operator_review_package"]["version"] == "single_item_real_test_operator_review_package_v1"
    assert job["operator_review_package"]["execution_allowed"] is False
    assert job["operator_review_package"]["ozon_api_call_allowed"] is False


def test_batch_dry_run_still_forbids_batch_real_test():
    batch = build_batch_listing_dry_run_job([_snapshot()])

    assert batch["batch_real_test_allowed"] is False
    assert batch["batch_real_test_status"] == "FORBIDDEN"
    assert batch["items"][0]["operator_review_package"]["batch_allowed"] is False
