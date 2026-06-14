# -*- coding: utf-8 -*-
"""Tests for semi-auto new candidate refill gap report."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_new_candidate_refill_gap_report import (
    build_semiauto_new_candidate_refill_gap_report,
)


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_summarizes_ready_and_missing_candidate_slots(tmp_path):
    intake_path = tmp_path / "intake.json"
    validation_path = tmp_path / "validation.json"
    output_path = tmp_path / "gap.json"
    _write_json(
        intake_path,
        {
            "status": "collection_intake_incomplete",
            "ready_from_collection_count": 7,
            "filled_slot_count": 7,
            "missing_ready_candidate_count": 5,
        },
    )
    _write_json(
        validation_path,
        {
            "status": "blocked",
            "ready_for_local_import_count": 7,
            "candidate_reports": [
                {"slot": 1, "product_id": 16, "ready_for_local_import": True, "blockers": []},
                {"slot": 2, "product_id": 18, "ready_for_local_import": True, "blockers": []},
                {"slot": 3, "product_id": 20, "ready_for_local_import": True, "blockers": []},
                {"slot": 4, "product_id": 22, "ready_for_local_import": True, "blockers": []},
                {"slot": 5, "product_id": 36, "ready_for_local_import": True, "blockers": []},
                {"slot": 6, "product_id": 37, "ready_for_local_import": True, "blockers": []},
                {"slot": 7, "product_id": 38, "ready_for_local_import": True, "blockers": []},
                {
                    "slot": 8,
                    "product_id": None,
                    "ready_for_local_import": False,
                    "blockers": ["slot_8:price_fact_missing", "slot_8:url_1688_invalid"],
                },
            ],
        },
    )

    report = build_semiauto_new_candidate_refill_gap_report(
        intake_report_path=intake_path,
        validation_report_path=validation_path,
        output_path=output_path,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "blocked"
    assert report["blocker"] == "needs_more_1688_candidate_facts"
    assert report["minimum_required"] == 12
    assert report["ready_for_local_import_count"] == 7
    assert report["missing_ready_candidate_count"] == 5
    assert report["ready_product_ids"] == [16, 18, 20, 22, 36, 37, 38]
    assert saved["missing_slots"][0]["slot"] == 8
    assert saved["safety_flags"]["db_write_performed"] is False
    assert "detail.1688.com" in saved["next_step"]


def test_marks_ready_only_when_12_slots_are_valid(tmp_path):
    intake_path = tmp_path / "intake.json"
    validation_path = tmp_path / "validation.json"
    output_path = tmp_path / "gap.json"
    _write_json(
        intake_path,
        {
            "status": "collection_intake_ready_for_validation",
            "ready_from_collection_count": 12,
            "filled_slot_count": 12,
            "missing_ready_candidate_count": 0,
        },
    )
    _write_json(
        validation_path,
        {
            "status": "ready_for_local_import",
            "ready_for_local_import_count": 12,
            "candidate_reports": [
                {"slot": slot, "product_id": 100 + slot, "ready_for_local_import": True, "blockers": []}
                for slot in range(1, 13)
            ],
        },
    )

    report = build_semiauto_new_candidate_refill_gap_report(
        intake_report_path=intake_path,
        validation_report_path=validation_path,
        output_path=output_path,
    )

    assert report["status"] == "ready_for_local_import"
    assert report["blocker"] is None
    assert report["missing_ready_candidate_count"] == 0
    assert report["missing_slots"] == []
    assert all(value is False for value in report["safety_flags"].values())
