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
        model: Optional[str] = None,
        timeout: int = 120
    ):
        """
        初始化云端生图服务
        
        Args:
            provider: 生图提供商 (gpt-image-2 | dall-e-3 | flux | custom)
            api_key: API密钥
            api_url: API URL (可选，默认使用provider配置)
            model: 模型名称 (可选)
            timeout: 超时时间（秒）
        """
        self.provider = provider
        self.api_key = api_key
        self.timeout = timeout
        
        # 加载provider配置（如果存在）
        if provider in self.PROVIDERS:
            config = self.PROVIDERS[provider]
            self.api_url = api_url or config["api_url"]
            self.model = model or config["model"]
            self.default_size = config["default_size"]
            self.cost_per_image = config["cost_per_image"]
        else:
            # 自定义provider
            if not api_url or not model:
                raise ValueError("自定义provider需要提供api_url和model")
            self.api_url = api_url
            self.model = model
            self.default_size = "1024x1792"
            self.cost_per_image = 0.05
    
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
            
            # 调用API（获取URL和Base64）
            image_url, b64_data = self._call_api(enhanced_prompt, size or self.default_size)
            
            if image_url or b64_data:
                result.success = True
                result.image_url = image_url
                result.cost = self.cost_per_image
                
                # 下载图片到本地（优先使用Base64）
                if output_path:
                    # 如果有Base64数据，直接保存
                    if b64_data:
                        logger.info(f"使用Base64数据保存图片（长度: {len(b64_data)}）")
                        
                        import base64
                        img_data = base64.b64decode(b64_data)
                        
                        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                        Path(output_path).write_bytes(img_data)
                        
                        result.image_path = output_path
                        logger.info(f"✅ 图片已保存（Base64）: {output_path} ({len(img_data)} bytes)")
                    elif image_url:
                        # 否则尝试从URL下载
                        logger.info(f"尝试从URL下载: {image_url}")
                        local_path = self._download_image(image_url, output_path, b64_data=None)
                        if local_path:
                            result.image_path = local_path
                    else:
                        logger.warning("既无URL也无Base64，无法保存")
                
                logger.info(f"✅ 生成成功: {image_url or 'Base64'}")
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
    
    def _call_api(self, prompt: str, size: str) -> tuple[Optional[str], Optional[str]]:
        """
        调用云端生图API
        
        Args:
            prompt: Prompt
            size: 图片尺寸
        
        Returns:
            (图片URL, Base64数据)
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
            "response_format": "url",  # 同时请求URL和b64（如果API支持）
        }
        
        # DALL-E 3 不支持 quality 参数，只有 standard 和 hd
        if self.provider in ["gpt-image-2", "dall-e-3"]:
            payload["quality"] = "standard"  # 使用 standard 而非 hd
        
        logger.info(f"调用 {self.provider} API (model={self.model}, size={size})...")
        logger.debug(f"Request payload: {payload}")
        
        try:
            resp = requests.post(
                self.api_url, 
                headers=headers, 
                json=payload, 
                timeout=self.timeout
            )
            
            # 打印响应内容以便调试
            if resp.status_code != 200:
                logger.error(f"API错误响应: {resp.status_code} - {resp.text[:500]}")
            
            resp.raise_for_status()
            
            data = resp.json()
            
            if "error" in data:
                raise RuntimeError(f"API错误: {data['error']}")
            
            if "data" in data and data["data"]:
                image_data = data["data"][0]
                
                # 提取URL和Base64
                image_url = image_data.get("url")
                b64_json = image_data.get("b64_json")  # 关键字段
                
                # 优先使用Base64（避免下载问题）
                if b64_json:
                    logger.info(f"✅ API返回Base64数据（长度: {len(b64_json)}）")
                    return None, b64_json  # 返回None URL，优先使用Base64
                
                if image_url:
                    logger.info(f"API返回图片URL: {image_url}")
                
                return image_url, b64_json
            
            logger.warning("API响应中没有图片数据")
            return None, None
            
        except requests.exceptions.RequestException as e:
            logger.error(f"API调用失败: {e}")
            raise
    
    def _download_image(self, url: str, output_path: str, b64_data: Optional[str] = None) -> Optional[str]:
        """下载生成的图片到本地
        
        Args:
            url: 图片URL
            output_path: 输出路径
            b64_data: Base64数据（如果API直接返回）
        
        Returns:
            保存路径
        """
        try:
            # 优先使用Base64数据（如果提供）
            if b64_data:
                logger.info(f"使用Base64数据保存图片")
                
                import base64
                img_data = base64.b64decode(b64_data)
                
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                Path(output_path).write_bytes(img_data)
                
                logger.info(f"图片已保存（Base64）: {output_path} ({len(img_data)} bytes)")
                return output_path
            
            # 从URL下载
            logger.info(f"下载图片: {url} -> {output_path}")
            
            # 尝试多种下载方式
            download_methods = [
                # 方法1：带认证
                lambda: requests.get(url, headers={"Authorization": f"Bearer {self.api_key}"}, timeout=60),
                # 方法2：不带认证
                lambda: requests.get(url, timeout=60),
                # 方法3：添加User-Agent
                lambda: requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60),
            ]
            
            for i, method in enumerate(download_methods, 1):
                try:
                    resp = method()
                    
                    if resp.status_code == 200:
                        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                        Path(output_path).write_bytes(resp.content)
                        
                        logger.info(f"图片已保存（方法{i}): {output_path} ({len(resp.content)} bytes)")
                        return output_path
                    
                except Exception as e:
                    logger.warning(f"下载方法{i}失败: {e}")
                    continue
            
            logger.error(f"所有下载方法都失败")
            return None
            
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