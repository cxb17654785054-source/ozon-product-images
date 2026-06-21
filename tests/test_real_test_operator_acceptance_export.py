# -*- coding: utf-8 -*-
"""Tests for record-only operator acceptance export packages."""
from __future__ import annotations

from app.services.listing_operator_dry_run_job import (
    build_batch_listing_dry_run_job,
    build_listing_dry_run_job,
)
from app.services.listing_real_test_authorization_gate import build_real_test_authorization_gate_v1
from app.services.real_test_operator_acceptance_export import (
    build_real_test_operator_acceptance_export_v1,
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


def _authorized_job():
    job = build_listing_dry_run_job(_snapshot())
    job["real_test_authorization_gate"] = build_real_test_authorization_gate_v1(
        job["real_test_request_package"],
        job["listing_payload_preview_v1"],
        job["image_real_test_readiness"],
        operator_authorization=True,
    )
    job["operator_review_package"]["authorization_review"]["gate_status"] = "READY_FOR_MANUAL_REVIEW_ONLY"
    job["operator_review_package"]["authorization_review"]["authorization_status"] = "AUTHORIZATION_RECORDED_ONLY"
    return job


def test_normal_input_builds_record_only_export_package():
    export = build_real_test_operator_acceptance_export_v1(_authorized_job(), generated_at="2026-06-22T00:00:00Z")

    assert export["version"] == "real_test_operator_acceptance_export_v1"
    assert export["mode"] == "record_only"
    assert export["read_only"] is True
    assert export["execution_allowed"] is False
    assert export["operator_acceptance_summary"]["ready_for_human_acceptance"] is True
    assert export["final_decision"]["status"] == "READY_FOR_AUTHORIZATION_REVIEW"
    assert export["final_decision"]["real_test_authorization_allowed"] is False


def test_request_package_missing_blocks_authorization_review():
    job = _authorized_job()
    job.pop("real_test_request_package")

    export = build_real_test_operator_acceptance_export_v1(job)

    assert export["final_decision"]["status"] == "BLOCKED"
    assert "request_package_missing" in export["operator_acceptance_summary"]["blocking_sections"]
    assert export["export_manifest"]["export_allowed"] is True
    assert export["final_decision"]["real_test_authorization_allowed"] is False


def test_authorization_gate_not_allowed_blocks_final_authorization():
    export = build_real_test_operator_acceptance_export_v1(build_listing_dry_run_job(_snapshot()))

    assert export["final_decision"]["status"] == "BLOCKED"
    assert "authorization_gate_not_allowed" in export["operator_acceptance_summary"]["blocking_sections"]
    assert export["sections"]["authorization"]["real_test_authorization_allowed"] is False


def test_operator_review_package_content_is_included_in_export():
    export = build_real_test_operator_acceptance_export_v1(_authorized_job())

    sections = export["sections"]
    assert sections["operator_review_package"]["version"] == "single_item_real_test_operator_review_package_v1"
    assert sections["operator_review_package"]["payload_review"]["version"] == "operator_payload_review_v1"
    assert sections["operator_review_package"]["authorization_review"]["version"] == "operator_authorization_review_v1"
    assert sections["operator_review_package"]["image_review"]["version"] == "operator_image_review_v1"
    assert sections["operator_review_package"]["api_manifest_review"]["version"] == "operator_api_manifest_review_v1"
    assert sections["operator_review_package"]["response_recording_review"]["version"] == "operator_response_recording_review_v1"
    assert sections["operator_review_package"]["failure_policy_review"]["version"] == "operator_failure_policy_review_v1"
    assert sections["operator_review_package"]["final_decision"]["real_test_allowed"] is False


def test_safety_flags_keep_all_real_actions_forbidden():
    export = build_real_test_operator_acceptance_export_v1(_authorized_job())

    assert export["ozon_api_allowed"] is False
    assert export["would_publish"] is False
    assert export["would_import_images"] is False
    assert export["would_update_price"] is False
    assert export["would_update_stock"] is False
    safety = export["sections"]["safety"]
    assert safety["real_publish_allowed"] is False
    assert safety["db_write_allowed"] is False
    assert safety["provider_calls_allowed"] is False


def test_price_stock_policy_explicitly_forbids_write_operations():
    policy = build_real_test_operator_acceptance_export_v1(_authorized_job())["sections"]["price_stock_policy"]

    assert policy["price_update_allowed"] is False
    assert policy["stock_write_allowed"] is False
    assert policy["stock_api_allowed"] is False
    assert policy["stock_greater_than_zero_allowed"] is False
    assert policy["price_change_allowed"] is False


def test_image_import_generation_ocr_and_vision_are_forbidden():
    image = build_real_test_operator_acceptance_export_v1(_authorized_job())["sections"]["image_readiness"]

    assert image["would_import_images"] is False
    assert image["image_import_allowed"] is False
    assert image["image_generation_allowed"] is False
    assert image["ocr_allowed"] is False
    assert image["vision_allowed"] is False
    assert image["provider_calls_allowed"] is False


def test_export_manifest_is_would_create_only_and_does_not_write_files(tmp_path):
    export = build_real_test_operator_acceptance_export_v1(_authorized_job(), export_root=str(tmp_path))

    assert export["export_manifest"]["record_only"] is True
    assert export["export_manifest"]["files_would_be_created"]
    assert export["export_manifest"]["files_created"] == []
    assert list(tmp_path.iterdir()) == []


def test_final_decision_never_allows_real_test_execution():
    export = build_real_test_operator_acceptance_export_v1(_authorized_job())

    assert export["final_decision"]["real_test_authorization_allowed"] is False
    assert export["final_decision"]["execution_allowed"] is False
    assert export["final_decision"]["ozon_api_allowed"] is False


def test_batch_real_test_export_is_forbidden():
    batch = build_batch_listing_dry_run_job([_snapshot()])

    export = build_real_test_operator_acceptance_export_v1(batch)

    assert export["sections"]["batch_policy"]["batch_input"] is True
    assert export["sections"]["batch_policy"]["batch_real_test_allowed"] is False
    assert export["sections"]["batch_policy"]["batch_real_test_status"] == "FORBIDDEN"
    assert "batch_real_test_forbidden" in export["operator_acceptance_summary"]["blocking_sections"]
