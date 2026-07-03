# -*- coding: utf-8 -*-
"""
基于 Ozon 类目树的语义匹配
==========================

核心思路：
1. 加载完整的 Ozon 类目树（7416 个 type）
2. AI 分析商品得到产品类型和用途
3. 用 AI 将中文分析结果翻译成俄语
4. 在类目树中搜索语义最相似的 type

不需要手动维护映射规则！
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger("services.ozon_category_semantic_matcher")


@dataclass
class TypeInfo:
    """类目类型信息."""
    type_id: int
    type_name: str
    category_id: int
    category_name: str
    category_path: list[str]
    

@dataclass  
class SemanticMatchResult:
    """语义匹配结果."""
    type_id: int
    type_name: str
    category_id: int
    category_name: str
    category_path: list[str]
    similarity_score: float
    match_reason: str


class OzonCategorySemanticMatcher:
    """基于语义的 Ozon 类目匹配器."""
    
    def __init__(self, category_tree_path: str | Path = "data/ozon_metadata/category_tree.json"):
        self.category_tree_path = Path(category_tree_path)
        self._type_index: list[TypeInfo] | None = None
        self._ai_client = None
    
    def _load_type_index(self) -> list[TypeInfo]:
        """加载所有 type 索引."""
        if self._type_index is not None:
            return self._type_index
        
        if not self.category_tree_path.exists():
            logger.warning(f"类目树文件不存在: {self.category_tree_path}")
            return []
        
        tree = json.loads(self.category_tree_path.read_text(encoding="utf-8"))
        
        types = []
        
        def extract_types(nodes: list[dict], path: list[str] = [], parent_category_id: int | None = None):
            for node in nodes:
                category_id = node.get("description_category_id") or parent_category_id
                category_name = node.get("category_name", "")
                current_path = path + [category_name] if category_name else path
                
                # 提取 type
                type_id = node.get("type_id")
                type_name = node.get("type_name", "")
                
                if type_id and type_name:
                    types.append(TypeInfo(
                        type_id=type_id,
                        type_name=type_name,
                        category_id=category_id or 0,
                        category_name=category_name,
                        category_path=current_path,
                    ))
                
                # 递归处理子节点
                children = node.get("children", [])
                if children:
                    extract_types(children, current_path, category_id)
        
        extract_types(tree.get("categories", []))
        
        self._type_index = types
        logger.info(f"加载了 {len(types)} 个 type")
        
        return types
    
    def _get_ai_client(self):
        """获取 AI 客户端配置."""
        if self._ai_client is not None:
            return self._ai_client
        
        # 从配置加载
        config_path = Path("data/module_test_config.json")
        if config_path.exists():
            config = json.loads(config_path.read_text(encoding="utf-8"))
            self._ai_api_url = config.get("ai_api_url", "https://api.deepseek.com")
            self._ai_api_key = config.get("ai_api_key")
            self._ai_model = config.get("ai_model", "deepseek-v4-flash")
        else:
            self._ai_api_url = None
            self._ai_api_key = None
            self._ai_model = None
        
        return self._ai_api_key
    
    async def match_by_semantic(
        self,
        product_name: str,
        product_description: str | None = None,
        product_name_ru: str | None = None,
    ) -> SemanticMatchResult | None:
        """通过语义匹配类目 - 简化方案.
        
        核心思路：
        1. 预定义常见类目列表（type_id: type_name）
        2. AI 直接从中选择最合适的
        3. 精确匹配返回结果
        """
        
        # 预定义常见类目映射（手动维护高质量列表）
        COMMON_TYPES = {
            # 宠物用品
            95238: "Игрушка для животных",
            95249: "Расческа для животных",
            95247: "Полотенце для животных",
            95240: "Когтеточка",
            95203: "Лежак для животных",
            95189: "Миска для животных",
            95191: "Поилка для животных",
            97667: "Игровой комплекс для животных",
            95182: "Шампунь для животных",
            95157: "Влажные салфетки для животных",
            # 服装
            93236: "Топ",
            93150: "Майка",
            93221: "Костюм спортивный",
            93244: "Футболка",
            93148: "Брюки",
            93151: "Платье",
            # 美妆
            93443: "Румяна",
            93429: "Помада",
            93419: "Тушь для ресниц",
            93427: "Тени для век",
            93409: "Тональная основа",
            # 睡眠家居
            94295: "Маска для сна",
            92618: "Подушка",
            92620: "Одеяло",
            98411: "Постельное белье",
        }
        
        # 构建 prompt
        type_list = [f"{tid}: {tname}" for tid, tname in COMMON_TYPES.items()]
        
        prompt = f'''商品: {product_name}

请从以下 Ozon 类目中选择最合适的一个:
{chr(10).join(type_list)}

只输出类目的 type_id 数字，不要解释。'''

        # 调用 AI
        import httpx
        
        if not self._get_ai_client():
            return None
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._ai_api_url}/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._ai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "deepseek-v4-flash",
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                        "max_tokens": 20,
                    }
                )
                
                if resp.status_code == 200:
                    data = resp.json()
                    message = data.get("choices", [{}])[0].get("message", {})
                    # DS V4: 优先用 reasoning_content（推理内容）
                    reasoning = message.get("reasoning_content", "")
                    content = message.get("content", "")
                    
                    # 合并两者，找数字
                    combined = reasoning + content
                    
                    # 解析 type_id
                    import re
                    match = re.search(r'\b(95\d{3}|97\d{5}|93\d{3}|92\d{3})\b', combined)  # 匹配 Ozon type_id 格式
                    if match:
                        type_id = int(match.group())
                        
                        if type_id in COMMON_TYPES:
                            # 加载完整类目信息
                            types = self._load_type_index()
                            for t in types:
                                if t.type_id == type_id:
                                    return SemanticMatchResult(
                                        type_id=t.type_id,
                                        type_name=t.type_name,
                                        category_id=t.category_id,
                                        category_name=t.category_name,
                                        category_path=t.category_path,
                                        similarity_score=1.0,
                                        match_reason=f"AI选择: {t.type_name}",
                                    )
        
        except Exception as e:
            logger.warning(f"AI 选择失败: {e}")
        
        return None
    
    def _filter_candidates(self, types: list[TypeInfo], name: str, name_ru: str | None) -> list[TypeInfo]:
        """粗筛候选类目."""
        
        # 判断是否宠物用品
        is_pet = any(kw in name.lower() for kw in ["宠物", "猫", "狗", "猫咪", "狗狗", "逗猫", "猫抓", "宠物用"])
        
        # 宠物类目的主类目 ID
        PET_CATEGORY_ID = 17027487  # Товары для животных
        
        candidates = []
        
        for t in types:
            if is_pet:
                # 宠物用品：只保留宠物主类目下的
                # 检查 category_path 是否包含宠物主类目名
                if "Товары для животных" not in t.category_path:
                    continue
            else:
                # 非宠物用品：排除宠物类目
                if "Товары для животных" in t.category_path:
                    continue
            
            candidates.append(t)
        
        # 限制数量
        if len(candidates) > 100:
            candidates = candidates[:100]
        
        return candidates
    
    async def _ai_select_best(
        self,
        name: str,
        description: str | None,
        name_ru: str | None,
        candidates: list[TypeInfo],
    ) -> SemanticMatchResult | None:
        """让 AI 从候选中选择最合适的类目."""
        
        if not self._get_ai_client():
            return None
        
        import httpx
        
        # 构建候选列表（简化格式）
        candidate_names = [t.type_name for t in candidates[:50]]
        
        prompt = f'''商品 "{name}" 在 Ozon 应该归类到哪个类目？

可选类目: {', '.join(candidate_names)}

只输出类目名称，不要解释。'''

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._ai_api_url}/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._ai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "deepseek-chat",
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                        "max_tokens": 50,
                    }
                )
                
                if resp.status_code == 200:
                    data = resp.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                    
                    # 在候选中查找匹配的类目名
                    for t in candidates:
                        if t.type_name.lower() == content.lower():
                            return SemanticMatchResult(
                                type_id=t.type_id,
                                type_name=t.type_name,
                                category_id=t.category_id,
                                category_name=t.category_name,
                                category_path=t.category_path,
                                similarity_score=1.0,
                                match_reason=f"AI选择: {t.type_name}",
                            )
                        # 部分匹配
                        elif content.lower() in t.type_name.lower() or t.type_name.lower() in content.lower():
                            return SemanticMatchResult(
                                type_id=t.type_id,
                                type_name=t.type_name,
                                category_id=t.category_id,
                                category_name=t.category_name,
                                category_path=t.category_path,
                                similarity_score=0.8,
                                match_reason=f"AI选择(部分匹配): {t.type_name}",
                            )
        
        except Exception as e:
            logger.warning(f"AI 选择失败: {e}")
        
        return None
    
    async def _ai_analyze_product(
        self,
        name: str,
        description: str | None,
        name_ru: str | None,
    ) -> dict:
        """AI 分析商品."""
        
        if not self._get_ai_client():
            # 无 AI，简单返回
            return {
                "product_type": name.split()[0] if name else "",
                "usage": None,
                "target": "未知",
                "keywords_ru": [],
                "category_guess": None,
            }
        
        import httpx
        
        prompt = f"""商品名称: {name}
描述: {(description or "")[:100]}

从以下 Ozon 类目中选择最合适的一个（只输出一个名称）：
Игрушка для животных, Когтеточка, Расческа для животных, Полотенце для животных, Миска для животных, Поилка для животных, Игровой комплекс для животных, Лежанка для животных, Топ, Майка, Костюм спортивный, Футболка, Маска для сна, Подушка, Румяна, Помада, Тени для век

只输出类目名称，不要解释。"""

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._ai_api_url}/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._ai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "deepseek-chat",
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                        "max_tokens": 100,
                    }
                )
                
                if resp.status_code == 200:
                    data = resp.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    
                    # 解析类目名称（逗号分隔）
                    keywords = [k.strip() for k in content.split(",") if k.strip()]
                    
                    return {
                        "product_type": name.split()[0] if name else "",
                        "keywords_ru": keywords[:3],
                        "category_guess": keywords[0] if keywords else None,
                        "target": "宠物" if any(kw in name.lower() for kw in ["宠物", "猫", "狗"]) else "人",
                    }
        
        except Exception as e:
            logger.warning(f"AI 分析失败: {e}")
        
        return None
    
    async def _generate_russian_search_terms(self, analysis: dict, name_ru: str | None) -> list[str]:
        """生成俄语搜索词."""
        
        terms = []
        
        # 从分析结果提取
        if analysis.get("keywords_ru"):
            terms.extend(analysis["keywords_ru"])
        
        # 如果有俄语名称，提取关键词
        if name_ru:
            # 简单分词，取前几个词
            words = name_ru.split()[:5]
            terms.extend([w for w in words if len(w) > 3])
        
        # 去重
        return list(set(terms))
    
    def _search_in_types(self, search_terms: list[str], analysis: dict) -> list[SemanticMatchResult]:
        """在类目树中搜索匹配."""
        
        types = self._load_type_index()
        
        results = []
        
        target = analysis.get("target", "")
        is_pet = target in ["宠物", "猫", "狗", "通用宠物"]
        
        for t in types:
            # 计算相似度分数
            score = self._calculate_similarity(
                type_name=t.type_name,
                search_terms=search_terms,
                is_pet_category="животных" in " ".join(t.category_path).lower(),
                is_pet_product=is_pet,
            )
            
            if score > 0.5:  # 提高阈值
                results.append(SemanticMatchResult(
                    type_id=t.type_id,
                    type_name=t.type_name,
                    category_id=t.category_id,
                    category_name=t.category_name,
                    category_path=t.category_path,
                    similarity_score=score,
                    match_reason=f"搜索词匹配: {search_terms[:3]}",
                ))
        
        # 按分数排序
        results.sort(key=lambda x: x.similarity_score, reverse=True)
        
        return results[:10]  # 返回前10个
    
    def _calculate_similarity(
        self,
        type_name: str,
        search_terms: list[str],
        is_pet_category: bool,
        is_pet_product: bool,
    ) -> float:
        """计算相似度分数."""
        
        type_lower = type_name.lower()
        
        score = 0.0
        
        # 1. 精确匹配（最高分）
        for term in search_terms:
            term_lower = term.lower()
            if term_lower == type_lower:
                score += 1.0
            elif term_lower in type_lower:
                score += 0.5
            elif type_lower in term_lower:
                score += 0.4
            # 部分匹配（单词匹配）
            else:
                # 将俄语词拆分
                type_words = type_lower.split()
                term_words = term_lower.split()
                for tw in type_words:
                    for tew in term_words:
                        if tw == tew:
                            score += 0.3
                        elif tw in tew or tew in tw:
                            score += 0.2
        
        # 2. 宠物类目过滤
        if is_pet_product and not is_pet_category:
            score *= 0.3  # 非宠物类目降权
        elif not is_pet_product and is_pet_category:
            score *= 0.3  # 宠物类目降权
        
        return min(score, 1.0)
