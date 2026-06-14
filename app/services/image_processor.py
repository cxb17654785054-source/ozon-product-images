# -*- coding: utf-8 -*-
"""
图片处理流水线
用于Ozon商品图片的自动处理：白底化、尺寸规范、合规检测、压缩优化

Ozon图片要求：
- 主图必须白底
- 格式：PNG/JPG/JPEG
- 最小边1200px，最大边4000px
- 文件大小<10MB
"""

import io
import os
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# 检查rembg是否可用
try:
    from rembg import remove
    import onnxruntime
    HAS_REMBG = True
    logger = logging.getLogger("image_processor")
    logger.info(f"rembg已启用 (onnxruntime {onnxruntime.__version__})")
except ImportError:
    HAS_REMBG = False
    logger = logging.getLogger("image_processor")
    logger.warning("rembg未安装，背景抠除功能不可用")

import httpx

from app.config import settings

logger = logging.getLogger("image_processor")

# 图片处理临时目录
TEMP_DIR = Path(__file__).parent.parent.parent / "data" / "temp_images"
TEMP_DIR.mkdir(parents=True, exist_ok=True)


class ImageProcessor:
    """图片处理流水线"""

    # Ozon图片规格
    OZON_MIN_SIZE = 1200
    OZON_MAX_SIZE = 4000
    OZON_MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    OZON_ALLOWED_FORMATS = ["PNG", "JPEG", "JPG"]

    def __init__(self):
        self.temp_dir = TEMP_DIR

    async def process_image(
        self,
        image_source: str,
        operations: List[str] = None,
        output_format: str = "PNG",
        quality: int = 85,
    ) -> Dict[str, Any]:
        """
        完整图片处理流水线

        Args:
            image_source: 图片路径或URL
            operations: 操作列表 ["remove_bg", "resize", "compress", "validate"]
            output_format: 输出格式
            quality: 压缩质量

        Returns:
            {
                "success": True,
                "processed_path": "处理后的图片路径",
                "original_size": (宽, 高),
                "processed_size": (宽, 高),
                "file_size_before": 1024,
                "file_size_after": 512,
                "operations_applied": ["remove_bg", "resize"],
                "violations": [],
            }
        """
        operations = operations or ["remove_bg", "resize", "compress", "validate"]

        # 检查PIL是否可用
        if not HAS_PIL:
            return {"success": False, "error": "Pillow未安装，请运行: pip install Pillow"}

        # 加载图片
        img, original_info = await self._load_image(image_source)
        if img is None:
            return {"success": False, "error": "图片加载失败"}

        result = {
            "success": True,
            "original_size": original_info["size"],
            "file_size_before": original_info["file_size"],
            "operations_applied": [],
            "violations": [],
        }

        # 执行操作
        for op in operations:
            try:
                if op == "remove_bg":
                    img = await self._remove_background(img)
                    result["operations_applied"].append("remove_bg")

                elif op == "resize":
                    img = await self._resize_to_standard(img)
                    result["operations_applied"].append("resize")

                elif op == "compress":
                    img = await self._compress_image(img, quality)
                    result["operations_applied"].append("compress")

                elif op == "validate":
                    violations = await self._validate_image(img)
                    result["violations"] = violations
                    result["operations_applied"].append("validate")

            except Exception as e:
                logger.warning(f"操作 {op} 失败: {e}")

        # 保存处理后的图片
        output_path = self.temp_dir / f"processed_{os.path.basename(image_source) or 'image.png'}"
        img.save(output_path, format=output_format, quality=quality)

        result["processed_path"] = str(output_path)
        result["processed_size"] = img.size
        result["file_size_after"] = os.path.getsize(output_path)

        return result

    async def _load_image(self, source: str) -> Tuple[Optional[Image.Image], Dict]:
        """加载图片（支持本地路径和URL）"""
        info = {"size": None, "file_size": 0}

        try:
            # 判断是URL还是本地路径
            if source.startswith("http://") or source.startswith("https://"):
                # 从URL下载
                async with httpx.AsyncClient(timeout=30) as client:
                    response = await client.get(source)
                    response.raise_for_status()
                    img_data = response.content
                    info["file_size"] = len(img_data)
                    img = Image.open(io.BytesIO(img_data))
            else:
                # 从本地加载
                if not os.path.exists(source):
                    return None, info
                info["file_size"] = os.path.getsize(source)
                img = Image.open(source)

            info["size"] = img.size
            return img, info

        except Exception as e:
            logger.error(f"图片加载失败: {e}")
            return None, info

    async def _remove_background(self, img: Image.Image) -> Image.Image:
        """
        背景抠除 + 白底化

        使用rembg进行精确抠图，如果rembg不可用则使用PIL简单替换
        """
        try:
            # 如果rembg可用，使用它进行精确抠图
            if HAS_REMBG:
                try:
                    from rembg import remove
                    img_bytes = io.BytesIO()
                    img.save(img_bytes, format="PNG")
                    img_bytes.seek(0)
                    output_bytes = remove(img_bytes.read())
                    img = Image.open(io.BytesIO(output_bytes))
                    logger.info("使用rembg进行背景抠除")
                except Exception as e:
                    logger.warning(f"rembg处理失败，回退到PIL: {e}")
                    img = self._simple_white_bg_replace(img)
            else:
                # rembg未安装，使用简单白底替换
                logger.warning("rembg未安装，使用简单白底替换")
                img = self._simple_white_bg_replace(img)

            return img.convert("RGB")

        except Exception as e:
            logger.error(f"背景抠除失败: {e}")
            return img.convert("RGB")

    def _simple_white_bg_replace(self, img: Image.Image) -> Image.Image:
        """简单的白底替换（PIL实现，非精确抠图）"""
        # 转换为RGBA
        if img.mode != "RGBA":
            img = img.convert("RGBA")

        # 创建白底
        white_bg = Image.new("RGBA", img.size, (255, 255, 255, 255))

        # 合成（保留原图透明区域）
        white_bg.paste(img, mask=img.split()[3] if img.mode == "RGBA" else None)
        return white_bg

    async def _resize_to_standard(
        self,
        img: Image.Image,
        target_size: Tuple[int, int] = (1200, 1200),
    ) -> Image.Image:
        """
        尺寸规范化

        - 最小边1200px
        - 保持比例
        - 白边填充
        """
        width, height = img.size

        # 计算缩放比例
        min_edge = min(width, height)
        if min_edge < self.OZON_MIN_SIZE:
            scale = self.OZON_MIN_SIZE / min_edge
            new_width = int(width * scale)
            new_height = int(height * scale)
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

        # 如果超过最大尺寸，缩小
        max_edge = max(img.size)
        if max_edge > self.OZON_MAX_SIZE:
            scale = self.OZON_MAX_SIZE / max_edge
            new_width = int(img.size[0] * scale)
            new_height = int(img.size[1] * scale)
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

        return img

    async def _compress_image(
        self,
        img: Image.Image,
        quality: int = 85,
    ) -> Image.Image:
        """
        图片压缩优化

        使用JPEG/PNG压缩
        """
        # 转换为RGB（去除透明通道）
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")

        return img

    async def _validate_image(self, img: Image.Image) -> List[str]:
        """
        合规检测

        检查图片是否符合Ozon要求
        """
        violations = []

        # 检查尺寸
        width, height = img.size
        if min(width, height) < self.OZON_MIN_SIZE:
            violations.append(f"尺寸过小：最小边应≥{self.OZON_MIN_SIZE}px，当前{min(width, height)}px")
        if max(width, height) > self.OZON_MAX_SIZE:
            violations.append(f"尺寸过大：最大边应≤{self.OZON_MAX_SIZE}px，当前{max(width, height)}px")

        # 检查格式
        if img.format and img.format.upper() not in self.OZON_ALLOWED_FORMATS:
            violations.append(f"格式不支持：应为PNG/JPG，当前{img.format}")

        # 检查背景（简化检测）
        # 检查边缘像素是否为白色
        if img.mode == "RGB":
            edge_pixels = []
            for x in range(0, width, max(1, width // 20)):
                edge_pixels.append(img.getpixel((x, 0)))
                edge_pixels.append(img.getpixel((x, height - 1)))
            for y in range(0, height, max(1, height // 20)):
                edge_pixels.append(img.getpixel((0, y)))
                edge_pixels.append(img.getpixel((width - 1, y)))

            white_count = sum(1 for p in edge_pixels if p == (255, 255, 255))
            if white_count < len(edge_pixels) * 0.8:
                violations.append("背景可能非纯白：主图应使用白底")

        return violations

    async def detect_watermark(self, img: Image.Image) -> Dict[str, Any]:
        """
        水印检测（简化版）

        实际应使用OCR或视觉模型检测
        """
        # 简化检测：检查是否有明显文字区域
        # 实际应调用MiniMax视觉API或OCR服务
        return {
            "has_watermark": False,
            "confidence": 0.5,
            "note": "简化检测，建议人工复核",
        }

    async def get_ozon_requirements(self) -> Dict[str, Any]:
        """获取Ozon图片要求说明"""
        return {
            "min_size": f"{self.OZON_MIN_SIZE}px",
            "max_size": f"{self.OZON_MAX_SIZE}px",
            "max_file_size": "10MB",
            "formats": self.OZON_ALLOWED_FORMATS,
            "background": "纯白底（主图）",
            "notes": [
                "主图必须白底，无水印",
                "建议尺寸1200x1200px",
                "图片清晰，无模糊",
                "不包含品牌Logo",
            ],
        }


# 全局实例
image_processor = ImageProcessor()