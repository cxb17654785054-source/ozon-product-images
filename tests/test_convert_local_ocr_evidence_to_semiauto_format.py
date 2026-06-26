# -*- coding: utf-8 -*-
"""Tests for converting local_ocr_result_evidence_v1 to semiauto_ocr_text_manifest_v1."""
from __future__ import annotations

import json
from pathlib import Path

from tools.convert_local_ocr_evidence_to_semiauto_format import (
    convert_local_ocr_evidence_to_semiauto_format,
    LOCAL_OCR_RESULT_EVIDENCE_VERSION,
    SEMIAUTO_OCR_TEXT_MANIFEST_VERSION,
    SOURCE_TYPE_DETAIL_IMAGE_OCR,
    STATUS_OCR_COMPLETED,
    STATUS_OCR_FAILED,
    STATUS_READY_FOR_SEMIAUTO_DRY_RUN,
)


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def test_converts_local_ocr_evidence_to_semiauto_format(tmp_path):
    """成功把 local_ocr_result_evidence_v1 转成 semiauto_ocr_text_manifest_v1。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 100,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://cbu01.alicdn.com/img/detail.jpg",
                    "local_path": "/tmp/detail.jpg",
                    "sha256": "abc123",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [
                        {"text": "产品名称", "confidence": 0.95, "bbox": [], "contains_cjk": True}
                    ],
                    "text_block_count": 1,
                    "cjk_text_block_count": 1,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["version"] == SEMIAUTO_OCR_TEXT_MANIFEST_VERSION
    assert manifest["source_version"] == LOCAL_OCR_RESULT_EVIDENCE_VERSION
    assert manifest["product_id"] == 100
    assert manifest["source_type"] == SOURCE_TYPE_DETAIL_IMAGE_OCR
    assert len(manifest["items"]) == 1


def test_ocr_completed_enters_items(tmp_path):
    """OCR_COMPLETED 进入 items。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 101,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img1.jpg",
                    "local_path": "/tmp/img1.jpg",
                    "sha256": "hash1",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [{"text": "规格参数", "confidence": 0.90, "bbox": []}],
                    "text_block_count": 1,
                    "cjk_text_block_count": 1,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["summary"]["converted_count"] == 1
    assert manifest["items"][0]["status"] == STATUS_READY_FOR_SEMIAUTO_DRY_RUN


def test_ocr_failed_enters_warnings(tmp_path):
    """OCR_FAILED 进入 warnings。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 102,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/failed.jpg",
                    "local_path": "/tmp/failed.jpg",
                    "sha256": "hash_failed",
                    "status": STATUS_OCR_FAILED,
                    "text_blocks": [],
                    "text_block_count": 0,
                    "cjk_text_block_count": 0,
                    "error": "OCR engine error",
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["summary"]["converted_count"] == 0
    assert manifest["summary"]["failed_count"] == 1
    assert len(manifest["items"]) == 0
    assert len(manifest["warnings"]) == 1
    assert manifest["warnings"][0]["type"] == "ocr_failed"


def test_joined_text_correctly_concatenated(tmp_path):
    """joined_text 正确拼接。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 103,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img.jpg",
                    "local_path": "/tmp/img.jpg",
                    "sha256": "hash",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [
                        {"text": "产品名称：宠物碗", "confidence": 0.95, "bbox": []},
                        {"text": "容量：400ml", "confidence": 0.90, "bbox": []},
                    ],
                    "text_block_count": 2,
                    "cjk_text_block_count": 2,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["items"][0]["joined_text"] == "产品名称：宠物碗 容量：400ml"


def test_source_type_is_detail_image_ocr(tmp_path):
    """source_type=detail_image_ocr。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 104,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img.jpg",
                    "local_path": "/tmp/img.jpg",
                    "sha256": "hash",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [],
                    "text_block_count": 0,
                    "cjk_text_block_count": 0,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["items"][0]["source_type"] == SOURCE_TYPE_DETAIL_IMAGE_OCR
    assert manifest["source_type"] == SOURCE_TYPE_DETAIL_IMAGE_OCR


def test_hard_fact_authority_is_false(tmp_path):
    """hard_fact_authority=false。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 105,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img.jpg",
                    "local_path": "/tmp/img.jpg",
                    "sha256": "hash",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [{"text": "重量：500g", "confidence": 0.95, "bbox": []}],
                    "text_block_count": 1,
                    "cjk_text_block_count": 1,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["items"][0]["hard_fact_authority"] is False


def test_direct_db_write_allowed_is_false(tmp_path):
    """direct_db_write_allowed=false。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 106,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img.jpg",
                    "local_path": "/tmp/img.jpg",
                    "sha256": "hash",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [],
                    "text_block_count": 0,
                    "cjk_text_block_count": 0,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["direct_db_write_allowed"] is False


def test_requires_rule_validation_is_true(tmp_path):
    """requires_rule_validation=true。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 107,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img.jpg",
                    "local_path": "/tmp/img.jpg",
                    "sha256": "hash",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [],
                    "text_block_count": 0,
                    "cjk_text_block_count": 0,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["items"][0]["requires_rule_validation"] is True


def test_requires_ai_dry_run_is_true(tmp_path):
    """requires_ai_dry_run=true。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 108,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img.jpg",
                    "local_path": "/tmp/img.jpg",
                    "sha256": "hash",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [],
                    "text_block_count": 0,
                    "cjk_text_block_count": 0,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["items"][0]["requires_ai_dry_run"] is True


def test_invalid_input_version_is_rejected(tmp_path):
    """非法输入版本被拒绝。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": "invalid_version",
            "product_id": 109,
            "results": [],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert len(manifest["warnings"]) == 1
    assert manifest["warnings"][0]["type"] == "invalid_input_version"
    assert manifest["summary"]["converted_count"] == 0


def test_no_external_calls(tmp_path):
    """不调用 OCR / AI / 外部 API / Ozon / DB。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 110,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img.jpg",
                    "local_path": "/tmp/img.jpg",
                    "sha256": "hash",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [],
                    "text_block_count": 0,
                    "cjk_text_block_count": 0,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    # Verify safety flags
    assert manifest["safety_flags"]["read_only"] is True
    assert manifest["safety_flags"]["local_db_write_performed"] is False
    assert manifest["safety_flags"]["ai_api_called"] is False
    assert manifest["safety_flags"]["ocr_api_called"] is False
    assert manifest["safety_flags"]["ozon_write_performed"] is False


def test_excluded_items_preserved_in_warnings(tmp_path):
    """excluded_items 保留到 warnings。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 111,
            "results": [],
            "excluded_items": [
                {
                    "source_group": "main_images",
                    "source_order": 0,
                    "source_url": "https://example.com/main.jpg",
                    "status": "VALID",
                    "exclusion_reason": "not_detail_images:main_images",
                }
            ],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["summary"]["excluded_count"] == 1
    # Check if excluded items are in warnings
    excluded_warnings = [w for w in manifest["warnings"] if w.get("type") == "excluded_from_ocr"]
    assert len(excluded_warnings) == 1


def test_source_evidence_preserved(tmp_path):
    """来源证据（source_url, local_path, sha256, source_order）保留。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 112,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 5,
                    "source_url": "https://example.com/detail5.jpg",
                    "local_path": "/data/detail5.jpg",
                    "sha256": "sha256hash5",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [],
                    "text_block_count": 0,
                    "cjk_text_block_count": 0,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    item = manifest["items"][0]
    assert item["source_url"] == "https://example.com/detail5.jpg"
    assert item["local_path"] == "/data/detail5.jpg"
    assert item["sha256"] == "sha256hash5"
    assert item["source_order"] == 5


def test_listing_feature_candidate_allowed_is_true(tmp_path):
    """listing_feature_candidate_allowed=true。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 113,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img.jpg",
                    "local_path": "/tmp/img.jpg",
                    "sha256": "hash",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [],
                    "text_block_count": 0,
                    "cjk_text_block_count": 0,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert manifest["items"][0]["listing_feature_candidate_allowed"] is True


def test_source_note_indicates_not_hard_fact(tmp_path):
    """source_note 明确说明 OCR 文本不是 hard fact。"""
    input_path = tmp_path / "ocr_evidence.json"
    output_path = tmp_path / "manifest.json"

    _write_json(
        input_path,
        {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "product_id": 114,
            "results": [
                {
                    "source_group": "detail_images",
                    "source_order": 0,
                    "source_url": "https://example.com/img.jpg",
                    "local_path": "/tmp/img.jpg",
                    "sha256": "hash",
                    "status": STATUS_OCR_COMPLETED,
                    "text_blocks": [],
                    "text_block_count": 0,
                    "cjk_text_block_count": 0,
                    "error": None,
                }
            ],
            "excluded_items": [],
        },
    )

    manifest = convert_local_ocr_evidence_to_semiauto_format(
        input_path=input_path,
        output_path=output_path,
    )

    assert "not accepted as hard fact" in manifest["items"][0]["source_note"]
