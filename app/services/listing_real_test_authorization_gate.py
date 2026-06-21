# -*- coding: utf-8 -*-
"""Read-only gates for future single-item listing real-test review.

The builders in this module only derive local contracts from supplied
snapshots. They do not call Ozon APIs, import images, write stock/price, read
artifacts, call providers, or write the database.
"""
from __future__ import annotations

from typing import Any


PENDING_AUTHORIZATION = "PENDING_AUTHORIZATION"


def build_real_test_authorization_gate_v1(
    real_test_request_package: dict[str, Any] | None,
    listing_payload_preview: dict[str, Any] | None,
    image_real_test_readiness: dict[str, Any] | None,
    operator_authorization: bool | None = None,
) -> dict[str, Any]:
    package = real_test_request_package or {}
    payload = listing_payload_preview or {}
    readiness = image_real_test_readiness or {}
    confirmations = list(package.get("manual_confirmation_required") or [])
    auth_recorded = operator_authorization is True

    blocking_reasons = [
        "real_execution_disabled_in_this_phase",
        "ozon_api_call_forbidden",
        "listing_create_forbidden_without_separate_release_gate",
        "image_import_forbidden_without_separate_authorization",
    ]
    if not auth_recorded:
        blocking_reasons.append("operator_authorization_missing")
    if package.get("batch_allowed") is not False:
        blocking_reasons.append("batch_scope_not_explicitly_forbidden")
    if payload.get("execution_allowed") is not False:
        blocking_reasons.append("payload_preview_execution_flag_not_locked")
    if readiness.get("real_image_import_allowed") is not False:
        blocking_reasons.append("image_import_flag_not_locked")

    return {
        "version": "real_test_authorization_gate_v1",
        "read_only": True,
        "execution_allowed": False,
        "ozon_api_call_allowed": False,
        "gate_status": "READY_FOR_MANUAL_REVIEW_ONLY" if auth_recorded else "BLOCKED",
        "authorization_status": "AUTHORIZATION_RECORDED_ONLY" if auth_recorded else "NOT_AUTHORIZED",
        "operator_authorization_required": True,
        "scope": "single_item_only",
        "batch_allowed": False,
        "stock_write_allowed": False,
        "price_update_allowed": False,
        "image_import_allowed": False,
        "listing_create_allowed": False,
        "blocking_reasons": blocking_reasons,
        "required_operator_confirmations": confirmations,
        "safety_flags": _safety_flags(),
    }


def build_allowed_api_manifest_v1() -> dict[str, Any]:
    return {
        "version": "allowed_api_manifest_v1",
        "read_only": True,
        "execution_allowed": False,
        "ozon_api_call_allowed": False,
        "api_candidates": {
            "/v3/product/import": {
                "purpose": "single_item_listing_create",
                "status": PENDING_AUTHORIZATION,
                "call_allowed": False,
            },
            "v1/product/pictures/import": {
                "purpose": "single_item_image_import",
                "status": PENDING_AUTHORIZATION,
                "call_allowed": False,
            },
        },
        "forbidden_apis": [
            "stock API",
            "price update API",
            "batch import",
            "warehouse API",
            "account API",
        ],
    }


def build_payload_freeze_audit_v1(listing_payload_preview: dict[str, Any] | None) -> dict[str, Any]:
    payload = listing_payload_preview or {}
    required_sections = {
        "offer_id": bool(payload.get("offer_id")),
        "title": bool(payload.get("title")),
        "description": bool(payload.get("description")),
        "category": _category_present(payload.get("category")),
        "attributes": bool(payload.get("attributes")),
        "price": payload.get("price") is not None,
        "weight_or_dimensions": bool(payload.get("weight") or payload.get("dimensions")),
        "image_references": _image_references_present(payload.get("image_references")),
        "inventory_policy": isinstance(payload.get("inventory_policy"), dict),
        "safety_flags": isinstance(payload.get("safety_flags"), dict),
    }
    missing_sections = [section for section, present in required_sections.items() if not present]
    forbidden_sections_present = _forbidden_payload_sections(payload)
    inventory_policy = payload.get("inventory_policy") if isinstance(payload.get("inventory_policy"), dict) else {}
    safety_flags = payload.get("safety_flags") if isinstance(payload.get("safety_flags"), dict) else {}
    inventory_policy_valid = (
        inventory_policy.get("stock_write_allowed") is False
        and inventory_policy.get("warehouse_write_allowed") is False
        and inventory_policy.get("stock_api_allowed") is False
    )
    stock_is_zero_or_omitted = _stock_is_zero_or_omitted(inventory_policy)
    safety_flags_valid = all(value is False for value in safety_flags.values()) and bool(safety_flags)
    price_present = payload.get("price") is not None
    ready_for_review = (
        not missing_sections
        and not forbidden_sections_present
        and inventory_policy_valid
        and stock_is_zero_or_omitted
        and safety_flags_valid
    )

    return {
        "version": "payload_freeze_audit_v1",
        "read_only": True,
        "execution_allowed": False,
        "payload_ready_for_operator_review": ready_for_review,
        "required_sections_present": required_sections,
        "missing_sections": missing_sections,
        "forbidden_sections_present": forbidden_sections_present,
        "inventory_policy_valid": inventory_policy_valid,
        "stock_is_zero_or_omitted": stock_is_zero_or_omitted,
        "price_present_but_update_api_forbidden": price_present,
        "image_references_present": required_sections["image_references"],
        "safety_flags_valid": safety_flags_valid,
        "audit_status": "PASSED_FOR_REVIEW" if ready_for_review else "BLOCKED",
    }


def build_image_import_authorization_gate_v1(
    image_real_test_readiness: dict[str, Any] | None,
) -> dict[str, Any]:
    readiness = image_real_test_readiness or {}
    image_payload_ready = bool(
        readiness.get("has_primary_image")
        and readiness.get("has_image_references")
        and readiness.get("ozon_payload_image_ready")
    )
    return {
        "version": "image_import_authorization_gate_v1",
        "read_only": True,
        "execution_allowed": False,
        "image_import_allowed": False,
        "separate_authorization_required": True,
        "has_primary_image": bool(readiness.get("has_primary_image")),
        "has_image_references": bool(readiness.get("has_image_references")),
        "has_image_urls": bool(readiness.get("has_image_urls")),
        "image_payload_ready_for_review": image_payload_ready,
        "ozon_picture_import_api_allowed": False,
        "status": "BLOCKED_WAITING_FOR_IMAGE_IMPORT_AUTHORIZATION",
    }


def build_response_recording_contract_v1() -> dict[str, Any]:
    return {
        "version": "real_test_response_recording_contract_v1",
        "read_only": True,
        "execution_allowed": False,
        "response_recording_required": True,
        "request_payload_snapshot_required": True,
        "status_code_required": True,
        "response_body_required": True,
        "error_body_required_on_failure": True,
        "task_id_required_if_returned": True,
        "product_id_required_if_returned": True,
        "stop_on_failure": True,
        "db_write_allowed": False,
    }


def build_failure_stop_policy_v1() -> dict[str, Any]:
    return {
        "version": "real_test_failure_stop_policy_v1",
        "stop_on_first_failure": True,
        "retry_allowed": False,
        "batch_continue_allowed": False,
        "fallback_api_allowed": False,
        "stock_retry_allowed": False,
        "price_retry_allowed": False,
        "image_retry_without_authorization_allowed": False,
        "manual_review_required_after_failure": True,
    }


def build_operator_final_real_test_checklist_v1() -> dict[str, Any]:
    return {
        "version": "operator_final_real_test_checklist_v1",
        "read_only": True,
        "execution_allowed": False,
        "all_items_required": True,
        "checklist_items": [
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
        ],
    }


def _safety_flags() -> dict[str, bool]:
    return {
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


def _category_present(category: Any) -> bool:
    return isinstance(category, dict) and bool(category.get("category_id") or category.get("type_id"))


def _image_references_present(image_references: Any) -> bool:
    if not isinstance(image_references, dict):
        return False
    return bool(image_references.get("primary_image") or image_references.get("candidates"))


def _forbidden_payload_sections(payload: dict[str, Any]) -> list[str]:
    forbidden = []
    if payload.get("execution_allowed") is not False:
        forbidden.append("execution_allowed")
    if payload.get("ozon_api_call_allowed") is True:
        forbidden.append("ozon_api_call_allowed")
    for section in ("stock_write", "warehouse_write", "price_update", "image_import"):
        if payload.get(section) is True:
            forbidden.append(section)
    return forbidden


def _stock_is_zero_or_omitted(inventory_policy: dict[str, Any]) -> bool:
    if "stock_value" not in inventory_policy:
        return True
    try:
        return float(inventory_policy.get("stock_value") or 0) == 0
    except (TypeError, ValueError):
        return False
