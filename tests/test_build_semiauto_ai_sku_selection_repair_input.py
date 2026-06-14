# -*- coding: utf-8 -*-
"""Tests for converting SKU conflict findings into audited repair input."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_ai_sku_selection_repair_input import (
    build_semiauto_ai_sku_selection_repair_input,
)


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _findings() -> dict:
    return {
        "findings": [
            {
                "product_id": 19,
                "field": "weight_g",
                "value": 70,
                "unit": "g",
                "confidence": 0.95,
                "source_type": "api_data",
                "source_note": "sku spec table: 蹭毛器【灰色】小号 -> 重量(g) -> 70",
            },
            {
                "product_id": 19,
                "field": "length_cm",
                "value": 13,
                "unit": "cm",
                "confidence": 0.95,
                "source_type": "api_data",
                "source_note": "sku spec table: 蹭毛器【灰色】小号 -> 长(cm) -> 13",
            },
            {
                "product_id": 19,
                "field": "width_cm",
                "value": 8.5,
                "unit": "cm",
                "confidence": 0.95,
                "source_type": "api_data",
                "source_note": "sku spec table: 蹭毛器【灰色】小号 -> 宽(cm) -> 8.5",
            },
            {
                "product_id": 19,
                "field": "height_cm",
                "value": 5,
                "unit": "cm",
                "confidence": 0.95,
                "source_type": "api_data",
                "source_note": "sku spec table: 蹭毛器【灰色】小号 -> 高(cm) -> 5",
            },
            {
                "product_id": 19,
                "field": "weight_g",
                "value": 90,
                "unit": "g",
                "confidence": 0.95,
                "source_type": "api_data",
                "source_note": "sku spec table: 蹭毛器【灰色】大号 -> 重量(g) -> 90",
            },
            {
                "product_id": 19,
                "field": "length_cm",
                "value": 15.5,
                "unit": "cm",
                "confidence": 0.95,
                "source_type": "api_data",
                "source_note": "sku spec table: 蹭毛器【灰色】大号 -> 长(cm) -> 15.5",
            },
        ]
    }


def _validation_report() -> dict:
    return {
        "rejected_findings": [
            {
                "product_id": 19,
                "field": "weight_g",
                "value": 70,
                "reject_codes": ["conflicting_values_for_product_field"],
            }
        ]
    }


def test_builds_conflict_queue_without_writing_repair_when_no_selection(tmp_path):
    findings_path = tmp_path / "findings.json"
    validation_path = tmp_path / "validation.json"
    selection_path = tmp_path / "missing_selection.json"
    queue_path = tmp_path / "queue.json"
    repair_path = tmp_path / "repair.json"
    _write_json(findings_path, _findings())
    _write_json(validation_path, _validation_report())

    report = build_semiauto_ai_sku_selection_repair_input(
        findings_path=findings_path,
        validation_report_path=validation_path,
        selection_input_path=selection_path,
        queue_output_path=queue_path,
        repair_output_path=repair_path,
    )

    assert report["status"] == "sku_conflicts_found"
    assert report["conflict_group_count"] == 2
    assert report["repair_count"] == 0
    assert report["safety_flags"]["local_db_write_performed"] is False
    assert not repair_path.exists()
    queue = json.loads(queue_path.read_text(encoding="utf-8"))
    assert [item["sku_key"] for item in queue["conflict_queue"]] == ["蹭毛器【灰色】大号", "蹭毛器【灰色】小号"]


def test_selected_sku_creates_standard_audited_repair_input(tmp_path):
    findings_path = tmp_path / "findings.json"
    validation_path = tmp_path / "validation.json"
    selection_path = tmp_path / "selection.json"
    queue_path = tmp_path / "queue.json"
    repair_path = tmp_path / "repair.json"
    _write_json(findings_path, _findings())
    _write_json(validation_path, _validation_report())
    _write_json(
        selection_path,
        {
            "selections": [
                {
                    "product_id": 19,
                    "selected_sku_key": "蹭毛器【灰色】小号",
                    "confidence": 0.9,
                    "source_note": "operator selected the small gray SKU for listing",
                }
            ]
        },
    )

    report = build_semiauto_ai_sku_selection_repair_input(
        findings_path=findings_path,
        validation_report_path=validation_path,
        selection_input_path=selection_path,
        queue_output_path=queue_path,
        repair_output_path=repair_path,
    )

    assert report["status"] == "ready_for_audited_repair"
    assert report["repair_count"] == 4
    repair_input = json.loads(repair_path.read_text(encoding="utf-8"))
    fields = {item["field"]: item["value"] for item in repair_input["repairs"]}
    assert fields == {"height_cm": 5, "length_cm": 13, "weight_g": 70, "width_cm": 8.5}
    assert all("audited SKU selection: 蹭毛器【灰色】小号" in item["source_note"] for item in repair_input["repairs"])


def test_rejects_selection_without_source_note(tmp_path):
    findings_path = tmp_path / "findings.json"
    validation_path = tmp_path / "validation.json"
    selection_path = tmp_path / "selection.json"
    queue_path = tmp_path / "queue.json"
    repair_path = tmp_path / "repair.json"
    _write_json(findings_path, _findings())
    _write_json(validation_path, _validation_report())
    _write_json(selection_path, {"selections": [{"product_id": 19, "selected_sku_key": "蹭毛器【灰色】小号"}]})

    try:
        build_semiauto_ai_sku_selection_repair_input(
            findings_path=findings_path,
            validation_report_path=validation_path,
            selection_input_path=selection_path,
            queue_output_path=queue_path,
            repair_output_path=repair_path,
        )
    except ValueError as exc:
        assert "selection source_note is required" in str(exc)
    else:
        raise AssertionError("selection without source_note should fail")
