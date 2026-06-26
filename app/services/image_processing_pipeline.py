# -*- coding: utf-8 -*-
"""Image Processing Pipeline - 图片处理管线编排

此模块编排 Task 5 (主图翻译和 AI 主图) 的完整处理流程。

Pipeline 流程:
1. 图片分类 → 识别主图/详情图
2. OCR 检测 → 提取中文文本
3. 翻译 → 中文转俄语
4. Inpainting → 擦除原文
5. Relayout → 渲染俄文
6. 质量检查 → 验证结果

主图生成流程:
1. 背景移除 → 提取商品主体
2. GPT Image 2 → 生成电商主图
3. 质量检查 → 验证尺寸/比例
"""
from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Optional, Dict, List, Any, Tuple
from dataclasses import dataclass, field

from app.services.real_image_adapters import (
    OCRAdapter,
    TranslationAdapter,
    InpaintingAdapter,
    RussianRelayoutAdapter,
    BackgroundRemovalAdapter,
    GPTImage2Adapter,
    TextBlock,
    ImageAdapterFactory,
    get_adapter_status_report,
)
from app.services.provider_execution_gate import BLOCKED_STATUS

logger = logging.getLogger("image_processing_pipeline")


# ============================================================
# Pipeline Data Structures
# ============================================================

@dataclass
class ImageProcessingResult:
    """图片处理结果"""
    success: bool
    input_path: str
    output_path: Optional[str] = None
    error: Optional[str] = None
    steps_completed: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MainImageGenerationResult:
    """主图生成结果"""
    success: bool
    output_path: Optional[str] = None
    error: Optional[str] = None
    provider: Optional[str] = None
    prompt_used: Optional[str] = None
    status: Optional[str] = None  # BLOCKED_STATUS or other status codes
    image_generated: bool = False  # 是否真实生成了图片文件
    metadata: Dict[str, Any] = field(default_factory=dict)


# ============================================================
# Detail Image Localization Pipeline
# ============================================================

class DetailImageLocalizationPipeline:
    """详情图本土化管线

    处理流程:
    1. OCR 检测中文文本
    2. 翻译为俄语
    3. Inpainting 擦除原文
    4. Relayout 渲染俄文
    5. 质量检查
    """

    def __init__(
        self,
        ocr_adapter: Optional[OCRAdapter] = None,
        translation_adapter: Optional[TranslationAdapter] = None,
        inpainting_adapter: Optional[InpaintingAdapter] = None,
        relayout_adapter: Optional[RussianRelayoutAdapter] = None,
    ):
        self.ocr = ocr_adapter or ImageAdapterFactory.create_ocr_adapter()
        self.translation = translation_adapter or ImageAdapterFactory.create_translation_adapter()
        self.inpainting = inpainting_adapter or ImageAdapterFactory.create_inpainting_adapter()
        self.relayout = relayout_adapter or ImageAdapterFactory.create_relayout_adapter()

    def process(
        self,
        input_path: str,
        output_path: str,
        translate: bool = True,
        inpaint: bool = True,
        relayout: bool = True,
    ) -> ImageProcessingResult:
        """
        处理单张详情图

        Args:
            input_path: 输入图片路径
            output_path: 输出图片路径
            translate: 是否翻译
            inpaint: 是否擦除原文
            relayout: 是否渲染俄文

        Returns:
            处理结果
        """
        result = ImageProcessingResult(
            success=False,
            input_path=input_path,
        )

        try:
            # 确保输出目录存在
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            # Step 1: OCR 检测
            logger.info(f"Step 1: OCR 检测 - {input_path}")
            text_blocks = self.ocr.detect_text(input_path)
            result.steps_completed.append("ocr")
            result.metadata["text_blocks_count"] = len(text_blocks)

            if not text_blocks:
                # 无文本，直接复制
                import shutil
                shutil.copy(input_path, output_path)
                result.success = True
                result.output_path = output_path
                result.steps_completed.append("copy_no_text")
                return result

            # 筛选包含 CJK 的文本块
            cjk_blocks = [b for b in text_blocks if b.contains_cjk]
            result.metadata["cjk_blocks_count"] = len(cjk_blocks)

            if not cjk_blocks:
                # 无中文，直接复制
                import shutil
                shutil.copy(input_path, output_path)
                result.success = True
                result.output_path = output_path
                result.steps_completed.append("copy_no_cjk")
                return result

            # Step 2: 翻译
            translated_blocks = []
            if translate:
                logger.info(f"Step 2: 翻译 {len(cjk_blocks)} 个文本块")
                for block in cjk_blocks:
                    russian_text = self.translation.translate_text(block.text)
                    translated_blocks.append((block.bbox, russian_text))
                result.steps_completed.append("translation")
                result.metadata["translated_blocks_count"] = len(translated_blocks)
            else:
                # 跳过翻译
                translated_blocks = [(b.bbox, b.text) for b in cjk_blocks]
                result.steps_completed.append("skip_translation")

            # Step 3: Inpainting
            temp_path = output_path + ".inpainted.png"
            if inpaint:
                logger.info(f"Step 3: Inpainting 擦除原文")
                self.inpainting.inpaint_text_regions(input_path, cjk_blocks, temp_path)
                result.steps_completed.append("inpainting")
            else:
                temp_path = input_path
                result.steps_completed.append("skip_inpainting")

            # Step 4: Relayout
            if relayout and translated_blocks:
                logger.info(f"Step 4: Relayout 渲染俄文")
                self.relayout.render_text(temp_path, translated_blocks, output_path)
                result.steps_completed.append("relayout")

                # 清理临时文件
                if inpaint and os.path.exists(temp_path):
                    os.remove(temp_path)
            else:
                # 直接输出
                import shutil
                shutil.move(temp_path, output_path)
                result.steps_completed.append("skip_relayout")

            result.success = True
            result.output_path = output_path

        except Exception as e:
            result.error = str(e)
            logger.error(f"处理失败: {e}")

        return result


# ============================================================
# Main Image Generation Pipeline
# ============================================================

class MainImageGenerationPipeline:
    """主图生成管线

    处理流程:
    1. 背景移除 (可选)
    2. GPT Image 2 生成
    3. 质量检查
    """

    def __init__(
        self,
        gpt_adapter: Optional[GPTImage2Adapter] = None,
        bg_removal_adapter: Optional[BackgroundRemovalAdapter] = None,
    ):
        self.gpt = gpt_adapter or ImageAdapterFactory.create_gpt_image2_adapter()
        self.bg_removal = bg_removal_adapter or ImageAdapterFactory.create_background_removal_adapter()

    def generate(
        self,
        prompt: str,
        reference_image_path: Optional[str] = None,
        output_path: Optional[str] = None,
        remove_background: bool = False,
        size: str = "1024x1792",
        quality: str = "standard",
    ) -> MainImageGenerationResult:
        """
        生成主图

        Args:
            prompt: 生成提示词
            reference_image_path: 参考图路径
            output_path: 输出路径
            remove_background: 是否移除参考图背景
            size: 图片尺寸
            quality: 图片质量

        Returns:
            生成结果
        """
        result = MainImageGenerationResult(
            success=False,
            provider="gpt-image-2",
            prompt_used=prompt,
        )

        try:
            # 可选：背景移除
            ref_path = reference_image_path
            if remove_background and reference_image_path and os.path.exists(reference_image_path):
                logger.info("Step 1: 背景移除")
                temp_bg_path = reference_image_path + ".nobg.png"
                self.bg_removal.remove_background(
                    reference_image_path,
                    temp_bg_path,
                    add_white_background=True
                )
                ref_path = temp_bg_path
                result.metadata["background_removed"] = True

            # GPT Image 2 生成
            logger.info(f"Step 2: GPT Image 2 生成 - size={size}")
            generated_path = self.gpt.generate_main_image(
                prompt=prompt,
                reference_image_path=ref_path,
                output_path=output_path,
                size=size,
                quality=quality,
            )

            # 检查返回结果类型
            # - dict: 阻断状态或错误信息
            # - str: 实际生成的图片路径
            if isinstance(generated_path, dict):
                # 安全闸阻断或错误
                result.success = False
                result.status = generated_path.get("status", "UNKNOWN_ERROR")
                result.error = generated_path.get("message", "生成失败")
                result.metadata["provider_response"] = generated_path
                result.image_generated = False
                logger.warning(f"生成被阻断: {result.status} - {result.error}")
            elif isinstance(generated_path, str):
                # 成功生成
                result.success = True
                result.output_path = generated_path
                result.status = "SUCCESS"
                result.image_generated = True

                # 质量检查
                if output_path and os.path.exists(output_path):
                    validation = self._validate_image(output_path)
                    result.metadata["validation"] = validation
            else:
                # 异常返回类型
                result.success = False
                result.status = "UNEXPECTED_RESPONSE_TYPE"
                result.error = f"Adapter 返回了非预期的类型: {type(generated_path)}"
                result.image_generated = False

            # 清理临时文件
            if remove_background and ref_path != reference_image_path:
                if os.path.exists(ref_path):
                    os.remove(ref_path)

        except Exception as e:
            result.error = str(e)
            logger.error(f"生成失败: {e}")

        return result

    def _validate_image(self, image_path: str) -> Dict[str, Any]:
        """验证生成的图片"""
        from PIL import Image

        validation = {"valid": True, "issues": []}

        try:
            img = Image.open(image_path)
            w, h = img.size

            # 检查尺寸
            if w < 1000 or h < 1000:
                validation["issues"].append(f"分辨率不足: {w}x{h}")
                validation["valid"] = False

            # 检查文件大小
            size_kb = os.path.getsize(image_path) / 1024
            if size_kb < 50:
                validation["issues"].append(f"文件过小: {size_kb:.0f}KB")
                validation["valid"] = False

            validation["size"] = (w, h)
            validation["file_size_kb"] = round(size_kb, 1)

        except Exception as e:
            validation["valid"] = False
            validation["issues"].append(f"无法打开图片: {e}")

        return validation


# ============================================================
# Unified Image Processing Orchestrator
# ============================================================

class ImageProcessingOrchestrator:
    """统一图片处理编排器"""

    def __init__(self):
        self.detail_pipeline = DetailImageLocalizationPipeline()
        self.main_pipeline = MainImageGenerationPipeline()
        self.status = get_adapter_status_report()

    def process_detail_images(
        self,
        image_paths: List[str],
        output_dir: str,
    ) -> List[ImageProcessingResult]:
        """
        批量处理详情图

        Args:
            image_paths: 输入图片路径列表
            output_dir: 输出目录

        Returns:
            处理结果列表
        """
        results = []
        os.makedirs(output_dir, exist_ok=True)

        for i, input_path in enumerate(image_paths, 1):
            filename = os.path.basename(input_path)
            output_path = os.path.join(output_dir, f"localized_{i}_{filename}")

            result = self.detail_pipeline.process(input_path, output_path)
            results.append(result)

            if result.success:
                logger.info(f"✓ 详情图 {i}/{len(image_paths)} 处理完成")
            else:
                logger.error(f"✗ 详情图 {i}/{len(image_paths)} 处理失败: {result.error}")

        return results

    def generate_main_image(
        self,
        prompt: str,
        reference_image_path: Optional[str] = None,
        output_path: Optional[str] = None,
        **kwargs,
    ) -> MainImageGenerationResult:
        """
        生成主图

        Args:
            prompt: 生成提示词
            reference_image_path: 参考图路径
            output_path: 输出路径
            **kwargs: 其他参数

        Returns:
            生成结果
        """
        return self.main_pipeline.generate(
            prompt=prompt,
            reference_image_path=reference_image_path,
            output_path=output_path,
            **kwargs,
        )

    def get_pipeline_status(self) -> Dict[str, Any]:
        """获取管线状态"""
        return self.status


# ============================================================
# Convenience Functions
# ============================================================

def localize_detail_image(
    input_path: str,
    output_path: str,
) -> ImageProcessingResult:
    """
    便捷函数：本土化单张详情图

    Args:
        input_path: 输入路径
        output_path: 输出路径

    Returns:
        处理结果
    """
    pipeline = DetailImageLocalizationPipeline()
    return pipeline.process(input_path, output_path)


def generate_main_image(
    prompt: str,
    output_path: Optional[str] = None,
    reference_image_path: Optional[str] = None,
) -> MainImageGenerationResult:
    """
    便捷函数：生成主图

    Args:
        prompt: 生成提示词
        output_path: 输出路径
        reference_image_path: 参考图路径

    Returns:
        生成结果
    """
    pipeline = MainImageGenerationPipeline()
    return pipeline.generate(
        prompt=prompt,
        output_path=output_path,
        reference_image_path=reference_image_path,
    )
