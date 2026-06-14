# -*- coding: utf-8 -*-
"""
Ozon 标题生成器
=====================================
Phase 2 — 标题

双模式:
  Mode A: 自动命名品类 — 按"类型+品牌+型号+关键属性"公式生成
  Mode B: 手动命名品类 — AI创意生成 + 合规校验

核心约束:
  - 纯俄语，无英语外来词(англицизмы)
  - 无价格/促销/折扣词
  - 无违禁词 (лучший, идеальный...)
  - 100字符以内
  - 性数格一致
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import re
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger("services.title_generator")


@dataclass
class TitleResult:
    """标题生成结果"""
    title_seo: str = ""           # SEO标题 (≤100字符, 用于搜索)
    title_display: str = ""       # 展示标题 (≤60字符, 搜索结果页)
    subtitle: str = ""            # 副标题/卖点行
    mode: str = "auto"            # auto/manual
    issues: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


# ─── 强制自动命名的品类（Ozon 规则） ─────────────────────

AUTO_NAME_CATEGORIES = [
    "автомобильные товары", "бытовая техника", "видео и аудио",
    "гаджеты и аксессуары", "компьютерная техника", "мобильные телефоны",
    "ноутбуки и планшеты", "одежда", "обувь", "аксессуары",
    "красота и уход", "электроника", "фотоаппараты",
    "спорт и отдых", "инструменты", "строительство",
    "мебель", "товары для дома", "продукты питания",
    "зоотовары",  # 宠物用品部分子类目可能强制自动命名
]

# ─── 违禁词 ──────────────────────────────────────────────

FORBIDDEN_WORDS = [
    "лучший", "идеальный", "невероятный", "супер", "топ",
    "скидка", "распродажа", "только сегодня", "акция",
    "подделка", "реплика", "1:1", "копия",
    "бесплатно", "дешевый",
]

ANGLICISMS = [
    "кешбэк", "шопинг", "прайс", "сейл", "хит",
    "бестселлер", "премиум", "эксклюзив",
]


class TitleGenerator:
    """
    Ozon 标题生成器

    用法:
        gen = TitleGenerator()
        result = gen.generate(
            product_name="猫抓板 瓦楞纸 可折叠",
            category="猫抓板",
            attributes={"Назначение": "для кошек", "Тип": "когтеточка", "Материал": "картон"},
            features=["可折叠", "耐磨"],
        )
        print(result.title_seo)
    """

    # 品类映射（中→俄）
    CATEGORY_RU = {
        "猫抓板": "когтеточка",
        "宠物用品": "зоотовары",
        "宠物饮水机": "автоматическая поилка",
        "宠物玩具": "игрушки для животных",
        "宠物窝": "лежанка",
        "手机壳": "чехол для телефона",
    }

    def __init__(self):
        self.minimax = None

    def _get_minimax(self):
        if self.minimax is None:
            from app.services.minimax_client import minimax_client
            self.minimax = minimax_client
        return self.minimax

    def generate(
        self,
        product_name: str,
        category: str,
        attributes: Dict[str, str] = None,
        features: List[str] = None,
        brand: str = "",
        model: str = "",
    ) -> TitleResult:
        """
        生成标题

        Args:
            product_name: 中文商品名称
            category: 商品品类
            attributes: 属性字典（从 Phase 1 获取）
            features: 商品特性
            brand: 品牌（如有）
            model: 型号（如有）
        """
        attributes = attributes or {}
        features = features or []

        # 1. 判断品类命名模式
        mode = self._detect_mode(category)

        if mode == "auto":
            # Mode A: 公式化自动命名
            result = self._generate_auto(
                product_name, category, attributes, brand, model
            )
        else:
            # Mode B: AI创意生成 + 合规校验
            result = self._generate_manual(
                product_name, category, attributes, features
            )

        result.mode = mode

        # 2. 合规后处理
        issues = self._validate_title(result.title_seo)
        result.issues = issues
        result.warnings = self._warnings(issues)

        # 3. 如果合规问题太多，给出修正建议
        if issues:
            result.title_seo = self._auto_fix(result.title_seo, issues)

        return result

    def _detect_mode(self, category: str) -> str:
        """
        判断品类命名模式

        Ozon 对部分品类强制自动命名，
        手动命名会被系统打回。
        """
        category_lower = category.lower()
        for auto_cat in AUTO_NAME_CATEGORIES:
            if auto_cat in category_lower:
                return "auto"

        # 检查品类模板中是否标记为自动命名
        for auto_cat in AUTO_NAME_CATEGORIES:
            for word in auto_cat.split():
                if word in category_lower:
                    return "auto"

        return "manual"

    def _generate_auto(
        self,
        product_name: str,
        category: str,
        attributes: Dict[str, str],
        brand: str = "",
        model: str = "",
    ) -> TitleResult:
        """
        Mode A: 公式化自动命名

        Ozon 标准公式: [类型] + [品牌] + [型号] + [关键属性]
        """
        result = TitleResult()

        # 从属性中提取关键词
        attr_type = attributes.get("Тип", "")
        attr_material = attributes.get("Материал", "")
        attr_features = attributes.get("Особенности", "")

        # 构建公式化标题
        parts = []

        # 类型（必填）
        if attr_type:
            parts.append(attr_type)
        else:
            # 从中文名翻译
            from app.services.content_generator import CN_TO_RU_DICT
            type_ru = CN_TO_RU_DICT.get(product_name.split()[0] if product_name else "", "")
            if type_ru:
                parts.append(type_ru)
            else:
                parts.append(self.CATEGORY_RU.get(category, "товар"))

        # 品牌（如有）
        if brand:
            parts.append(brand)

        # 型号（如有）
        if model:
            parts.append(model)

        # 关键属性（材质+特性组合取最重要的一条）
        if attr_material:
            parts.append(attr_material)
        if attr_features:
            parts.append(attr_features)

        title = " ".join(parts)

        # 限制长度
        if len(title) > 100:
            title = title[:97] + "..."

        result.title_seo = title
        result.title_display = title[:60] if len(title) > 60 else title

        return result

    async def _generate_manual(
        self,
        product_name: str,
        category: str,
        attributes: Dict[str, str],
        features: List[str],
    ) -> TitleResult:
        """
        Mode B: AI创意生成 + 合规校验

        使用 MiniMax 生成创意标题，
        然后通过合规过滤器和语法校验。
        """
        result = TitleResult()

        try:
            mm = self._get_minimax()

            # 构建属性描述
            attr_text = ", ".join([f"{k}: {v}" for k, v in attributes.items() if v])

            prompt = (
                f"Сгенерируй SEO-заголовок для товара на Ozon.\n"
                f"Товар: {product_name}\n"
                f"Категория: {category}\n"
            )
            if attr_text:
                prompt += f"Характеристики: {attr_text}\n"
            if features:
                prompt += f"Особенности: {', '.join(features)}\n"

            prompt += (
                "\nПравила:\n"
                "1. Только русский язык, без английских слов\n"
                "2. Максимум 100 символов\n"
                "3. Запрещены: лучший, идеальный, супер, скидка, распродажа\n"
                "4. Запрещены английские заимствования: кешбэк, шопинг, прайс\n"
                "5. Грамматически правильно (согласование родов, чисел)\n"
                "6. Естественно, не ключевики подряд\n\n"
                "Верни только заголовок, без пояснений."
            )

            system_prompt = (
                "Ты эксперт SEO-копирайтинга для Ozon. "
                "Создавай заголовки, которые проходят модерацию и хорошо ранжируются."
            )

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ]

            title = await mm.chat_completion(messages, temperature=0.5, max_tokens=200)
            title = title.strip().strip('"').strip("«»")

            # MiniMax 有时会返回 <think> 块
            title = re.sub(r'<think>.*?</think>', '', title, flags=re.DOTALL).strip()

            if not title:
                title = self._fallback_title(product_name, category, attributes)

            result.title_seo = title[:100]
            result.title_display = title[:60] if len(title) > 60 else title

        except Exception as e:
            logger.warning(f"AI标题生成失败: {e}")
            result.title_seo = self._fallback_title(product_name, category, attributes)
            result.title_display = result.title_seo[:60]

        return result

    def _fallback_title(
        self,
        product_name: str,
        category: str,
        attributes: Dict[str, str],
    ) -> str:
        """降级方案：基于规则的标题生成"""
        from app.services.content_generator import ContentGenerator
        gen = ContentGenerator()

        title_cn = product_name
        title_ru = gen._translate_title(title_cn, category)

        # 添加关键属性
        attr_values = [v for v in attributes.values() if v and len(v) < 30]
        if attr_values:
            key_attr = attr_values[0]
            if key_attr not in title_ru:
                title_ru = f"{key_attr} {title_ru}"

        return title_ru[:100]

    def _validate_title(self, title: str) -> List[str]:
        """标题合规校验"""
        issues = []
        if not title:
            return ["标题为空"]

        title_lower = title.lower()

        # 长度
        if len(title) > 100:
            issues.append(f"标题超长 ({len(title)}/100)")

        # 英语字符
        en_chars = set(re.findall(r'[a-zA-Z]', title))
        if en_chars:
            issues.append(f"含英语字符: {en_chars}")

        # 违禁词
        for word in FORBIDDEN_WORDS:
            if word in title_lower:
                issues.append(f"含违禁词: {word}")

        # 英语外来词
        for word in ANGLICISMS:
            if word in title_lower:
                issues.append(f"含英语外来词: {word}")

        # 价格信息
        if re.search(r'\d+\s*[₽$€]', title):
            issues.append("含价格信息")

        # 关键词堆砌（连续5个以上名词）
        words = title.split()
        if len(words) > 12:
            issues.append(f"关键词过多 ({len(words)}词)")

        return issues

    def _warnings(self, issues: List[str]) -> List[str]:
        """将问题转为人类可读的警告"""
        return [f"⚠ {i}" for i in issues]

    def _auto_fix(self, title: str, issues: List[str]) -> str:
        """自动修正可修复的问题"""
        result = title

        for issue in issues:
            if "超长" in issue:
                result = result[:97] + "..."

        return result


# ─── 语法工具 ─────────────────────────────────────────────

class GrammarHelper:
    """俄语语法辅助工具"""

    # 性数格修正映射
    GENDER_FIXES = {
        "качественная": "качественные",
        "качественный": "качественные",
        "популярная": "популярные",
        "популярный": "популярные",
        "белый": "белые",
        "черный": "черные",
        "тихий": "тихие",
        "складной": "складные",
    }

    @staticmethod
    def fix_gender(title: str) -> str:
        """修正性数格不一致"""
        result = title
        for wrong, correct in GrammarHelper.GENDER_FIXES.items():
            result = result.replace(wrong, correct)
            result = result.replace(wrong.capitalize(), correct.capitalize())
        return result

    @staticmethod
    def remove_anglicisms(title: str) -> str:
        """替换英语外来词为俄语同义词"""
        replacements = {
            "хит": "популярный",
            "топ": "лучший",
        }
        result = title
        for eng, ru in replacements.items():
            # 只替换独立的词
            result = re.sub(rf'\b{eng}\b', ru, result, flags=re.IGNORECASE)
        return result


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    import asyncio

    async def test():
        print("=" * 60)
        print("标题生成器测试")
        print("=" * 60)

        gen = TitleGenerator()

        # Mode A 测试
        print("\n--- Mode A: 自动命名 ---")
        result_a = gen.generate(
            product_name="手机壳 苹果 透明",
            category="手机壳",
            attributes={
                "Тип": "прозрачный чехол",
                "Материал": "силикон",
                "Совместимый бренд": "Apple",
            },
            brand="Apple",
        )
        print(f"模式: {result_a.mode}")
        print(f"SEO: {result_a.title_seo}")
        print(f"展示: {result_a.title_display}")
        if result_a.issues:
            print(f"问题: {result_a.issues}")

        # Mode B 测试
        print("\n--- Mode B: 手动命名 ---")
        result_b = gen.generate(
            product_name="猫抓板 瓦楞纸 可折叠",
            category="猫抓板",
            attributes={
                "Назначение": "для кошек",
                "Тип": "когтеточка",
                "Материал": "гофрокартон",
                "Цвет": "коричневый",
            },
            features=["складной", "экологичный"],
        )
        print(f"模式: {result_b.mode}")
        print(f"SEO: {result_b.title_seo}")
        print(f"展示: {result_b.title_display}")
        if result_b.issues:
            print(f"问题: {result_b.issues}")

        # 合规检查
        print("\n--- 合规校验 ---")
        bad = gen.generate(
            product_name="测试",
            category="测试",
            attributes={},
        )
        # 手动设一个违规标题来测试
        bad.title_seo = "Лучший супер чехол для iPhone! Скидка 50%! Бестселлер кешбэк"
        issues = gen._validate_title(bad.title_seo)
        print(f"标题: {bad.title_seo}")
        print(f"问题: {issues}")
        for issue in issues:
            print(f"  [{issue}]")

    asyncio.run(test())
