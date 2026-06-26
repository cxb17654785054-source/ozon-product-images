# -*- coding: utf-8 -*-
"""Tests for detail image OCR queue preview and execution plan from image_asset_manifest_v1."""
from __future__ import annotations

from pathlib import Path

from app.services.detail_image_fact_extractor import (
    build_detail_image_ocr_queue_preview_from_manifest,
    build_local_ocr_execution_plan_from_queue_preview,
    DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
    LOCAL_OCR_EXECUTION_PLAN_VERSION,
    SOURCE_MANIFEST_VERSION,
    STATUS_QUEUED_FOR_OCR_PREVIEW,
    STATUS_PLANNED_ONLY,
    PLANNED_OPERATION_LOCAL_OCR,
)
from app.services.collection_image_evidence import (
    STATUS_VALID,
    STATUS_CORRUPTED_IMAGE,
    STATUS_MISSING_LOCAL_FILE,
    STATUS_DUPLICATE,
    STATUS_UNSUPPORTED_FORMAT,
    SOURCE_GROUP_MAIN,
    SOURCE_GROUP_SKU,
    SOURCE_GROUP_DETAIL,
)


def test_reads_detail_images_from_manifest():
    """从 image_asset_manifest_v1 中读取 detail_images。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 100,
        "assets": [
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/detail.jpg",
                "local_path": "/tmp/detail.jpg",
                "sha256": "abc123",
                "width": 800,
                "height": 1200,
                "status": STATUS_VALID,
            }
        ],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert preview["version"] == DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION
    assert preview["source_manifest_version"] == SOURCE_MANIFEST_VERSION
    assert preview["product_id"] == 100
    assert preview["summary"]["detail_images_total"] == 1


def test_valid_detail_images_enter_queue():
    """VALID detail_images 进入 queue_items。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 101,
        "assets": [
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/detail-valid.jpg",
                "local_path": "/tmp/detail-valid.jpg",
                "sha256": "sha256valid",
                "width": 800,
                "height": 1200,
                "status": STATUS_VALID,
            }
        ],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert len(preview["queue_items"]) == 1
    assert preview["queue_items"][0]["source_url"] == "https://cbu01.alicdn.com/img/detail-valid.jpg"
    assert preview["queue_items"][0]["status"] == STATUS_QUEUED_FOR_OCR_PREVIEW
    assert preview["queue_items"][0]["execution_allowed"] is False
    assert preview["summary"]["queued_count"] == 1


def test_main_images_are_excluded():
    """main_images 被排除。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 102,
        "assets": [
            {
                "source_group": SOURCE_GROUP_MAIN,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/main.jpg",
                "status": STATUS_VALID,
            }
        ],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert len(preview["queue_items"]) == 0
    assert len(preview["excluded_images"]) == 1
    assert preview["excluded_images"][0]["source_group"] == SOURCE_GROUP_MAIN
    assert "not_detail_images" in preview["excluded_images"][0]["exclusion_reason"]


def test_sku_images_are_excluded():
    """sku_images 被排除。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 103,
        "assets": [
            {
                "source_group": SOURCE_GROUP_SKU,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/sku.jpg",
                "status": STATUS_VALID,
            }
        ],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert len(preview["queue_items"]) == 0
    assert len(preview["excluded_images"]) == 1
    assert preview["excluded_images"][0]["source_group"] == SOURCE_GROUP_SKU


def test_corrupted_images_are_excluded():
    """CORRUPTED_IMAGE 被排除。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 104,
        "assets": [
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/corrupted.jpg",
                "status": STATUS_CORRUPTED_IMAGE,
            }
        ],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert len(preview["queue_items"]) == 0
    assert len(preview["excluded_images"]) == 1
    assert preview["excluded_images"][0]["status"] == STATUS_CORRUPTED_IMAGE
    assert preview["excluded_images"][0]["exclusion_reason"] == "corrupted_image"


def test_missing_images_are_excluded():
    """MISSING_LOCAL_FILE 被排除。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 105,
        "assets": [
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/missing.jpg",
                "status": STATUS_MISSING_LOCAL_FILE,
            }
        ],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert len(preview["queue_items"]) == 0
    assert len(preview["excluded_images"]) == 1
    assert preview["excluded_images"][0]["exclusion_reason"] == "missing_local_file"


def test_duplicate_images_are_excluded():
    """DUPLICATE 被排除。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 106,
        "assets": [
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/original.jpg",
                "sha256": "hash123",
                "status": STATUS_VALID,
            },
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 1,
                "source_url": "https://cbu01.alicdn.com/img/duplicate.jpg",
                "sha256": "hash123",
                "status": STATUS_DUPLICATE,
            },
        ],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    # Only the original should be queued
    assert len(preview["queue_items"]) == 1
    assert preview["queue_items"][0]["source_url"] == "https://cbu01.alicdn.com/img/original.jpg"
    # Duplicate should be excluded
    assert len(preview["excluded_images"]) == 1
    assert preview["excluded_images"][0]["exclusion_reason"] == "duplicate"


def test_unsupported_format_images_are_excluded():
    """UNSUPPORTED_FORMAT 被排除。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 107,
        "assets": [
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/unsupported.bmp",
                "status": STATUS_UNSUPPORTED_FORMAT,
            }
        ],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert len(preview["queue_items"]) == 0
    assert len(preview["excluded_images"]) == 1
    assert preview["excluded_images"][0]["exclusion_reason"] == "unsupported_format"


def test_all_toplevel_flags_are_false():
    """顶层 flag 全部为 false。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 108,
        "assets": [],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert preview["execution_allowed"] is False
    assert preview["ocr_allowed"] is False
    assert preview["ai_allowed"] is False
    assert preview["vision_allowed"] is False
    assert preview["external_api_allowed"] is False
    assert preview["ozon_api_allowed"] is False


def test_summary_counts_are_correct():
    """summary 数量正确。"""
    manifest = {
        "version": SOURCE_MANIFEST_VERSION,
        "product_id": 109,
        "assets": [
            # Valid detail image - should be queued
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/detail1.jpg",
                "sha256": "hash1",
                "status": STATUS_VALID,
            },
            # Corrupted detail image - excluded
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 1,
                "source_url": "https://cbu01.alicdn.com/img/detail2.jpg",
                "status": STATUS_CORRUPTED_IMAGE,
            },
            # Missing detail image - excluded
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 2,
                "source_url": "https://cbu01.alicdn.com/img/detail3.jpg",
                "status": STATUS_MISSING_LOCAL_FILE,
            },
            # Duplicate detail image - excluded
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 3,
                "source_url": "https://cbu01.alicdn.com/img/detail4.jpg",
                "status": STATUS_DUPLICATE,
            },
            # Main image - excluded (not detail)
            {
                "source_group": SOURCE_GROUP_MAIN,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/main.jpg",
                "status": STATUS_VALID,
            },
            # SKU image - excluded (not detail)
            {
                "source_group": SOURCE_GROUP_SKU,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/sku.jpg",
                "status": STATUS_VALID,
            },
        ],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert preview["summary"]["total_assets"] == 6
    assert preview["summary"]["detail_images_total"] == 4
    assert preview["summary"]["queued_count"] == 1
    assert preview["summary"]["excluded_count"] == 5
    assert preview["summary"]["corrupted_count"] == 1
    assert preview["summary"]["missing_count"] == 1
    assert preview["summary"]["duplicate_count"] == 1


# =============================================================================
# local_ocr_execution_plan_v1 tests
# =============================================================================


def test_builds_plan_from_queue_preview():
    """从 detail_image_ocr_queue_v1_preview 生成 local_ocr_execution_plan_v1。"""
    queue_preview = {
        "version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "product_id": 200,
        "queue_items": [
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/detail.jpg",
                "local_path": "/tmp/detail.jpg",
                "sha256": "abc123",
                "width": 800,
                "height": 1200,
            }
        ],
        "excluded_images": [],
    }

    plan = build_local_ocr_execution_plan_from_queue_preview(queue_preview)

    assert plan["version"] == LOCAL_OCR_EXECUTION_PLAN_VERSION
    assert plan["source_queue_version"] == DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION
    assert plan["product_id"] == 200


def test_queue_items_become_planned_items():
    """queue_items 进入 planned_items。"""
    queue_preview = {
        "version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "product_id": 201,
        "queue_items": [
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/detail1.jpg",
                "local_path": "/tmp/detail1.jpg",
                "sha256": "hash1",
                "width": 800,
                "height": 1200,
            },
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 1,
                "source_url": "https://cbu01.alicdn.com/img/detail2.jpg",
                "local_path": "/tmp/detail2.jpg",
                "sha256": "hash2",
                "width": 790,
                "height": 1600,
            },
        ],
        "excluded_images": [],
    }

    plan = build_local_ocr_execution_plan_from_queue_preview(queue_preview)

    assert len(plan["planned_items"]) == 2
    assert plan["planned_items"][0]["source_url"] == "https://cbu01.alicdn.com/img/detail1.jpg"
    assert plan["planned_items"][0]["planned_operation"] == PLANNED_OPERATION_LOCAL_OCR
    assert plan["planned_items"][0]["status"] == STATUS_PLANNED_ONLY
    assert plan["planned_items"][0]["execution_allowed"] is False


def test_excluded_images_become_excluded_items():
    """excluded_images 进入 excluded_items。"""
    queue_preview = {
        "version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "product_id": 202,
        "queue_items": [],
        "excluded_images": [
            {
                "source_group": SOURCE_GROUP_MAIN,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/main.jpg",
                "status": STATUS_VALID,
                "exclusion_reason": "not_detail_images:main_images",
            },
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 1,
                "source_url": "https://cbu01.alicdn.com/img/corrupted.jpg",
                "status": STATUS_CORRUPTED_IMAGE,
                "exclusion_reason": "corrupted_image",
            },
        ],
    }

    plan = build_local_ocr_execution_plan_from_queue_preview(queue_preview)

    assert len(plan["excluded_items"]) == 2
    assert plan["excluded_items"][0]["exclusion_reason"] == "not_detail_images:main_images"
    assert plan["excluded_items"][1]["exclusion_reason"] == "corrupted_image"


def test_invalid_queue_preview_version_is_rejected():
    """非法输入版本被拒绝。"""
    queue_preview = {
        "version": "invalid_version",
        "product_id": 203,
        "queue_items": [],
        "excluded_images": [],
    }

    plan = build_local_ocr_execution_plan_from_queue_preview(queue_preview)

    assert "error" in plan["summary"]
    assert "invalid queue preview version" in plan["summary"]["error"]


def test_empty_queue_generates_empty_plan():
    """空队列也能生成 plan，但 planned_items=[]。"""
    queue_preview = {
        "version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "product_id": 204,
        "queue_items": [],
        "excluded_images": [],
    }

    plan = build_local_ocr_execution_plan_from_queue_preview(queue_preview)

    assert plan["planned_items"] == []
    assert plan["summary"]["planned_count"] == 0


def test_all_execution_flags_are_false():
    """顶层 flag 全部为 false。"""
    queue_preview = {
        "version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "product_id": 205,
        "queue_items": [],
        "excluded_images": [],
    }

    plan = build_local_ocr_execution_plan_from_queue_preview(queue_preview)

    assert plan["execution_allowed"] is False
    assert plan["ocr_execution_allowed"] is False
    assert plan["local_ocr_allowed"] is False
    assert plan["external_api_allowed"] is False
    assert plan["ai_allowed"] is False
    assert plan["vision_allowed"] is False
    assert plan["ozon_api_allowed"] is False


def test_ocr_engine_info_is_local():
    """OCR engine 信息为本地 RapidOCR。"""
    queue_preview = {
        "version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "product_id": 206,
        "queue_items": [],
        "excluded_images": [],
    }

    plan = build_local_ocr_execution_plan_from_queue_preview(queue_preview)

    assert plan["ocr_engine"]["name"] == "RapidOCR"
    assert plan["ocr_engine"]["provider_type"] == "local"
    assert plan["ocr_engine"]["real_execution_required"] is True


def test_plan_summary_counts_are_correct():
    """summary 数量正确。"""
    queue_preview = {
        "version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "product_id": 207,
        "queue_items": [
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/detail1.jpg",
                "local_path": "/tmp/detail1.jpg",
                "sha256": "hash1",
            },
            {
                "source_group": SOURCE_GROUP_DETAIL,
                "source_order": 1,
                "source_url": "https://cbu01.alicdn.com/img/detail2.jpg",
                "local_path": "/tmp/detail2.jpg",
                "sha256": "hash2",
            },
        ],
        "excluded_images": [
            {
                "source_group": SOURCE_GROUP_MAIN,
                "source_order": 0,
                "source_url": "https://cbu01.alicdn.com/img/main.jpg",
                "status": STATUS_VALID,
                "exclusion_reason": "not_detail_images:main_images",
            },
        ],
    }

    plan = build_local_ocr_execution_plan_from_queue_preview(queue_preview)

    assert plan["summary"]["planned_count"] == 2
    assert plan["summary"]["excluded_count"] == 1
    assert plan["summary"]["total_items"] == 3


def test_rejects_invalid_manifest_version():
    """无效 manifest 版本返回错误。"""
    manifest = {
        "version": "invalid_version",
        "product_id": 110,
        "assets": [],
    }

    preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    assert "error" in preview["summary"]
    assert "invalid manifest version" in preview["summary"]["error"]
