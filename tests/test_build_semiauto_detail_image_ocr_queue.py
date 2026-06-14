# -*- coding: utf-8 -*-
"""Tests for detail-image OCR queue generation."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_detail_image_ocr_queue import build_semiauto_detail_image_ocr_queue


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def test_builds_queue_for_packets_that_need_detail_image_ocr(tmp_path):
    packets_path = tmp_path / "packets.json"
    output_path = tmp_path / "queue.json"
    _write_json(
        packets_path,
        {
            "packets": [
                {
                    "product_id": 15,
                    "name": "宠物外出水粮杯",
                    "url_1688": "https://detail.1688.com/offer/15.html",
                    "recommended_repair_path": "ocr_or_manual_dimension_repair",
                    "recommended_processors": ["ocr_detail_images", "ai_fact_extraction"],
                    "current_missing_facts": ["length_cm", "width_cm", "height_cm"],
                    "raw_evidence": {
                        "image_urls": ["https://img.example.com/main.jpg", "https://img.example.com/detail-1.jpg"],
                        "image_sources": {
                            "main_images": ["https://img.example.com/main.jpg"],
                            "gallery_images": ["https://img.example.com/gallery.jpg"],
                            "sku_images": [],
                            "detail_images": ["https://img.example.com/detail-1.jpg"],
                            "selling_point_images": ["https://img.example.com/selling.jpg"],
                            "unknown_images": [],
                        },
                    },
                    "negative_hints": {"capacity_terms_not_dimensions": ["400ml"]},
                }
            ]
        },
    )

    report = build_semiauto_detail_image_ocr_queue(packets_path=packets_path, output_path=output_path)

    assert report["status"] == "detail_image_ocr_queue_ready"
    assert report["queue_count"] == 1
    item = report["items"][0]
    assert item["product_id"] == 15
    assert item["image_urls"] == ["https://img.example.com/detail-1.jpg"]
    assert item["detail_image_urls"] == ["https://img.example.com/detail-1.jpg"]
    assert item["selling_point_image_urls"] == ["https://img.example.com/selling.jpg"]
    assert item["image_selection_reason"] == "classified_detail_images"
    assert item["fallback_used"] is False
    assert item["source_image_required"] is True
    assert item["required_output_schema"]["source_type"] == "detail_image_ocr"
    assert item["required_output_schema"]["source_image"] == "image URL or local path actually inspected"
    assert item["negative_hints"]["capacity_terms_are_not_dimensions"] == ["400ml"]
    assert item["negative_hints"]["selling_point_images_are_for_content_optimization_not_hard_logistics_facts"] is True
    assert "selling_points" in item["content_insight_output_schema"]
    assert item["safety_flags"]["local_db_write_performed"] is False
    assert item["safety_flags"]["ozon_write_performed"] is False


def test_skips_packet_without_detail_images_but_reports_reason(tmp_path):
    packets_path = tmp_path / "packets.json"
    output_path = tmp_path / "queue.json"
    _write_json(
        packets_path,
        {
            "packets": [
                {
                    "product_id": 17,
                    "recommended_processors": ["ocr_detail_images"],
                    "current_missing_facts": ["length_cm"],
                    "raw_evidence": {"image_sources": {"detail_images": [], "unknown_images": []}},
                }
            ]
        },
    )

    report = build_semiauto_detail_image_ocr_queue(packets_path=packets_path, output_path=output_path)

    assert report["queue_count"] == 0
    assert report["skipped_count"] == 1
    assert report["skipped_items"][0]["product_id"] == 17
    assert report["skipped_items"][0]["reason"] == "no_classified_detail_or_unknown_images"


def test_queues_weight_or_dimension_gaps_even_without_explicit_processor(tmp_path):
    packets_path = tmp_path / "packets.json"
    output_path = tmp_path / "queue.json"
    _write_json(
        packets_path,
        {
            "packets": [
                {
                    "product_id": 26,
                    "recommended_processors": ["ai_fact_extraction"],
                    "current_missing_facts": ["weight_g"],
                    "raw_evidence": {"image_sources": {"detail_images": ["https://img.example.com/spec.jpg"]}},
                },
                {
                    "product_id": 27,
                    "recommended_processors": ["ai_fact_extraction"],
                    "current_missing_facts": ["min_order"],
                    "raw_evidence": {"image_sources": {"detail_images": ["https://img.example.com/moq.jpg"]}},
                },
            ]
        },
    )

    report = build_semiauto_detail_image_ocr_queue(packets_path=packets_path, output_path=output_path)

    assert report["queue_product_ids"] == [26]


def test_skips_unknown_images_instead_of_using_them_for_hard_fact_ocr(tmp_path):
    packets_path = tmp_path / "packets.json"
    output_path = tmp_path / "queue.json"
    _write_json(
        packets_path,
        {
            "packets": [
                {
                    "product_id": 36,
                    "recommended_processors": ["ocr_detail_images"],
                    "current_missing_facts": ["height_cm"],
                    "raw_evidence": {
                        "image_sources": {
                            "main_images": ["https://img.example.com/main.jpg"],
                            "gallery_images": [],
                            "sku_images": [],
                            "detail_images": [],
                            "selling_point_images": ["https://img.example.com/selling.jpg"],
                            "unknown_images": ["https://img.example.com/unknown-long.jpg"],
                        }
                    },
                }
            ]
        },
    )

    report = build_semiauto_detail_image_ocr_queue(packets_path=packets_path, output_path=output_path)

    assert report["queue_count"] == 0
    assert report["skipped_count"] == 1
    assert report["skipped_items"][0]["product_id"] == 36
    assert report["skipped_items"][0]["reason"] == "unknown_images_not_allowed_for_hard_fact_ocr"
    assert report["skipped_items"][0]["fallback_used"] is False


def test_uses_detail_evidence_candidates_when_classified_detail_images_are_missing(tmp_path):
    packets_path = tmp_path / "packets.json"
    output_path = tmp_path / "queue.json"
    _write_json(
        packets_path,
        {
            "packets": [
                {
                    "product_id": 38,
                    "recommended_processors": ["ocr_detail_images", "ai_fact_extraction"],
                    "current_missing_facts": ["weight_g"],
                    "raw_evidence": {
                        "image_sources": {
                            "main_images": ["https://img.example.com/main.jpg"],
                            "gallery_images": [],
                            "sku_images": [],
                            "detail_images": [],
                            "detail_evidence_images": ["https://img.example.com/detail-evidence.jpg"],
                            "selling_point_images": [],
                            "unknown_images": ["https://img.example.com/unknown.jpg"],
                        }
                    },
                }
            ]
        },
    )

    report = build_semiauto_detail_image_ocr_queue(packets_path=packets_path, output_path=output_path)

    assert report["queue_count"] == 1
    item = report["items"][0]
    assert item["product_id"] == 38
    assert item["image_urls"] == ["https://img.example.com/detail-evidence.jpg"]
    assert item["image_selection_reason"] == "detail_evidence_packet_candidate_images"
    assert item["fallback_used"] is True
