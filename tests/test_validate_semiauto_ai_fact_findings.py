# -*- coding: utf-8 -*-
"""Tests for AI/OCR fact finding intake validation."""
from __future__ import annotations

import json
from pathlib import Path

from tools.validate_semiauto_ai_fact_findings import validate_semiauto_ai_fact_findings


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def test_accepts_sourced_ai_findings_and_builds_audited_repair_draft(tmp_path):
    packets_path = tmp_path / "packets.json"
    findings_path = tmp_path / "findings.json"
    output_path = tmp_path / "validation_report.json"
    repair_path = tmp_path / "repair_input.json"
    _write_json(
        packets_path,
        {
            "packet_product_ids": [15],
            "packets": [
                {
                    "product_id": 15,
                    "current_missing_facts": ["length_cm", "width_cm", "height_cm", "min_order"],
                    "negative_hints": {"capacity_terms_not_dimensions": ["400ml"]},
                }
            ],
        },
    )
    _write_json(
        findings_path,
        {
            "findings": [
                {
                    "product_id": 15,
                    "field": "length_cm",
                    "value": 18.5,
                    "unit": "cm",
                    "confidence": 0.91,
                    "source_type": "detail_image_ocr",
                    "source_note": "detail image size table shows 长18.5cm",
                    "source_image": "https://img.example.com/detail-1.jpg",
                },
                {
                    "product_id": 15,
                    "field": "min_order",
                    "value": 50,
                    "unit": "piece",
                    "confidence": 0.88,
                    "source_type": "api_data",
                    "source_note": "api_data.visibleFactSnapshot.minOrderText = 50个起批",
                },
            ]
        },
    )

    report = validate_semiauto_ai_fact_findings(
        packets_path=packets_path,
        findings_path=findings_path,
        output_path=output_path,
        repair_input_output_path=repair_path,
    )

    assert report["status"] == "accepted_with_repair_draft"
    assert report["accepted_count"] == 2
    assert report["rejected_count"] == 0
    assert report["safety_flags"]["local_db_write_performed"] is False
    repair_input = json.loads(repair_path.read_text(encoding="utf-8"))
    assert repair_input["repairs"][0]["product_id"] == 15
    assert repair_input["repairs"][0]["field"] == "length_cm"
    assert repair_input["repairs"][0]["source_image"] == "https://img.example.com/detail-1.jpg"
    assert repair_input["repairs"][1]["field"] == "min_order"


def test_rejects_defaults_capacity_dimensions_weak_sources_and_unknown_products(tmp_path):
    packets_path = tmp_path / "packets.json"
    findings_path = tmp_path / "findings.json"
    output_path = tmp_path / "validation_report.json"
    repair_path = tmp_path / "repair_input.json"
    _write_json(
        packets_path,
        {
            "packet_product_ids": [15],
            "packets": [
                {
                    "product_id": 15,
                    "current_missing_facts": ["weight_g", "length_cm", "min_order"],
                    "negative_hints": {"capacity_terms_not_dimensions": ["400ml"]},
                }
            ],
        },
    )
    _write_json(
        findings_path,
        {
            "findings": [
                {
                    "product_id": 15,
                    "field": "weight_g",
                    "value": 500,
                    "unit": "g",
                    "confidence": 0.9,
                    "source_type": "sku_snapshot",
                    "source_note": "default fallback",
                },
                {
                    "product_id": 15,
                    "field": "length_cm",
                    "value": 400,
                    "unit": "ml",
                    "confidence": 0.8,
                    "source_type": "detail_image_ocr",
                    "source_note": "OCR saw 400ml capacity",
                },
                {
                    "product_id": 15,
                    "field": "min_order",
                    "value": 1,
                    "unit": "piece",
                    "confidence": 0.8,
                    "source_type": "page_html",
                    "source_note": "not found, assume one",
                },
                {
                    "product_id": 15,
                    "field": "weight_g",
                    "value": 200,
                    "unit": "g",
                    "confidence": 0.8,
                    "source_type": "description",
                    "source_note": "description says 200",
                },
                {
                    "product_id": 999,
                    "field": "weight_g",
                    "value": 200,
                    "unit": "g",
                    "confidence": 0.8,
                    "source_type": "sku_snapshot",
                    "source_note": "sku weight list shows 200g",
                },
            ]
        },
    )

    report = validate_semiauto_ai_fact_findings(
        packets_path=packets_path,
        findings_path=findings_path,
        output_path=output_path,
        repair_input_output_path=repair_path,
    )

    assert report["status"] == "rejected"
    assert report["accepted_count"] == 0
    reject_codes = {code for item in report["rejected_findings"] for code in item["reject_codes"]}
    assert "forbidden_default_weight_500" in reject_codes
    assert "capacity_term_used_as_dimension" in reject_codes
    assert "forbidden_default_min_order_1" in reject_codes
    assert "source_type_not_allowed" in reject_codes
    assert "product_not_in_ai_packet" in reject_codes
    repair_input = json.loads(repair_path.read_text(encoding="utf-8"))
    assert repair_input["repairs"] == []


def test_rejects_conflicting_values_for_same_product_field(tmp_path):
    packets_path = tmp_path / "packets.json"
    findings_path = tmp_path / "findings.json"
    output_path = tmp_path / "validation_report.json"
    repair_path = tmp_path / "repair_input.json"
    _write_json(packets_path, {"packet_product_ids": [19], "packets": [{"product_id": 19}]})
    _write_json(
        findings_path,
        {
            "findings": [
                {
                    "product_id": 19,
                    "field": "weight_g",
                    "value": 70,
                    "unit": "g",
                    "confidence": 0.95,
                    "source_type": "api_data",
                    "source_note": "sku spec table: small -> 重量(g) -> 70",
                },
                {
                    "product_id": 19,
                    "field": "weight_g",
                    "value": 90,
                    "unit": "g",
                    "confidence": 0.95,
                    "source_type": "api_data",
                    "source_note": "sku spec table: large -> 重量(g) -> 90",
                },
            ]
        },
    )

    report = validate_semiauto_ai_fact_findings(
        packets_path=packets_path,
        findings_path=findings_path,
        output_path=output_path,
        repair_input_output_path=repair_path,
    )

    assert report["status"] == "rejected"
    assert report["accepted_count"] == 0
    reject_codes = {code for item in report["rejected_findings"] for code in item["reject_codes"]}
    assert "conflicting_values_for_product_field" in reject_codes
    repair_input = json.loads(repair_path.read_text(encoding="utf-8"))
    assert repair_input["repairs"] == []


def test_deduplicates_same_value_for_same_product_field(tmp_path):
    packets_path = tmp_path / "packets.json"
    findings_path = tmp_path / "findings.json"
    output_path = tmp_path / "validation_report.json"
    repair_path = tmp_path / "repair_input.json"
    _write_json(packets_path, {"packet_product_ids": [19], "packets": [{"product_id": 19}]})
    finding = {
        "product_id": 19,
        "field": "height_cm",
        "value": 5,
        "unit": "cm",
        "confidence": 0.95,
        "source_type": "api_data",
        "source_note": "sku spec table: small -> 高(cm) -> 5",
    }
    _write_json(findings_path, {"findings": [finding, dict(finding)]})

    report = validate_semiauto_ai_fact_findings(
        packets_path=packets_path,
        findings_path=findings_path,
        output_path=output_path,
        repair_input_output_path=repair_path,
    )

    assert report["status"] == "accepted_with_repair_draft"
    assert report["accepted_count"] == 1
    assert report["rejected_count"] == 0
    repair_input = json.loads(repair_path.read_text(encoding="utf-8"))
    assert len(repair_input["repairs"]) == 1


def test_rejects_min_order_one_when_note_says_no_explicit_number(tmp_path):
    packets_path = tmp_path / "packets.json"
    findings_path = tmp_path / "findings.json"
    output_path = tmp_path / "validation_report.json"
    repair_path = tmp_path / "repair_input.json"
    _write_json(packets_path, {"packet_product_ids": [38], "packets": [{"product_id": 38}]})
    _write_json(
        findings_path,
        {
            "findings": [
                {
                    "product_id": 38,
                    "field": "min_order",
                    "value": 1,
                    "unit": "piece",
                    "confidence": 0.74,
                    "source_type": "detail_image_ocr",
                    "source_note": "Badge text indicates minimum order, but no explicit numeric value is shown.",
                    "source_image": "https://img.example.com/detail-38.jpg",
                }
            ]
        },
    )

    report = validate_semiauto_ai_fact_findings(
        packets_path=packets_path,
        findings_path=findings_path,
        output_path=output_path,
        repair_input_output_path=repair_path,
    )

    assert report["status"] == "rejected"
    assert report["accepted_count"] == 0
    assert report["rejected_findings"][0]["reject_codes"] == [
        "forbidden_default_min_order_1",
        "min_order_source_note_lacks_order_keyword",
    ]
    repair_input = json.loads(repair_path.read_text(encoding="utf-8"))
    assert repair_input["repairs"] == []


def test_rejects_detail_image_ocr_without_source_image(tmp_path):
    packets_path = tmp_path / "packets.json"
    findings_path = tmp_path / "findings.json"
    output_path = tmp_path / "validation_report.json"
    repair_path = tmp_path / "repair_input.json"
    _write_json(packets_path, {"packet_product_ids": [15], "packets": [{"product_id": 15}]})
    _write_json(
        findings_path,
        {
            "findings": [
                {
                    "product_id": 15,
                    "field": "height_cm",
                    "value": 24,
                    "unit": "cm",
                    "confidence": 0.92,
                    "source_type": "detail_image_ocr",
                    "source_note": "detail image shows 24CM vertical dimension",
                }
            ]
        },
    )

    report = validate_semiauto_ai_fact_findings(
        packets_path=packets_path,
        findings_path=findings_path,
        output_path=output_path,
        repair_input_output_path=repair_path,
    )

    assert report["status"] == "rejected"
    assert report["accepted_count"] == 0
    assert report["rejected_findings"][0]["reject_codes"] == ["source_image_required_for_detail_image_ocr"]
    repair_input = json.loads(repair_path.read_text(encoding="utf-8"))
    assert repair_input["repairs"] == []
