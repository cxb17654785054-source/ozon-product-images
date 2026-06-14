# -*- coding: utf-8 -*-
"""
Ozon 自动类目匹配系统
=====================
智能匹配1688商品到Ozon类目，带AI验证层防止错误匹配。

流程:
1. 关键词提取 → 从商品名称/描述提取关键特征
2. 规则匹配 → 基于词典和规则快速筛选候选类目
3. AI验证 → Claude验证匹配结果是否合理
4. 返回最佳匹配 + 置信度

核心原则:
- 宁可返回低置信度让人工审核，不要返回错误的高置信度
- AI必须验证"这个商品真的属于这个类目吗"
- 保留审计日志用于后续优化
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.services.ozon_category_metadata import DEFAULT_CACHE_DIR, validate_category_type_pair

logger = logging.getLogger("services.ozon_category_matcher")

# ─── 数据结构 ─────────────────────────────────────────────────────

@dataclass
class CategoryCandidate:
    """类目候选"""
    category_id: int
    category_name: str
    type_id: int
    type_name: str
    category_path: list[str]  # ["Товары для животных", "Игрушки для животных"]
    confidence: float  # 0.0 - 1.0
    match_reasons: list[str] = field(default_factory=list)
    warning_flags: list[str] = field(default_factory=list)
    category_type_validation: dict = field(default_factory=dict)


@dataclass
class CategoryMatchResult:
    """类目匹配结果"""
    success: bool
    best_match: CategoryCandidate | None = None
    all_candidates: list[CategoryCandidate] = field(default_factory=list)
    ai_validation: dict = field(default_factory=dict)
    error: str = ""
    warnings: list[str] = field(default_factory=list)


# ─── 类目匹配规则 ───────────────────────────────────────────────────

# 关键词 → 类目映射 (高精度规则)
CATEGORY_KEYWORD_RULES = {
    # 宠物用品
    "宠物玩具": {
        "keywords_cn": ["宠物玩具", "猫玩具", "狗玩具", "逗猫棒", "猫抓板", "宠物球"],
        "keywords_ru": ["игрушка для животных", "игрушка для кошек", "игрушка для собак"],
        "category_id": 17028968,
        "type_id": 97667,
        "type_name": "Игровой комплекс для животных",
        "path": ["Товары для животных", "Товар для ухода за животными"],
    },
    "猫抓板": {
        "keywords_cn": ["猫抓板", "猫爬架", "猫磨爪", "瓦楞纸猫抓板"],
        "keywords_ru": ["когтеточка", "когтеточка для кошек"],
        "category_id": 17028968,
        "type_id": 970915373,  # Когтеточка
        "type_name": "Когтеточка",
        "path": ["Товары для животных", "Товар для ухода за животными"],
    },
    "宠物喂食器": {
        "keywords_cn": ["宠物喂食器", "自动喂食器", "猫喂食器", "狗喂食器"],
        "keywords_ru": ["кормушка автоматическая", "кормушка для кошек", "кормушка для собак"],
        "category_id": 17028968,
        "type_id": 95166,  # Автоматическая кормушка
        "type_name": "Автоматическая кормушка для животных",
        "path": ["Товары для животных", "Товар для ухода за животными"],
    },
    "宠物饮水机": {
        "keywords_cn": ["宠物饮水机", "猫咪饮水机", "狗饮水机", "自动饮水器"],
        "keywords_ru": ["поилка автоматическая", "поилка для кошек", "фонтан для воды"],
        "category_id": 17028968,
        "type_id": 95170,  # Автоматическая поилка
        "type_name": "Автоматическая поилка для животных",
        "path": ["Товары для животных", "Товар для ухода за животными"],
    },
    "宠物窝": {
        "keywords_cn": ["猫窝", "狗窝", "宠物床", "宠物垫", "猫床", "狗床"],
        "keywords_ru": ["лежанка", "домик для кошек", "домик для собак", "кровать для животных"],
        "category_id": 17028968,
        "type_id": 95240,  # Домик
        "type_name": "Домик",
        "path": ["Товары для животных", "Товар для ухода за животными"],
    },
    "宠物包": {
        "keywords_cn": ["宠物包", "猫包", "狗包", "航空箱", "宠物笼"],
        "keywords_ru": ["переноска", "переноска для кошек", "переноска для собак", "клетка"],
        "category_id": 17028968,
        "type_id": 95246,  # Клетка для животных
        "type_name": "Клетка для животных",
        "path": ["Товары для животных", "Товар для ухода за животными"],
    },
    "宠物碗": {
        "keywords_cn": ["宠物碗", "猫碗", "狗碗", "食盆", "水盆"],
        "keywords_ru": ["миска", "миска для кошек", "миска для собак"],
        "category_id": 17028968,
        "type_id": 95244,  # Миска для животных
        "type_name": "Миска для животных",
        "path": ["Товары для животных", "Товар для ухода за животными"],
    },

    # 儿童玩具 (注意：这是容易混淆的类目！)
    "儿童玩具": {
        "keywords_cn": ["儿童玩具", "小孩玩具", "婴儿玩具", "幼儿玩具", "益智玩具", "积木", "早教玩具"],
        "keywords_ru": ["игрушка детская", "игрушка для детей", "детские игрушки", "развивающие игрушки"],
        "category_id": 17028973,  # Игрушки
        "type_id": None,  # 需要根据具体玩具类型确定
        "type_name": "",  # 需要动态确定
        "path": ["Игрушки"],
        "warning": "儿童玩具类目，请确保不是宠物玩具！",
    },

    # 服装
    "女装": {
        "keywords_cn": ["女装", "女士", "女款", "女性"],
        "keywords_ru": ["женская одежда", "для женщин"],
        "category_id": 17027982,  # Одежда
        "type_id": None,
        "type_name": "",
        "path": ["Одежда и обувь", "Одежда"],
    },
    "男装": {
        "keywords_cn": ["男装", "男士", "男款", "男性"],
        "keywords_ru": ["мужская одежда", "для мужчин"],
        "category_id": 17027982,
        "type_id": None,
        "type_name": "",
        "path": ["Одежда и обувь", "Одежда"],
    },

    # 家居
    "收纳": {
        "keywords_cn": ["收纳盒", "收纳箱", "整理箱", "储物盒"],
        "keywords_ru": ["органайзер", "короб для хранения", "контейнер"],
        "category_id": 17028621,  # Дом
        "type_id": None,
        "type_name": "",
        "path": ["Дом и сад", "Товары для дома"],
    },

    # 电子产品
    "手机配件": {
        "keywords_cn": ["手机壳", "手机膜", "充电器", "数据线"],
        "keywords_ru": ["чехол для телефона", "зарядка", "кабель"],
        "category_id": 17027949,  # Аксессуары для телефонов
        "type_id": None,
        "type_name": "",
        "path": ["Электроника", "Аксессуары для телефонов"],
    },
}

# 易混淆类目对照表
CONFUSABLE_CATEGORIES = {
    "宠物玩具 vs 儿童玩具": {
        "pet_indicators": ["猫", "狗", "宠物", "猫抓", "逗猫", "宠物用", "для кошек", "для собак", "для животных"],
        "child_indicators": ["儿童", "小孩", "婴儿", "幼儿", "детский", "для детей", "ребенок"],
        "default": "pet",  # 默认倾向宠物玩具
    },
    "宠物窝 vs 人用床品": {
        "pet_indicators": ["猫窝", "狗窝", "宠物床", "宠物垫", "для кошек", "для собак"],
        "human_indicators": ["单人床", "双人床", "枕头", "被子", "для сна"],
        "default": "pet",
    },
}


# ─── 核心匹配逻辑 ───────────────────────────────────────────────────

class OzonCategoryMatcher:
    """Ozon类目智能匹配器"""

    def __init__(
        self,
        ozon_client: Any = None,
        ai_client: Any = None,
        metadata_cache_dir: Path | str = DEFAULT_CACHE_DIR,
    ):
        self.ozon_client = ozon_client
        self.ai_client = ai_client
        self.metadata_cache_dir = Path(metadata_cache_dir)
        self._category_tree: list[dict] = []

    async def load_category_tree(self) -> list[dict]:
        """加载Ozon类目树"""
        if self._category_tree:
            return self._category_tree

        if self.ozon_client:
            result = await self.ozon_client._post('v1/description-category/tree', {})
            cats = result.get('result', [])
            if isinstance(cats, list):
                self._category_tree = cats
                return self._category_tree

        return []

    def match_by_keywords(
        self,
        name_cn: str = "",
        name_ru: str = "",
        description: str = "",
    ) -> list[CategoryCandidate]:
        """基于关键词匹配类目"""
        candidates = []
        text_cn = (name_cn + " " + description).lower()
        text_ru = (name_ru + " " + description).lower()

        for rule_name, rule in CATEGORY_KEYWORD_RULES.items():
            score = 0.0
            matched_keywords = []

            # 中文关键词匹配
            for kw in rule.get("keywords_cn", []):
                if kw.lower() in text_cn:
                    score += 0.3
                    matched_keywords.append(f"CN:{kw}")

            # 俄语关键词匹配
            for kw in rule.get("keywords_ru", []):
                if kw.lower() in text_ru:
                    score += 0.4
                    matched_keywords.append(f"RU:{kw}")

            if score > 0:
                candidate = CategoryCandidate(
                    category_id=rule["category_id"],
                    category_name=rule.get("path", [""])[0] if rule.get("path") else "",
                    type_id=rule.get("type_id"),
                    type_name=rule.get("type_name", ""),
                    category_path=rule.get("path", []),
                    confidence=min(score, 1.0),
                    match_reasons=matched_keywords,
                )

                # 添加警告
                if rule.get("warning"):
                    candidate.warning_flags.append(rule["warning"])

                candidates.append(candidate)

        # 按置信度排序
        candidates.sort(key=lambda x: x.confidence, reverse=True)
        return candidates

    def check_confusable(
        self,
        candidates: list[CategoryCandidate],
        text_cn: str,
        text_ru: str,
    ) -> list[CategoryCandidate]:
        """检查易混淆类目"""
        text = (text_cn + " " + text_ru).lower()

        for candidate in candidates:
            for conf_name, conf_rule in CONFUSABLE_CATEGORIES.items():
                # 检查是否命中混淆规则
                pet_indicators = conf_rule.get("pet_indicators", [])
                child_indicators = conf_rule.get("child_indicators", conf_rule.get("human_indicators", []))

                pet_hits = sum(1 for ind in pet_indicators if ind.lower() in text)
                child_hits = sum(1 for ind in child_indicators if ind.lower() in text)

                if pet_hits > 0 or child_hits > 0:
                    if pet_hits > child_hits:
                        # 确认是宠物类
                        candidate.match_reasons.append(f"确认:宠物指标({pet_hits}个)")
                    elif child_hits > pet_hits:
                        # 可能是错误匹配
                        candidate.warning_flags.append(f"⚠️ 混淆风险: 发现{child_hits}个{conf_name.split(' vs ')[1]}指标")
                    else:
                        # 无法判断，使用默认
                        if conf_rule.get("default") == "pet":
                            candidate.match_reasons.append("默认:宠物类")
                        else:
                            candidate.warning_flags.append("⚠️ 无法区分类目，建议人工审核")

        return candidates

    def filter_invalid_category_type_pairs(self, candidates: list[CategoryCandidate]) -> list[CategoryCandidate]:
        """Drop candidates proven invalid by official metadata or real Ozon import evidence."""
        valid_candidates: list[CategoryCandidate] = []
        for candidate in candidates:
            if not candidate.category_id or not candidate.type_id:
                candidate.warning_flags.append("缺少 description_category_id/type_id，必须人工选择")
                continue

            validation = validate_category_type_pair(
                candidate.category_id,
                candidate.type_id,
                cache_dir=self.metadata_cache_dir,
            )
            candidate.category_type_validation = validation
            if validation.get("valid") and validation.get("verified"):
                valid_candidates.append(candidate)
                continue

            error_code = validation.get("error_code") or "category_type_pair_invalid"
            candidate.warning_flags.append(f"Ozon类目/type校验失败:{error_code}")
            candidate.confidence = 0.0

        return valid_candidates

    async def validate_with_ai(
        self,
        candidate: CategoryCandidate,
        product_info: dict,
    ) -> dict:
        """使用AI验证类目匹配是否正确

        核心逻辑：
        1. 检查是否命中易混淆类目（宠物玩具 vs 儿童玩具）
        2. 使用AI判断商品真实用途
        3. 防止错误的高置信度匹配
        """
        if not self.ai_client:
            return {"validated": True, "reason": "AI client not configured, skip validation"}

        # 检查是否是易混淆类目
        is_pet_toy_category = candidate.category_id == 17028968 and candidate.type_id == 95238
        is_child_toy_category = candidate.category_id == 17028973

        # 构建验证提示
        prompt = f"""你是Ozon平台类目审核专家。请验证以下商品的类目匹配是否正确。

【商品信息】
中文名称: {product_info.get('name_cn', '')}
俄语名称: {product_info.get('name_ru', '')}
描述片段: {product_info.get('description', '')[:500]}
来源类目: {product_info.get('source_category', '')}

【匹配结果】
Ozon类目路径: {' > '.join(candidate.category_path)}
类目ID: {candidate.category_id}
类型: {candidate.type_name}
类型ID: {candidate.type_id}
匹配置信度: {candidate.confidence:.2%}

【验证重点】
1. 该商品是否真的属于匹配的类目？
2. 是否存在类目混淆风险？
   - 宠物玩具 (Товары для животных > Игрушка для животных)
   - 儿童玩具 (Игрушки)
   - 宠物窝 vs 人用床品
   - 宠物碗 vs 人用餐具

【判断规则】
- 如果商品名称包含"猫"、"狗"、"宠物"、"для кошек"、"для собак"，应归类为宠物用品
- 如果商品名称包含"儿童"、"小孩"、"детский"、"для детей"，应归类为儿童用品
- 宠物玩具特征: 逗猫、磨爪、互动、发声、球类、老鼠形状
- 儿童玩具特征: 益智、学习、早教、积木、娃娃

请用JSON格式回答:
{{"verdict": "correct/incorrect/uncertain", "reason": "判断原因", "suggested_type": "建议类型(如果错误)", "confidence": 0.0-1.0}}
"""

        try:
            # 调用AI验证
            if hasattr(self.ai_client, 'chat'):
                response = await self.ai_client.chat(prompt)
            elif hasattr(self.ai_client, 'chat_completion'):
                response = await self.ai_client.chat_completion([{"role": "user", "content": prompt}])
            else:
                return {"validated": True, "reason": "AI client method not supported"}

            result = parse_json(response)

            # 解析结果
            verdict = result.get("verdict", "uncertain")
            reason = result.get("reason", "")
            suggested_type = result.get("suggested_type", "")
            ai_confidence = result.get("confidence", 0.5)

            # 如果AI判定错误，降低置信度
            if verdict == "incorrect":
                return {
                    "validated": False,
                    "verdict": "incorrect",
                    "reason": reason,
                    "suggested_type": suggested_type,
                    "confidence": ai_confidence,
                }
            elif verdict == "uncertain":
                return {
                    "validated": True,
                    "verdict": "uncertain",
                    "reason": reason,
                    "confidence": ai_confidence,
                    "needs_review": True,
                }
            else:
                return {
                    "validated": True,
                    "verdict": "correct",
                    "reason": reason,
                    "confidence": ai_confidence,
                }

        except Exception as e:
            logger.warning(f"AI验证失败: {e}")
            return {"validated": True, "reason": f"AI验证异常: {e}", "fallback": True}

    async def match(
        self,
        name_cn: str = "",
        name_ru: str = "",
        description: str = "",
        source_category: str = "",
        validate: bool = True,
    ) -> CategoryMatchResult:
        """
        主入口：匹配商品到Ozon类目

        Args:
            name_cn: 中文名称
            name_ru: 俄语名称
            description: 商品描述
            source_category: 1688来源类目
            validate: 是否启用AI验证

        Returns:
            CategoryMatchResult
        """
        # 1. 关键词匹配
        candidates = self.match_by_keywords(name_cn, name_ru, description)

        if not candidates:
            return CategoryMatchResult(
                success=False,
                error="无法匹配到任何类目",
                warnings=["请检查商品名称是否包含有效关键词"],
            )

        # 2. 检查易混淆类目
        candidates = self.check_confusable(candidates, name_cn + " " + source_category, name_ru)

        # 3. 官方元数据/真实导入否定证据校验
        original_candidates = candidates
        candidates = self.filter_invalid_category_type_pairs(candidates)
        if not candidates:
            rejected_codes = [
                c.category_type_validation.get("error_code")
                for c in original_candidates
                if c.category_type_validation.get("error_code")
            ]
            return CategoryMatchResult(
                success=False,
                all_candidates=original_candidates[:3],
                error="所有候选类目/type 均未通过 Ozon 官方元数据或真实导入证据校验",
                warnings=list(dict.fromkeys(rejected_codes)),
            )

        # 4. 选择最佳候选
        best = candidates[0]

        # 5. AI验证 (如果启用)
        ai_result = {}
        if validate and self.ai_client:
            product_info = {
                "name_cn": name_cn,
                "name_ru": name_ru,
                "description": description,
                "source_category": source_category,
            }
            ai_result = await self.validate_with_ai(best, product_info)

            # 如果AI判定错误，尝试其他候选
            if ai_result.get("verdict") == "incorrect":
                best.warning_flags.append("AI判定:类目错误")
                best.confidence *= 0.5

                # 尝试第二个候选
                if len(candidates) > 1:
                    second = candidates[1]
                    second_ai = await self.validate_with_ai(second, product_info)
                    if second_ai.get("verdict") == "correct":
                        best = second
                        ai_result = second_ai
            elif ai_result.get("verdict") == "uncertain":
                best.warning_flags.append("AI判定:需要人工审核")
                best.confidence = min(best.confidence, 0.6)

        # 6. 低置信度警告
        if best.confidence < 0.5:
            best.warning_flags.append(f"低置信度匹配({best.confidence:.0%})，建议人工审核")

        # 7. 构建结果
        return CategoryMatchResult(
            success=True,
            best_match=best,
            all_candidates=candidates[:3],  # 返回前3个候选
            ai_validation=ai_result if validate else {},
            warnings=best.warning_flags,
        )

    def get_category_attributes(
        self,
        category_id: int,
        type_id: int,
    ) -> dict:
        """获取类目必填属性"""
        # 这里可以从缓存的元数据中获取
        # 暂时返回模拟数据
        return {
            "required": [],
            "optional": [],
        }


# ─── 辅助函数 ─────────────────────────────────────────────────────

def parse_json(text: str) -> dict:
    """从文本中提取JSON"""
    import json
    match = re.search(r'\{[^{}]*\}', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return {}
