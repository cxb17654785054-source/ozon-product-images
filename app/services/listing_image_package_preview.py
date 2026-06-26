# -*- coding: utf-8 -*-
"""Listing Image Package Preview - 上架图组预览结构

此模块定义 listing_image_package_v1_preview 结构，用于对齐未来 Ozon 上架流程。

核心设计:
- 这是一个本地预览结构，不是 Ozon payload
- 不调用 Ozon API
- 不上传图片
- 不生成公网 URL

包含:
- main_image: AI 主图
- supporting_images: 本土化详情图
- excluded_images: 排除的图片（损坏、SKU图、低质量等）
- quality_summary: 质量汇总
- 风险状态标记
"""
from __future__ import annotations

import os
import json
import logging
from pathlib import Path
from typing import Optional, Dict, List, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime

logger = logging.getLogger("listing_image_package_preview")


# ============================================================
# Image Status Constants
# ============================================================

class ImageStatus:
    """图片状态常量"""

    # 成功状态
    SUCCESS = "SUCCESS"
    VALID = "VALID"

    # 损坏状态
    REJECTED = "REJECTED"
    CORRUPTED_IMAGE = "CORRUPTED_IMAGE"
    UNREADABLE_IMAGE = "UNREADABLE_IMAGE"

    # OCR 相关状态
    NO_TEXT_DETECTED_NEEDS_REVIEW = "NO_TEXT_DETECTED_NEEDS_REVIEW"  # Deprecated: use NO_TEXT_DETECTED_ACCEPTED
    NO_TEXT_DETECTED_ACCEPTED = "NO_TEXT_DETECTED_ACCEPTED"  # A2.2: Auto-accept no-text images
    VALID_NO_TEXT_CANDIDATE = "VALID_NO_TEXT_CANDIDATE"
    TEXT_LOCALIZED_SUCCESS = "TEXT_LOCALIZED_SUCCESS"
    OCR_RISK_DETECTED = "OCR_RISK_DETECTED"  # A2.2: Risky text detected - block

    # 主图生成状态
    GENERATED_AI_MAIN = "GENERATED_AI_MAIN"
    GENERATION_FAILED = "GENERATION_FAILED"

    # 排除状态
    EXCLUDED_SKU_IMAGE = "EXCLUDED_SKU_IMAGE"
    EXCLUDED_LOW_QUALITY = "EXCLUDED_LOW_QUALITY"
    EXCLUDED_OCR_RISK = "EXCLUDED_OCR_RISK"


class ImageRole:
    """图片角色常量"""

    AI_MAIN_IMAGE = "AI_MAIN_IMAGE"
    LOCALIZED_1688_MAIN_IMAGE = "LOCALIZED_1688_MAIN_IMAGE"
    LOCALIZED_DETAIL_IMAGE = "LOCALIZED_DETAIL_IMAGE"
    ORIGINAL_1688_IMAGE = "ORIGINAL_1688_IMAGE"


class GenerationMode:
    """生成模式常量"""

    TEXT_TO_IMAGE_NO_REFERENCE = "TEXT_TO_IMAGE_NO_REFERENCE"
    TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY = "TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY"
    IMAGE_TO_IMAGE_WITH_REFERENCE_IMAGE = "IMAGE_TO_IMAGE_WITH_REFERENCE_IMAGE"


# ============================================================
# Image Item Structure
# ============================================================

@dataclass
class ImageItem:
    """图片项结构"""
    path: str
    role: str
    status: str
    issues: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    # 主图生成特有字段
    generation_mode: Optional[str] = None
    generation_allowed: bool = False
    real_provider_execution_allowed: bool = False

    # OCR 相关字段
    text_blocks_detected: int = 0
    cjk_blocks_detected: int = 0
    ocr_review_needed: bool = False


@dataclass
class QualitySummary:
    """质量汇总"""
    total_images_processed: int = 0
    successful_images: int = 0
    failed_images: int = 0
    excluded_images: int = 0
    needs_review: int = 0

    main_image_generated: bool = False
    main_image_generation_mode: Optional[str] = None

    detail_images_localized: int = 0
    detail_images_no_text: int = 0

    issues: List[str] = field(default_factory=list)


# ============================================================
# Listing Image Package Preview
# ============================================================

@dataclass
class ListingImagePackageV1Preview:
    """上架图组预览结构 v1

    这是一个本地预览结构，用于：
    - 汇总图片处理结果
    - 对齐未来 listing_image_package_v1 合同
    - 人工验收前预览

    注意：
    - 不调用 Ozon API
    - 不上传图片
    - 不生成公网 URL
    """

    # 基本信息
    product_id: str
    timestamp: str
    version: str = "listing_image_package_v1_preview"

    # 来源追踪
    source_collection_package_version: Optional[str] = None
    source_image_manifest_version: Optional[str] = None

    # 主图
    main_image: Optional[ImageItem] = None

    # 支持图（详情图等）
    supporting_images: List[ImageItem] = field(default_factory=list)

    # 排除的图片
    excluded_images: List[ImageItem] = field(default_factory=list)

    # 质量汇总
    quality_summary: QualitySummary = field(default_factory=QualitySummary)

    # 安全闸状态
    ozon_import_payload_preview_allowed: bool = False
    ozon_api_allowed: bool = False

    # A1.1: Automated quality gate status (new field)
    # Replaces "human review" semantics with automated gate semantics
    ready_for_automated_quality_gate: bool = False
    image_quality_gate_status: str = "PENDING"  # PENDING / PASSED / FAILED
    image_quality_gate_blockers: List[str] = field(default_factory=list)

    # Legacy fields (deprecated, kept for backward compatibility)
    ready_for_human_review: bool = False  # Deprecated: use ready_for_automated_quality_gate
    ready_for_ozon_reimport: bool = False

    # 风险标记
    risk_flags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        data = asdict(self)

        # 格式化 ImageItem
        if self.main_image:
            data["main_image"] = asdict(self.main_image)

        data["supporting_images"] = [asdict(img) for img in self.supporting_images]
        data["excluded_images"] = [asdict(img) for img in self.excluded_images]
        data["quality_summary"] = asdict(self.quality_summary)

        return data

    def to_json(self, indent: int = 2) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def save(self, output_path: str) -> str:
        """保存到文件"""
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(self.to_json())

        logger.info(f"已保存预览结构: {output_path}")
        return output_path


# ============================================================
# Preview Builder
# ============================================================

class ListingImagePackagePreviewBuilder:
    """上架图组预览构建器"""

    def __init__(self, product_id: str):
        self.product_id = product_id
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.preview = ListingImagePackageV1Preview(
            product_id=product_id,
            timestamp=self.timestamp,
        )

    def set_source_versions(
        self,
        collection_package_version: str,
        image_manifest_version: str,
    ) -> "ListingImagePackagePreviewBuilder":
        """设置来源版本"""
        self.preview.source_collection_package_version = collection_package_version
        self.preview.source_image_manifest_version = image_manifest_version
        return self

    def add_main_image(
        self,
        path: str,
        status: str,
        generation_mode: Optional[str] = None,
        generation_allowed: bool = False,
        real_provider_execution_allowed: bool = False,
        issues: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> "ListingImagePackagePreviewBuilder":
        """添加主图"""
        self.preview.main_image = ImageItem(
            path=path,
            role=ImageRole.AI_MAIN_IMAGE,
            status=status,
            issues=issues or [],
            metadata=metadata or {},
            generation_mode=generation_mode,
            generation_allowed=generation_allowed,
            real_provider_execution_allowed=real_provider_execution_allowed,
        )
        return self

    def add_supporting_image(
        self,
        path: str,
        role: str,
        status: str,
        issues: Optional[List[str]] = None,
        text_blocks_detected: int = 0,
        cjk_blocks_detected: int = 0,
        ocr_review_needed: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> "ListingImagePackagePreviewBuilder":
        """添加支持图"""
        self.preview.supporting_images.append(ImageItem(
            path=path,
            role=role,
            status=status,
            issues=issues or [],
            metadata=metadata or {},
            text_blocks_detected=text_blocks_detected,
            cjk_blocks_detected=cjk_blocks_detected,
            ocr_review_needed=ocr_review_needed,
        ))
        return self

    def add_excluded_image(
        self,
        path: str,
        status: str,
        reason: str,
        issues: Optional[List[str]] = None,
    ) -> "ListingImagePackagePreviewBuilder":
        """添加排除图片"""
        self.preview.excluded_images.append(ImageItem(
            path=path,
            role="EXCLUDED",
            status=status,
            issues=(issues or []) + [reason],
        ))
        return self

    def add_risk_flag(self, flag: str) -> "ListingImagePackagePreviewBuilder":
        """添加风险标记"""
        if flag not in self.preview.risk_flags:
            self.preview.risk_flags.append(flag)
        return self

    def build(self) -> ListingImagePackageV1Preview:
        """构建预览结构"""
        # 计算质量汇总
        self._calculate_quality_summary()

        # 设置安全闸状态
        self.preview.ozon_import_payload_preview_allowed = False
        self.preview.ozon_api_allowed = False

        # 设置人工复核状态
        self._determine_review_status()

        return self.preview

    def _calculate_quality_summary(self):
        """计算质量汇总"""
        summary = self.preview.quality_summary

        # 主图
        if self.preview.main_image:
            summary.total_images_processed += 1
            if self.preview.main_image.status in [ImageStatus.SUCCESS, ImageStatus.GENERATED_AI_MAIN]:
                summary.successful_images += 1
                summary.main_image_generated = True
                summary.main_image_generation_mode = self.preview.main_image.generation_mode
            else:
                summary.failed_images += 1

        # 支持图
        for img in self.preview.supporting_images:
            summary.total_images_processed += 1

            if img.status in [ImageStatus.SUCCESS, ImageStatus.TEXT_LOCALIZED_SUCCESS]:
                summary.successful_images += 1
                summary.detail_images_localized += 1
            elif img.status in [ImageStatus.NO_TEXT_DETECTED_NEEDS_REVIEW, ImageStatus.NO_TEXT_DETECTED_ACCEPTED, ImageStatus.VALID_NO_TEXT_CANDIDATE]:
                # A2.2: No-text images are auto-accepted, not pending review
                summary.successful_images += 1
                summary.detail_images_no_text += 1
                # A2.2: needs_review only counts images that truly need action (OCR failure, unreadable)
                # NO_TEXT_DETECTED images are accepted by automated gate
                if img.status == ImageStatus.OCR_RISK_DETECTED:
                    summary.needs_review += 1
            else:
                summary.failed_images += 1

        # 排除图
        summary.excluded_images = len(self.preview.excluded_images)

        # 收集问题
        if summary.failed_images > 0:
            summary.issues.append(f"{summary.failed_images} 张图片处理失败")

        if summary.needs_review > 0:
            # A1.1: Change wording to automated gate semantics (internal wording only)
            # A2.2: Only true blockers (OCR risk) trigger needs_review, not no-text images
            summary.issues.append(f"{summary.needs_review} 张图片检测到风险文字")

    def _determine_review_status(self):
        """A1.1: Determine automated quality gate status (replaces human review semantics)."""
        summary = self.preview.quality_summary

        # A1.1: New automated quality gate status
        # ready_for_automated_quality_gate: 至少有一张成功图片
        self.preview.ready_for_automated_quality_gate = summary.successful_images > 0

        # Determine image_quality_gate_status and blockers
        if not summary.main_image_generated:
            self.preview.image_quality_gate_status = "FAILED"
            self.preview.image_quality_gate_blockers.append("IMAGE_NO_VALID_MAIN_IMAGE")
        elif summary.needs_review > 0:
            # OCR detected no text - needs automated quality check
            self.preview.image_quality_gate_status = "PENDING"
            self.preview.image_quality_gate_blockers.append("IMAGE_AUTOMATED_QUALITY_GATE_PENDING")
        elif summary.failed_images > 0 and summary.successful_images == 0:
            self.preview.image_quality_gate_status = "FAILED"
            self.preview.image_quality_gate_blockers.append("IMAGE_ALL_EXCLUDED_NO_AVAILABLE")
        else:
            self.preview.image_quality_gate_status = "PASSED"
            self.preview.image_quality_gate_blockers = []

        # Legacy fields (deprecated, kept for backward compatibility)
        self.preview.ready_for_human_review = summary.successful_images > 0
        self.preview.ready_for_ozon_reimport = False

        # 添加风险标记
        if not summary.main_image_generated:
            self.add_risk_flag("NO_MAIN_IMAGE_GENERATED")

        # A2.2: needs_review now only counts OCR_RISK_DETECTED images
        # No-text images are auto-accepted, no risk flag needed
        if summary.needs_review > 0:
            # A2.2: Only OCR risk triggers this flag
            self.add_risk_flag("IMAGE_OCR_RISK_DETECTED")

        if summary.failed_images > 0:
            self.add_risk_flag("SOME_IMAGES_FAILED")


# ============================================================
# Utility Functions
# ============================================================

def build_preview_from_test_report(
    test_report_path: str,
    product_id: str = "unknown",
    output_path: Optional[str] = None,
) -> ListingImagePackageV1Preview:
    """从测试报告构建预览结构

    Args:
        test_report_path: 测试报告 JSON 路径
        product_id: 商品 ID
        output_path: 输出路径（可选）

    Returns:
        预览结构
    """
    with open(test_report_path, "r", encoding="utf-8") as f:
        report = json.load(f)

    builder = ListingImagePackagePreviewBuilder(product_id=product_id)
    builder.timestamp = report.get("timestamp", builder.timestamp)

    # 处理详情图结果
    detail_pipeline = report.get("detail_pipeline", {})
    for result in detail_pipeline.get("results", []):
        input_path = result.get("input", "")
        output_path_result = result.get("output")
        success = result.get("success", False)
        text_blocks = result.get("text_blocks", 0)
        cjk_blocks = result.get("cjk_blocks", 0)
        error = result.get("error")

        # 判断状态
        if error:
            # 检查是否是损坏图片
            if "cannot identify image file" in error.lower() or "corrupted" in error.lower():
                builder.add_excluded_image(
                    path=input_path,
                    status=ImageStatus.CORRUPTED_IMAGE,
                    reason="图片损坏或无法识别",
                    issues=[error],
                )
            else:
                builder.add_supporting_image(
                    path=input_path,
                    role=ImageRole.ORIGINAL_1688_IMAGE,
                    status=ImageStatus.REJECTED,
                    issues=[error],
                )
        elif success:
            if text_blocks == 0:
                # 未检测到文字
                builder.add_supporting_image(
                    path=output_path_result or input_path,
                    role=ImageRole.LOCALIZED_DETAIL_IMAGE,
                    status=ImageStatus.NO_TEXT_DETECTED_NEEDS_REVIEW,
                    text_blocks_detected=text_blocks,
                    cjk_blocks_detected=cjk_blocks,
                    ocr_review_needed=True,
                    issues=["OCR 未检测到文字，无法区分真的无文字和 OCR 漏检"],
                )
            else:
                # 成功处理
                builder.add_supporting_image(
                    path=output_path_result or input_path,
                    role=ImageRole.LOCALIZED_DETAIL_IMAGE,
                    status=ImageStatus.TEXT_LOCALIZED_SUCCESS,
                    text_blocks_detected=text_blocks,
                    cjk_blocks_detected=cjk_blocks,
                )
        else:
            builder.add_supporting_image(
                path=input_path,
                role=ImageRole.ORIGINAL_1688_IMAGE,
                status=ImageStatus.REJECTED,
                issues=["处理失败"],
            )

    # 处理主图结果
    main_pipeline = report.get("main_pipeline", {})
    if main_pipeline:
        success = main_pipeline.get("success", False)
        output = main_pipeline.get("output")
        provider = main_pipeline.get("provider")
        validation = main_pipeline.get("validation", {})
        error = main_pipeline.get("error")

        # 确定生成模式
        generation_mode = GenerationMode.TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY

        if success:
            builder.add_main_image(
                path=output or "",
                status=ImageStatus.GENERATED_AI_MAIN,
                generation_mode=generation_mode,
                generation_allowed=True,
                real_provider_execution_allowed=True,
                metadata={"provider": provider, "validation": validation},
            )
        else:
            builder.add_main_image(
                path="",
                status=ImageStatus.GENERATION_FAILED,
                generation_mode=generation_mode,
                generation_allowed=False,
                real_provider_execution_allowed=False,
                issues=[error or "主图生成失败"],
            )

    preview = builder.build()

    # 保存
    if output_path:
        preview.save(output_path)

    return preview