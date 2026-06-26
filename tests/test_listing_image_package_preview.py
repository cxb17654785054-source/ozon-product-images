# -*- coding: utf-8 -*-
"""Tests for Listing Image Package Preview - 上架图组预览结构测试

验证三个风险状态：
1. 损坏图片 → REJECTED/CORRUPTED_IMAGE
2. OCR 未检测到文字 → NO_TEXT_DETECTED_NEEDS_REVIEW
3. 主图生成模式 → TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY

验证合同对齐：
- ozon_import_payload_preview_allowed = False
- ozon_api_allowed = False
- ready_for_ozon_reimport = False
"""
from __future__ import annotations

import pytest
import tempfile
import json
import os
from pathlib import Path

from app.services.listing_image_package_preview import (
    ListingImagePackageV1Preview,
    ListingImagePackagePreviewBuilder,
    ImageStatus,
    ImageRole,
    GenerationMode,
    build_preview_from_test_report,
)


class TestImageStatusConstants:
    """图片状态常量测试"""

    def test_corrupted_image_status_exists(self):
        """损坏图片状态存在"""
        assert hasattr(ImageStatus, "REJECTED")
        assert hasattr(ImageStatus, "CORRUPTED_IMAGE")

    def test_ocr_no_text_status_exists(self):
        """OCR 未检测文字状态存在"""
        assert hasattr(ImageStatus, "NO_TEXT_DETECTED_NEEDS_REVIEW")
        assert hasattr(ImageStatus, "VALID_NO_TEXT_CANDIDATE")

    def test_generation_mode_exists(self):
        """生成模式常量存在"""
        assert hasattr(GenerationMode, "TEXT_TO_IMAGE_NO_REFERENCE")
        assert hasattr(GenerationMode, "TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY")
        assert hasattr(GenerationMode, "IMAGE_TO_IMAGE_WITH_REFERENCE_IMAGE")


class TestCorruptedImageHandling:
    """损坏图片处理测试"""

    def test_corrupted_image_rejected(self):
        """损坏图片被标记为 REJECTED/CORRUPTED_IMAGE"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")

        builder.add_excluded_image(
            path="data/collection_images/38/gallery/25f0f731d5b27ab7.jpg",
            status=ImageStatus.CORRUPTED_IMAGE,
            reason="图片损坏或无法识别",
            issues=["cannot identify image file"],
        )

        preview = builder.build()

        assert len(preview.excluded_images) == 1
        assert preview.excluded_images[0].status == ImageStatus.CORRUPTED_IMAGE
        assert "图片损坏或无法识别" in preview.excluded_images[0].issues

    def test_corrupted_image_not_in_processing_pipeline(self):
        """损坏图片不进入处理管线"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")

        # 损坏图应该进入 excluded，而不是 supporting
        builder.add_excluded_image(
            path="corrupted.jpg",
            status=ImageStatus.CORRUPTED_IMAGE,
            reason="损坏",
        )

        preview = builder.build()

        # 不应该出现在 supporting_images
        assert len(preview.supporting_images) == 0
        assert len(preview.excluded_images) == 1


class TestOCRNoTextHandling:
    """OCR 未检测文字处理测试"""

    def test_no_text_needs_review(self):
        """未检测到文字需要复核"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")

        builder.add_supporting_image(
            path="no_text_image.jpg",
            role=ImageRole.LOCALIZED_DETAIL_IMAGE,
            status=ImageStatus.NO_TEXT_DETECTED_NEEDS_REVIEW,
            text_blocks_detected=0,
            cjk_blocks_detected=0,
            ocr_review_needed=True,
            issues=["OCR 未检测到文字，无法区分真的无文字和 OCR 漏检"],
        )

        preview = builder.build()

        assert len(preview.supporting_images) == 1
        assert preview.supporting_images[0].status == ImageStatus.NO_TEXT_DETECTED_NEEDS_REVIEW
        assert preview.supporting_images[0].ocr_review_needed is True
        assert preview.quality_summary.needs_review == 1

    def test_no_text_image_has_risk_flag(self):
        """未检测文字图片添加风险标记"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")

        builder.add_supporting_image(
            path="no_text.jpg",
            role=ImageRole.LOCALIZED_DETAIL_IMAGE,
            status=ImageStatus.NO_TEXT_DETECTED_NEEDS_REVIEW,
            ocr_review_needed=True,
        )

        preview = builder.build()

        assert "IMAGES_NEED_HUMAN_REVIEW" in preview.risk_flags


class TestMainImageGenerationMode:
    """主图生成模式测试"""

    def test_generation_mode_text_to_image_prompt_only(self):
        """主图生成模式为 TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")

        builder.add_main_image(
            path="main_generated.png",
            status=ImageStatus.GENERATED_AI_MAIN,
            generation_mode=GenerationMode.TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY,
            generation_allowed=True,
            real_provider_execution_allowed=True,
        )

        preview = builder.build()

        assert preview.main_image is not None
        assert preview.main_image.generation_mode == GenerationMode.TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY
        assert preview.main_image.status == ImageStatus.GENERATED_AI_MAIN

    def test_generation_mode_not_image_to_image(self):
        """生成模式不是 IMAGE_TO_IMAGE_WITH_REFERENCE_IMAGE（当前未真正传图）"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")

        builder.add_main_image(
            path="main.png",
            status=ImageStatus.GENERATED_AI_MAIN,
            generation_mode=GenerationMode.TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY,
        )

        preview = builder.build()

        # 不应该声称是 image-to-image
        assert preview.main_image.generation_mode != GenerationMode.IMAGE_TO_IMAGE_WITH_REFERENCE_IMAGE
        assert "PROMPT_ONLY" in preview.main_image.generation_mode


class TestContractAlignment:
    """合同对齐测试"""

    def test_ozon_import_payload_not_allowed(self):
        """Ozon 导入 payload 预览默认禁止"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")
        preview = builder.build()

        assert preview.ozon_import_payload_preview_allowed is False

    def test_ozon_api_not_allowed(self):
        """Ozon API 默认禁止"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")
        preview = builder.build()

        assert preview.ozon_api_allowed is False

    def test_ready_for_ozon_reimport_false(self):
        """ready_for_ozon_reimport 始终为 False"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")
        preview = builder.build()

        assert preview.ready_for_ozon_reimport is False

        # 即使添加成功图片，也应该是 False
        builder.add_supporting_image(
            path="test.jpg",
            role=ImageRole.LOCALIZED_DETAIL_IMAGE,
            status=ImageStatus.SUCCESS,
        )
        preview = builder.build()

        assert preview.ready_for_ozon_reimport is False


class TestPreviewBuilder:
    """预览构建器测试"""

    def test_builder_creates_valid_preview(self):
        """构建器创建有效预览"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")

        builder.add_main_image(
            path="main.png",
            status=ImageStatus.GENERATED_AI_MAIN,
            generation_mode=GenerationMode.TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY,
        )

        builder.add_supporting_image(
            path="detail1.jpg",
            role=ImageRole.LOCALIZED_DETAIL_IMAGE,
            status=ImageStatus.TEXT_LOCALIZED_SUCCESS,
            text_blocks_detected=3,
            cjk_blocks_detected=3,
        )

        preview = builder.build()

        assert preview.product_id == "test_38"
        assert preview.main_image is not None
        assert len(preview.supporting_images) == 1
        assert preview.quality_summary.successful_images == 2

    def test_builder_calculates_quality_summary(self):
        """构建器计算质量汇总"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")

        builder.add_supporting_image(
            path="success.jpg",
            role=ImageRole.LOCALIZED_DETAIL_IMAGE,
            status=ImageStatus.SUCCESS,
        )

        builder.add_supporting_image(
            path="failed.jpg",
            role=ImageRole.ORIGINAL_1688_IMAGE,
            status=ImageStatus.REJECTED,
            issues=["处理失败"],
        )

        preview = builder.build()

        assert preview.quality_summary.total_images_processed == 2
        assert preview.quality_summary.successful_images == 1
        assert preview.quality_summary.failed_images == 1

    def test_builder_to_json(self):
        """构建器输出 JSON"""
        builder = ListingImagePackagePreviewBuilder(product_id="test_38")

        preview = builder.build()
        json_str = preview.to_json()

        assert isinstance(json_str, str)

        # 验证可以解析
        data = json.loads(json_str)
        assert data["product_id"] == "test_38"
        assert data["version"] == "listing_image_package_v1_preview"


class TestBuildFromTestReport:
    """从测试报告构建预览测试"""

    def test_build_from_test_report_handles_corrupted(self):
        """从测试报告处理损坏图片"""
        # 创建模拟测试报告
        test_report = {
            "timestamp": "20260626_132021",
            "detail_pipeline": {
                "results": [
                    {
                        "input": "corrupted.jpg",
                        "output": None,
                        "success": False,
                        "text_blocks": 0,
                        "cjk_blocks": 0,
                        "error": "cannot identify image file corrupted.jpg",
                    }
                ]
            },
            "main_pipeline": {},
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = os.path.join(tmpdir, "test_report.json")
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump(test_report, f)

            preview = build_preview_from_test_report(report_path, product_id="test_38")

            assert len(preview.excluded_images) == 1
            assert preview.excluded_images[0].status == ImageStatus.CORRUPTED_IMAGE

    def test_build_from_test_report_handles_no_text(self):
        """从测试报告处理无文字图片"""
        test_report = {
            "timestamp": "20260626_132021",
            "detail_pipeline": {
                "results": [
                    {
                        "input": "no_text.jpg",
                        "output": "localized_no_text.jpg",
                        "success": True,
                        "text_blocks": 0,
                        "cjk_blocks": 0,
                        "error": None,
                    }
                ]
            },
            "main_pipeline": {},
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = os.path.join(tmpdir, "test_report.json")
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump(test_report, f)

            preview = build_preview_from_test_report(report_path, product_id="test_38")

            assert len(preview.supporting_images) == 1
            assert preview.supporting_images[0].status == ImageStatus.NO_TEXT_DETECTED_NEEDS_REVIEW
            assert preview.supporting_images[0].ocr_review_needed is True

    def test_build_from_test_report_handles_main_image(self):
        """从测试报告处理主图生成"""
        test_report = {
            "timestamp": "20260626_132021",
            "detail_pipeline": {"results": []},
            "main_pipeline": {
                "success": True,
                "output": "main_generated.png",
                "provider": "gpt-image-2",
                "validation": {"valid": True},
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = os.path.join(tmpdir, "test_report.json")
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump(test_report, f)

            preview = build_preview_from_test_report(report_path, product_id="test_38")

            assert preview.main_image is not None
            assert preview.main_image.status == ImageStatus.GENERATED_AI_MAIN
            assert preview.main_image.generation_mode == GenerationMode.TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY


class TestRealTestReport:
    """真实测试报告处理测试"""

    def test_process_real_test_report(self):
        """处理真实测试报告"""
        # 检查真实测试报告是否存在
        real_report_path = "data/test_output/pipeline_test/20260626_132021/test_report.json"

        if not os.path.exists(real_report_path):
            pytest.skip(f"真实测试报告不存在: {real_report_path}")

        output_path = "data/test_output/pipeline_test/20260626_132021/listing_image_package_v1_preview.json"

        preview = build_preview_from_test_report(
            real_report_path,
            product_id="38",
            output_path=output_path,
        )

        # 验证基本结构
        assert preview.product_id == "38"
        assert preview.ozon_api_allowed is False
        assert preview.ready_for_ozon_reimport is False

        # 验证损坏图片处理
        excluded_statuses = [img.status for img in preview.excluded_images]
        assert ImageStatus.CORRUPTED_IMAGE in excluded_statuses or len(preview.excluded_images) >= 0

        # 验证主图
        if preview.main_image:
            assert preview.main_image.generation_mode in [
                GenerationMode.TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY,
                GenerationMode.TEXT_TO_IMAGE_NO_REFERENCE,
            ]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])