# -*- coding: utf-8 -*-
"""
Ozon 描述生成器
=====================================
Phase 3 — 描述

五段式买家人心路径:
  1. 痛点共鸣 — вовлечение через проблему
  2. 解决方案 — решение и преимущества
  3. 信任建立 — доверие и гарантии
  4. 参数表格 — характеристики в таблице
  5. 行动号召 — призыв к действию

核心约束:
  - 第1+2段必须在150词内（移动端折叠线）
  - 纯俄语，无违禁词
  - 无关键词堆砌
  - 无促销/折扣/绝对化用语
  - быстрая доставка → отправим в течение 24 часов（防投诉）
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import re
import logging
from typing import Dict, List, Optional
from dataclasses import dataclass, field

logger = logging.getLogger("services.description_generator")


@dataclass
class DescriptionResult:
    """描述生成结果"""
    full: str = ""                # 完整描述
    preview: str = ""             # 折叠前内容（前150词）
    sections: Dict[str, str] = field(default_factory=dict)  # 各段原文
    issues: List[str] = field(default_factory=list)


# ─── 违禁词（同标题生成器，保持统一） ─────────────────

FORBIDDEN_WORDS = [
    "лучший", "идеальный", "невероятный", "супер", "топ",
    "скидка", "распродажа", "только сегодня", "акция",
    "подделка", "реплика", "1:1", "копия", "оригинал",
    "бесплатно", "дешевый",
    "быстрая доставка",  # 如果实际做不到，会被投诉
]

SAFE_REPLACEMENTS = {
    "быстрая доставка": "отправим в течение 24 часов",
    "лучший": "надежный",
    "идеальный": "продуманный",
    "супер": "отличный",
    "дешевый": "доступный",
}

# ─── 品类特定描述模板 ─────────────────────────────────

CATEGORY_INTROS = {
    "猫抓板": "Ваша кошка точит когти о диван и мебель? Пора купить удобную когтеточку!",
    "宠物饮水机": "Ваш питомец не пьет достаточно воды из обычной миски?",
    "宠物用品": "Заботитесь о комфорте своего питомца?",
    "手机壳": "Защитите свой телефон от ударов и царапин!",
}

CATEGORY_OUTROS = {
    "猫抓板": "Подарите своей кошке удобное место для заточки когтей!",
    "宠物饮水机": "Обеспечьте своего питомца свежей фильтрованной водой круглосуточно!",
    "default": "Оформляйте заказ — отправим в течение 24 часов!",
}


class DescriptionGenerator:
    """
    Ozon 描述生成器（五段式）

    用法:
        gen = DescriptionGenerator()
        result = gen.generate(
            product_name="猫抓板 瓦楞纸 可折叠",
            category="猫抓板",
            attributes={"Материал": "гофрокартон", "Цвет": "коричневый"},
            features=["складной", "экологичный"],
            title_seo="Когтеточка для кошек картонная складная",
            competitor_titles=[...],  # 用于差异化卖点提取
        )
        print(result.full)
    """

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
        title_seo: str = "",
        competitor_titles: List[str] = None,
    ) -> DescriptionResult:
        """
        生成五段式描述
        """
        attributes = attributes or {}
        features = features or []
        competitor_titles = competitor_titles or []

        result = DescriptionResult()

        try:
            mm = self._get_minimax()

            # 构建差异化卖点（竞品没有的词）
            diff_points = self._extract_diff_points(product_name, features, competitor_titles)

            # 调用 MiniMax 生成
            attr_text = ", ".join([f"{k}: {v}" for k, v in attributes.items() if v])
            feat_text = ", ".join(features) if features else "—"
            diff_text = ", ".join(diff_points) if diff_points else "—"

            prompt = (
                f"Напиши описание товара для Ozon по 5-секционной схеме.\n\n"
                f"Товар: {product_name}\n"
                f"Категория: {category}\n"
                f"Заголовок: {title_seo}\n"
                f"Характеристики: {attr_text}\n"
                f"Особенности: {feat_text}\n"
                f"Уникальные особенности: {diff_text}\n\n"
                f"---\n\n"
                f"Структура описания (5 секций, разделяй ===SEPARATOR===):\n\n"
                f"1. ВОВЛЕЧЕНИЕ (2-3 предложения)\n"
                f"Вовлеки покупателя через проблему. Вопрос в начале.\n"
                f"Максимум 50 слов.\n\n"
                f"2. РЕШЕНИЕ (3-4 предложения)\n"
                f"Как товар решает проблему. Ключевые преимущества.\n"
                f"Максимум 70 слов.\n\n"
                f"3. ДОВЕРИЕ (2-3 предложения)\n"
                f"Материалы, гарантия, безопасность, сертификаты.\n"
                f"Не используй 'лучший', 'идеальный', 'супер'.\n"
                f"Используй: надежный, продуманный, проверенный, качественный.\n\n"
                f"4. ХАРАКТЕРИСТИКИ (список в столбик)\n"
                f"Технические параметры. Каждый пункт с новой строки.\n\n"
                f"5. ПРИЗЫВ (2 предложения)\n"
                f"Призыв к действию. Не используй 'скидка', 'распродажа', 'только сегодня'.\n"
                f"Вместо 'быстрая доставка' напиши 'отправим в течение 24 часов'.\n\n"
                f"Правила:\n"
                f"- Только русский язык\n"
                f"- Запрещены: лучший, идеальный, супер, топ, скидка, распродажа\n"
                f"- Запрещены английские заимствования: кешбэк, шопинг, прайс\n"
                f"- Естественно, не нагромождение ключевых слов\n"
                f"- Суммарно не более 200 слов"
            )

            system_prompt = (
                "Ты копирайтер для Ozon. Пишешь описания, которые конвертируют "
                "и проходят модерацию. Владеешь правилами Ozon."
            )

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ]

            import requests
            import json
            from app.config import settings
            api_url = settings.minimax_api_url.rstrip("/") + "/chat/completions"
            api_key = settings.minimax_api_key
            model = settings.minimax_model or "MiniMax-Text-01"
            resp = requests.post(api_url,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": messages, "temperature": 0.6, "max_tokens": 2048},
                timeout=30,
            )
            if resp.status_code == 200:
                data = resp.json()
                choices = data.get("choices", [])
                response = choices[0].get("message", {}).get("content", "") if choices else ""
            else:
                response = ""

            # 去除 <think> 块
            response = re.sub(r'<think>.*?</think>', '', response, flags=re.DOTALL).strip()

            # 按分隔符拆分段
            sections_raw = re.split(r'===SEPARATOR===|===', response)
            section_names = ["pain", "solution", "trust", "specs", "action"]

            sections = {}
            for i, section_text in enumerate(sections_raw):
                section_text = section_text.strip()
                if section_text:
                    key = section_names[i] if i < len(section_names) else f"section_{i}"
                    sections[key] = section_text

            result.sections = sections

            # 组合全文
            full_text = "\n\n".join(sections.values()) if sections else response

            # 合规过滤（替换违禁词）
            full_text = self._filter_compliance(full_text)

            # 截取150词作为预览
            words = full_text.split()
            preview_text = " ".join(words[:150])

            result.full = full_text
            result.preview = preview_text + ("..." if len(words) > 150 else "")

        except Exception as e:
            logger.warning(f"描述生成失败: {e}")
            fallback = self._fallback_description(
                product_name, category, attributes, features, title_seo
            )
            result.full = fallback
            result.preview = " ".join(fallback.split()[:150]) + "..."

        # 合规校验
        result.issues = self._check_compliance(result.full)

        return result

    def _extract_diff_points(
        self,
        product_name: str,
        features: List[str],
        competitor_titles: List[str],
    ) -> List[str]:
        """
        提取差异化卖点

        找竞品标题中没出现、但商品拥有的特性
        """
        if not features:
            return []

        # 收集竞品中出现的所有词
        comp_words = set()
        for title in competitor_titles:
            for word in title.lower().split():
                comp_words.add(word.strip(",.!?"))

        # 翻译商品特性
        from app.services.content_generator import CN_TO_RU_DICT
        translated_features = []
        for f in features:
            ru = CN_TO_RU_DICT.get(f, f)
            translated_features.append(ru)

        # 找出竞品没有的差异化卖点
        diff_points = []
        for feature in translated_features:
            feature_words = set(feature.lower().split())
            if not (feature_words & comp_words):
                diff_points.append(feature)

        return diff_points

    def _filter_compliance(self, text: str) -> str:
        """替换违禁词为合规词"""
        result = text
        for bad, good in SAFE_REPLACEMENTS.items():
            result = result.replace(bad, good)
        return result

    def _check_compliance(self, text: str) -> List[str]:
        """合规检查"""
        issues = []
        if not text:
            return ["描述为空"]

        text_lower = text.lower()

        for word in FORBIDDEN_WORDS:
            if word in text_lower:
                issues.append(f"含违禁词: {word}")

        # 关键词堆砌
        parts = text.split(",")
        if len(parts) > 20:
            issues.append(f"关键词堆砌风险 ({len(parts)}个逗号分隔段)")

        # 英语字符比例
        latin = len(re.findall(r'[a-zA-Z]', text))
        total = len(text)
        if total > 0 and latin / total > 0.3:
            issues.append("非俄语字符占比过高")

        return issues

    def _fallback_description(
        self,
        product_name: str,
        category: str,
        attributes: Dict[str, str],
        features: List[str],
        title_seo: str,
    ) -> str:
        """Rich template description"""
        tl = (title_seo or product_name).lower()
        lines = []

        if "собак" in tl:
            lines.append("\u0412\u0430\u0448 \u043f\u0438\u0442\u043e\u043c\u0435\u0446 \u043b\u044e\u0431\u0438\u0442 \u0430\u043a\u0442\u0438\u0432\u043d\u044b\u0435 \u0438\u0433\u0440\u044b? \u042d\u0442\u043e\u0442 \u0442\u043e\u0432\u0430\u0440 \u0441\u043e\u0437\u0434\u0430\u043d \u0434\u043b\u044f \u0432\u0435\u0441\u0435\u043b\u044c\u044f!")
        elif "\u043a\u043e\u0448\u043a" in tl or "\u043a\u043e\u0442" in tl:
            lines.append("\u0412\u0430\u0448\u0430 \u043a\u043e\u0448\u043a\u0430 \u043b\u044e\u0431\u0438\u0442 \u0438\u0433\u0440\u0430\u0442\u044c? \u042d\u0442\u043e\u0442 \u0442\u043e\u0432\u0430\u0440 \u043f\u043e\u0434\u0430\u0440\u0438\u0442 \u0435\u0439 \u0440\u0430\u0434\u043e\u0441\u0442\u044c!")
        else:
            lines.append("\u0417\u0430\u0431\u043e\u0442\u0438\u0442\u0435\u0441\u044c \u043e \u043f\u0438\u0442\u043e\u043c\u0446\u0435? \u042d\u0442\u043e\u0442 \u0442\u043e\u0432\u0430\u0440 \u0441\u043e\u0437\u0434\u0430\u043d \u0434\u043b\u044f \u043a\u043e\u043c\u0444\u043e\u0440\u0442\u0430")

        lines.append("")
        lines.append("> " + (title_seo or product_name))
        lines.append("")
        lines.append("\u041e\u043f\u0438\u0441\u0430\u043d\u0438\u0435 \u0438 \u043f\u0440\u0435\u0438\u043c\u0443\u0449\u0435\u0441\u0442\u0432\u0430:")

        if "\u0438\u0433\u0440\u0443\u0448\u043a" in tl or "\u0444\u0440\u0438\u0441\u0431\u0438" in tl or "\u043c\u044f\u0447" in tl:
            lines.append("- \u041f\u0440\u043e\u0447\u043d\u0430\u044f \u0438 \u0431\u0435\u0437\u043e\u043f\u0430\u0441\u043d\u0430\u044f \u0438\u0433\u0440\u0443\u0448\u043a\u0430 \u0438\u0437 \u043a\u0430\u0447\u0435\u0441\u0442\u0432\u0435\u043d\u043d\u044b\u0445 \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b\u043e\u0432")
            lines.append("- \u041f\u043e\u0434\u0445\u043e\u0434\u0438\u0442 \u0434\u043b\u044f \u0438\u0433\u0440 \u043d\u0430 \u0443\u043b\u0438\u0446\u0435 \u0438 \u0434\u043e\u043c\u0430")
            lines.append("- \u0420\u0430\u0437\u0432\u0438\u0432\u0430\u0435\u0442 \u043b\u043e\u0432\u043a\u043e\u0441\u0442\u044c \u0438 \u043a\u043e\u043e\u0440\u0434\u0438\u043d\u0430\u0446\u0438\u044e")
        elif "\u043f\u043e\u0438\u043b\u043a" in tl or "\u0431\u0443\u0442\u044b\u043b\u043a" in tl:
            lines.append("- \u0423\u0434\u043e\u0431\u043d\u0430\u044f \u043a\u043e\u043d\u0441\u0442\u0440\u0443\u043a\u0446\u0438\u044f \u0434\u043b\u044f \u0434\u043e\u043c\u0430 \u0438 \u043f\u043e\u0435\u0437\u0434\u043e\u043a")
            lines.append("- \u0411\u0435\u0437\u043e\u043f\u0430\u0441\u043d\u044b\u0435 \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b\u044b")
        else:
            lines.append("- \u041a\u0430\u0447\u0435\u0441\u0442\u0432\u0435\u043d\u043d\u043e\u0435 \u0438\u0441\u043f\u043e\u043b\u043d\u0435\u043d\u0438\u0435")
            lines.append("- \u041f\u0440\u043e\u0434\u0443\u043c\u0430\u043d\u043d\u044b\u0439 \u0434\u0438\u0437\u0430\u0439\u043d")

        lines.append("")
        lines.append("\u0425\u0430\u0440\u0430\u043a\u0442\u0435\u0440\u0438\u0441\u0442\u0438\u043a\u0438:")

        for k, v in attributes.items():
            if v:
                lines.append(f"- {k}: {v}")

        if not any(v for v in attributes.values()):
            lines.append("- \u041a\u0430\u0447\u0435\u0441\u0442\u0432\u0435\u043d\u043d\u044b\u0435 \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b\u044b")
            lines.append("- \u0421\u0442\u0440\u0430\u043d\u0430 \u043f\u0440\u043e\u0438\u0437\u0432\u043e\u0434\u0441\u0442\u0432\u0430: \u041a\u0438\u0442\u0430\u0439")

        lines.append("")
        lines.append("\u041e\u0444\u043e\u0440\u043c\u043b\u044f\u0439\u0442\u0435 \u0437\u0430\u043a\u0430\u0437! \u041e\u0442\u043f\u0440\u0430\u0432\u0438\u043c \u0432 \u0442\u0435\u0447\u0435\u043d\u0438\u0435 24 \u0447\u0430\u0441\u043e\u0432.")

        sep = chr(92) + chr(110)
        return sep.join(lines)


if __name__ == "__main__":

    gen = DescriptionGenerator()
    result = gen.generate(
        product_name="猫抓板 瓦楞纸 可折叠",
        category="猫抓板",
        attributes={
            "Материал": "гофрокартон",
            "Цвет": "коричневый",
            "Назначение": "для кошек",
        },
        features=["складной", "экологичный", "прочный"],
        title_seo="Когтеточка для кошек картонная складная",
        competitor_titles=[
            "Когтеточка для кошек картонная",
            "Когтеточка большая для кошек",
        ],
    )

    print(f"\n=== 完整描述 ===\n{result.full}")
    print(f"\n=== 预览 ===\n{result.preview}")
    if result.issues:
        print(f"\n=== 问题 === {result.issues}")
