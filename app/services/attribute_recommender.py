# -*- coding: utf-8 -*-
"""
Ozon 属性推荐系统
=====================================
Phase 1 — 属性先行

核心原则:
  1. 属性搜索权重 > 描述权重
  2. 属性值应与标题"语义互补"，不重复标题已有词
  3. 利用复合属性值嵌入长尾关键词
  4. 可筛选属性(фильтруемые)必须优先填满

流程:
  竞品TOP10 → 属性频次统计 → 品类模板匹配 → 3条铁律优化 → 输出
"""

import sys
import os
import re
import json
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger("services.attribute_recommender")


@dataclass
class AttributeSuggestion:
    """单个属性建议"""
    name: str                      # 属性名 (俄语, e.g. "Цвет", "Материал")
    suggested_value: str           # 建议值 (e.g. "матовый белый")
    alternatives: List[str] = field(default_factory=list)  # 备选值
    priority: str = "recommended"  # required/recommended/optional
    is_filterable: bool = False    # 是否可被买家筛选
    confidence: str = "medium"     # high/medium/low
    source: str = ""               # 数据来源


@dataclass
class AttributeRecommendation:
    """属性推荐结果"""
    category: str
    product_name: str
    required_attributes: List[AttributeSuggestion] = field(default_factory=list)
    recommended_attributes: List[AttributeSuggestion] = field(default_factory=list)
    optional_attributes: List[AttributeSuggestion] = field(default_factory=list)
    missing_required: List[str] = field(default_factory=list)  # 漏填的必填属性
    warnings: List[str] = field(default_factory=list)


# ─── 品类属性模板 ─────────────────────────────────────────
# 基于 Ozon 常见品类 + 竞品数据分析得出
# 可筛选属性标记 filterable=True

CATEGORY_ATTRIBUTES = {
    "宠物用品": {
        "required": [
            {"name": "Назначение", "filterable": True, "options": ["для кошек", "для собак", "для птиц", "для грызунов", "универсальное"]},
            {"name": "Тип", "filterable": True, "options": ["поилка", "кормушка", "лежанка", "когтеточка", "игрушка", "миска", "переноска"]},
            {"name": "Материал", "filterable": True, "options": ["пластик", "керамика", "стекло", "дерево", "текстиль", "металл", "картон", "силикон"]},
        ],
        "recommended": [
            {"name": "Цвет", "filterable": True, "options": ["белый", "черный", "серый", "розовый", "голубой", "бежевый", "коричневый"]},
            {"name": "Объем", "filterable": True, "options": []},
            {"name": "Вес", "filterable": False, "options": []},
            {"name": "Страна производства", "filterable": True, "options": ["Китай", "Россия"]},
        ],
        "optional": [
            {"name": "Особенности", "filterable": False, "options": ["водонепроницаемый", "складной", "антивандальный", "с фильтром", "тихий"]},
            {"name": "Размер", "filterable": False, "options": []},
        ]
    },
    "猫抓板": {
        "required": [
            {"name": "Назначение", "filterable": True, "options": ["для кошек"]},
            {"name": "Тип", "filterable": True, "options": ["когтеточка", "когтеточка-столбик", "когтеточка-домик", "когтеточка-лежанка", "настенная когтеточка", "угловая когтеточка"]},
            {"name": "Материал", "filterable": True, "options": ["картон", "гофрокартон", "сизаль", "джут", "ковролин", "дерево"]},
        ],
        "recommended": [
            {"name": "Форма", "filterable": True, "options": ["прямоугольная", "круглая", "угловая", "волна", "домик", "столбик"]},
            {"name": "Цвет", "filterable": True, "options": ["белый", "черный", "серый", "бежевый", "коричневый"]},
            {"name": "Складная", "filterable": False, "options": ["да", "нет"]},
            {"name": "Макс. нагрузка", "filterable": False, "options": []},
        ],
        "optional": [
            {"name": "Размер (Д×Ш×В)", "filterable": False, "options": []},
            {"name": "Страна производства", "filterable": True, "options": ["Китай", "Россия"]},
        ]
    },
    "宠物饮水机": {
        "required": [
            {"name": "Назначение", "filterable": True, "options": ["для кошек", "для собак", "для кошек и собак"]},
            {"name": "Тип", "filterable": True, "options": ["автоматическая поилка", "поилка с фильтром", "поилка-фонтан", "поилка с насосом"]},
            {"name": "Материал", "filterable": True, "options": ["пластик", "керамика", "нержавеющая сталь", "стекло"]},
        ],
        "recommended": [
            {"name": "Объем", "filterable": True, "options": ["1 л", "1.5 л", "2 л", "2.5 л", "3 л", "5 л"]},
            {"name": "Цвет", "filterable": True, "options": ["белый", "черный", "серый", "прозрачный"]},
            {"name": "Тип фильтрации", "filterable": False, "options": ["угольный фильтр", "механический фильтр", "без фильтра"]},
            {"name": "Уровень шума", "filterable": False, "options": ["тихий", "стандартный"]},
        ],
        "optional": [
            {"name": "USB-зарядка", "filterable": False, "options": ["да", "нет"]},
            {"name": "Страна производства", "filterable": True, "options": ["Китай"]},
        ]
    },
    "手机壳": {
        "required": [
            {"name": "Совместимый бренд", "filterable": True, "options": ["Apple", "Samsung", "Xiaomi", "Huawei", "Realme"]},
            {"name": "Тип", "filterable": True, "options": ["чехол-книжка", "силиконовый чехол", "бампер", "прозрачный чехол", "противоударный чехол"]},
            {"name": "Материал", "filterable": True, "options": ["силикон", "поликарбонат", "кожа", "ТПУ", "пластик"]},
        ],
        "recommended": [
            {"name": "Цвет", "filterable": True, "options": ["прозрачный", "черный", "белый", "розовый", "синий"]},
            {"name": "Совместимая модель", "filterable": True, "options": []},
            {"name": "Особенности", "filterable": False, "options": ["противоударный", "водонепроницаемый", "с подставкой", "с магнитным держателем"]},
        ],
        "optional": [
            {"name": "Страна производства", "filterable": True, "options": ["Китай"]},
        ]
    },
}

# 默认模板（未匹配到具体品类时使用）
DEFAULT_ATTRIBUTES = {
    "required": [
        {"name": "Назначение", "filterable": True, "options": []},
        {"name": "Тип", "filterable": True, "options": []},
        {"name": "Материал", "filterable": True, "options": []},
    ],
    "recommended": [
        {"name": "Цвет", "filterable": True, "options": []},
        {"name": "Вес", "filterable": False, "options": []},
        {"name": "Страна производства", "filterable": True, "options": ["Китай"]},
    ],
    "optional": [
        {"name": "Размер", "filterable": False, "options": []},
    ]
}

# ─── 竞品属性提取关键词映射 ──────────────────────────────

# 从标题中识别属性词的模式
ATTRIBUTE_PATTERNS = {
    "Цвет": [
        r"(?:бел|черн|сер|розов|голуб|зелен|красн|син|желт|фиолет|оранж|коричн|бежев|золот|серебр)",
        r"матовый", r"глянцевый", r"прозрачный",
    ],
    "Материал": [
        r"(?:пластик|керамик|стекл|дерев|металл|текстил|картон|силикон|поликарбонат|ТПУ|кож|сизал|джут|ковролин|нейлон|стал)",
        r"гофрокартон",
    ],
    "Размер": [
        r"\d+\s*[xх]\s*\d+",  # 10x20
        r"\d+\s*[xх]\s*\d+\s*[xх]\s*\d+",  # 10x20x30
        r"(?:маленьк|средн|больш|мини|компактн)",
    ],
    "Объем": [
        r"\d+[.,]?\d*\s*[лL]",
        r"\d+[.,]?\d*\s*м[лL]",
    ],
    "Вес": [
        r"\d+\s*[гG]",
        r"\d+[.,]?\d*\s*к[гG]",
    ],
}

# ─── 俄语语法辅助 ────────────────────────────────────────

# 常见词性数格修正映射
GENDER_FIXES = {
    "качественная": "качественные",  # ед→мн
    "качественный": "качественные",
    "популярная": "популярные",
    "популярный": "популярные",
    "белый": "белые",
    "черный": "черные",
    "тихий": "тихие",
    "складной": "складные",
}

# ─── 违禁词列表（用于审核预检） ──────────────────────────

FORBIDDEN_WORDS = [
    "лучший", "идеальный", "невероятный", "супер", "топ",
    "скидка", "распродажа", "только сегодня", "акция",
    "подделка", "реплика", "1:1", "копия", "оригинал",
    "бесплатно", "дешевый",
]

ANGLICISMS = [
    "кешбэк", "шопинг", "прайс", "сейл", "хит",
    "бестселлер", "премиум", "эксклюзив",
]


class AttributeRecommender:
    """
    Ozon 属性推荐系统

    用法:
        recommender = AttributeRecommender()
        result = recommender.recommend(
            product_name="猫抓板 瓦楞纸 可折叠",
            category="猫抓板",
            competitor_titles=["Когтеточка для кошек картонная складная"],
            features=["可折叠", "耐磨", "环保纸板"],
        )
        for attr in result.required_attributes:
            print(f"{attr.name}: {attr.suggested_value}")
    """

    def __init__(self):
        self.minimax = None

    def _get_minimax(self):
        if self.minimax is None:
            from app.services.minimax_client import minimax_client
            self.minimax = minimax_client
        return self.minimax

    def recommend(
        self,
        product_name: str,
        category: str,
        competitor_titles: List[str] = None,
        features: List[str] = None,
    ) -> AttributeRecommendation:
        """
        主入口：生成属性推荐

        1. 匹配品类模板
        2. 从竞品标题提取属性关键词
        3. 按3条铁律优化
        4. 输出建议
        """
        result = AttributeRecommendation(
            category=category,
            product_name=product_name,
        )

        # 1. 获取品类模板
        template = self._get_category_template(category)

        # 2. 从竞品标题提取属性线索
        competitor_attrs = self._extract_from_competitors(competitor_titles or [])

        # 3. 从商品特性提取属性线索
        feature_attrs = self._extract_from_features(features or [])

        # 4. 为每个属性生成建议值
        for attr_def in template.get("required", []):
            suggestion = self._suggest_attribute(
                attr_def, competitor_attrs, feature_attrs,
                product_name, category, priority="required",
            )
            result.required_attributes.append(suggestion)
            if not suggestion.suggested_value:
                result.missing_required.append(attr_def["name"])

        for attr_def in template.get("recommended", []):
            suggestion = self._suggest_attribute(
                attr_def, competitor_attrs, feature_attrs,
                product_name, category, priority="recommended",
            )
            result.recommended_attributes.append(suggestion)

        for attr_def in template.get("optional", []):
            suggestion = self._suggest_attribute(
                attr_def, competitor_attrs, feature_attrs,
                product_name, category, priority="optional",
            )
            result.optional_attributes.append(suggestion)

        # 5. 应用3条铁律优化
        result = self._apply_golden_rules(result, product_name)

        # 6. 生成警告
        result.warnings = self._generate_warnings(result, category)

        return result

    def _get_category_template(self, category: str) -> Dict:
        """匹配品类模板（支持中/俄文品类名）"""
        category_map = {
            "宠物用品": "宠物用品", "宠物": "宠物用品", "товары для животных": "宠物用品",
            "猫抓板": "猫抓板", "когтеточка": "猫抓板",
            "宠物饮水机": "宠物饮水机", "поилка": "宠物饮水机",
            "手机壳": "手机壳", "чехол": "手机壳",
        }
        matched = category_map.get(category, category_map.get(category.lower(), ""))
        template = CATEGORY_ATTRIBUTES.get(matched)
        if template:
            return template
        # 模糊匹配
        for key, tmpl in CATEGORY_ATTRIBUTES.items():
            if any(word in category.lower() for word in key.lower().split()):
                return tmpl
        return DEFAULT_ATTRIBUTES

    def _extract_from_competitors(self, titles: List[str]) -> Dict[str, List[str]]:
        """从竞品标题提取属性值"""
        attrs: Dict[str, List[str]] = {}
        for title in titles:
            for attr_name, patterns in ATTRIBUTE_PATTERNS.items():
                if attr_name not in attrs:
                    attrs[attr_name] = []
                for pattern in patterns:
                    matches = re.findall(pattern, title, re.IGNORECASE)
                    for m in matches:
                        m_clean = m.strip().lower()
                        if m_clean and len(m_clean) > 1 and m_clean not in attrs[attr_name]:
                            attrs[attr_name].append(m_clean)
        return attrs

    def _extract_from_features(self, features: List[str]) -> Dict[str, str]:
        """从商品特性提取属性线索"""
        from app.services.content_generator import CN_TO_RU_DICT
        result = {}
        for f in features:
            ru = CN_TO_RU_DICT.get(f, f)
            result[f] = ru
        return result

    def _suggest_attribute(
        self,
        attr_def: Dict,
        competitor_attrs: Dict[str, List[str]],
        feature_attrs: Dict[str, str],
        product_name: str,
        category: str,
        priority: str = "recommended",
    ) -> AttributeSuggestion:
        """
        为单个属性生成建议值

        优先级:
          1. 竞品高频出现（频次≥5）
          2. 品类模板预设选项
          3. AI推断（通过MiniMax）
        """
        name = attr_def["name"]
        options = attr_def.get("options", [])
        is_filterable = attr_def.get("filterable", False)

        # 1. 检查竞品高频属性值
        comp_values = competitor_attrs.get(name, [])
        if comp_values:
            # 取最长的值（通常信息量更大）
            best = max(comp_values, key=len)
            alternatives = [v for v in comp_values if v != best][:3]
            return AttributeSuggestion(
                name=name,
                suggested_value=best,
                alternatives=alternatives,
                priority=priority,
                is_filterable=is_filterable,
                confidence="high" if len(comp_values) >= 3 else "medium",
                source=f"competitor_top{len(comp_values)}",
            )

        # 2. 匹配品类预设值
        if options and len(options) <= 10:
            # 从商品名称/特性猜测最匹配的选项
            best_option = self._match_option(options, product_name, category, feature_attrs)
            if best_option:
                return AttributeSuggestion(
                    name=name,
                    suggested_value=best_option,
                    alternatives=[o for o in options if o != best_option][:3],
                    priority=priority,
                    is_filterable=is_filterable,
                    confidence="medium",
                    source="category_template",
                )

        # 3. 无数据时留空
        return AttributeSuggestion(
            name=name,
            suggested_value="",
            alternatives=options[:3] if options else [],
            priority=priority,
            is_filterable=is_filterable,
            confidence="low",
            source="none",
        )

    def _match_option(
        self,
        options: List[str],
        product_name: str,
        category: str,
        feature_attrs: Dict[str, str],
    ) -> Optional[str]:
        """从品类预设值中匹配最合适的选项"""
        # 中文→俄语映射
        cn_to_ru = {
            "猫": "кошек", "狗": "собак",
            "纸板": "картон", "瓦楞纸": "гофрокартон",
            "可折叠": "складной", "塑料": "пластик",
            "白色": "белый", "黑色": "черный", "灰色": "серый",
            "静音": "тихий", "大容量": "большой",
        }

        # 合并所有线索
        clues = (product_name + " " + category + " " + " ".join(feature_attrs.values())).lower()

        for option in options:
            option_lower = option.lower()
            # 直接匹配
            if option_lower in clues:
                return option
            # 通过中文映射匹配
            for cn_word, ru_word in cn_to_ru.items():
                if cn_word in product_name.lower() and ru_word in option_lower:
                    return option

        # 取第一个作为默认
        return options[0] if options else None

    def _apply_golden_rules(
        self,
        result: AttributeRecommendation,
        product_name: str,
    ) -> AttributeRecommendation:
        """
        应用3条铁律优化属性值

        铁律1: 不与标题已有的词重复（语义互补）
        铁律2: 利用复合属性值嵌入长尾关键词
        铁律3: 可筛选属性优先填满
        """
        # 获取标题中的词
        title_words = set()
        # 尝试从中文名称推断俄语词
        from app.services.content_generator import CN_TO_RU_DICT
        for word, trans in CN_TO_RU_DICT.items():
            if word in product_name:
                for t_word in trans.split():
                    title_words.add(t_word.lower())

        all_attrs = (
            result.required_attributes +
            result.recommended_attributes +
            result.optional_attributes
        )

        for attr in all_attrs:
            if not attr.suggested_value:
                continue

            # 铁律1: 如果属性值在标题中已出现，尝试换一个
            suggested_words = set(attr.suggested_value.lower().split())
            overlap = suggested_words & title_words
            if overlap and attr.alternatives:
                for alt in attr.alternatives:
                    alt_words = set(alt.lower().split())
                    if not (alt_words & title_words):
                        attr.suggested_value = alt
                        attr.source += " (adjusted: golden rule 1)"
                        break

            # 铁律2: 对颜色等属性，使用复合值嵌入长尾
            if attr.name == "Цвет" and attr.suggested_value and len(attr.suggested_value.split()) < 2:
                # 如果产品有特性词，可以组合
                compound_options = {
                    "белый": "матовый белый",
                    "черный": "матовый черный",
                    "серый": "светло-серый",
                    "розовый": "нежно-розовый",
                }
                if attr.suggested_value in compound_options:
                    attr.suggested_value = compound_options[attr.suggested_value]
                    attr.source += " (enhanced: golden rule 2)"

        # 铁律3: 优先填满可筛选属性
        filterable_attrs = [a for a in all_attrs if a.is_filterable and not a.suggested_value]
        for attr in filterable_attrs:
            result.warnings.append(
                f"可筛选属性「{attr.name}」未填写，"
                f"建议填上以避免商品被买家筛选时漏掉"
            )

        return result

    def _generate_warnings(self, result: AttributeRecommendation, category: str) -> List[str]:
        """生成属性相关警告"""
        warnings = []

        # 检查必填缺失
        if result.missing_required:
            warnings.append(
                f"必填属性缺失: {', '.join(result.missing_required)}，"
                f"可能导致商品在前端筛选中被过滤"
            )

        # 检查是否有违禁词
        for attr in (result.required_attributes + result.recommended_attributes):
            if attr.suggested_value:
                val_lower = attr.suggested_value.lower()
                for forbidden in FORBIDDEN_WORDS:
                    if forbidden in val_lower:
                        warnings.append(
                            f"属性「{attr.name}」值包含违禁词「{forbidden}」，"
                            f"可能触发审核"
                        )

        return warnings


# ─── 合规检查工具 ─────────────────────────────────────────

class ComplianceChecker:
    """
    审核预检工具（用于 Phase 5）

    对标题/描述/属性做合规检查，输出评分卡
    """

    @staticmethod
    def check_title(title: str) -> List[str]:
        """检查标题合规性"""
        issues = []
        if not title:
            issues.append("标题为空")
            return issues

        # 非俄语字符检查
        non_russian = re.findall(r'[a-zA-Z]', title)
        if non_russian:
            issues.append(f"标题含英语字符: {set(non_russian)}")

        # 违禁词
        for word in FORBIDDEN_WORDS:
            if word in title.lower():
                issues.append(f"含违禁词: {word}")

        # 英语外来词
        for word in ANGLICISMS:
            if word in title.lower():
                issues.append(f"含英语外来词(англицизмы): {word}")

        # 促销/价格词
        if re.search(r'\d+\s*[₽$€]', title):
            issues.append("含价格信息")

        # 长度（Ozon 限制 100字符以内）
        if len(title) > 100:
            issues.append(f"标题超长 ({len(title)}/100)")

        return issues

    @staticmethod
    def check_description(desc: str) -> List[str]:
        """检查描述合规性"""
        issues = []
        if not desc:
            issues.append("描述为空")
            return issues

        for word in FORBIDDEN_WORDS:
            if word in desc.lower():
                issues.append(f"含违禁词: {word}")

        # 关键词堆砌检测（连续3个以上逗号分隔的词）
        parts = desc.split(",")
        if len(parts) > 20:
            issues.append("关键词堆砌风险（大量逗号分隔）")

        # 非俄语占比
        total_chars = len(desc)
        latin_chars = len(re.findall(r'[a-zA-Z]', desc))
        if total_chars > 0 and latin_chars / total_chars > 0.3:
            issues.append("非俄语字符占比过高")

        return issues

    @staticmethod
    def score_card(title_issues: List[str], desc_issues: List[str],
                   attr_completeness: float) -> Dict:
        """生成审核预检评分卡"""
        score = 100
        deductions = []

        # 标题问题扣分
        for issue in title_issues:
            if "违禁词" in issue:
                score -= 30
                deductions.append({"item": issue, "severity": "critical"})
            elif "超长" in issue:
                score -= 10
                deductions.append({"item": issue, "severity": "warning"})
            else:
                score -= 15
                deductions.append({"item": issue, "severity": "high"})

        # 描述问题扣分
        for issue in desc_issues:
            if "违禁词" in issue:
                score -= 20
                deductions.append({"item": issue, "severity": "critical"})
            else:
                score -= 10
                deductions.append({"item": issue, "severity": "warning"})

        # 属性完整率扣分
        if attr_completeness < 0.5:
            score -= 20
            deductions.append({"item": "属性完整率不足50%", "severity": "critical"})
        elif attr_completeness < 0.8:
            score -= 10
            deductions.append({"item": "属性完整率不足80%", "severity": "warning"})

        score = max(0, min(100, score))

        if score >= 80:
            verdict = "✅ 可通过"
        elif score >= 60:
            verdict = "⚠️ 建议修改后提交"
        else:
            verdict = "❌ 请勿提交（有被驳回/降权风险）"

        return {
            "score": score,
            "verdict": verdict,
            "deductions": deductions,
        }


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    print("=" * 60)
    print("属性推荐系统测试")
    print("=" * 60)

    recommender = AttributeRecommender()

    # 测试: 猫抓板
    result = recommender.recommend(
        product_name="猫抓板 瓦楞纸 可折叠",
        category="猫抓板",
        competitor_titles=[
            "Когтеточка для кошек картонная складная",
            "Когтеточка картонная с когтеточкой",
            "Когтеточка для кошек большая картонная",
            "Настенная когтеточка для кошек",
        ],
        features=["可折叠", "耐磨", "环保纸板"],
    )

    print(f"\n品类: {result.category}")
    print(f"商品: {result.product_name}")
    print(f"\n=== 必填属性 ({len(result.required_attributes)}) ===")
    for a in result.required_attributes:
        print(f"  {a.name}: {a.suggested_value or '(空)'} [{a.source}]")

    print(f"\n=== 推荐属性 ({len(result.recommended_attributes)}) ===")
    for a in result.recommended_attributes:
        print(f"  {a.name}: {a.suggested_value or '(空)'} [{a.source}]")

    if result.warnings:
        print(f"\n=== 警告 ===")
        for w in result.warnings:
            print(f"  ⚠ {w}")

    # 测试合规检查
    print(f"\n{'='*60}")
    print("合规检查测试")
    print('='*60)

    checker = ComplianceChecker()
    test_title = "Качественная когтеточка для кошек картонная супер"
    test_desc = "Лучшая когтеточка для вашей кошки! Скидка 50% только сегодня!"

    title_issues = checker.check_title(test_title)
    desc_issues = checker.check_description(test_desc)
    score = checker.score_card(title_issues, desc_issues, 0.6)

    print(f"\n标题: {test_title}")
    print(f"标题问题: {title_issues}")
    print(f"\n描述问题: {desc_issues}")
    print(f"\n评分: {score['score']}/100 ({score['verdict']})")
    for d in score['deductions']:
        print(f"  [{d['severity']}] -{d['item']}")


# ============================================================
# Enhanced 3-Tier Attribute Filling (from Desktop/s _engine.js)
# ============================================================

class EnhancedAttributeFiller:
    """3-Tier attribute filling: 1688 specs -> smart defaults

    Usage:
        filler = EnhancedAttributeFiller()
        result = filler.fill_attributes(cat_attrs, specs, cn_title, cat)
    """

    def fill_attributes(self, cat_attrs, specs, cn_title, cat, image_attrs=None):
        """三层属性填充"""
        from app.services.ozon_dict_data import (
            CN_VALUE_DICT, ATTR_CN_KEYWORDS,
            fix_ru_value,
        )

        result = []
        filled = set()

        def add_attr(attr_id, value, dict_id=0):
            if attr_id in filled or not value or str(value).strip() in ('', '-'):
                return
            filled.add(attr_id)
            entry = {'id': attr_id, 'complex_id': 0, 'values': []}
            if dict_id and dict_id > 0:
                entry['values'].append({'dictionary_value_id': dict_id})
            else:
                entry['values'].append({'dictionary_value_id': 0, 'value': str(value).strip()})
            result.append(entry)

        if not cat_attrs:
            return result

        required = [a for a in cat_attrs if a.get('is_required')]
        optional = [a for a in cat_attrs if not a.get('is_required')]

        for attr in required + optional:
            attr_id = attr.get('id')
            attr_name = (attr.get('name') or '').lower()
            dict_id = attr.get('dictionary_id') or 0

            # Brand: hardcoded "Нет бренда"
            if attr_id == 85:
                add_attr(85, 'Нет бренда', 126745801)
                continue

            # Generate CN search keywords from ATTR_CN_KEYWORDS
            keywords = []
            for key, kws in ATTR_CN_KEYWORDS.items():
                if key in attr_name or attr_name in key:
                    keywords.extend(kws)
            if not keywords:
                keywords.append(attr_name)
            keywords.append(attr_name)
            keywords.append(attr.get('name', ''))

            found = None
            found_source = ''

            # --- Tier 1: 1688 specs reverse-match ---
            for kw in keywords:
                if not specs:
                    break
                for spec in specs:
                    spec_key = (spec.get('key') or '').lower()
                    spec_key_ru = (spec.get('key_ru') or '').lower()
                    if len(kw) <= 2:
                        matched = spec_key == kw or spec_key_ru == kw
                    else:
                        matched = kw in spec_key or kw in spec_key_ru or spec_key in kw
                    if matched:
                        val = spec.get('value_ru') or CN_VALUE_DICT.get(spec.get('value', '')) or spec.get('value', '')
                        val = fix_ru_value(val)
                        if val and val != '-':
                            found = val
                            found_source = f'spec:{spec.get("key")}'
                            break
                if found:
                    break

            # --- Tier 2: LLaVA image attributes ---
            if not found and image_attrs:
                if 'цвет' in attr_name and image_attrs.get('colors'):
                    found = image_attrs['colors'][0]
                    found_source = 'image:color'
                elif 'материал' in attr_name and image_attrs.get('materials'):
                    found = image_attrs['materials'][0]
                    found_source = 'image:material'

            # --- Tier 3: Smart defaults ---
            if not found:
                title_lower = (cn_title or '').lower()
                if 'пол' in attr_name or attr_id == 9163:
                    if '女' in title_lower or 'женск' in title_lower:
                        found = 'Женский'
                    elif '男' in title_lower or 'мужск' in title_lower:
                        found = 'Мужской'
                    else:
                        found = 'Унисекс'
                    found_source = 'default:gender'
                elif 'страна' in attr_name or attr_id == 4389:
                    found = 'Китай'
                    found_source = 'default:country'
                elif 'сезон' in attr_name:
                    found = 'Мульти сезон'
                    found_source = 'default:season'
                elif 'стил' in attr_name:
                    found = 'Повседневный'
                    found_source = 'default:style'
                elif 'название модели' in attr_name or attr_id == 9048:
                    found = cn_title[:30] if cn_title else 'STD001'
                    found_source = 'default:model'

            if not found:
                continue

            found = fix_ru_value(found)

            if dict_id > 0:
                # Try to match against dictionary values
                add_attr(attr_id, found, 0)
            else:
                add_attr(attr_id, found, 0)

        return result
