# -*- coding: utf-8 -*-
"""
俄语类目名直索匹配器
====================

核心思路：
1. 构建俄语类目名索引（覆盖全部 7416 个 type）
2. AI 分析商品 → 直接输出俄语类目名（非翻译）
3. 在索引中模糊搜索匹配

优势：
- 无翻译损失：AI 直接用俄语思维输出类目名
- 全量覆盖：不需要手动维护映射表
- 准确率高：语义匹配而非关键词匹配
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger("services.russian_category_index")


@dataclass
class TypeInfo:
    """类目类型信息."""
    type_id: int
    type_name: str
    category_id: int
    category_name: str
    category_path: list[str]
    type_name_words: set[str]  # 预分词


class RussianCategoryIndex:
    """俄语类目名索引匹配器."""
    
    def __init__(self, category_tree_path: str | Path = "data/ozon_metadata/category_tree.json"):
        self.category_tree_path = Path(category_tree_path)
        self._type_by_id: dict[int, TypeInfo] = {}
        self._type_index: list[TypeInfo] = []
        self._word_index: dict[str, list[int]] = {}  # word -> [type_id, ...]
        self._ai_api_url: str | None = None
        self._ai_api_key: str | None = None
        
    def build_index(self) -> int:
        """构建索引，返回 type 数量."""
        if self._type_index:
            return len(self._type_index)
        
        if not self.category_tree_path.exists():
            logger.warning(f"类目树文件不存在: {self.category_tree_path}")
            return 0
        
        tree = json.loads(self.category_tree_path.read_text(encoding="utf-8"))
        
        def extract_types(nodes: list[dict], path: list[str] = [], parent_category_id: int | None = None):
            for node in nodes:
                category_id = node.get("description_category_id") or parent_category_id
                category_name = node.get("category_name", "")
                current_path = path + [category_name] if category_name else path
                
                # 提取 type
                type_id = node.get("type_id")
                type_name = node.get("type_name", "")
                
                if type_id and type_name:
                    # 预分词（俄语小写）
                    words = self._tokenize_russian(type_name)
                    
                    info = TypeInfo(
                        type_id=type_id,
                        type_name=type_name,
                        category_id=category_id or 0,
                        category_name=category_name,
                        category_path=current_path,
                        type_name_words=words,
                    )
                    
                    self._type_index.append(info)
                    self._type_by_id[type_id] = info
                    
                    # 构建倒排索引
                    for word in words:
                        if word not in self._word_index:
                            self._word_index[word] = []
                        self._word_index[word].append(type_id)
                
                # 递归处理子节点
                children = node.get("children", [])
                if children:
                    extract_types(children, current_path, category_id)
        
        extract_types(tree.get("categories", []))
        
        logger.info(f"索引构建完成: {len(self._type_index)} 个 type, {len(self._word_index)} 个词")
        
        return len(self._type_index)
    
    def _tokenize_russian(self, text: str) -> set[str]:
        """俄语分词（简单空格分词 + 小写）."""
        # 提取俄语单词和数字
        words = re.findall(r'[а-яё0-9]+', text.lower())
        return set(words)
    
    def _get_ai_config(self) -> bool:
        """获取 AI 配置."""
        if self._ai_api_key:
            return True
        
        config_path = Path("data/module_test_config.json")
        if config_path.exists():
            config = json.loads(config_path.read_text(encoding="utf-8"))
            self._ai_api_url = config.get("ai_api_url", "https://api.ds.com")
            self._ai_api_key = config.get("ai_api_key")
            return bool(self._ai_api_key)
        
        return False
    
    async def match_by_ai(
        self,
        product_name: str,
        product_description: str | None = None,
        product_name_ru: str | None = None,
    ) -> tuple[int, str] | None:
        """
        AI 直接输出俄语类目名匹配.
        
        返回: (type_id, type_name) 或 None
        """
        
        if not self._type_index:
            self.build_index()
        
        if not self._get_ai_config():
            logger.warning("AI 配置未找到")
            return None
        
        # 构建 prompt - 提供丰富示例帮助 AI 理解
        examples = """
示例映射:
宠物玩具 → Игрушка для животных
宠物毛巾 → Полотенце для животных
宠物梳子 → Расческа для животных
猫抓板 → Когтеточка
瑜伽服 → Костюм спортивный
运动背心 → Топ
眼罩 → Маска для сна
腮红 → Румяна
口红 → Помада
粉底 → Тональная основа
枕头 → Подушка
袜子 → Носки
笔记本 → Блокнот
钥匙扣挂件 → Брелок
包包 → Сумка
"""
        
        prompt = f'''任务: 将商品名称映射到 Ozon 俄语类目名

{examples}

商品: {product_name}
{f"描述: {product_description[:100]}" if product_description else ""}
{f"俄语名: {product_name_ru}" if product_name_ru else ""}

输出规则:
1. 参考示例，选择最相似的类目
2. 只输出俄语类目名（如: Игрушка для животных）
3. 不要输出翻译过程，只输出最终结果

输出:'''

        import httpx
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._ai_api_url}/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._ai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "deepseek-chat",  # 使用普通对话模型而非推理模型
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.1,
                        "max_tokens": 50,
                    }
                )
                
                if resp.status_code != 200:
                    logger.warning(f"AI 调用失败: {resp.status_code}")
                    return None
                
                data = resp.json()
                choice = data.get("choices", [{}])[0]
                message = choice.get("message", {})
                
                # 优先使用 content，其次 reasoning_content
                content = message.get("content", "") or message.get("reasoning_content", "")
                content = content.strip()
                
                logger.info(f"商品: {product_name[:40]}")
                logger.info(f"AI 输出俄语类目名: {content}")
                
                if not content:
                    logger.warning(f"AI 返回空内容: message keys = {list(message.keys())}")
                    return None
                
                logger.info(f"AI 输出俄语类目名: {content}")
                
                # 在索引中搜索匹配
                return self._fuzzy_search_type(content)
                
        except Exception as e:
            logger.error(f"AI 匹配失败: {e}")
            return None
    
    def _fuzzy_search_type(self, russian_name: str) -> tuple[int, str] | None:
        """在索引中模糊搜索类目 - 优先完全匹配和短类目名."""
        
        russian_lower = russian_name.lower().strip()
        
        # 1. 先尝试完全匹配
        for info in self._type_index:
            if info.type_name.lower() == russian_lower:
                logger.info(f"完全匹配: {russian_name} → {info.type_name}")
                return (info.type_id, info.type_name)
        
        # 2. 尝试子串匹配，优先选择类目名最短的
        substring_matches = []
        for info in self._type_index:
            if russian_lower in info.type_name.lower() or info.type_name.lower() in russian_lower:
                substring_matches.append(info)
        
        if substring_matches:
            # 按类目名长度排序，优先选择最短的（更通用）
            substring_matches.sort(key=lambda x: len(x.type_name))
            best = substring_matches[0]
            logger.info(f"子串匹配: {russian_name} → {best.type_name} (共 {len(substring_matches)} 个候选)")
            return (best.type_id, best.type_name)
        
        # 3. 分词匹配
        query_words = self._tokenize_russian(russian_name)
        
        if not query_words:
            logger.warning(f"未找到匹配: {russian_name}")
            return None
        
        # 统计每个 type 的匹配词数
        match_scores: dict[int, int] = {}
        
        for word in query_words:
            if word in self._word_index:
                for type_id in self._word_index[word]:
                    match_scores[type_id] = match_scores.get(type_id, 0) + 1
        
        if match_scores:
            # 找匹配词数最多的，如果有多个则选最短的
            max_score = max(match_scores.values())
            best_matches = [tid for tid, score in match_scores.items() if score == max_score]
            
            # 按类目名长度排序
            best_matches.sort(key=lambda tid: len(self._type_by_id[tid].type_name))
            best_type_id = best_matches[0]
            best_info = self._type_by_id[best_type_id]
            
            logger.info(f"分词匹配: {russian_name} → {best_info.type_name} (匹配 {max_score} 词)")
            return (best_type_id, best_info.type_name)
        
        logger.warning(f"未找到匹配: {russian_name}")
        return None
    
    def search_by_keywords(self, keywords: list[str]) -> list[TypeInfo]:
        """通过关键词搜索类目."""
        
        if not self._type_index:
            self.build_index()
        
        results = []
        
        for kw in keywords:
            kw_words = self._tokenize_russian(kw)
            
            for info in self._type_index:
                # 检查是否包含任意关键词
                if kw_words & info.type_name_words:
                    if info not in results:
                        results.append(info)
        
        return results
    
    def get_type_info(self, type_id: int) -> TypeInfo | None:
        """获取 type 信息."""
        if not self._type_by_id:
            self.build_index()
        
        return self._type_by_id.get(type_id)
    
    def get_stats(self) -> dict:
        """获取索引统计."""
        return {
            "total_types": len(self._type_index),
            "total_words": len(self._word_index),
            "categories": len(set(info.category_id for info in self._type_index)),
        }