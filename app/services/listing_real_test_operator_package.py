# -*- coding: utf-8 -*-
"""Read-only operator review package for single-item real-test preparation.

This module only summarizes already supplied dry-run results. It does not read
files, write the database, call Ozon APIs, import images, or call providers.
"""
from __future__ import annotations

from typing import Any


READY_FOR_OPERATOR_REVIEW = "READY_FOR_OPERATOR_REVIEW"
BLOCKED_FOR_REVIEW = "BLOCKED_FOR_REVIEW"
READY_FOR_OPERATOR_REVIEW_ONLY = "READY_FOR_OPERATOR_REVIEW_ONLY"

MANDATORY_CHECKLIST_ITEMS = [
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
]


def build_single_item_real_test_operator_review_package_v1(
    dry_run_job_result: dict[str, Any] | None,
    operator_note: str | None = None,
) -> dict[str, Any]:
    job = dry_run_job_result or {}
    payload = _dict_value(job, "listing_payload_preview_v1")
    request_package = _dict_value(job, "real_test_request_package")
    image_readiness = _dict_value(job, "image_real_test_readiness")
    authorization_gate = _dict_value(job, "real_test_authorization_gate")
    api_manifest = _dict_value(job, "allowed_api_manifest")
    payload_audit = _dict_value(job, "payload_freeze_audit")
    image_gate = _dict_value(job, "image_import_authorization_gate")
    response_contract = _dict_value(job, "response_recording_contract")
    failure_policy = _dict_value(job, "failure_stop_policy")
    checklist = _dict_value(job, "operator_final_checklist")

    payload_review = _payload_review(payload, payload_audit)
    authorization_review = _authorization_review(authorization_gate)
    image_review = _image_review(image_readiness, image_gate)
    api_manifest_review = _api_manifest_review(api_manifest)
    response_recording_review = _response_recording_review(response_contract)
    failure_policy_review = _failure_policy_review(failure_policy)
    checklist_review = _checklist_review(checklist)

    section_reviews = [
        payload_review["payload_status"],
        authorization_review["review_status"],
        image_review["image_review_status"],
        api_manifest_review["review_status"],
        response_recording_review["review_status"],
        failure_policy_review["review_status"],
        checklist_review["checklist_status"],
    ]
    ready_for_review = all(status in {READY_FOR_OPERATOR_REVIEW, "READY_FOR_OPERATOR_CHECK"} for status in section_reviews)
    package_status = READY_FOR_OPERATOR_REVIEW if ready_for_review else BLOCKED_FOR_REVIEW

    return {
        "version": "single_item_real_test_operator_review_package_v1",
        "read_only": True,
        "execution_allowed": False,
        "ozon_api_call_allowed": False,
        "real_publish_allowed": False,
        "real_image_import_allowed": False,
        "stock_write_allowed": False,
        "price_update_allowed": False,
        "batch_allowed": False,
        "package_status": package_status,
        "source_sections": _source_sections(
            payload,
            request_package,
            image_readiness,
            authorization_gate,
            api_manifest,
            payload_audit,
            image_gate,
            response_contract,
            failure_policy,
            checklist,
        ),
        "operator_summary": _operator_summary(
            payload,
            authorization_gate,
            image_readiness,
            payload_audit,
            checklist_review,
            operator_note,
        ),
        "risk_summary": _risk_summary(package_status, payload_review, authorization_review, image_review),
        "payload_review": payload_review,
        "authorization_review": authorization_review,
        "image_review": image_review,
        "api_manifest_review": api_manifest_review,
        "response_recording_review": response_recording_review,
        "failure_policy_review": failure_policy_review,
        "checklist_review": checklist_review,
        "final_decision": _final_decision(package_status),
        "safety_flags": _safety_flags(),
    }


def _source_sections(
    payload: dict[str, Any],
    request_package: dict[str, Any],
    image_readiness: dict[str, Any],
    authorization_gate: dict[str, Any],
    api_manifest: dict[str, Any],
    payload_audit: dict[str, Any],
    image_gate: dict[str, Any],
    response_contract: dict[str, Any],
    failure_policy: dict[str, Any],
    checklist: dict[str, Any],
) -> dict[str, Any]:
    return {
        "listing_payload_preview_v1": _section(payload),
        "single_item_real_test_request_package_v1": _section(request_package),
        "image_real_test_readiness_v1": _section(image_readiness),
        "real_test_authorization_gate_v1": _section(authorization_gate),
        "allowed_api_manifest_v1": _section(api_manifest),
        "payload_freeze_audit_v1": _section(payload_audit),
        "image_import_authorization_gate_v1": _section(image_gate),
        "real_test_response_recording_contract_v1": _section(response_contract),
        "real_test_failure_stop_policy_v1": _section(failure_policy),
        "operator_final_real_test_checklist_v1": _section(checklist),
    }


def _operator_summary(
    payload: dict[str, Any],
    authorization_gate: dict[str, Any],
    image_readiness: dict[str, Any],
    payload_audit: dict[str, Any],
    checklist_review: dict[str, Any],
    operator_note: str | None,
) -> dict[str, Any]:
    category = payload.get("category") if isinstance(payload.get("category"), dict) else {}
    return {
        "version": "operator_real_test_summary_v1",
        "product_identity": {
            "offer_id": payload.get("offer_id") or "",
            "title": payload.get("title") or "",
            "category": category,
            "category/type": category,
        },
        "what_will_be_tested": [
            "single item only",
            "listing create candidate only",
            "image import candidate only",
        ],
        "what_is_forbidden": [
            "batch",
            "stock write",
            "price update API",
            "warehouse/account API",
            "provider/OCR/vision/image generation",
        ],
        "current_gate_status": authorization_gate.get("gate_status") or "MISSING",
        "current_image_status": image_readiness.get("image_import_status") or "MISSING",
        "current_payload_status": payload_audit.get("audit_status") or "MISSING",
        "required_human_actions": list(checklist_review.get("checklist_items") or []),
        "cannot_execute_reason": [
            "operator_review_package_is_read_only",
            "real_test_authorization_not_granted_by_this_package",
            "ozon_api_call_allowed_false",
        ],
        "operator_note": operator_note or "",
    }


def _risk_summary(
    package_status: str,
    payload_review: dict[str, Any],
    authorization_review: dict[str, Any],
    image_review: dict[str, Any],
) -> dict[str, Any]:
    return {
        "version": "operator_package_risk_summary_v1",
        "package_status": package_status,
        "blocking_sections": [
            name
            for name, ready in {
                "payload_review": payload_review["payload_status"] == READY_FOR_OPERATOR_REVIEW,
                "authorization_review": authorization_review["review_status"] == READY_FOR_OPERATOR_REVIEW,
                "image_review": image_review["image_review_status"] == READY_FOR_OPERATOR_REVIEW,
            }.items()
            if not ready
        ],
        "execution_risk_locked": True,
        "real_write_paths_locked": True,
    }


def _payload_review(payload: dict[str, Any], audit: dict[str, Any]) -> dict[str, Any]:
    payload_present = bool(payload)
    audit_present = bool(audit)
    required_fields = audit.get("required_sections_present") if isinstance(audit.get("required_sections_present"), dict) else {}
    missing_fields = list(audit.get("missing_sections") or [])
    stock_zero_or_omitted = audit.get("stock_is_zero_or_omitted") is True
    ready = (
        payload_present
        and audit_present
        and audit.get("audit_status") == "PASSED_FOR_REVIEW"
        and stock_zero_or_omitted
    )
    return {
        "version": "operator_payload_review_v1",
        "payload_present": payload_present,
        "payload_review_allowed": payload_present,
        "payload_execution_allowed": False,
        "required_fields_present": required_fields,
        "missing_fields": missing_fields,
        "inventory_policy_summary": payload.get("inventory_policy") or {},
        "stock_zero_or_omitted": stock_zero_or_omitted,
        "image_references_present": audit.get("image_references_present") is True,
        "price_present": audit.get("price_present_but_update_api_forbidden") is True,
        "price_update_api_allowed": False,
        "payload_status": READY_FOR_OPERATOR_REVIEW if ready else "BLOCKED",
    }


def _authorization_review(gate: dict[str, Any]) -> dict[str, Any]:
    ready = bool(gate) and gate.get("execution_allowed") is False and gate.get("ozon_api_call_allowed") is False
    return {
        "version": "operator_authorization_review_v1",
        "gate_status": gate.get("gate_status") or "MISSING",
        "authorization_status": gate.get("authorization_status") or "MISSING",
        "operator_authorization_required": gate.get("operator_authorization_required") is True,
        "execution_allowed": False,
        "ozon_api_call_allowed": False,
        "blocking_reasons": list(gate.get("blocking_reasons") or []),
        "required_confirmations": list(gate.get("required_operator_confirmations") or []),
        "review_status": READY_FOR_OPERATOR_REVIEW if ready else BLOCKED_FOR_REVIEW,
    }


def _image_review(readiness: dict[str, Any], gate: dict[str, Any]) -> dict[str, Any]:
    image_payload_ready = gate.get("image_payload_ready_for_review") is True
    ready = bool(readiness) and bool(gate) and image_payload_ready and gate.get("image_import_allowed") is False
    return {
        "version": "operator_image_review_v1",
        "has_primary_image": readiness.get("has_primary_image") is True or gate.get("has_primary_image") is True,
        "has_image_urls": readiness.get("has_image_urls") is True or gate.get("has_image_urls") is True,
        "has_image_references": readiness.get("has_image_references") is True or gate.get("has_image_references") is True,
        "image_payload_ready_for_review": image_payload_ready,
        "image_import_allowed": False,
        "separate_image_import_authorization_required": True,
        "ozon_picture_import_api_allowed": False,
        "image_review_status": READY_FOR_OPERATOR_REVIEW if ready else BLOCKED_FOR_REVIEW,
    }


def _api_manifest_review(manifest: dict[str, Any]) -> dict[str, Any]:
    candidates = manifest.get("api_candidates") if isinstance(manifest.get("api_candidates"), dict) else {}
    forbidden_apis = list(manifest.get("forbidden_apis") or [])
    pending_only = bool(candidates) and all(
        isinstance(api, dict) and api.get("status") == "PENDING_AUTHORIZATION" and api.get("call_allowed") is False
        for api in candidates.values()
    )
    ready = bool(manifest) and pending_only and manifest.get("ozon_api_call_allowed") is False
    return {
        "version": "operator_api_manifest_review_v1",
        "candidate_apis": candidates,
        "forbidden_apis": forbidden_apis,
        "all_candidate_apis_pending_only": pending_only,
        "any_api_call_allowed": False,
        "stock_api_forbidden": "stock API" in forbidden_apis,
        "price_update_api_forbidden": "price update API" in forbidden_apis,
        "batch_api_forbidden": "batch import" in forbidden_apis,
        "warehouse_api_forbidden": "warehouse API" in forbidden_apis,
        "account_api_forbidden": "account API" in forbidden_apis,
        "review_status": READY_FOR_OPERATOR_REVIEW if ready else BLOCKED_FOR_REVIEW,
    }


def _response_recording_review(contract: dict[str, Any]) -> dict[str, Any]:
    ready = bool(contract) and all(
        contract.get(key) is True
        for key in (
            "response_recording_required",
            "request_payload_snapshot_required",
            "status_code_required",
            "response_body_required",
            "error_body_required_on_failure",
        )
    )
    return {
        "version": "operator_response_recording_review_v1",
        "response_recording_required": contract.get("response_recording_required") is True,
        "request_payload_snapshot_required": contract.get("request_payload_snapshot_required") is True,
        "status_code_required": contract.get("status_code_required") is True,
        "response_body_required": contract.get("response_body_required") is True,
        "error_body_required_on_failure": contract.get("error_body_required_on_failure") is True,
        "db_write_allowed": False,
        "review_status": READY_FOR_OPERATOR_REVIEW if ready and contract.get("db_write_allowed") is False else BLOCKED_FOR_REVIEW,
    }


def _failure_policy_review(policy: dict[str, Any]) -> dict[str, Any]:
    ready = bool(policy) and policy.get("stop_on_first_failure") is True and policy.get("retry_allowed") is False
    return {
        "version": "operator_failure_policy_review_v1",
        "stop_on_first_failure": policy.get("stop_on_first_failure") is True,
        "retry_allowed": False,
        "batch_continue_allowed": False,
        "fallback_api_allowed": False,
        "manual_review_required_after_failure": policy.get("manual_review_required_after_failure") is True,
        "review_status": READY_FOR_OPERATOR_REVIEW if ready else BLOCKED_FOR_REVIEW,
    }


def _checklist_review(checklist: dict[str, Any]) -> dict[str, Any]:
    items = list(checklist.get("checklist_items") or [])
    missing_items = [item for item in MANDATORY_CHECKLIST_ITEMS if item not in items]
    ready = bool(checklist) and checklist.get("all_items_required") is True and not missing_items
    return {
        "version": "operator_checklist_review_v1",
        "checklist_present": bool(checklist),
        "all_items_required": checklist.get("all_items_required") is True,
        "checklist_items": items,
        "missing_checklist_items": missing_items,
        "checklist_status": "READY_FOR_OPERATOR_CHECK" if ready else "BLOCKED",
    }


def _final_decision(package_status: str) -> dict[str, Any]:
    return {
        "version": "operator_package_final_decision_v1",
        "decision": READY_FOR_OPERATOR_REVIEW_ONLY if package_status == READY_FOR_OPERATOR_REVIEW else BLOCKED_FOR_REVIEW,
        "real_test_allowed": False,
        "execution_allowed": False,
        "ozon_api_call_allowed": False,
        "listing_create_allowed": False,
        "image_import_allowed": False,
        "stock_write_allowed": False,
        "price_update_allowed": False,
        "batch_allowed": False,
        "next_step": "operator_review_required_before_any_real_test_authorization",
    }


def _safety_flags() -> dict[str, bool]:
    return {
        "ozon_api_call_allowed": False,
        "real_publish_allowed": False,
        "real_image_import_allowed": False,
        "stock_write_allowed": False,
        "price_update_allowed": False,
        "batch_allowed": False,
        "db_write_allowed": False,
        "provider_calls_allowed": False,
        "ocr_allowed": False,
        "vision_allowed": False,
        "image_generation_allowed": False,
    }


def _section(section: dict[str, Any]) -> dict[str, Any]:
    return {
        "present": bool(section),
        "version": section.get("version") or "",
    }


def _dict_value(source: dict[str, Any], key: str) -> dict[str, Any]:
    value = source.get(key)
    return value if isinstance(value, dict) else {}
