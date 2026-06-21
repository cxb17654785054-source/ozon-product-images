# -*- coding: utf-8 -*-
"""Record-only export package for pre-authorization operator acceptance.

The builder in this module only reshapes supplied dry-run/review dictionaries.
It does not read files, create files, write the database, call Ozon APIs,
import images, or call providers.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


EXPORT_VERSION = "real_test_operator_acceptance_export_v1"
PENDING_OPERATOR_ACCEPTANCE = "PENDING_OPERATOR_ACCEPTANCE"
READY_FOR_AUTHORIZATION_REVIEW = "READY_FOR_AUTHORIZATION_REVIEW"
BLOCKED = "BLOCKED"


def build_real_test_operator_acceptance_export_v1(
    dry_run_job_result: dict[str, Any] | None,
    generated_at: str | None = None,
    export_root: str | None = None,
) -> dict[str, Any]:
    """Build a local record-only export preview for operator acceptance."""
    job = dry_run_job_result or {}
    is_batch = job.get("version") == "batch_listing_operator_dry_run_job_v1"

    request_package = _dict_value(job, "real_test_request_package")
    authorization_gate = _dict_value(job, "real_test_authorization_gate")
    operator_review_package = _dict_value(job, "operator_review_package")
    payload_preview = _dict_value(job, "listing_payload_preview_v1")
    dry_run_version = str(job.get("version") or "")

    source_packages = {
        "request_package_version": request_package.get("version") or "",
        "authorization_gate_version": authorization_gate.get("version") or "",
        "operator_review_package_version": operator_review_package.get("version") or "",
        "dry_run_job_version": dry_run_version,
    }
    blocking_sections = _blocking_sections(
        request_package,
        authorization_gate,
        operator_review_package,
        is_batch,
    )
    warning_sections = _warning_sections(operator_review_package)
    ready_for_human_acceptance = not blocking_sections
    final_status = READY_FOR_AUTHORIZATION_REVIEW if ready_for_human_acceptance else BLOCKED

    return {
        "version": EXPORT_VERSION,
        "mode": "record_only",
        "read_only": True,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "would_publish": False,
        "would_import_images": False,
        "would_update_price": False,
        "would_update_stock": False,
        "source_packages": source_packages,
        "operator_acceptance_summary": {
            "product_id": job.get("product_id") or payload_preview.get("offer_id") or "",
            "offer_id": job.get("offer_id") or payload_preview.get("offer_id") or "",
            "title": payload_preview.get("title") or "",
            "current_decision": PENDING_OPERATOR_ACCEPTANCE,
            "ready_for_human_acceptance": ready_for_human_acceptance,
            "blocking_sections": blocking_sections,
            "warning_sections": warning_sections,
        },
        "checklist": _checklist(operator_review_package, blocking_sections),
        "sections": {
            "payload_preview": payload_preview,
            "authorization": _authorization_section(authorization_gate),
            "safety": _safety_section(),
            "image_readiness": _image_section(job),
            "price_stock_policy": _price_stock_policy(),
            "failure_policy": _failure_policy_section(job),
            "operator_notes": _operator_notes(operator_review_package),
            "operator_review_package": operator_review_package,
            "batch_policy": _batch_policy(is_batch, job),
        },
        "export_manifest": {
            "generated_at": generated_at or _utc_now(),
            "record_only": True,
            "export_allowed": True,
            "export_blockers": [],
            "export_root": export_root or "",
            "files_would_be_created": _files_would_be_created(job),
            "files_created": [],
        },
        "final_decision": {
            "status": final_status,
            "real_test_authorization_allowed": False,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "reason": _final_reason(final_status, blocking_sections),
        },
    }


def _blocking_sections(
    request_package: dict[str, Any],
    authorization_gate: dict[str, Any],
    operator_review_package: dict[str, Any],
    is_batch: bool,
) -> list[str]:
    blockers = []
    if not request_package:
        blockers.append("request_package_missing")
    if not authorization_gate:
        blockers.append("authorization_gate_missing")
    elif authorization_gate.get("gate_status") != "READY_FOR_MANUAL_REVIEW_ONLY":
        blockers.append("authorization_gate_not_allowed")
    if not operator_review_package:
        blockers.append("operator_review_package_missing")
    elif operator_review_package.get("package_status") != "READY_FOR_OPERATOR_REVIEW":
        blockers.append("operator_review_package_not_ready")
    if is_batch:
        blockers.append("batch_real_test_forbidden")
    return blockers


def _warning_sections(operator_review_package: dict[str, Any]) -> list[str]:
    if not operator_review_package:
        return ["operator_review_package_unavailable"]
    risk = _dict_value(operator_review_package, "risk_summary")
    return list(risk.get("blocking_sections") or [])


def _checklist(operator_review_package: dict[str, Any], blocking_sections: list[str]) -> list[dict[str, Any]]:
    payload_review = _dict_value(operator_review_package, "payload_review")
    authorization_review = _dict_value(operator_review_package, "authorization_review")
    image_review = _dict_value(operator_review_package, "image_review")
    api_manifest_review = _dict_value(operator_review_package, "api_manifest_review")
    response_review = _dict_value(operator_review_package, "response_recording_review")
    failure_review = _dict_value(operator_review_package, "failure_policy_review")
    final_decision = _dict_value(operator_review_package, "final_decision")

    return [
        _item("payload_review", "Payload 人工复核", payload_review.get("payload_status"), True, payload_review),
        _item("authorization_review", "授权门人工复核", authorization_review.get("review_status"), True, authorization_review),
        _item("image_review", "图片导入复核", image_review.get("image_review_status"), True, image_review),
        _item("api_manifest_review", "接口清单复核", api_manifest_review.get("review_status"), True, api_manifest_review),
        _item("response_recording_review", "响应记录复核", response_review.get("review_status"), True, response_review),
        _item("failure_policy_review", "失败策略复核", failure_review.get("review_status"), True, failure_review),
        {
            "id": "final_decision",
            "label": "最终决定复核",
            "status": "BLOCKED" if blocking_sections else "PASS",
            "required": True,
            "evidence": [final_decision],
        },
    ]


def _item(
    item_id: str,
    label: str,
    source_status: Any,
    required: bool,
    evidence: dict[str, Any],
) -> dict[str, Any]:
    return {
        "id": item_id,
        "label": label,
        "status": _status_from_review(source_status, bool(evidence)),
        "required": required,
        "evidence": [evidence] if evidence else [],
    }


def _status_from_review(source_status: Any, present: bool) -> str:
    if not present:
        return "BLOCKED"
    if source_status in {"READY_FOR_OPERATOR_REVIEW", "READY_FOR_OPERATOR_CHECK"}:
        return "PASS"
    if source_status in {"BLOCKED", "BLOCKED_FOR_REVIEW"}:
        return "BLOCKED"
    return "WARN"


def _authorization_section(gate: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": gate,
        "real_test_authorization_allowed": False,
        "execution_allowed": False,
        "ozon_api_call_allowed": False,
        "gate_ready_for_review": gate.get("gate_status") == "READY_FOR_MANUAL_REVIEW_ONLY",
        "authorization_recorded_only": gate.get("authorization_status") == "AUTHORIZATION_RECORDED_ONLY",
    }


def _safety_section() -> dict[str, bool]:
    return {
        "record_only": True,
        "read_only": True,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_publish_allowed": False,
        "image_import_allowed": False,
        "image_generation_allowed": False,
        "ocr_allowed": False,
        "vision_allowed": False,
        "provider_calls_allowed": False,
        "price_update_allowed": False,
        "stock_write_allowed": False,
        "db_write_allowed": False,
    }


def _image_section(job: dict[str, Any]) -> dict[str, Any]:
    readiness = _dict_value(job, "image_real_test_readiness")
    image_gate = _dict_value(job, "image_import_authorization_gate")
    return {
        "source_readiness": readiness,
        "source_gate": image_gate,
        "would_import_images": False,
        "image_import_allowed": False,
        "image_generation_allowed": False,
        "vision_allowed": False,
        "ocr_allowed": False,
        "provider_calls_allowed": False,
        "ozon_picture_import_api_allowed": False,
    }


def _price_stock_policy() -> dict[str, Any]:
    return {
        "would_update_price": False,
        "would_update_stock": False,
        "price_update_allowed": False,
        "stock_write_allowed": False,
        "stock_api_allowed": False,
        "stock_greater_than_zero_allowed": False,
        "price_change_allowed": False,
        "warehouse_write_allowed": False,
        "forbidden_rules": [
            "no_price_update",
            "no_stock_update",
            "stock_api_forbidden",
            "stock_greater_than_zero_forbidden",
            "price_change_forbidden",
        ],
    }


def _failure_policy_section(job: dict[str, Any]) -> dict[str, Any]:
    policy = _dict_value(job, "failure_stop_policy")
    return {
        "source": policy,
        "stop_on_first_failure": policy.get("stop_on_first_failure") is True,
        "retry_allowed": False,
        "batch_continue_allowed": False,
        "fallback_api_allowed": False,
    }


def _operator_notes(operator_review_package: dict[str, Any]) -> dict[str, Any]:
    summary = _dict_value(operator_review_package, "operator_summary")
    return {
        "operator_note": summary.get("operator_note") or "",
        "required_human_actions": list(summary.get("required_human_actions") or []),
        "cannot_execute_reason": list(summary.get("cannot_execute_reason") or []),
    }


def _batch_policy(is_batch: bool, job: dict[str, Any]) -> dict[str, Any]:
    return {
        "batch_input": is_batch,
        "batch_real_test_allowed": False,
        "batch_real_test_status": "FORBIDDEN",
        "total": job.get("total") if is_batch else 1,
    }


def _files_would_be_created(job: dict[str, Any]) -> list[str]:
    offer_id = str(job.get("offer_id") or job.get("product_id") or "UNKNOWN").replace("\\", "_").replace("/", "_")
    return [
        f"{offer_id}_operator_acceptance_export.json",
        f"{offer_id}_operator_acceptance_summary.json",
        f"{offer_id}_operator_acceptance_manifest.json",
    ]


def _final_reason(status: str, blocking_sections: list[str]) -> str:
    if status == READY_FOR_AUTHORIZATION_REVIEW:
        return "record_only_export_ready_for_human_authorization_review_but_execution_still_forbidden"
    return "blocked_before_authorization_review: " + ", ".join(blocking_sections)


def _dict_value(source: dict[str, Any], key: str) -> dict[str, Any]:
    value = source.get(key)
    return value if isinstance(value, dict) else {}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
