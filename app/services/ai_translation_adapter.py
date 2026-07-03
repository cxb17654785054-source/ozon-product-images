# -*- coding: utf-8 -*-
"""AI Translation Adapter - AI翻译适配器

使用 DeepSeek / 其他 AI API 进行高质量翻译。

优势：
- 语境理解强（电商营销文案）
- 翻译质量高（比百度API更自然）
- 支持长文本翻译（详情图卖点）
- 可自定义翻译风格

适用场景：
- 详情图文本翻译（OCR提取的文本）
- 主图卖点文案翻译
- 商品描述翻译
"""
from __future__ import annotations

import logging
import requests
import re
from typing import Optional, List
from dataclasses import dataclass

logger = logging.getLogger("services.ai_translation")


@dataclass
class TranslationResult:
    """翻译结果"""
    success: bool
    original_text: str
    translated_text: str
    provider: str = ""
    error: Optional[str] = None


class AITranslationAdapter:
    """AI翻译适配器 - 支持DeepSeek和其他AI API"""
    
    # 支持的AI提供商
    PROVIDERS = {
        "ds": {
            "api_url": "https://api.deepseek.com/v1/chat/completions",  # 正确URL
            "model": "deepseek-chat",
            "supports_long_text": True
        },
        "minimax": {
            "api_url": "https://api.minimaxi.com/v1/chat/completions",
            "model": "MiniMax-Text-01",
            "supports_long_text": True
        }
    }
    
    # 翻译Prompt模板
    TRANSLATION_PROMPTS = {
        "default": """You are a professional translator for e-commerce products.
Translate the following Chinese text to Russian.

Rules:
1. Keep the translation natural and appealing for Russian customers
2. Preserve product features and selling points
3. Use proper Russian e-commerce terminology
4. No explanations, no thinking process, just the translation

Chinese text: {text}

Russian translation:""",
        
        "marketing": """You are a marketing copywriter for Ozon marketplace.
Translate the Chinese product selling points to attractive Russian marketing text.

Rules:
1. Make it appealing and persuasive for Russian buyers
2. Use emotional words and power phrases
3. Keep it concise (suitable for image overlay)
4. No explanations, just the translated text

Chinese selling points: {text}

Russian marketing text:""",
        
        "detail_image": """You are translating text from product detail images.
Translate Chinese text to Russian, maintaining clarity and accuracy.

Context: This text appears on product detail images (specifications, features, usage instructions).

Rules:
1. Keep technical accuracy
2. Make it easy to read on images
3. Preserve formatting hints (bullet points, etc.)
4. No explanations, just translation

Chinese image text: {text}

Russian text for image:"""
    }
    
    def __init__(
        self,
        provider: str = "deepseek",
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: int = 30,
        style: str = "default"
    ):
        """
        初始化AI翻译适配器
        
        Args:
            provider: AI提供商 (deepseek / minimax)
            api_key: API密钥
            api_url: API URL (可选)
            model: 模型名称 (可选)
            timeout: 超时时间（秒）
            style: 翻译风格 (default / marketing / detail_image)
        """
        # 验证provider
        if provider not in self.PROVIDERS:
            raise ValueError(f"Unsupported provider: {provider}")
        
        self.provider = provider
        self.api_key = api_key
        self.timeout = timeout
        self.style = style
        
        # 加载provider配置
        config = self.PROVIDERS[provider]
        self.api_url = api_url or config["api_url"]
        self.model = model or config["model"]
        self.supports_long_text = config["supports_long_text"]
    
    def translate(
        self,
        text: str,
        style: Optional[str] = None,
        context: Optional[str] = None
    ) -> TranslationResult:
        """
        翻译文本
        
        Args:
            text: 中文文本
            style: 翻译风格（可选，覆盖默认）
            context: 上下文信息（可选）
        
        Returns:
            翻译结果
        """
        result = TranslationResult(
            success=False,
            original_text=text,
            translated_text=text,
            provider=self.provider
        )
        
        if not text or len(text.strip()) < 2:
            result.success = True
            result.translated_text = text
            return result
        
        if not self.api_key:
            result.error = "API Key 未配置"
            logger.error("API Key 未配置，无法翻译")
            return result
        
        try:
            # 选择Prompt模板
            prompt_template = self.TRANSLATION_PROMPTS.get(
                style or self.style,
                self.TRANSLATION_PROMPTS["default"]
            )
            
            # 构建Prompt
            prompt = prompt_template.format(text=text.strip())
            
            # 如果有上下文，添加到Prompt
            if context:
                prompt = f"{prompt}\n\nContext: {context}"
            
            # 调用API
            translated = self._call_api(prompt)
            
            if translated:
                result.success = True
                result.translated_text = translated
                logger.info(f"翻译成功: {text[:30]}... → {translated[:40]}...")
            else:
                result.error = "API返回空结果"
                
        except Exception as e:
            logger.error(f"翻译失败: {e}")
            result.error = str(e)
        
        return result
    
    def batch_translate(
        self,
        texts: List[str],
        style: Optional[str] = None
    ) -> List[TranslationResult]:
        """
        批量翻译
        
        Args:
            texts: 文本列表
            style: 翻译风格
        
        Returns:
            翻译结果列表
        """
        results = []
        
        for text in texts:
            result = self.translate(text, style=style)
            results.append(result)
            
            # 如果失败，保留原文
            if not result.success:
                result.translated_text = text
        
        return results
    
    def _call_api(self, prompt: str) -> Optional[str]:
        """
        调用AI API
        
        Args:
            prompt: Prompt
        
        Returns:
            翻译结果文本
        """
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,  # 翻译用较低temperature保证准确性
            "max_tokens": 2000,
        }
        
        logger.info(f"调用 {self.provider} API (model={self.model})...")
        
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
            
            # 提取翻译结果
            choices = data.get("choices", [])
            if choices:
                content = choices[0].get("message", {}).get("content", "")
                
                # 清理结果（移除思考过程标签）
                cleaned = re.sub(
                    r'༰.*?ր', '', content,
                    flags=re.DOTALL
                ).strip().strip('"\' ')
                
                if len(cleaned) > 1:
                    return cleaned
            
            logger.warning("API响应中没有有效内容")
            return None
            
        except requests.exceptions.RequestException as e:
            logger.error(f"API调用失败: {e}")
            raise
    
    def translate_for_image_overlay(
        self,
        text: str,
        max_length: int = 50
    ) -> TranslationResult:
        """
        为图片文字叠加优化翻译
        
        Args:
            text: 中文文本
            max_length: 最大长度（字符）
        
        Returns:
            翻译结果（适合图片显示）
        """
        # 使用营销风格翻译
        result = self.translate(text, style="marketing")
        
        if result.success:
            # 如果太长，截断或请求缩短
            if len(result.translated_text) > max_length:
                shorten_prompt = f"""Shorten this Russian text to max {max_length} characters for image overlay.
Keep the key message and appeal.

Text: {result.translated_text}

Shortened text:"""
                
                shortened = self._call_api(shorten_prompt)
                if shortened and len(shortened) <= max_length:
                    result.translated_text = shortened
        
        return result