# -*- coding: utf-8 -*-
"""Cloud Image Generation Service - 云端AI生图服务

统一接口支持多个云端生图模型：
- GPT Image 2 (OpenAI) - 推荐
- DALL-E 3 (OpenAI)
- Flux (Black Forest Labs)

功能：
- 电商主图生成（3:4比例）
- Prompt增强（添加电商风格）
- 多Provider支持
- 自动下载生成的图片

Usage:
    service = CloudImageGenerationService(
        provider="gpt-image-2",
        api_key="your-key"
    )
    
    result = await service.generate_main_image(
        prompt="Professional product photography",
        selling_points=["舒适", "保暖"]
    )
"""
from __future__ import annotations

import logging
import requests
from typing import Optional, Dict, List
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("services.cloud_image_generation")


@dataclass
class GenerationResult:
    """生图结果"""
    success: bool
    image_url: Optional[str] = None
    image_path: Optional[str] = None
    error: Optional[str] = None
    provider: str = ""
    prompt_used: str = ""
    cost: float = 0.0


class CloudImageGenerationService:
    """云端AI生图服务"""
    
    # Provider配置
    PROVIDERS = {
        "gpt-image-2": {
            "api_url": "https://api.openai.com/v1/images/generations",
            "model": "gpt-image-2",
            "default_size": "1024x1792",  # 3:4比例
            "cost_per_image": 0.04
        },
        "dall-e-3": {
            "api_url": "https://api.openai.com/v1/images/generations",
            "model": "dall-e-3",
            "default_size": "1024x1792",
            "cost_per_image": 0.04
        },
        "flux": {
            "api_url": "https://api.blackforestlabs.com/v1/images/generations",
            "model": "flux-pro",
            "default_size": "1024x1792",
            "cost_per_image": 0.05
        }
    }
    
    def __init__(
        self,
        provider: str = "gpt-image-2",
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        timeout: int = 120
    ):
        """
        初始化云端生图服务
        
        Args:
            provider: 生图提供商 (gpt-image-2 | dall-e-3 | flux)
            api_key: API密钥
            api_url: API URL (可选，默认使用provider配置)
            timeout: 超时时间（秒）
        """
        # 验证provider
        if provider not in self.PROVIDERS:
            raise ValueError(f"Unsupported provider: {provider}. Supported: {list(self.PROVIDERS.keys())}")
        
        self.provider = provider
        self.api_key = api_key
        self.timeout = timeout
        
        # 加载provider配置
        config = self.PROVIDERS[provider]
        self.api_url = api_url or config["api_url"]
        self.model = config["model"]
        self.default_size = config["default_size"]
        self.cost_per_image = config["cost_per_image"]
    
    async def generate_main_image(
        self,
        prompt: str,
        product_name: str = "",
        selling_points: List[str] = None,
        reference_image_path: Optional[str] = None,
        output_path: Optional[str] = None,
        size: Optional[str] = None
    ) -> GenerationResult:
        """
        生成电商主图
        
        Args:
            prompt: 基础Prompt
            product_name: 商品名称
            selling_points: 卖点列表（中文或俄语）
            reference_image_path: 参考图片路径（可选）
            output_path: 输出路径（可选，不指定则返回URL）
            size: 图片尺寸（默认1024x1792，3:4比例）
        
        Returns:
            生图结果
        """
        result = GenerationResult(success=False, provider=self.provider, prompt_used=prompt)
        
        if not self.api_key:
            result.error = "API Key 未配置"
            logger.error("API Key 未配置，无法生成图片")
            return result
        
        try:
            # 增强Prompt
            enhanced_prompt = self._enhance_prompt(prompt, selling_points)
            result.prompt_used = enhanced_prompt
            
            logger.info(f"生成主图: {product_name}, provider={self.provider}, size={size or self.default_size}")
            
            # 调用API
            image_url = self._call_api(enhanced_prompt, size or self.default_size)
            
            if image_url:
                result.success = True
                result.image_url = image_url
                result.cost = self.cost_per_image
                
                # 下载图片到本地（如果指定了输出路径）
                if output_path:
                    local_path = self._download_image(image_url, output_path)
                    if local_path:
                        result.image_path = local_path
                
                logger.info(f"生成成功: {image_url}")
            else:
                result.error = "API返回空结果"
                logger.error("API返回空结果")
                
        except Exception as e:
            logger.error(f"生图失败: {e}")
            result.error = str(e)
        
        return result
    
    def _enhance_prompt(
        self, 
        base_prompt: str, 
        selling_points: List[str] = None
    ) -> str:
        """
        增强Prompt（添加电商风格和卖点）
        
        Args:
            base_prompt: 基础Prompt
            selling_points: 卖点列表
        
        Returns:
            增强后的Prompt
        """
        # 电商主图风格模板
        ecommerce_style = """
Professional e-commerce product photography, clean and modern composition,
soft studio lighting, high detail, 8k resolution, photorealistic,
suitable for online marketplace listing, no watermarks, no text overlay,
product is the clear subject, well-lit and in focus.
""".strip()
        
        enhanced = f"{base_prompt}\n\n{ecommerce_style}"
        
        # 添加卖点文案（最多3个）
        if selling_points:
            points_text = " | ".join(selling_points[:3])
            enhanced += f"\n\nKey benefits: {points_text}"
        
        return enhanced
    
    def _call_api(self, prompt: str, size: str) -> Optional[str]:
        """
        调用云端生图API
        
        Args:
            prompt: Prompt
            size: 图片尺寸
        
        Returns:
            图片URL
        """
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        
        payload = {
            "model": self.model,
            "prompt": prompt,
            "n": 1,
            "size": size,
            "quality": "hd",  # 高质量
            "response_format": "url",
        }
        
        logger.info(f"调用 {self.provider} API (model={self.model}, size={size})...")
        
        try:
            resp = requests.post(
                self.api_url, 
                headers=headers, 
                json=payload, 
                timeout=self.timeout
            )
            resp.raise_for_status()
            
            data = resp.json()
            
            if "error" in data:
                raise RuntimeError(f"API错误: {data['error']}")
            
            if "data" in data and data["data"]:
                image_url = data["data"][0].get("url")
                logger.info(f"API返回图片URL: {image_url}")
                return image_url
            
            logger.warning("API响应中没有图片数据")
            return None
            
        except requests.exceptions.RequestException as e:
            logger.error(f"API调用失败: {e}")
            raise
    
    def _download_image(self, url: str, output_path: str) -> Optional[str]:
        """下载生成的图片到本地"""
        try:
            logger.info(f"下载图片: {url} -> {output_path}")
            
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
            
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            Path(output_path).write_bytes(resp.content)
            
            logger.info(f"图片已保存: {output_path} ({len(resp.content)} bytes)")
            return output_path
        except Exception as e:
            logger.error(f"下载图片失败: {e}")
            return None
    
    def build_main_image_prompt(
        self,
        product_name: str,
        category: str = "",
        scenario: str = "温馨居家",
        selling_points_ru: List[str] = None
    ) -> str:
        """
        构建主图Prompt
        
        Args:
            product_name: 商品名称
            category: 类目
            scenario: 场景（温馨居家/天然食材/户外探险/极简科技）
            selling_points_ru: 俄语卖点列表
        
        Returns:
            完整Prompt
        """
        # 场景描述模板
        scenario_templates = {
            "温馨居家": """
Warm, contemporary living room setting, soft golden morning sunlight,
clean light-colored wooden floor, cozy and inviting atmosphere,
thick-pile white rug, modern minimalist home decor in background.
""",
            "天然食材": """
Natural ingredients background, fresh and organic setting,
clean white kitchen counter, soft natural lighting,
healthy and wholesome atmosphere.
""",
            "户外探险": """
Outdoor adventure setting, natural landscape background,
sunlight through trees, active lifestyle atmosphere,
durable and practical design.
""",
            "极简科技": """
Clean minimalist studio setting, pure white or light gray background,
soft diffused lighting, modern technology aesthetic,
sleek and professional appearance.
"""
        }
        
        scenario_desc = scenario_templates.get(scenario, scenario_templates["温馨居家"])
        
        prompt = f"""
{product_name} product photography, {scenario_desc}

Product should be the clear subject, well-lit and in focus.
Background should complement but not overpower the product.
"""
        
        if selling_points_ru:
            points = " | ".join(selling_points_ru[:3])
            prompt += f"\n\nKey selling points: {points}"
        
        return prompt.strip()