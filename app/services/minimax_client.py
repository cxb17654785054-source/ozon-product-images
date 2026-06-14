# -*- coding: utf-8 -*-
"""
MiniMax AI API 客户端
"""

import httpx
import logging
import re
from typing import Optional, List, Dict, Any
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings

logger = logging.getLogger("minimax")


class MiniMaxClient:
    def __init__(self, api_url=None, api_key=None, model=None):
        self.api_url = api_url or settings.minimax_api_url
        self.api_key = api_key or settings.minimax_api_key
        self.model = model or settings.minimax_model
        self.timeout = 120.0

    def _strip_think_blocks(self, content):
        """剥离 MiniMax 的思考块"""
        result = content
        # 格式1: 中文方括号
        result = re.sub(r'「[\s\S]*?」', '', result)
        # 格式2: XML 标签
        result = re.sub(r'<think>[\s\S]*?</think>', '', result, flags=re.IGNORECASE)
        # 格式3: 取最后一段非空内容
        parts = result.strip().split('\n\n')
        if len(parts) > 1:
            for part in reversed(parts):
                part = part.strip()
                if part and not part.startswith('「') and not part.startswith('<'):
                    result = part
                    break
        return result.strip()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def chat_completion(self, messages, temperature=0.7, max_tokens=2048, stream=False):
        """调用 MiniMax Chat Completion API"""
        url = f"{self.api_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {"model": self.model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens, "stream": stream}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()

                if "choices" in data and len(data["choices"]) > 0:
                    result = data["choices"][0]["message"]["content"]
                    result = self._strip_think_blocks(result)
                    return result
                else:
                    logger.error(f"MiniMax API 返回格式异常: {data}")
                    return ""
        except Exception as e:
            logger.error(f"MiniMax API 调用失败: {e}")
            raise

    async def chat(self, prompt):
        """通用对话接口"""
        return await self.chat_completion(messages=[{"role": "user", "content": prompt}])

    async def translate_to_russian(self, text, context=""):
        """将中文翻译为俄语"""
        system_prompt = "你是中俄翻译专家，为Ozon平台翻译商品信息。只返回翻译结果，不要解释。"
        user_message = f"翻译为俄语: {text}"
        return await self.chat_completion(
            messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}],
            temperature=0.3
        )

    async def seo_optimize_title(self, cn_title, category_ru="", keywords=None, max_length=120):
        """SEO优化俄语商品标题"""
        import json
        system_prompt = f"你是Ozon平台SEO专家。生成俄语商品标题，长度{max_length}字符以内。只返回标题。"
        user_message = f"优化标题: {cn_title}"
        if category_ru:
            user_message += f"\n品类: {category_ru}"
        return await self.chat_completion(
            messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}],
            temperature=0.5
        )

    async def localize_description(self, cn_description, category="", style="professional"):
        """本地化商品描述"""
        system_prompt = "你是Ozon平台内容专家，为俄罗斯消费者重写商品描述。只返回描述内容。"
        user_message = f"本地化描述: {cn_description}"
        if category:
            user_message += f"\n品类: {category}"
        return await self.chat_completion(
            messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}],
            temperature=0.6,
            max_tokens=3000
        )

    async def generate_keyword_candidates(self, product_name, category="", features=None, competitor_titles=None):
        """生成关键词候选列表"""
        import json
        system_prompt = "你是Ozon平台SEO专家。生成俄语搜索关键词，用逗号分隔。只返回关键词列表。"
        user_message = f"为商品生成关键词: {product_name}"
        if category:
            user_message += f"\n品类: {category}"
        response = await self.chat_completion(
            messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}],
            temperature=0.5
        )
        # 解析关键词
        keywords = [k.strip() for k in response.replace('\n', ',').split(',') if k.strip()]
        return [{"keyword": k, "type": "main", "relevance": "high"} for k in keywords[:10]]


minimax_client = MiniMaxClient()
