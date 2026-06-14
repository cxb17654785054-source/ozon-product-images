# -*- coding: utf-8 -*-
"""
Ozon Rich Content 生成器
=====================================
Phase 4 — JSON富文本

按品类预置 JSON 模板，仅暴露可编辑字段（图片URL、文案），
结构体锁死，输出时做 JSON schema 校验。

支持模板:
  - 宠物用品 (pet)
  - 家居用品 (home)
  - 电子产品 (electronics)
  - 通用 (default)
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import json
import logging
from typing import Dict, List, Optional
from dataclasses import dataclass, field

logger = logging.getLogger("services.rich_content")


@dataclass
class RichContentResult:
    """Rich Content 生成结果"""
    json_raw: str = ""             # 原始 JSON 字符串（可直接粘贴到 Ozon 后台）
    template_name: str = ""        # 使用的模板名
    valid: bool = False            # JSON 是否有效
    validation_errors: List[str] = field(default_factory=list)


# ─── Rich Content JSON 模板 ───────────────────────────────
# Ozon Rich Content 使用特定 JSON schema
# https://docs.ozon.ru/global/zh-hans/products/upload/adding-content/rich-content/

TEMPLATES = {
    "pet": {
        "name": "pet",
        "sections": [
            {
                "type": "header",
                "title": "О товаре",
                "subtitle": "",
            },
            {
                "type": "text_with_image",
                "title": "Преимущества",
                "text": "",
                "image_url": "",
                "image_position": "right",
            },
            {
                "type": "text_with_image",
                "title": "Характеристики",
                "text": "",
                "image_url": "",
                "image_position": "left",
            },
            {
                "type": "gallery",
                "title": "Фотографии",
                "images": ["", "", ""],
            },
            {
                "type": "text",
                "title": "Уход и использование",
                "text": "",
            },
        ],
    },
    "home": {
        "name": "home",
        "sections": [
            {
                "type": "header",
                "title": "Описание",
                "subtitle": "",
            },
            {
                "type": "gallery",
                "title": "Варианты использования",
                "images": ["", ""],
            },
            {
                "type": "text_with_image",
                "title": "Материалы и качество",
                "text": "",
                "image_url": "",
                "image_position": "right",
            },
            {
                "type": "specs",
                "title": "Характеристики",
                "specs": [{"key": "", "value": ""}],
            },
        ],
    },
    "electronics": {
        "name": "electronics",
        "sections": [
            {
                "type": "header",
                "title": "Обзор товара",
                "subtitle": "",
            },
            {
                "type": "text_with_image",
                "title": "Ключевые особенности",
                "text": "",
                "image_url": "",
                "image_position": "right",
            },
            {
                "type": "specs",
                "title": "Технические характеристики",
                "specs": [{"key": "", "value": ""}],
            },
            {
                "type": "gallery",
                "title": "Комплектация",
                "images": ["", ""],
            },
            {
                "type": "text",
                "title": "Совместимость",
                "text": "",
            },
        ],
    },
    "default": {
        "name": "default",
        "sections": [
            {
                "type": "header",
                "title": "О товаре",
                "subtitle": "",
            },
            {
                "type": "text",
                "title": "Описание",
                "text": "",
            },
            {
                "type": "gallery",
                "title": "Фото",
                "images": [""],
            },
        ],
    },
}


class RichContentGenerator:
    """
    Rich Content JSON 生成器

    用法:
        gen = RichContentGenerator()
        result = gen.generate(
            category="猫抓板",
            description="..." (从 Phase 3 获取),
            image_urls=["https://..."],
            attributes={"Материал": "гофрокартон", ...},
        )
        print(result.json_raw)  # 可粘贴到 Ozon 后台

    Ozon Rich Content JSON 说明:
      https://docs.ozon.ru/global/zh-hans/products/upload/adding-content/rich-content/
    """

    def __init__(self):
        pass

    def generate(
        self,
        category: str,
        description: str = "",
        image_urls: List[str] = None,
        attributes: Dict[str, str] = None,
    ) -> RichContentResult:
        """
        生成 Rich Content JSON

        Args:
            category: 商品品类
            description: 商品描述（从 Phase 3 获取）
            image_urls: 图片URL列表（仅 HTTPS 且允许 Ozon 跨域加载）
            attributes: 属性字典
        """
        image_urls = image_urls or []
        attributes = attributes or {}

        result = RichContentResult()

        # 1. 选择模板
        template = self._select_template(category)
        result.template_name = template["name"]

        # 2. 填充模板
        sections = self._fill_template(template, description, image_urls, attributes, category)

        # 3. 构建最终 JSON
        rich_content = {
            "sections": sections,
        }

        json_str = json.dumps(rich_content, ensure_ascii=False, indent=2)
        result.json_raw = json_str

        # 4. JSON schema 校验
        valid, errors = self._validate(json_str)
        result.valid = valid
        result.validation_errors = errors

        return result

    def _select_template(self, category: str) -> Dict:
        """按品类选择模板"""
        category_lower = category.lower()

        # 宠物类
        pet_keywords = ["кошк", "собак", "питом", "животн", "зоо",
                        "кот", "пес", "пет", "宠物", "猫", "狗"]
        if any(kw in category_lower for kw in pet_keywords):
            return TEMPLATES["pet"]

        # 电子类
        elec_keywords = ["телефон", "электро", "гаджет", "заряд",
                         "наушник", "ноутбук", "苹果", "手机", "充电"]
        if any(kw in category_lower for kw in elec_keywords):
            return TEMPLATES["electronics"]

        # 家居类
        home_keywords = ["дом", "мебел", "кухн", "интерьер",
                         "家居", "收纳", "家居"]
        if any(kw in category_lower for kw in home_keywords):
            return TEMPLATES["home"]

        return TEMPLATES["default"]

    def _fill_template(
        self,
        template: Dict,
        description: str,
        image_urls: List[str],
        attributes: Dict[str, str],
        category: str,
    ) -> List[Dict]:
        """用实际数据填充模板"""
        sections = template["sections"]
        filled = []

        for section in sections:
            s = dict(section)  # 复制

            if s["type"] == "header":
                # 从品类名生成标题
                s["subtitle"] = description[:100] if description else ""

            elif s["type"] == "text_with_image":
                if not s["text"] and description:
                    s["text"] = description[:200]
                if not s["image_url"] and image_urls:
                    s["image_url"] = image_urls[0]

            elif s["type"] == "gallery":
                if not any(s["images"]):
                    s["images"] = image_urls[:5]

            elif s["type"] == "specs":
                if attributes:
                    s["specs"] = [
                        {"key": k, "value": v}
                        for k, v in attributes.items() if v
                    ]

            elif s["type"] == "text":
                if not s["text"] and description:
                    # 取描述中间段
                    words = description.split()
                    mid = len(words) // 2
                    s["text"] = " ".join(words[mid:mid+80])

            filled.append(s)

        return filled

    def _validate(self, json_str: str) -> tuple:
        """JSON schema 校验"""
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            return False, [f"JSON 格式错误: {e}"]

        errors = []

        if not isinstance(data, dict) or "sections" not in data:
            errors.append("缺少 sections 字段")
            return False, errors

        for i, section in enumerate(data["sections"]):
            if "type" not in section:
                errors.append(f"第 {i+1} 块缺少 type 字段")

            # 图片 URL 必须是 HTTPS
            for field in ["image_url", "images"]:
                if field in section:
                    if isinstance(section[field], str) and section[field]:
                        if not section[field].startswith("https://"):
                            errors.append(f"第 {i+1} 块图片URL不是HTTPS: {section[field][:30]}")
                    elif isinstance(section[field], list):
                        for url in section[field]:
                            if url and not url.startswith("https://"):
                                errors.append(f"第 {i+1} 块图片URL不是HTTPS: {url[:30]}")

        return len(errors) == 0, errors

    def get_templates_info(self) -> List[Dict]:
        """获取所有可用模板信息"""
        info = []
        for key, template in TEMPLATES.items():
            sections_summary = []
            for s in template["sections"]:
                sections_summary.append({
                    "type": s["type"],
                    "title": s.get("title", ""),
                })
            info.append({
                "name": template["name"],
                "sections": sections_summary,
                "sections_count": len(template["sections"]),
            })
        return info


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Rich Content 生成器测试")
    print("=" * 60)

    gen = RichContentGenerator()

    # 宠物品类
    result = gen.generate(
        category="猫抓板",
        description=(
            "Ваша кошка точит когти о диван? "
            "Наша когтеточка из гофрокартона решит эту проблему. "
            "Она прочная, устойчивая и безопасная для питомца. "
            "Складная конструкция — удобно хранить. "
            "Экологичный материал — без вреда для животного. "
            "Подходит для кошек любого размера. "
            "Более 5000 довольных покупателей. "
            "Отправим в течение 24 часов!"
        ),
        image_urls=[
            "https://example.com/img1.jpg",
            "https://example.com/img2.jpg",
            "https://example.com/img3.jpg",
        ],
        attributes={
            "Материал": "гофрокартон",
            "Цвет": "коричневый",
            "Назначение": "для кошек",
            "Размер": "50×30×5 см",
        },
    )

    print(f"\n模板: {result.template_name}")
    print(f"有效: {result.valid}")
    if result.validation_errors:
        print(f"错误: {result.validation_errors}")
    print(f"\nJSON:\n{result.json_raw}")

    # 通用模板
    print(f"\n{'='*60}")
    result2 = gen.generate(category="тестовый товар")
    print(f"模板: {result2.template_name}")
    print(f"有效: {result2.valid}")
    print(f"\nJSON:\n{result2.json_raw}")
