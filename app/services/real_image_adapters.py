# -*- coding: utf-8 -*-
"""Real Image Adapters - 真实图片处理适配器实现

此模块实现 Task 5 (主图翻译和 AI 主图) 的真实执行层。

已授权操作:
- image_file_read: 允许读取真实图片文件
- provider_execution: 允许调用 OCR/翻译/AI 生成服务
- real_adapter_execution: 允许真实适配器执行

组件映射:
- OCR: RapidOCR (已安装 rapidocr-onnxruntime)
- Translation: translate_sync.py 三层流水线
- Inpainting: IOPaint/lama-cleaner (需安装)
- Relayout: Pillow 文本渲染 (需实现)
- Main Image Gen: GPT Image 2 API (需配置)
- Background Removal: rembg (已安装)
"""
from __future__ import annotations

import os
import base64
import io
import logging
from pathlib import Path
from typing import Optional, Dict, List, Any, Tuple
from dataclasses import dataclass

import requests
from PIL import Image, ImageDraw, ImageFont

from app.services.provider_execution_gate import (
    get_execution_gate_config,
    BLOCKED_STATUS,
    PAID_EXTERNAL_PROVIDERS,
    LOCAL_PROVIDERS,
)


logger = logging.getLogger("real_image_adapters")


# ============================================================
# OCR Adapter - 使用 RapidOCR
# ============================================================

@dataclass
class TextBlock:
    """OCR 检测到的文本块"""
    text: str
    bbox: Tuple[int, int, int, int]  # (x1, y1, x2, y2)
    confidence: float
    language: str = "unknown"
    contains_cjk: bool = False


class OCRAdapter:
    """OCR 适配器 - 基于 RapidOCR"""

    def __init__(self, use_gpu: bool = False):
        self.use_gpu = use_gpu
        self._engine = None

    def _get_engine(self):
        """延迟加载 OCR 引擎"""
        if self._engine is None:
            try:
                from rapidocr_onnxruntime import RapidOCR
                self._engine = RapidOCR()
                logger.info("RapidOCR 引擎已加载")
            except ImportError as e:
                raise RuntimeError(
                    "RapidOCR 未安装。请运行: pip install rapidocr-onnxruntime"
                ) from e
        return self._engine

    def detect_text(self, image_path: str) -> List[TextBlock]:
        """
        检测图片中的文本

        Args:
            image_path: 图片路径

        Returns:
            检测到的文本块列表
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"图片不存在: {image_path}")

        engine = self._get_engine()
        result, _ = engine(image_path)

        if result is None or len(result) == 0:
            logger.info(f"未检测到文本: {image_path}")
            return []

        text_blocks = []
        for item in result:
            # RapidOCR 返回: (bbox, text, confidence)
            bbox_points = item[0]  # [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
            text = item[1]
            confidence = float(item[2])

            # 转换为 (x1, y1, x2, y2) 格式
            x_coords = [p[0] for p in bbox_points]
            y_coords = [p[1] for p in bbox_points]
            bbox = (int(min(x_coords)), int(min(y_coords)),
                    int(max(x_coords)), int(max(y_coords)))

            # 检测是否包含 CJK 字符
            contains_cjk = self._contains_cjk(text)

            text_blocks.append(TextBlock(
                text=text,
                bbox=bbox,
                confidence=confidence,
                language="zh" if contains_cjk else "unknown",
                contains_cjk=contains_cjk
            ))

        logger.info(f"检测到 {len(text_blocks)} 个文本块")
        return text_blocks

    def _contains_cjk(self, text: str) -> bool:
        """检测文本是否包含 CJK 字符"""
        for char in text:
            if '一' <= char <= '鿿':
                return True
        return False


# ============================================================
# Translation Adapter - 使用 translate_sync
# ============================================================

class TranslationAdapter:
    """翻译适配器 - 基于 translate_sync 三层流水线

    安全闸：
    - 百度翻译 API 属于付费外部服务商
    - 默认禁止真实调用，需要显式授权
    """

    def __init__(self, real_provider_execution_allowed: bool = False):
        """
        Args:
            real_provider_execution_allowed: 是否允许真实调用付费翻译 API
        """
        self.real_provider_execution_allowed = real_provider_execution_allowed
        self._translator = None

    def _get_translator(self):
        """延迟加载翻译器"""
        if self._translator is None:
            from app.services.translate_sync import translate_sku_to_ru
            self._translator = translate_sku_to_ru
        return self._translator

    def translate_text(self, text: str, source_lang: str = "zh", target_lang: str = "ru") -> str:
        """
        翻译文本

        Args:
            text: 源文本
            source_lang: 源语言 (默认中文)
            target_lang: 目标语言 (默认俄语)

        Returns:
            翻译后的文本，或阻断状态
        """
        if not text or len(text.strip()) < 2:
            return text

        # 安全闸检查
        gate = get_execution_gate_config()
        if not self.real_provider_execution_allowed and not gate.is_provider_allowed("baidu_translation"):
            logger.warning(f"[安全闸阻断] 百度翻译 API 未授权")
            raise RuntimeError(f"{BLOCKED_STATUS}: 百度翻译 API 未授权，请通过 real_provider_execution_allowed=True 显式授权")

        translator = self._get_translator()
        result = translator(text)
        logger.info(f"翻译: {text[:30]}... → {result[:30]}...")
        return result

    def translate_batch(self, texts: List[str]) -> List[str]:
        """
        批量翻译文本

        Args:
            texts: 文本列表

        Returns:
            翻译结果列表
        """
        return [self.translate_text(text) for text in texts]


# ============================================================
# Inpainting Adapter - 文字擦除
# ============================================================

class InpaintingAdapter:
    """Inpainting 适配器 - 文字擦除和填补

    优先使用 IOPaint/lama-cleaner，如果不可用则使用 OpenCV inpainting
    """

    def __init__(self, method: str = "auto"):
        """
        Args:
            method: "iopaint" | "opencv" | "auto"
        """
        self.method = method
        self._iopaint_available = None
        self._cv2_available = None

    def _check_iopaint(self) -> bool:
        """检查 IOPaint 是否可用"""
        if self._iopaint_available is None:
            try:
                import iopaint
                self._iopaint_available = True
                logger.info("IOPaint 可用")
            except ImportError:
                self._iopaint_available = False
                logger.warning("IOPaint 未安装，将使用 OpenCV inpainting")
        return self._iopaint_available

    def _check_cv2(self) -> bool:
        """检查 OpenCV 是否可用"""
        if self._cv2_available is None:
            try:
                import cv2
                self._cv2_available = True
            except ImportError:
                self._cv2_available = False
                logger.warning("OpenCV 未安装")
        return self._cv2_available

    def inpaint_text_regions(
        self,
        image_path: str,
        text_blocks: List[TextBlock],
        output_path: str
    ) -> str:
        """
        擦除图片中的文本区域并填补

        Args:
            image_path: 输入图片路径
            text_blocks: 要擦除的文本块列表
            output_path: 输出图片路径

        Returns:
            输出图片路径
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"图片不存在: {image_path}")

        if not text_blocks:
            # 无需处理，直接复制
            import shutil
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            shutil.copy(image_path, output_path)
            return output_path

        # 选择处理方法
        if self.method == "iopaint" or (self.method == "auto" and self._check_iopaint()):
            return self._inpaint_with_iopaint(image_path, text_blocks, output_path)
        elif self.method == "opencv" or (self.method == "auto" and self._check_cv2()):
            return self._inpaint_with_opencv(image_path, text_blocks, output_path)
        else:
            raise RuntimeError("无可用的 inpainting 方法 (IOPaint 或 OpenCV)")

    def _inpaint_with_opencv(
        self,
        image_path: str,
        text_blocks: List[TextBlock],
        output_path: str
    ) -> str:
        """使用 OpenCV inpainting"""
        try:
            import cv2
            import numpy as np
        except ImportError as e:
            raise RuntimeError(f"OpenCV 未安装，无法执行 inpainting: {e}")

        # 读取图片
        img = cv2.imread(image_path)
        if img is None:
            raise RuntimeError(f"无法读取图片: {image_path}")

        # 创建掩码
        mask = np.zeros(img.shape[:2], dtype=np.uint8)

        for block in text_blocks:
            x1, y1, x2, y2 = block.bbox
            # 扩展边界
            pad = 3
            x1 = max(0, x1 - pad)
            y1 = max(0, y1 - pad)
            x2 = min(img.shape[1], x2 + pad)
            y2 = min(img.shape[0], y2 + pad)
            cv2.rectangle(mask, (x1, y1), (x2, y2), 255, -1)

        # Inpainting
        result = cv2.inpaint(img, mask, inpaintRadius=5, flags=cv2.INPAINT_TELEA)

        # 保存
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        cv2.imwrite(output_path, result)

        logger.info(f"OpenCV inpainting 完成: {output_path}")
        return output_path

    def _inpaint_with_iopaint(
        self,
        image_path: str,
        text_blocks: List[TextBlock],
        output_path: str
    ) -> str:
        """使用 IOPaint inpainting (高级方法)"""
        # IOPaint 实现较复杂，需要配置模型
        # 暂时回退到 OpenCV
        logger.info("IOPaint 实现待完成，使用 OpenCV fallback")
        return self._inpaint_with_opencv(image_path, text_blocks, output_path)


# ============================================================
# Russian Text Relayout Adapter - 俄文文本重新排版
# ============================================================

class RussianRelayoutAdapter:
    """俄文文本重新排版适配器 - 基于 Pillow 文本渲染"""

    def __init__(self, font_path: Optional[str] = None, default_font_size: int = 24):
        """
        Args:
            font_path: 俄文字体路径 (TTF)
            default_font_size: 默认字体大小
        """
        self.font_path = font_path
        self.default_font_size = default_font_size
        self._font_cache = {}

    def _get_font(self, size: int) -> ImageFont.FreeTypeFont:
        """获取字体实例"""
        if size not in self._font_cache:
            if self.font_path and os.path.exists(self.font_path):
                self._font_cache[size] = ImageFont.truetype(self.font_path, size)
            else:
                # 使用默认字体
                self._font_cache[size] = ImageFont.load_default()
        return self._font_cache[size]

    def render_text(
        self,
        image_path: str,
        text_blocks: List[Tuple[Tuple[int, int, int, int], str]],  # (bbox, russian_text)
        output_path: str,
        font_size: Optional[int] = None,
        text_color: Tuple[int, int, int] = (0, 0, 0),
        background_color: Optional[Tuple[int, int, int, int]] = None  # RGBA
    ) -> str:
        """
        在图片上渲染俄文文本

        Args:
            image_path: 输入图片路径
            text_blocks: [(bbox, russian_text), ...]
            output_path: 输出图片路径
            font_size: 字体大小
            text_color: 文本颜色 RGB
            background_color: 背景色 RGBA (可选，用于覆盖原文本)

        Returns:
            输出图片路径
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"图片不存在: {image_path}")

        # 打开图片
        img = Image.open(image_path).convert("RGBA")
        draw = ImageDraw.Draw(img)

        font_size = font_size or self.default_font_size
        font = self._get_font(font_size)

        for bbox, russian_text in text_blocks:
            x1, y1, x2, y2 = bbox

            # 如果需要背景色，先绘制背景
            if background_color:
                draw.rectangle([x1, y1, x2, y2], fill=background_color)

            # 绘制文本
            draw.text(
                (x1 + 5, y1 + 5),
                russian_text,
                fill=text_color + (255,),  # RGBA
                font=font
            )

        # 转换回 RGB 并保存
        img_rgb = Image.alpha_composite(
            Image.new("RGBA", img.size, (255, 255, 255, 255)),
            img
        ).convert("RGB")

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        img_rgb.save(output_path, quality=95)

        logger.info(f"俄文文本渲染完成: {output_path}")
        return output_path


# ============================================================
# Background Removal Adapter - 使用 rembg
# ============================================================

class BackgroundRemovalAdapter:
    """背景移除适配器 - 基于 rembg"""

    def __init__(self, model: str = "u2net"):
        """
        Args:
            model: rembg 模型名称
        """
        self.model = model

    def remove_background(
        self,
        input_path: str,
        output_path: str,
        add_white_background: bool = True
    ) -> str:
        """
        移除图片背景

        Args:
            input_path: 输入图片路径
            output_path: 输出图片路径
            add_white_background: 是否添加白色背景

        Returns:
            输出图片路径
        """
        if not os.path.exists(input_path):
            raise FileNotFoundError(f"图片不存在: {input_path}")

        try:
            from rembg import remove
        except ImportError:
            raise RuntimeError("rembg 未安装。请运行: pip install rembg")

        # 读取输入图片
        with open(input_path, "rb") as f:
            input_data = f.read()

        # 移除背景
        output_data = remove(input_data, model=self.model)

        # 转换为 PIL Image
        img = Image.open(io.BytesIO(output_data)).convert("RGBA")

        # 如果需要白色背景
        if add_white_background:
            background = Image.new("RGBA", img.size, (255, 255, 255, 255))
            img = Image.alpha_composite(background, img)

        # 保存
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        img.convert("RGB").save(output_path, quality=95)

        logger.info(f"背景移除完成: {output_path}")
        return output_path


# ============================================================
# GPT Image 2 Main Image Generator Adapter
# ============================================================

class GPTImage2Adapter:
    """GPT Image 2 主图生成适配器

    使用 OpenAI 兼容的 Images API 格式:
    - 端点: POST /v1/images/generations
    - 模型: gpt-image-2 或兼容模型
    - 尺寸: 1024x1024, 1024x1792, 1792x1024

    安全闸：
    - GPT Image 2 API 属于付费外部服务商
    - 默认禁止真实调用，需要显式授权
    - reference_image_path 当前只用于增强 prompt，未真正传图给 API
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-image-2",
        base_url: str = "https://api.openai.com",
        real_provider_execution_allowed: bool = False,
    ):
        """
        Args:
            api_key: API 密钥 (不自动读取环境变量，需显式传入)
            model: 模型名称 (默认 gpt-image-2)
            base_url: API 基础 URL (可配置中转站)
            real_provider_execution_allowed: 是否允许真实调用付费 API
        """
        # 不自动读取环境变量，避免意外扣费
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.real_provider_execution_allowed = real_provider_execution_allowed

        # 记录参考图处理模式
        self.reference_image_mode = "PROMPT_ENHANCEMENT_ONLY"  # 当前只增强 prompt

        if not self.api_key:
            logger.info("GPT Image 2 API Key 未配置（安全模式）")

    def generate_main_image(
        self,
        prompt: str,
        reference_image_path: Optional[str] = None,
        output_path: Optional[str] = None,
        size: str = "1024x1792",  # 3:4 比例
        quality: str = "standard",
        max_retries: int = 3
    ) -> Dict[str, Any]:
        """
        生成主图

        Args:
            prompt: 生成提示词
            reference_image_path: 参考图路径 (当前只用于增强 prompt，未真正传图)
            output_path: 输出路径
            size: 图片尺寸 ("1024x1024", "1024x1792", "1792x1024")
            quality: 图片质量 ("standard" | "hd")
            max_retries: 最大重试次数

        Returns:
            生成结果字典，包含 success, output_path, generation_mode 等字段
        """
        # 安全闸检查
        gate = get_execution_gate_config()
        if not self.real_provider_execution_allowed and not gate.is_provider_allowed("gpt_image2"):
            logger.warning(f"[安全闸阻断] GPT Image 2 API 未授权")
            return {
                "success": False,
                "status": BLOCKED_STATUS,
                "provider": "gpt_image2",
                "operation": "generate_main_image",
                "message": "GPT Image 2 API 未授权",
                "hint": "请通过 real_provider_execution_allowed=True 显式授权",
            }

        if not self.api_key:
            return {
                "success": False,
                "status": "API_KEY_NOT_CONFIGURED",
                "message": "API Key 未配置",
            }

        if output_path:
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # 确定生成模式
        generation_mode = "TEXT_TO_IMAGE_NO_REFERENCE"
        enhanced_prompt = prompt

        if reference_image_path and os.path.exists(reference_image_path):
            logger.info(f"参考图: {os.path.basename(reference_image_path)}")
            # 当前只增强 prompt，未真正传图给 API
            enhanced_prompt = f"{prompt}\n\n保持产品主体特征，高质量电商商品图风格"
            generation_mode = "TEXT_TO_IMAGE_WITH_REFERENCE_PROMPT_ONLY"
            # 注意：这不是真正的 image-to-image，只是 prompt 增强

        # 调用 API
        for attempt in range(1, max_retries + 1):
            try:
                result = self._call_api(enhanced_prompt, size, quality)

                if result:
                    if output_path:
                        output_file = self._save_result(result, output_path)
                        return {
                            "success": True,
                            "output_path": output_file,
                            "generation_mode": generation_mode,
                            "reference_image_mode": self.reference_image_mode,
                            "provider": self.model,
                        }
                    elif result.get("url"):
                        return {
                            "success": True,
                            "url": result["url"],
                            "generation_mode": generation_mode,
                        }

            except Exception as e:
                logger.warning(f"第 {attempt} 次尝试失败: {e}")

                if attempt < max_retries:
                    import time
                    time.sleep(10 * attempt)
                else:
                    return {
                        "success": False,
                        "error": str(e),
                        "generation_mode": generation_mode,
                    }

    def _call_api(self, prompt: str, size: str, quality: str) -> Dict:
        """调用 GPT Image API"""
        url = f"{self.base_url}/v1/images/generations"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        payload = {
            "model": self.model,
            "prompt": prompt,
            "n": 1,
            "size": size,
            "quality": quality,
            "response_format": "url",
        }

        logger.info(f"调用 GPT Image API ({self.model}, size={size})...")

        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        resp.raise_for_status()

        data = resp.json()

        if "error" in data:
            raise RuntimeError(f"API 错误: {data['error']}")

        if "data" not in data or not data["data"]:
            raise ValueError("API 响应中没有图片数据")

        image_data = data["data"][0]

        if "url" in image_data:
            return {"type": "url", "url": image_data["url"]}
        elif "b64_json" in image_data:
            return {"type": "b64_json", "data": image_data["b64_json"]}
        else:
            raise ValueError("API 响应格式未知，无 url 或 b64_json")

    def _save_result(self, result: Dict, output_path: str) -> str:
        """保存结果到文件"""
        if result["type"] == "url":
            # 从 URL 下载
            logger.info("下载图片...")
            resp = requests.get(result["url"], timeout=60)
            resp.raise_for_status()

            content = resp.content
            size_kb = len(content) / 1024

            if size_kb < 10:
                raise RuntimeError(f"下载图片异常偏小 ({size_kb:.1f} KB)")

            with open(output_path, "wb") as f:
                f.write(content)

            logger.info(f"图片大小: {size_kb:.1f} KB → {output_path}")

        elif result["type"] == "b64_json":
            # 从 base64 解码
            image_bytes = base64.b64decode(result["data"])
            with open(output_path, "wb") as f:
                f.write(image_bytes)

            logger.info(f"图片大小: {len(image_bytes) / 1024:.1f} KB → {output_path}")

        else:
            raise ValueError(f"未知的结果类型: {result['type']}")

        return output_path


# ============================================================
# Adapter Factory
# ============================================================

class ImageAdapterFactory:
    """图片适配器工厂"""

    @staticmethod
    def create_ocr_adapter(use_gpu: bool = False) -> OCRAdapter:
        """创建 OCR 适配器"""
        return OCRAdapter(use_gpu=use_gpu)

    @staticmethod
    def create_translation_adapter(real_provider_execution_allowed: bool = False) -> TranslationAdapter:
        """创建翻译适配器

        Args:
            real_provider_execution_allowed: 是否允许真实调用付费翻译 API
        """
        return TranslationAdapter(real_provider_execution_allowed=real_provider_execution_allowed)

    @staticmethod
    def create_inpainting_adapter(method: str = "auto") -> InpaintingAdapter:
        """创建 Inpainting 适配器"""
        return InpaintingAdapter(method=method)

    @staticmethod
    def create_relayout_adapter(
        font_path: Optional[str] = None,
        default_font_size: int = 24
    ) -> RussianRelayoutAdapter:
        """创建俄文重新排版适配器"""
        return RussianRelayoutAdapter(font_path=font_path, default_font_size=default_font_size)

    @staticmethod
    def create_background_removal_adapter(model: str = "u2net") -> BackgroundRemovalAdapter:
        """创建背景移除适配器"""
        return BackgroundRemovalAdapter(model=model)

    @staticmethod
    def create_gpt_image2_adapter(
        api_key: Optional[str] = None,
        model: str = "gpt-image-2",
        base_url: str = "https://api.openai.com",
        real_provider_execution_allowed: bool = False,
    ) -> GPTImage2Adapter:
        """创建 GPT Image 2 适配器

        Args:
            api_key: API Key（需显式传入，不自动读取环境变量）
            model: 模型名称
            base_url: API 基础 URL
            real_provider_execution_allowed: 是否允许真实调用付费 API
        """
        return GPTImage2Adapter(
            api_key=api_key,
            model=model,
            base_url=base_url,
            real_provider_execution_allowed=real_provider_execution_allowed,
        )


# ============================================================
# Utility Functions
# ============================================================

def check_adapters_availability() -> Dict[str, bool]:
    """检查所有适配器的可用性"""
    availability = {}

    # OCR
    try:
        from rapidocr_onnxruntime import RapidOCR
        availability["ocr"] = True
    except ImportError:
        availability["ocr"] = False

    # Translation
    try:
        from app.services.translate_sync import translate_sku_to_ru
        availability["translation"] = True
    except ImportError:
        availability["translation"] = False

    # Inpainting - OpenCV
    try:
        import cv2
        availability["inpainting_opencv"] = True
    except ImportError:
        availability["inpainting_opencv"] = False

    # Inpainting - IOPaint
    try:
        import iopaint
        availability["inpainting_iopaint"] = True
    except ImportError:
        availability["inpainting_iopaint"] = False

    # Background Removal
    try:
        import rembg
        availability["background_removal"] = True
    except ImportError:
        availability["background_removal"] = False

    # GPT Image 2
    gpt_key = os.environ.get("GPT_IMAGE_API_KEY") or os.environ.get("OPENAI_API_KEY")
    availability["gpt_image2"] = bool(gpt_key)

    return availability


def get_adapter_status_report() -> Dict[str, Any]:
    """获取适配器状态报告"""
    availability = check_adapters_availability()

    ready_count = sum(1 for v in availability.values() if v)
    total_count = len(availability)

    # 获取安全闸状态
    gate = get_execution_gate_config()

    return {
        "version": "real_image_adapters_v1",
        "status": "READY" if ready_count == total_count else "PARTIAL",
        "ready_adapter_count": ready_count,
        "total_adapter_count": total_count,
        "availability": availability,
        "missing_dependencies": [
            name for name, available in availability.items() if not available
        ],
        # 安全闸状态
        "execution_allowed": gate.local_provider_execution_allowed,
        "real_execution_allowed": gate.real_provider_execution_allowed,
        "default_status": "SAFE_BLOCK_ALL_PAID_EXTERNAL",
        "hint": "默认安全模式：禁止所有付费外部 API 调用，本地能力可用",
    }
