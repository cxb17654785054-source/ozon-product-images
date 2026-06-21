# -*- coding: utf-8 -*-
"""Image Quality Evidence Bridge v1 - connects task evidence to quality gates."""
from __future__ import annotations

from typing import Any

BRIDGE_VERSION = "image_quality_evidence_bridge_v1"
CONTRACT_ONLY_STATUS = "CONTRACT_ONLY"

STATUS_WAITING = "BLOCKED_WAITING_FOR_QUALITY_EVIDENCE"
STATUS_INCOMPLETE = "BLOCKED_INCOMPLETE_QUALITY_EVIDENCE"
STATUS_SIMULATED = "EVIDENCE_RECORDED_REIMPORT_STILL_BLOCKED"
STATUS_READY = "QUALITY_EVIDENCE_READY_REIMPORT_REQUIRES_SEPARATE_AUTHORIZATION"

GATE_MAPPING = {
    "main_image": "CLICK_TEST_QUALITY_GATE",
    "detail_image_1": "LOCALIZATION_QUALITY_GATE",
    "detail_image_2": "LOCALIZATION_QUALITY_GATE",
    "detail_image_3": "LOCALIZATION_QUALITY_GATE",
    "image_set": "IMAGE_SET_QUALITY_GATE",
}

DEFAULT_TASK_EVIDENCE_REQUIREMENTS = {
    "main_image": {
        "quality_gate": "CLICK_TEST_QUALITY_GATE",
        "evidence_type": "REAL_QUALITY_EVIDENCE",
        "requires_human_review": True,
        "product_fidelity_check": True,
        "no_cjk_text_check": True,
        "background_cleanliness_check": True,
        "russian_text_readability_check": True,
    },
    "detail_image_1": {
        "quality_gate": "LOCALIZATION_QUALITY_GATE",
        "evidence_type": "REAL_QUALITY_EVIDENCE",
        "requires_human_review": True,
        "no_cjk_text_remaining_check": True,
        "russian_text_fit_check": True,
        "text_readability_check": True,
        "product_visibility_check": True,
    },
    "detail_image_2": {
        "quality_gate": "LOCALIZATION_QUALITY_GATE",
        "evidence_type": "REAL_QUALITY_EVIDENCE",
        "requires_human_review": True,
        "no_cjk_text_remaining_check": True,
        "russian_text_fit_check": True,
        "text_readability_check": True,
        "product_visibility_check": True,
    },
    "detail_image_3": {
        "quality_gate": "LOCALIZATION_QUALITY_GATE",
        "evidence_type": "REAL_QUALITY_EVIDENCE",
        "requires_human_review": True,
        "no_cjk_text_remaining_check": True,
        "russian_text_fit_check": True,
        "text_readability_check": True,
        "product_visibility_check": True,
    },
}

BLOCKED_ACTIONS = [
    "read_real_images",
    "call_ocr",
    "call_vision",
    "call_image_generation_provider",
    "export_jpeg_png",
    "reimport_ozon_images",
    "write_database",
    "run_external_collection",
    "call_translation_provider",
    "modify_image_pixels",
]

SAFETY_FLAGS = {
    "read_only": True,
    "execution_allowed": False,
    "real_image_read_allowed": False,
    "provider_calls_allowed": False,
    "ocr_allowed": False,
    "vision_allowed": False,
    "image_generation_allowed": False,
    "image_export_allowed": False,
    "ozon_reimport_allowed": False,
    "db_write_allowed": False,
    "external_collection_allowed": False,
}

EXECUTION_GUARD = {
    "execution_allowed": False,
    "real_image_read_allowed": False,
    "provider_calls_allowed": False,
    "ocr_allowed": False,
    "vision_allowed": False,
    "image_generation_allowed": False,
    "image_export_allowed": False,
    "ozon_reimport_allowed": False,
    "db_write_allowed": False,
    "external_collection_allowed": False,
}


def build_image_quality_evidence_bridge_v1(
    task_plan: dict | None = None,
    quality_evidence: dict | None = None,
    quality_gate_contract: dict | None = None,
) -> dict[str, Any]:
    """Build a contract-only bridge between task evidence and quality gates.

    This function evaluates quality evidence against task requirements but
    does NOT execute any real validation, image reading, or reimport operations.
    """
    task_requirements = _extract_task_requirements(task_plan)
    evidence_status = _evaluate_evidence_status(quality_evidence)
    missing_evidence = _identify_missing_evidence(task_requirements, quality_evidence)
    invalid_evidence = _identify_invalid_evidence(quality_evidence)
    status = _determine_status(evidence_status, missing_evidence)
    reimport_readiness = _build_reimport_readiness(evidence_status)

    return {
        "version": BRIDGE_VERSION,
        "status": status,
        "execution_allowed": False,
        "evidence_status": evidence_status,
        "task_evidence_requirements": task_requirements,
        "gate_mapping": dict(GATE_MAPPING),
        "reimport_readiness": reimport_readiness,
        "missing_evidence": missing_evidence,
        "invalid_evidence": invalid_evidence,
        "next_action": _next_action(status, missing_evidence),
        "execution_guard": dict(EXECUTION_GUARD),
        "blocked_actions": list(BLOCKED_ACTIONS),
        "safety_flags": dict(SAFETY_FLAGS),
    }


def _extract_task_requirements(task_plan: dict | None) -> dict[str, Any]:
    if not task_plan:
        return dict(DEFAULT_TASK_EVIDENCE_REQUIREMENTS)

    tasks = task_plan.get("tasks") or {}
    requirements = {}

    for slot_name in ("main_image", "detail_image_1", "detail_image_2", "detail_image_3"):
        task = tasks.get(slot_name) or {}
        task_req = task.get("quality_evidence_requirements")
        if task_req:
            requirements[slot_name] = dict(task_req)
        else:
            requirements[slot_name] = dict(DEFAULT_TASK_EVIDENCE_REQUIREMENTS.get(slot_name, {}))

    return requirements


def _evaluate_evidence_status(quality_evidence: dict | None) -> dict[str, Any]:
    if not quality_evidence:
        return {
            "has_evidence": False,
            "is_complete": False,
            "is_simulated": False,
            "marked_real_quality_evidence": False,
            "quality_gate_passed": False,
            "reimport_allowed": False,
        }

    slots = quality_evidence.get("slots") or {}
    has_evidence = bool(
        quality_evidence.get("evidence_present")
        or quality_evidence.get("images")
        or slots
    )
    is_simulated = bool(
        quality_evidence.get("is_simulated")
        or quality_evidence.get("evidence_type") == "SIMULATED_QUALITY_EVIDENCE"
    )
    marked_real = bool(quality_evidence.get("marked_real_quality_evidence"))
    gate_passed = bool(quality_evidence.get("quality_gate_passed") or quality_evidence.get("gate_status") == "PASSED")

    is_complete = _check_evidence_completeness(slots)

    return {
        "has_evidence": has_evidence,
        "is_complete": is_complete,
        "is_simulated": is_simulated,
        "marked_real_quality_evidence": marked_real,
        "quality_gate_passed": gate_passed,
        "reimport_allowed": False,  # Always False - reimport requires separate authorization
    }


def _check_evidence_completeness(slots: dict) -> bool:
    if not slots:
        return False

    required_slots = ["main_image", "detail_image_1", "detail_image_2", "detail_image_3"]
    for slot_name in required_slots:
        slot = slots.get(slot_name) or {}
        if not slot.get("evidence_present") and not slot.get("quality_gate_passed"):
            return False
    return True


def _identify_missing_evidence(
    task_requirements: dict,
    quality_evidence: dict | None,
) -> list[str]:
    if not quality_evidence:
        return ["main_image", "detail_image_1", "detail_image_2", "detail_image_3"]

    missing = []
    slots = quality_evidence.get("slots") or {}

    for slot_name in ("main_image", "detail_image_1", "detail_image_2", "detail_image_3"):
        slot = slots.get(slot_name) or {}
        if not slot.get("evidence_present") and not slot.get("quality_gate_passed"):
            missing.append(slot_name)

    return missing


def _identify_invalid_evidence(quality_evidence: dict | None) -> list[str]:
    if not quality_evidence:
        return []

    invalid = []
    evidence_type = quality_evidence.get("evidence_type") or ""
    if "SIMULATED" in evidence_type.upper() or quality_evidence.get("is_simulated"):
        invalid.append("evidence_is_simulated_not_real")

    if quality_evidence.get("marked_real_quality_evidence") is False:
        invalid.append("evidence_not_marked_as_real_quality_evidence")

    return invalid


def _determine_status(evidence_status: dict, missing_evidence: list[str]) -> str:
    if not evidence_status.get("has_evidence"):
        return STATUS_WAITING

    if missing_evidence:
        return STATUS_INCOMPLETE

    if evidence_status.get("is_simulated"):
        return STATUS_SIMULATED

    if evidence_status.get("marked_real_quality_evidence"):
        return STATUS_READY

    return STATUS_SIMULATED


def _build_reimport_readiness(evidence_status: dict) -> dict[str, Any]:
    return {
        "ozon_reimport_allowed": False,
        "requires_quality_evidence": True,
        "requires_separate_reimport_authorization": True,
        "reason": "Quality evidence readiness does not grant reimport authorization; reimport requires explicit user approval via authorization request package",
        "evidence_ready": evidence_status.get("marked_real_quality_evidence") is True,
    }


def _next_action(status: str, missing_evidence: list[str]) -> str:
    if status == STATUS_WAITING:
        return "provide_quality_evidence_for_all_image_slots"
    if status == STATUS_INCOMPLETE:
        return f"provide_quality_evidence_for_missing_slots: {', '.join(missing_evidence)}"
    if status == STATUS_SIMULATED:
        return "replace_simulated_evidence_with_real_quality_evidence_and_mark_as_real"
    if status == STATUS_READY:
        return "request_reimport_authorization_package"
    return "provide_quality_evidence"
