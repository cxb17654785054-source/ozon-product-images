# -*- coding: utf-8 -*-
"""Tests for local listing operator dry-run jobs."""
from __future__ import annotations

from app.services.listing_operator_dry_run_job import (
    build_batch_listing_dry_run_job,
    build_listing_dry_run_job,
)


def _ready_product(**overrides):
    product = {
        "product_id": "PLATFORM-38",
        "offer_id": "OFFER-38",
        "title": "Kitchen storage rack",
        "description": "Compact storage rack for kitchen counters.",
        "category_id": "17028968",
        "attributes": {"color": "white", "material": "plastic"},
        "price": 1990,
        "weight_g": 450,
        "image_readiness": {
            "status": "ready",
            "primary_image": "main.jpg",
            "candidates": ["main.jpg", "detail.jpg"],
        },
    }
    product.update(overrides)
    return product


def test_single_listing_dry_run_completed_with_payload_preview_and_safety_flags():
    job = build_listing_dry_run_job(_ready_product())

    assert job["version"] == "listing_operator_dry_run_job_v1"
    assert job["mode"] == "dry_run"
    assert job["ozon_api_allowed"] is False
    assert job["would_publish"] is False
    assert job["would_update_price"] is False
    assert job["would_update_stock"] is False
    assert job["status"] == "completed"
    assert job["payload_preview"]["product_id"] == "PLATFORM-38"
    assert job["payload_preview"]["offer_id"] == "OFFER-38"
    assert job["payload_preview"]["images"]["primary_image"] == "main.jpg"
    assert job["listing_payload_preview_v1"]["version"] == "listing_payload_preview_v1"
    assert job["listing_payload_preview_v1"]["execution_allowed"] is False
    assert job["real_test_request_package"]["version"] == "single_item_real_test_request_package_v1"
    assert job["real_test_request_package"]["real_test_allowed"] is False
    assert job["image_real_test_readiness"]["version"] == "image_real_test_readiness_v1"
    assert job["image_real_test_readiness"]["real_image_import_allowed"] is False
    assert job["real_test_authorization_gate"]["version"] == "real_test_authorization_gate_v1"
    assert job["real_test_authorization_gate"]["execution_allowed"] is False
    assert job["allowed_api_manifest"]["version"] == "allowed_api_manifest_v1"
    assert job["payload_freeze_audit"]["version"] == "payload_freeze_audit_v1"
    assert job["image_import_authorization_gate"]["image_import_allowed"] is False
    assert job["response_recording_contract"]["version"] == "real_test_response_recording_contract_v1"
    assert job["failure_stop_policy"]["stop_on_first_failure"] is True
    assert job["operator_final_checklist"]["version"] == "operator_final_real_test_checklist_v1"
    assert "dry-run completed" in "\n".join(job["logs"])
    assert "image readiness passed" in "\n".join(job["logs"])
    assert all(value is False for value in job["safety"].values())


def test_single_listing_dry_run_blocked_when_basic_facts_are_missing():
    product = _ready_product(product_id="", title="")

    job = build_listing_dry_run_job(product)

    assert job["status"] == "blocked"
    step = next(step for step in job["steps"] if step["code"] == "basic_facts_check")
    assert step["status"] == "blocked"
    assert "product_id" in step["message"]
    assert "title" in step["message"]
    assert "blocked" in "\n".join(job["logs"])


def test_single_listing_dry_run_blocked_when_image_readiness_is_missing():
    product = _ready_product(image_readiness={"status": "missing", "candidates": []})

    job = build_listing_dry_run_job(product)

    assert job["status"] == "blocked"
    step = next(step for step in job["steps"] if step["code"] == "image_readiness_check")
    assert step["status"] == "blocked"
    assert "image" in step["message"].lower()
    assert job["payload_preview"] == {}
    assert job["safety"]["provider_called"] is False
    assert job["safety"]["image_generation_called"] is False


def test_batch_listing_dry_run_summarizes_completed_and_blocked_items():
    ready = _ready_product(product_id="PLATFORM-38")
    blocked = _ready_product(
        product_id="PLATFORM-39",
        image_readiness={"status": "missing", "candidates": []},
    )

    batch = build_batch_listing_dry_run_job([ready, blocked])

    assert batch["version"] == "batch_listing_operator_dry_run_job_v1"
    assert batch["mode"] == "dry_run"
    assert batch["total"] == 2
    assert batch["completed"] == 1
    assert batch["blocked"] == 1
    assert batch["batch_real_test_allowed"] is False
    assert batch["batch_real_test_status"] == "FORBIDDEN"
    assert [item["status"] for item in batch["items"]] == ["completed", "blocked"]
    logs = "\n".join(batch["logs"])
    assert "开始批量上架 dry-run" in logs
    assert "PLATFORM-38" in logs
    assert "PLATFORM-39" in logs
    assert "批量结果" in logs
