# -*- coding: utf-8 -*-
"""Tests for image quality evidence bridge v1 contract."""
from __future__ import annotations

from app.services.image_quality_evidence_bridge import (
    BLOCKED_ACTIONS,
    EXECUTION_GUARD,
    GATE_MAPPING,
    SAFETY_FLAGS,
    STATUS_INCOMPLETE,
    STATUS_READY,
    STATUS_SIMULATED,
    STATUS_WAITING,
    build_image_quality_evidence_bridge_v1,
)


def test_empty_input_does_not_crash():
    bridge = build_image_quality_evidence_bridge_v1()

    assert bridge["version"] == "image_quality_evidence_bridge_v1"
    assert bridge["status"] == STATUS_WAITING
    assert bridge["execution_allowed"] is False


def test_no_evidence_returns_waiting_status():
    bridge = build_image_quality_evidence_bridge_v1(
        task_plan=None,
        quality_evidence=None,
        quality_gate_contract=None,
    )

    assert bridge["status"] == STATUS_WAITING
    assert bridge["evidence_status"]["has_evidence"] is False
    assert bridge["evidence_status"]["reimport_allowed"] is False


def test_no_evidence_reimport_not_allowed():
    bridge = build_image_quality_evidence_bridge_v1()

    assert bridge["reimport_readiness"]["ozon_reimport_allowed"] is False
    assert bridge["evidence_status"]["reimport_allowed"] is False


def test_incomplete_evidence_returns_incomplete_status():
    bridge = build_image_quality_evidence_bridge_v1(
        quality_evidence={
            "evidence_present": True,
            "slots": {
                "main_image": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_1": {"evidence_present": False, "quality_gate_passed": False},
            },
        }
    )

    assert bridge["status"] == STATUS_INCOMPLETE
    assert "detail_image_1" in bridge["missing_evidence"]
    assert "detail_image_2" in bridge["missing_evidence"]
    assert "detail_image_3" in bridge["missing_evidence"]


def test_simulated_evidence_not_allowed_for_reimport():
    bridge = build_image_quality_evidence_bridge_v1(
        quality_evidence={
            "evidence_present": True,
            "evidence_type": "SIMULATED_QUALITY_EVIDENCE",
            "is_simulated": True,
            "slots": {
                "main_image": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_1": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_2": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_3": {"evidence_present": True, "quality_gate_passed": True},
            },
        }
    )

    assert bridge["status"] == STATUS_SIMULATED
    assert bridge["evidence_status"]["is_simulated"] is True
    assert bridge["evidence_status"]["reimport_allowed"] is False
    assert bridge["reimport_readiness"]["ozon_reimport_allowed"] is False


def test_real_quality_evidence_ready_but_reimport_still_blocked():
    bridge = build_image_quality_evidence_bridge_v1(
        quality_evidence={
            "evidence_present": True,
            "evidence_type": "REAL_QUALITY_EVIDENCE",
            "is_simulated": False,
            "marked_real_quality_evidence": True,
            "quality_gate_passed": True,
            "slots": {
                "main_image": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_1": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_2": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_3": {"evidence_present": True, "quality_gate_passed": True},
            },
        }
    )

    assert bridge["status"] == STATUS_READY
    assert bridge["evidence_status"]["marked_real_quality_evidence"] is True
    assert bridge["evidence_status"]["reimport_allowed"] is False
    assert bridge["reimport_readiness"]["ozon_reimport_allowed"] is False


def test_gate_mapping_contains_main_detail_and_image_set():
    bridge = build_image_quality_evidence_bridge_v1()

    mapping = bridge["gate_mapping"]
    assert "main_image" in mapping
    assert "detail_image_1" in mapping
    assert "detail_image_2" in mapping
    assert "detail_image_3" in mapping
    assert "image_set" in mapping


def test_gate_mapping_routes_correctly():
    bridge = build_image_quality_evidence_bridge_v1()

    mapping = bridge["gate_mapping"]
    assert mapping["main_image"] == "CLICK_TEST_QUALITY_GATE"
    assert mapping["detail_image_1"] == "LOCALIZATION_QUALITY_GATE"
    assert mapping["detail_image_2"] == "LOCALIZATION_QUALITY_GATE"
    assert mapping["detail_image_3"] == "LOCALIZATION_QUALITY_GATE"
    assert mapping["image_set"] == "IMAGE_SET_QUALITY_GATE"


def test_task_evidence_requirements_extracted_from_task_plan():
    bridge = build_image_quality_evidence_bridge_v1(
        task_plan={
            "tasks": {
                "main_image": {
                    "quality_evidence_requirements": {
                        "quality_gate": "CLICK_TEST_QUALITY_GATE",
                        "product_fidelity_check": True,
                    },
                },
                "detail_image_1": {
                    "quality_evidence_requirements": {
                        "quality_gate": "LOCALIZATION_QUALITY_GATE",
                        "no_cjk_text_remaining_check": True,
                    },
                },
            },
        }
    )

    requirements = bridge["task_evidence_requirements"]
    assert requirements["main_image"]["quality_gate"] == "CLICK_TEST_QUALITY_GATE"
    assert requirements["detail_image_1"]["quality_gate"] == "LOCALIZATION_QUALITY_GATE"


def test_task_evidence_requirements_defaults_when_task_plan_empty():
    bridge = build_image_quality_evidence_bridge_v1(task_plan=None)

    requirements = bridge["task_evidence_requirements"]
    assert "main_image" in requirements
    assert "detail_image_1" in requirements
    assert requirements["main_image"]["quality_gate"] == "CLICK_TEST_QUALITY_GATE"


def test_execution_guard_all_locked():
    bridge = build_image_quality_evidence_bridge_v1()

    guard = bridge["execution_guard"]
    assert guard["execution_allowed"] is False
    assert guard["real_image_read_allowed"] is False
    assert guard["provider_calls_allowed"] is False
    assert guard["ocr_allowed"] is False
    assert guard["vision_allowed"] is False
    assert guard["image_generation_allowed"] is False
    assert guard["image_export_allowed"] is False
    assert guard["ozon_reimport_allowed"] is False
    assert guard["db_write_allowed"] is False
    assert guard["external_collection_allowed"] is False


def test_blocked_actions_contains_key_prohibitions():
    bridge = build_image_quality_evidence_bridge_v1()

    blocked = bridge["blocked_actions"]
    assert "read_real_images" in blocked
    assert "call_ocr" in blocked
    assert "call_vision" in blocked
    assert "call_image_generation_provider" in blocked
    assert "export_jpeg_png" in blocked
    assert "reimport_ozon_images" in blocked
    assert "write_database" in blocked
    assert "run_external_collection" in blocked


def test_safety_flags_all_locked():
    bridge = build_image_quality_evidence_bridge_v1()

    flags = bridge["safety_flags"]
    assert flags["read_only"] is True
    assert flags["execution_allowed"] is False
    assert flags["ozon_reimport_allowed"] is False


def test_missing_evidence_identified_correctly():
    bridge = build_image_quality_evidence_bridge_v1(
        quality_evidence={
            "slots": {
                "main_image": {"evidence_present": True},
                "detail_image_1": {"evidence_present": False},
            },
        }
    )

    assert "detail_image_1" in bridge["missing_evidence"]
    assert "detail_image_2" in bridge["missing_evidence"]
    assert "detail_image_3" in bridge["missing_evidence"]


def test_invalid_evidence_identifies_simulated():
    bridge = build_image_quality_evidence_bridge_v1(
        quality_evidence={
            "evidence_type": "SIMULATED_QUALITY_EVIDENCE",
            "is_simulated": True,
        }
    )

    assert "evidence_is_simulated_not_real" in bridge["invalid_evidence"]


def test_invalid_evidence_identifies_not_marked_real():
    bridge = build_image_quality_evidence_bridge_v1(
        quality_evidence={
            "marked_real_quality_evidence": False,
        }
    )

    assert "evidence_not_marked_as_real_quality_evidence" in bridge["invalid_evidence"]


def test_reimport_readiness_requires_quality_evidence():
    bridge = build_image_quality_evidence_bridge_v1()

    readiness = bridge["reimport_readiness"]
    assert readiness["ozon_reimport_allowed"] is False
    assert readiness["requires_quality_evidence"] is True
    assert readiness["requires_separate_reimport_authorization"] is True


def test_reimport_readiness_reason_is_explicit():
    bridge = build_image_quality_evidence_bridge_v1()

    reason = bridge["reimport_readiness"]["reason"]
    assert "does not grant reimport" in reason.lower()
    assert "authorization" in reason.lower()


def test_next_action_waiting_for_evidence():
    bridge = build_image_quality_evidence_bridge_v1()

    assert bridge["next_action"] == "provide_quality_evidence_for_all_image_slots"


def test_next_action_for_missing_slots():
    bridge = build_image_quality_evidence_bridge_v1(
        quality_evidence={
            "slots": {
                "main_image": {"evidence_present": True},
            },
        }
    )

    assert "provide_quality_evidence_for_missing_slots" in bridge["next_action"]


def test_next_action_for_simulated_evidence():
    bridge = build_image_quality_evidence_bridge_v1(
        quality_evidence={
            "evidence_type": "SIMULATED_QUALITY_EVIDENCE",
            "is_simulated": True,
            "slots": {
                "main_image": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_1": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_2": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_3": {"evidence_present": True, "quality_gate_passed": True},
            },
        }
    )

    assert "replace_simulated" in bridge["next_action"].lower()


def test_next_action_for_ready_evidence():
    bridge = build_image_quality_evidence_bridge_v1(
        quality_evidence={
            "marked_real_quality_evidence": True,
            "slots": {
                "main_image": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_1": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_2": {"evidence_present": True, "quality_gate_passed": True},
                "detail_image_3": {"evidence_present": True, "quality_gate_passed": True},
            },
        }
    )

    assert "request_reimport_authorization" in bridge["next_action"].lower()