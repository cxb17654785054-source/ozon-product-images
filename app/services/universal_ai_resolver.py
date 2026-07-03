# -*- coding: utf-8 -*-
"""
通用 AI 类目匹配 Resolver
========================

核心理念：
- 不依赖预设关键词规则
- OCR 提取图片真实信息
- AI 分析判断商品类型
- 自动匹配 Ozon 类目树最相似的 type_id

流程：
1. 调用 OCR API 提取主图/详情图文本
2. AI 分析：这个商品是什么？用途是什么？
3. 在 Ozon 类目树中搜索匹配的 category/type
4. 返回最相似的 pair + 匹配依据
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("services.ai_category_resolver")


@dataclass
class ProductAnalysis:
    """商品分析结果."""
    # AI 分析结论
    product_type: str = ""  # AI判断的商品类型
    usage: str | None = None  # AI判断的用途
    target_animal: str | None = None  # AI判断的适用对象
    
    # 原始数据
    ocr_text: str | None = None  # OCR提取的文本
    title: str = ""  # 商品标题
    description: str = ""  # 商品描述
    
    # 分析置信度
    confidence: float = 0.0
    reasoning: str = ""  # AI的分析理由


@dataclass
class CategoryMatch:
    """类目匹配结果."""
    description_category_id: int
    type_id: int
    category_name: str
    type_name: str
    category_path: list[str]
    
    # 匹配依据
    match_score: float  # 相似度分数 0-1
    match_reason: str  # 为什么匹配
    
    # 安全状态
    pair_safe_for_import: bool
    has_positive_evidence: bool


class UniversalAICategoryResolver:
    """通用 AI 类目匹配 Resolver."""
    
    def __init__(self):
        from app.services.ozon_category_metadata import OzonCategoryMetadataCache, DEFAULT_CACHE_DIR
        self.metadata_cache = OzonCategoryMetadataCache(cache_dir=DEFAULT_CACHE_DIR)
        
        # 加载 AI API 配置
        self._load_ai_config()
    
    def _load_ai_config(self):
        """加载 AI API 配置."""
        config_path = Path("data/module_test_config.json")
        if config_path.exists():
            try:
                config = json.loads(config_path.read_text(encoding="utf-8"))
                self.ai_api_url = config.get("ai_api_url", "https://api.openai.com")
                self.ai_api_key = config.get("ai_api_key")
                self.ai_model = config.get("ai_model", "gpt-4o")
            except:
                self.ai_api_url = None
                self.ai_api_key = None
        else:
            self.ai_api_url = None
            self.ai_api_key = None
    
    async def resolve(
        self,
        product_id: int,
        product_name_cn: str,
        product_name_ru: str | None = None,
        product_description: str | None = None,
        main_image_url: str | None = None,
        detail_images: list[str] | None = None,
    ) -> CategoryMatch | None:
        """解析商品类目.
        
        流程：
        1. OCR 提取图片信息（如果有图片）
        2. AI 分析商品真实身份
        3. 在 Ozon 类目树中搜索最相似的 type
        """
        
        # Step 1: OCR 提取图片信息
        ocr_text = None
        if main_image_url and self.ai_api_key:
            ocr_text = await self._ocr_image(main_image_url)
        
        # Step 2: AI 分析商品
        analysis = await self._ai_analyze(
            title=product_name_cn,
            title_ru=product_name_ru,
            description=product_description,
            ocr_text=ocr_text,
        )
        
        if not analysis or not analysis.product_type:
            logger.warning(f"AI分析失败: product_id={product_id}")
            return None
        
        # Step 3: 在 Ozon 类目树中搜索最相似的 type
        match = self._find_best_match_in_tree(analysis)
        
        return match
    
    async def _ocr_image(self, image_url: str) -> str | None:
        """OCR 提取图片文本."""
        
        # 调用 Vision API 或 OCR API
        # 这里集成实际的 OCR 服务
        
        try:
            import httpx
            
            # 使用 OpenAI Vision API 进行 OCR
            if not self.ai_api_key:
                return None
            
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{self.ai_api_url}/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.ai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "gpt-4o",
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": "请提取这张商品图片中的所有文字信息，包括：产品名称、材质、用途、规格、品牌、任何可见的文字。直接输出提取的文字，不要解释。"
                                    },
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": image_url}
                                    }
                                ]
                            }
                        ],
                        "max_tokens": 500,
                    }
                )
                
                if resp.status_code == 200:
                    data = resp.json()
                    return data.get("choices", [{}])[0].get("message", {}).get("content", "")
        
        except Exception as e:
            logger.warning(f"OCR failed: {e}")
        
        return None
    
    async def _ai_analyze(
        self,
        title: str,
        title_ru: str | None,
        description: str | None,
        ocr_text: str | None,
    ) -> ProductAnalysis | None:
        """AI 分析商品真实身份."""
        
        if not self.ai_api_key:
            # 没有 AI API，基于标题简单推断
            return self._simple_analyze(title, description)
        
        # 构建分析 prompt
        prompt = f"""你是电商商品类目分析专家。请分析以下商品的真实类型。

【商品信息】
标题: {title}
俄语标题: {title_ru or "无"}
描述: {(description or "")[:500]}
图片OCR提取: {ocr_text or "无"}

【分析要求】
请判断这个商品的真实类型，输出 JSON 格式，包含以下字段：
- product_type: 商品类型（如：毛巾、梳子、玩具、碗、饮水器等）
- usage: 主要用途（如：洗澡、喂食、玩耍、睡眠等）
- target: 适用对象（猫、狗、通用宠物、或非宠物）
- confidence: 置信度 0.0到1.0
- reasoning: 分析依据（简短说明）

【判断原则】
1. 优先依据 OCR 提取的图片文字（材质、产品分类等）
2. 其次依据描述中的规格信息
3. 最后依据标题关键词
4. 如果不是宠物用品，target字段输出"非宠物"

只输出 JSON 格式结果。"""

        try:
            import httpx
            
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{self.ai_api_url}/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.ai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.ai_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                        "max_tokens": 300,
                    }
                )
                
                if resp.status_code == 200:
                    data = resp.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    
                    # 解析 JSON
                    import re
                    json_match = re.search(r'\{[^{}]+\}', content)
                    if json_match:
                        result = json.loads(json_match.group())
                        
                        return ProductAnalysis(
                            product_type=result.get("product_type", ""),
                            usage=result.get("usage"),
                            target_animal=result.get("target"),
                            ocr_text=ocr_text,
                            title=title,
                            description=description or "",
                            confidence=result.get("confidence", 0.8),
                            reasoning=result.get("reasoning", ""),
                        )
        
        except Exception as e:
            logger.warning(f"AI分析失败: {e}")
        
        return None
    
    def _simple_analyze(self, title: str, description: str | None) -> ProductAnalysis:
        """无 AI API时的简单分析."""
        
        # 基于标题推断
        title_lower = (title or "").lower()
        desc_lower = (description or "").lower()
        combined = f"{title_lower} {desc_lower}"
        
        # 判断是否是宠物用品
        pet_keywords = ["宠物", "猫", "狗", "猫咪", "狗狗", "pet", "cat", "dog"]
        is_pet = any(kw in combined for kw in pet_keywords)
        
        # 推断产品类型
        product_type = ""
        usage = None
        
        type_keywords = {
            "毛巾": ["毛巾", "擦拭", "吸水"],
            "梳子": ["梳子", "刷子", "梳理"],
            "玩具": ["玩具", "逗猫", "玩耍"],
            "碗": ["碗", "盆", "餐具"],
            "饮水器": ["饮水", "喝水", "喂水"],
            "窝": ["窝", "床", "垫子", "睡"],
            "猫砂": ["猫砂", "砂", "厕所"],
            "抓板": ["抓板", "猫抓", "磨爪", "猫爬"],
        }
        
        for ptype, keywords in type_keywords.items():
            if any(kw in combined for kw in keywords):
                product_type = ptype
                break
        
        # 推断用途
        usage_keywords = {
            "洗澡": ["洗澡", "沐浴", "洗护"],
            "喂食": ["喂食", "吃饭", "餐具"],
            "饮水": ["饮水", "喝水"],
            "玩耍": ["玩具", "逗猫", "玩耍"],
            "睡眠": ["窝", "床", "睡"],
            "抓挠": ["抓板", "猫抓", "磨爪", "猫爬", "抓挠"],
        }
        
        for u, keywords in usage_keywords.items():
            if any(kw in combined for kw in keywords):
                usage = u
                break
        
        return ProductAnalysis(
            product_type=product_type or title.split()[0] if title else "",
            usage=usage,
            target_animal="宠物" if is_pet else "非宠物",
            title=title,
            description=description or "",
            confidence=0.5,
            reasoning="基于标题和描述关键词推断",
        )
    
    def _find_best_match_in_tree(self, analysis: ProductAnalysis) -> CategoryMatch | None:
        """在 Ozon 类目树中搜索最相似的 type."""
        
        # 加载类目树
        tree = self.metadata_cache.load_category_tree()
        if not tree:
            logger.warning("类目树未加载")
            return None
        
        # 在类目树中搜索匹配的 type
        # 使用 AI 分析的产品类型和用途进行匹配
        
        best_match = None
        best_score = 0.0
        
        # 递归遍历类目树，计算相似度
        all_matches = []
        for category in tree.get("categories", []):
            cat_name = category.get("category_name", "").lower()
            
            if analysis.target_animal == "非宠物":
                # 非宠物用品，排除宠物类目
                if "животных" in cat_name:
                    continue
            elif analysis.target_animal in ["猫", "狗", "通用宠物", "宠物"]:
                # 宠物用品，只搜索宠物类目
                if "животных" not in cat_name:
                    continue
            
            self._match_in_category_recursive(
                category, 
                analysis, 
                parent_path=[],
                collected_matches=all_matches,
            )
        
        if all_matches:
            return max(all_matches, key=lambda m: m.match_score)
        return None
    
    def _match_in_category_recursive(
        self, 
        node: dict, 
        analysis: ProductAnalysis,
        parent_path: list[str],
        parent_category_id: int | None = None,
        collected_matches: list | None = None,
    ) -> None:
        """递归遍历类目节点，收集所有匹配."""
        
        if collected_matches is None:
            collected_matches = []
        
        category_id = node.get("description_category_id")
        category_name = node.get("category_name", "")
        current_path = parent_path + [category_name]
        
        # 如果当前节点有 description_category_id，记录它作为父类目
        if category_id:
            parent_category_id = category_id
        
        # 检查当前节点是否有 type_id（叶子节点）
        type_id = node.get("type_id")
        type_name = node.get("type_name", "")
        
        if type_id and type_name:
            # 这是一个 type 节点，计算相似度
            score = self._calculate_similarity(
                product_type=analysis.product_type,
                usage=analysis.usage,
                type_name=type_name,
                category_name=category_name,
            )
            
            if score > 0.3:  # 最低阈值
                validation = self.metadata_cache.validate_category_type_pair(
                    parent_category_id, 
                    type_id
                )
                
                match = CategoryMatch(
                    description_category_id=parent_category_id,
                    type_id=type_id,
                    category_name=category_name,
                    type_name=type_name,
                    category_path=current_path,
                    match_score=score,
                    match_reason=f"AI判断:{analysis.product_type} → Ozon:{type_name}",
                    pair_safe_for_import=validation.get("pair_safe_for_import", False),
                    has_positive_evidence=validation.get("pair_safe_for_import") is True,
                )
                collected_matches.append(match)
        
        # 递归检查子节点
        for child in node.get("children", []):
            self._match_in_category_recursive(
                child, analysis, current_path, parent_category_id, collected_matches
            )
    
    def _calculate_similarity(
        self,
        product_type: str,
        usage: str | None,
        type_name: str,
        category_name: str,
    ) -> float:
        """计算商品类型与 Ozon type 的相似度."""
        
        # 中文到俄语的类型映射
        type_mapping = {
            # 宠物用品
            "毛巾": ["полотенце", "салфетки"],
            "梳子": ["расческа для животных", "щетка для шерсти"],
            "玩具": ["игрушка для животных"],
            "碗": ["миска для животных"],
            "饮水器": ["поилка для животных"],
            "窝": ["лежанка", "домик"],
            "猫砂": ["наполнитель"],
            "香波": ["шампунь для животных"],
            "抓板": ["когтеточка"],
            "爬架": ["игровой комплекс для животных"],
            "衣服": ["одежда", "комбинезон"],
            "项圈": ["ошейник", "поводок"],
            # 服装
            "瑜伽服": ["костюм спортивный", "леггинсы"],
            "运动背心": ["топ", "майка", "спортивный топ"],
            "健身服": ["костюм спортивный", "спортивная одежда"],
            "运动服": ["костюм спортивный"],
            "紧身裤": ["леггинсы"],
            "背心": ["топ", "майка"],
            # 美妆
            "腮红": ["румяна"],
            "口红": ["помада"],
            "粉底": ["тональный крем", "тональная основа"],
            "眼影": ["тени для век"],
            "睫毛膏": ["тушь для ресниц"],
            # 睡眠用品
            "眼罩": ["маска для сна", "повязка для сна"],
            "枕头": ["подушка"],
            "被子": ["одеяло"],
            # 家居
            "床上用品": ["постельное белье"],
            "毛巾": ["полотенце"],
            "浴巾": ["банное полотенце"],
        }
        
        # 用途到俄语关键词映射
        usage_mapping = {
            # 宠物用途
            "洗澡": ["купание", "мыть", "ванночка", "полотенце", "шампунь"],
            "喂食": ["миска", "кормушка"],
            "饮水": ["поилка", "вода"],
            "玩耍": ["игрушка", "игровой"],
            "睡眠": ["лежанка", "домик", "кровать"],
            "美容": ["груминг", "расческа", "щетка"],
            "梳理": ["расческа", "щетка", "груминг"],
            "抓挠": ["когтеточка", "когте"],
            "磨爪": ["когтеточка", "когте"],
            # 运动健身
            "运动": ["спортивный", "спорт", "фитнес", "костюм спортивный"],
            "健身": ["спортивный", "фитнес", "тренировка", "костюм спортивный"],
            "瑜伽": ["йога", "спортивный", "костюм спортивный"],
            "训练": ["тренировка", "спортивный", "костюм спортивный"],
            # 化妆美容
            "化妆": ["косметика", "макияж"],
            "彩妆": ["косметика", "макияж"],
            # 睡眠休息
            "助眠": ["сон", "для сна"],
            "遮光": ["для сна", "маска"],
        }
        
        type_lower = type_name.lower()
        product_lower = (product_type or "").lower()
        usage_lower = (usage or "").lower()
        
        score = 0.0
        
        # 0. 排除规则：不相关的 type 直接跳过
        exclude_keywords = {
            "服装": ["кабель", "провод", "браслет", "ремень", "запчасти", "аксессуар"],
            "化妆品": ["кабель", "провод", "браслет"],
            "睡眠用品": ["кабель", "провод", "электрон"],
        }
        
        # 判断产品大类
        product_category = None
        if any(kw in product_lower for kw in ["服", "背心", "裤", "衣", "裙", "瑜伽", "运动"]):
            product_category = "服装"
        elif any(kw in product_lower for kw in ["腮红", "口红", "粉", "妆", "睫毛", "眼影"]):
            product_category = "化妆品"
        elif any(kw in product_lower for kw in ["眼罩", "枕头", "被子", "睡眠"]):
            product_category = "睡眠用品"
        
        # 如果有排除规则，检查是否应该跳过
        if product_category and product_category in exclude_keywords:
            for excl_kw in exclude_keywords[product_category]:
                if excl_kw in type_lower:
                    return 0.0  # 不相关，跳过
        
        # 1. 产品类型匹配
        if product_type in type_mapping:
            for ru_kw in type_mapping[product_type]:
                if ru_kw in type_lower:
                    score += 0.6  # 高权重
                    break
        else:
            # 尝试部分匹配（如 "猫抓板" 匹配 "抓板"）
            for key, ru_keywords in type_mapping.items():
                if key in product_lower or product_lower in key:
                    for ru_kw in ru_keywords:
                        if ru_kw in type_lower:
                            score += 0.5
                            break
                    break
        
        # 2. 用途匹配（更高权重）
        if usage_lower:
            for usage_key, ozon_keywords in usage_mapping.items():
                if usage_key in usage_lower:
                    for ozon_kw in ozon_keywords:
                        if ozon_kw in type_lower:
                            score += 0.4  # 提高用途权重
                            break
        
        # 3. 类目名称加分（宠物类目）
        if "животных" in category_name.lower():
            score += 0.1
        
        return min(score, 1.0)