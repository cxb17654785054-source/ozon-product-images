# -*- coding: utf-8 -*-
"""Tests for importing source-bound detail-image OCR findings."""
from __future__ import annotations

import json
from pathlib import Path

from tools.import_semiauto_detail_image_ocr_findings import import_semiauto_detail_image_ocr_findings


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _queue(image_url: str = "https://img.example.com/detail-17.jpg") -> dict:
    return {
        "items": [
            {
                "product_id": 17,
                "image_urls": [image_url],
                "missing_facts": ["length_cm", "width_cm", "height_cm"],
            }
        ]
    }


def _packets() -> dict:
    return {
        "packet_product_ids": [17],
        "packets": [
            {
                "product_id": 17,
                "current_missing_facts": ["length_cm", "width_cm", "height_cm"],
                "negative_hints": {"capacity_terms_not_dimensions": ["400ml"]},
            }
        ],
    }


def test_imports_valid_detail_image_ocr_finding_and_runs_validator(tmp_path):
    queue_path = tmp_path / "queue.json"
    input_path = tmp_path / "manual_findings.json"
    findings_output = tmp_path / "findings.json"
    import_report = tmp_path / "import_report.json"
    packets_path = tmp_path / "packets.json"
    validation_output = tmp_path / "validation.json"
    repair_output = tmp_path / "repair.json"
    image_url = "https://img.example.com/detail-17.jpg"
    _write_json(queue_path, _queue(image_url))
    _write_json(packets_path, _packets())
    _write_json(
        input_path,
        {
            "findings": [
                {
                    "product_id": 17,
                    "field": "height_cm",
                    "value": 24,
                    "unit": "cm",
                    "confidence": 0.92,
                    "source_note": "OCR text on detail image shows 24CM vertical dimension",
                    "source_image": image_url,
                }
            ]
        },
    )

    report = import_semiauto_detail_image_ocr_findings(
        queue_path=queue_path,
        input_path=input_path,
        findings_output_path=findings_output,
        import_report_path=import_report,
        packets_path=packets_path,
        validation_output_path=validation_output,
        repair_input_output_path=repair_output,
    )

    assert report["status"] == "imported_and_validated"
    assert report["imported_count"] == 1
    assert report["validator_accepted_count"] == 1
    assert report["safety_flags"]["local_db_write_performed"] is False
    findings = json.loads(findings_output.read_text(encoding="utf-8"))
    assert findings["findings"][0]["source_type"] == "detail_image_ocr"
    repair = json.loads(repair_output.read_text(encoding="utf-8"))
    assert repair["repairs"][0]["source_image"] == image_url


def test_rejects_product_not_in_detail_image_queue(tmp_path):
    queue_path = tmp_path / "queue.json"
    input_path = tmp_path / "manual_findings.json"
    _write_json(queue_path, _queue())
    _write_json(
        input_path,
        {
            "findings": [
                {
                    "product_id": 999,
                    "field": "height_cm",
                    "value": 24,
                    "unit": "cm",
                    "confidence": 0.92,
                    "source_note": "OCR text shows 24CM",
                    "source_image": "https://img.example.com/detail-17.jpg",
                }
            ]
        },
    )

    try:
        import_semiauto_detail_image_ocr_findings(
            queue_path=queue_path,
            input_path=input_path,
            findings_output_path=tmp_path / "findings.json",
            import_report_path=tmp_path / "import_report.json",
            packets_path=tmp_path / "packets.json",
            validation_output_path=tmp_path / "validation.json",
            repair_input_output_path=tmp_path / "repair.json",
        )
    except ValueError as exc:
        assert "product_id is not in detail image OCR queue" in str(exc)
    else:
        raise AssertionError("finding for product outside OCR queue should fail")


def test_rejects_source_image_not_in_products_queued_images(tmp_path):
    queue_path = tmp_path / "queue.json"
    input_path = tmp_path / "manual_findings.json"
    _write_json(queue_path, _queue("https://img.example.com/queued.jpg"))
    _write_json(
        input_path,
        {
            "findings": [
                {
                    "product_id": 17,
                    "field": "height_cm",
                    "value": 24,
                    "unit": "cm",
                    "confidence": 0.92,
                    "source_note": "OCR text shows 24CM",
                    "source_image": "https://img.example.com/other-product.jpg",
                }
            ]
        },
    )

    try:
        import_semiauto_detail_image_ocr_findings(
            queue_path=queue_path,
            input_path=input_path,
            findings_output_path=tmp_path / "findings.json",
            import_report_path=tmp_path / "import_report.json",
            packets_path=tmp_path / "packets.json",
            validation_output_path=tmp_path / "validation.json",
            repair_input_output_path=tmp_path / "repair.json",
        )
    except ValueError as exc:
        assert "source_image is not in queued images" in str(exc)
    else:
        raise AssertionError("finding with an unqueued source_image should fail")


def test_rejects_missing_source_image(tmp_path):
    queue_path = tmp_path / "queue.json"
    input_path = tmp_path / "manual_findings.json"
    _write_json(queue_path, _queue())
    _write_json(
        input_path,
        {
            "findings": [
                {
                    "product_id": 17,
                    "field": "height_cm",
                    "value": 24,
                    "unit": "cm",
                    "confidence": 0.92,
                    "source_note": "OCR text shows 24CM",
                }
            ]
        },
    )

    try:
        import_semiauto_detail_image_ocr_findings(
            queue_path=queue_path,
            input_path=input_path,
            findings_output_path=tmp_path / "findings.json",
            import_report_path=tmp_path / "import_report.json",
            packets_path=tmp_path / "packets.json",
            validation_output_path=tmp_path / "validation.json",
            repair_input_output_path=tmp_path / "repair.json",
        )
    except ValueError as exc:
        assert "source_image is required" in str(exc)
    else:
        raise AssertionError("detail image OCR import without source_image should fail")


def test_capacity_as_dimension_imports_but_standard_validator_rejects(tmp_path):
    queue_path = tmp_path / "queue.json"
    input_path = tmp_path / "manual_findings.json"
    findings_output = tmp_path / "findings.json"
    import_report = tmp_path / "import_report.json"
    packets_path = tmp_path / "packets.json"
    validation_output = tmp_path / "validation.json"
    repair_output = tmp_path / "repair.json"
    image_url = "https://img.example.com/detail-17.jpg"
    _write_json(queue_path, _queue(image_url))
    _write_json(packets_path, _packets())
    _write_json(
        input_path,
        {
            "findings": [
                {
                    "product_id": 17,
                    "field": "length_cm",
                    "value": 400,
                    "unit": "ml",
                    "confidence": 0.9,
                    "source_note": "OCR text shows 400ml capacity",
                    "source_image": image_url,
                }
            ]
        },
    )

    report = import_semiauto_detail_image_ocr_findings(
        queue_path=queue_path,
        input_path=input_path,
        findings_output_path=findings_output,
        import_report_path=import_report,
        packets_path=packets_path,
        validation_output_path=validation_output,
        repair_input_output_path=repair_output,
    )

    validation = json.loads(validation_output.read_text(encoding="utf-8"))
    reject_codes = {code for item in validation["rejected_findings"] for code in item["reject_codes"]}
    assert report["validator_accepted_count"] == 0
    assert "capacity_term_used_as_dimension" in reject_codes
    assert json.loads(repair_output.read_text(encoding="utf-8"))["repairs"] == []
