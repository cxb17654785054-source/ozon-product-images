# -*- coding: utf-8 -*-
"""Image Optimization Pipeline - 图片优化完整管线

整合所有图片处理步骤：
1. 下载阿里图片（绕过防盗链）
2. 详情图翻译（OCR→翻译→擦除→渲染）
3. AI主图生成（云端模型：GPT Image 2 / DALL-E 3）
4. 上传到Ozon（使用现有update_product_images方法）

完整流程支持：
- Dry-run模式（默认，不调用外部API）
- Real-execution模式（需显式授权）

Usage:
    pipeline = ImageOptimizationPipeline()
    
    result = await pipeline.process_product_images(
        product_id=123,
        alicdn_image_urls=["https://cbu01.alicdn.com/img/..."],
        enable_translation=True,
        enable_ai_generation=True,
        real_execution=False  # dry-run
    )
"""
from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field

from app.services.image_download_service import ImageDownloadService
from app.services.github_image_host_service import GitHubImageHostService

logger = logging.getLogger("services.image_optimization_pipeline")


@dataclass
class OptimizationResult:
    """优化结果"""
    success: bool = False
    product_id: int = 0
    steps_completed: List[str] = field(default_factory=list)
    steps_failed: List[str] = field(default_factory=list)
    
    # 图片URL/路径
    original_urls: List[str] = field(default_factory=list)
    downloaded_images: List[str] = field(default_factory=list)
    translated_images: List[str] = field(default_factory=list)
    ai_generated_main_image: Optional[str] = None
    ozon_image_urls: List[str] = field(default_factory=list)
    
    # 错误信息
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class ImageOptimizationPipeline:
    """图片优化完整管线"""
    
    def __init__(
        self,
        download_service: Optional[ImageDownloadService] = None,
        ozon_client: Optional[Any] = None,
        translation_adapter: Optional[Any] = None,
        ai_gen_service: Optional[Any] = None,
        github_host_service: Optional[GitHubImageHostService] = None
    ):
        """
        初始化图片优化管线
        
        Args:
            download_service: 图片下载服务
            ozon_client: Ozon API客户端
            translation_adapter: 翻译适配器（用于详情图翻译）
            ai_gen_service: AI生图服务
            github_host_service: GitHub图床服务
        """
        self.download_service = download_service or ImageDownloadService()
        self.ozon_client = ozon_client
        
        # 详情图翻译管线（延迟初始化）
        self._translation_pipeline = None
        self.translation_adapter = translation_adapter
        
        # AI生图服务（延迟初始化）
        self._ai_gen_service = ai_gen_service
        
        # GitHub图床服务（延迟初始化）
        self._github_host_service = github_host_service
    
    async def process_product_images(
        self,
        product_id: int,
        alicdn_image_urls: List[str],
        product_name: str = "",
        product_category: str = "",
        selling_points: List[str] = None,
        enable_translation: bool = False,
        enable_ai_generation: bool = False,
        real_execution: bool = False,
        output_dir: str = "data/processed_images"
    ) -> OptimizationResult:
        """
        完整图片优化流程
        
        Args:
            product_id: 商品ID
            alicdn_image_urls: 阿里CDN图片URL列表
            product_name: 商品名称
            product_category: 商品类目
            selling_points: 卖点列表
            enable_translation: 是否启用详情图翻译
            enable_ai_generation: 是否启用AI主图生成
            real_execution: 是否真实执行（调用外部API）
            output_dir: 输出目录
        
        Returns:
            优化结果
        """
        result = OptimizationResult(
            product_id=product_id,
            original_urls=alicdn_image_urls
        )
        
        # 输出目录
        output_path = Path(output_dir) / str(product_id)
        output_path.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"开始图片优化流程: product_id={product_id}, images={len(alicdn_image_urls)}, real_execution={real_execution}")
        
        try:
            # Step 1: 下载图片
            logger.info(f"[Step 1] 下载图片: {len(alicdn_image_urls)} 张")
            downloaded = await self._download_images(
                alicdn_image_urls, 
                output_path / "downloaded"
            )
            result.downloaded_images = [str(p) for p in downloaded]
            result.steps_completed.append("download_images")
            
            if not downloaded:
                result.errors.append("所有图片下载失败")
                result.success = False
                return result
            
            # Step 2: 详情图翻译（如果启用）
            if enable_translation and real_execution:
                logger.info(f"[Step 2] 翻译详情图")
                translated = await self._translate_detail_images(
                    downloaded,
                    output_path / "translated",
                    real_execution
                )
                result.translated_images = [str(p) for p in translated]
                result.steps_completed.append("translate_detail_images")
            else:
                result.translated_images = result.downloaded_images
                if enable_translation and not real_execution:
                    result.warnings.append("翻译未执行（dry-run模式）")
                result.steps_completed.append("skip_translation")
            
            # Step 3: AI主图生成（如果启用）
            if enable_ai_generation and real_execution and selling_points:
                logger.info(f"[Step 3] 生成AI主图")
                ai_image = await self._generate_ai_main_image(
                    product_name=product_name,
                    product_category=product_category,
                    selling_points=selling_points,
                    output_path=str(output_path / "ai_main_image.jpg"),
                    real_execution=real_execution
                )
                if ai_image:
                    result.ai_generated_main_image = ai_image
                    result.steps_completed.append("generate_ai_main_image")
                else:
                    result.warnings.append("AI主图生成失败")
            else:
                if enable_ai_generation and not real_execution:
                    result.warnings.append("AI生成未执行（dry-run模式）")
                result.steps_completed.append("skip_ai_generation")
            
            # Step 4: 上传到Ozon
            if real_execution and self.ozon_client:
                logger.info(f"[Step 4] 上传图片到Ozon")
                
                upload_result = await self._upload_to_ozon(
                    product_id=product_id,
                    downloaded_images=result.downloaded_images,
                    translated_images=result.translated_images,
                    ai_main_image=result.ai_generated_main_image
                )
                
                logger.info(f"上传结果: {upload_result}")
                
                if upload_result.get("success"):
                    result.ozon_image_urls = upload_result.get("ozon_urls", [])
                    result.steps_completed.append("upload_to_ozon")
                    result.success = True
                    logger.info(f"✅ 上传成功，Ozon URLs: {len(result.ozon_image_urls)}")
                else:
                    error_msg = upload_result.get("error", "Unknown error")
                    result.errors.append(f"上传失败: {error_msg}")
                    result.steps_failed.append("upload_to_ozon")
                    logger.error(f"❌ 上传失败: {error_msg}")
            else:
                result.warnings.append("上传未执行（dry-run模式）")
                result.success = True
                logger.info("Dry-run模式，跳过上传")
            
        except Exception as e:
            logger.error(f"图片优化失败: {e}")
            result.errors.append(str(e))
            result.success = False
        
        logger.info(f"图片优化完成: success={result.success}, steps={len(result.steps_completed)}, errors={len(result.errors)}")
        return result
    
    async def _download_images(
        self, 
        urls: List[str], 
        output_dir: Path
    ) -> List[Path]:
        """下载图片到本地"""
        downloaded = []
        output_dir.mkdir(parents=True, exist_ok=True)
        
        for i, url in enumerate(urls):
            try:
                data = await self.download_service.download_image(url)
                
                if data:
                    # 自动识别图片格式
                    ext = self._detect_image_format(data)
                    output_path = output_dir / f"image_{i+1}.{ext}"
                    
                    if self.download_service.save_image(data, str(output_path)):
                        downloaded.append(output_path)
                else:
                    logger.warning(f"下载失败: {url[:60]}...")
                    
            except Exception as e:
                logger.error(f"下载异常: {url[:60]}..., error={e}")
        
        return downloaded
    
    def _detect_image_format(self, data: bytes) -> str:
        """检测图片格式"""
        if data[:8] == b'\x89PNG\r\n\x1a\n':
            return "png"
        elif data[:2] == b'\xff\xd8':
            return "jpg"
        elif data[:6] in (b'GIF87a', b'GIF89a'):
            return "gif"
        else:
            return "jpg"  # 默认
    
    async def _translate_detail_images(
        self,
        image_paths: List[Path],
        output_dir: Path,
        real_execution: bool
    ) -> List[Path]:
        """翻译详情图"""
        # 延迟初始化翻译管线
        if not self._translation_pipeline:
            try:
                from app.services.image_processing_pipeline import DetailImageLocalizationPipeline
                from app.services.real_image_adapters import (
                    OCRAdapter,
                    TranslationAdapter,
                    InpaintingAdapter,
                    RussianRelayoutAdapter
                )
                
                translation_adapter = self.translation_adapter or TranslationAdapter(
                    real_provider_execution_allowed=real_execution
                )
                
                self._translation_pipeline = DetailImageLocalizationPipeline(
                    ocr_adapter=OCRAdapter(),
                    translation_adapter=translation_adapter,
                    inpainting_adapter=InpaintingAdapter(method="opencv"),
                    relayout_adapter=RussianRelayoutAdapter()
                )
            except ImportError as e:
                logger.error(f"导入翻译管线失败: {e}")
                return image_paths  # 返回原图
        
        translated = []
        output_dir.mkdir(parents=True, exist_ok=True)
        
        for i, image_path in enumerate(image_paths):
            output_path = output_dir / f"translated_{i+1}.jpg"
            
            try:
                result = self._translation_pipeline.process(
                    input_path=str(image_path),
                    output_path=str(output_path),
                    translate=True,
                    inpaint=True,
                    relayout=True
                )
                
                if result.success:
                    translated.append(output_path)
                    logger.info(f"翻译成功: {image_path} -> {output_path}")
                else:
                    logger.warning(f"翻译失败: {image_path}, error={result.error}")
                    translated.append(image_path)  # 保留原图
                    
            except Exception as e:
                logger.error(f"翻译异常: {image_path}, error={e}")
                translated.append(image_path)  # 保留原图
        
        return translated
    
    async def _generate_ai_main_image(
        self,
        product_name: str,
        product_category: str,
        selling_points: List[str],
        output_path: str,
        real_execution: bool
    ) -> Optional[str]:
        """生成AI主图"""
        # 延迟初始化AI生图服务
        if not self._ai_gen_service:
            try:
                from app.services.cloud_image_generation_service import CloudImageGenerationService
                from app.config import settings
                
                # 从配置加载API密钥
                api_key = getattr(settings, 'openai_api_key', None) or os.environ.get('OPENAI_API_KEY')
                
                if not api_key:
                    logger.warning("OpenAI API Key 未配置，跳过AI主图生成")
                    return None
                
                self._ai_gen_service = CloudImageGenerationService(
                    provider="gpt-image-2",
                    api_key=api_key
                )
            except Exception as e:
                logger.error(f"初始化AI生图服务失败: {e}")
                return None
        
        # 构建Prompt
        prompt = self._ai_gen_service.build_main_image_prompt(
            product_name=product_name,
            category=product_category,
            scenario=self._select_scenario(product_category),
            selling_points_ru=selling_points
        )
        
        # 生成图片
        result = await self._ai_gen_service.generate_main_image(
            prompt=prompt,
            product_name=product_name,
            selling_points=selling_points,
            output_path=output_path
        )
        
        if result.success:
            logger.info(f"AI主图生成成功: {result.image_url or result.image_path}")
            return result.image_url or result.image_path
        else:
            logger.error(f"AI主图生成失败: {result.error}")
            return None
    
    def _select_scenario(self, category: str) -> str:
        """根据类目选择场景"""
        category_lower = category.lower()
        
        if any(kw in category_lower for kw in ["宠物", "pet", "狗", "猫", "窝", "床"]):
            return "温馨居家"
        elif any(kw in category_lower for kw in ["食品", "食物", "粮", "零食"]):
            return "天然食材"
        elif any(kw in category_lower for kw in ["户外", "牵引", "便携"]):
            return "户外探险"
        elif any(kw in category_lower for kw in ["智能", "电子", "科技"]):
            return "极简科技"
        else:
            return "温馨居家"  # 默认
    
    async def _upload_to_ozon(
        self,
        product_id: int,
        downloaded_images: List[str],
        translated_images: List[str],
        ai_main_image: Optional[str]
    ) -> Dict[str, Any]:
        """上传图片到Ozon（通过GitHub图床）"""
        try:
            # 准备本地图片路径列表
            # 优先级：AI生成主图 > 翻译图 > 原始下载图
            local_images = []

            if ai_main_image:
                local_images.append(ai_main_image)

            # 其他图片（最多8张）
            remaining_slots = 8 - len(local_images)
            local_images.extend(translated_images[:remaining_slots])

            if not local_images:
                # 如果没有处理过的图片，使用下载的原图
                local_images.extend(downloaded_images[:8])

            logger.info(f"准备上传 {len(local_images)} 张图片到Ozon（通过GitHub图床）")

            # 初始化GitHub图床服务
            if not self._github_host_service:
                self._github_host_service = GitHubImageHostService()

            # 上传到GitHub并获取公网URL
            public_urls = []
            for idx, local_path in enumerate(local_images):
                image_type = "main" if idx == 0 else f"detail_{idx}"

                upload_result = await self._github_host_service.upload_image(
                    local_path=local_path,
                    product_id=product_id,
                    image_type=image_type
                )

                if upload_result.success and upload_result.public_url:
                    public_urls.append(upload_result.public_url)
                    logger.info(f"✅ 图片{idx+1}上传到GitHub: {upload_result.public_url}")
                else:
                    logger.error(f"❌ 图片{idx+1}上传失败: {upload_result.error}")

            if not public_urls:
                return {
                    "success": False,
                    "error": "所有图片上传到GitHub失败"
                }

            logger.info(f"✅ 成功上传 {len(public_urls)} 张图片到GitHub")
            logger.info(f"公网URL列表: {public_urls}")

            # 调用Ozon API上传图片（使用GitHub公网URL）
            upload_result = await self.ozon_client.update_product_images(
                product_id=product_id,
                images=public_urls
            )

            logger.info(f"Ozon API响应: {upload_result}")

            # 解析结果
            if "error" in upload_result:
                error_msg = upload_result.get("error", "Unknown error from Ozon API")
                logger.error(f"Ozon API返回错误: {error_msg}")
                return {
                    "success": False,
                    "error": error_msg,
                    "api_response": upload_result,
                    "github_urls": public_urls
                }

            if "images" in upload_result or upload_result.get("result"):
                # 成功标志：有images字段或result字段
                ozon_urls = []

                if "images" in upload_result:
                    ozon_urls = [img.get("url") for img in upload_result.get("images", [])]

                logger.info(f"✅ Ozon上传成功: {len(ozon_urls)} 张图片")
                return {
                    "success": True,
                    "ozon_urls": ozon_urls,
                    "github_urls": public_urls,
                    "api_response": upload_result
                }
            else:
                # 未知的响应格式
                logger.error(f"未知的Ozon API响应格式: {upload_result}")
                return {
                    "success": False,
                    "error": "Unknown response format from Ozon API",
                    "api_response": upload_result,
                    "github_urls": public_urls
                }

        except Exception as e:
            logger.error(f"上传异常: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {
                "success": False,
                "error": str(e)
            }