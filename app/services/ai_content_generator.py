# -*- coding: utf-8 -*-
"""
AI 增强的商品内容生成
=====================
使用 MiniMax AI 生成专业的俄语标题、描述和卖点。

特点:
- 专业俄语本地化（非翻译）
- SEO 优化标题
- 丰富的商品描述
- 专业的属性填充建议
"""
import json
import logging
from typing import Any

from app.services.minimax_client import MiniMaxClient

logger = logging.getLogger("services.ai_content_generator")


async def generate_professional_russian_content(
    product: Any,
    client: MiniMaxClient | None = None,
) -> dict:
    """
    使用 AI 生成专业的俄语商品内容

    Args:
        product: CollectedProduct 实例
        client: MiniMaxClient 实例

    Returns:
        {
            "title": str,           # SEO 优化的标题
            "description": str,     # 丰富的描述
            "selling_points": list, # 卖点列表
            "attributes": dict,     # AI 建议的属性填充
            "report": dict          # 生成报告
        }
    """
    if client is None:
        client = MiniMaxClient()

    report = {
        "title_generated": False,
        "description_generated": False,
        "selling_points_generated": False,
        "attributes_suggested": 0,
        "warnings": [],
    }

    result = {
        "title": "",
        "description": "",
        "selling_points": [],
        "attributes": {},
        "report": report,
    }

    # 收集商品信息
    name_cn = product.name or ""
    keyword_ru = product.keyword_ru or ""
    category = product.category or ""
    description_cn = product.description or ""
    price_cny = product.price_cny or 0
    weight_g = product.weight_g or 0

    # 1. 生成 SEO 优化的标题
    if keyword_ru:
        # 如果已有俄语关键词，优化标题
        result["title"] = await _generate_seo_title(client, keyword_ru, name_cn, category)
        report["title_generated"] = bool(result["title"])
    else:
        # 从中文生成俄语标题
        result["title"] = await _translate_and_optimize_title(client, name_cn, category)
        report["title_generated"] = bool(result["title"])

    # 2. 生成丰富的描述
    result["description"] = await _generate_rich_description(
        client,
        name_cn=name_cn,
        keyword_ru=keyword_ru,
        description_cn=description_cn,
        price_cny=price_cny,
        weight_g=weight_g,
    )
    report["description_generated"] = bool(result["description"])

    # 3. 生成卖点
    result["selling_points"] = await _generate_selling_points(
        client,
        name_cn=name_cn,
        keyword_ru=keyword_ru,
        description_cn=description_cn,
    )
    report["selling_points_generated"] = bool(result["selling_points"])

    return result


async def _generate_seo_title(
    client: MiniMaxClient,
    keyword_ru: str,
    name_cn: str,
    category: str,
) -> str:
    """生成 SEO 优化的俄语标题"""
    prompt = f"""Ты SEO-эксперт для маркетплейса Ozon. Создай оптимизированный заголовок товара на русском языке.

Правила:
- Длина: 80-120 символов
- Включи ключевые слова для поиска
- Без китайских иероглифов
- Без цен, скидок, контактов
- Только фактическое описание товара

Исходные данные:
- Ключевые слова RU: {keyword_ru}
- Название CN: {name_cn}
- Категория: {category}

Верни только заголовок без объяснений."""

    try:
        title = await client.chat(prompt)
        # 清理和验证
        title = title.strip().strip('"').strip("'")
        if len(title) > 200:
            title = title[:200]
        return title
    except Exception as e:
        logger.error(f"Failed to generate SEO title: {e}")
        return keyword_ru  # 回退到关键词


async def _translate_and_optimize_title(
    client: MiniMaxClient,
    name_cn: str,
    category: str,
) -> str:
    """翻译并优化标题"""
    prompt = f"""Ты эксперт по локализации для Ozon. Переведи название товара на русский язык и оптимизируй для SEO.

Правила:
- Длина: 80-120 символов
- Профессиональный русский язык
- Без китайских иероглифов в результате
- Для российских покупателей

Название на китайском: {name_cn}
Категория: {category}

Верни только русский заголовок."""

    try:
        title = await client.chat(prompt)
        return title.strip().strip('"').strip("'")[:200]
    except Exception as e:
        logger.error(f"Failed to translate title: {e}")
        return ""


async def _generate_rich_description(
    client: MiniMaxClient,
    name_cn: str,
    keyword_ru: str,
    description_cn: str,
    price_cny: float,
    weight_g: float,
) -> str:
    """生成丰富的商品描述"""
    prompt = f"""Ты копирайтер для Ozon. Создай подробное описание товара на русском языке.

Правила:
- Минимум 500 символов
- Профессиональный стиль
- Фактическая информация
- Без цен и скидок
- Без контактов и ссылок
- Структурированный текст с абзацами

Исходные данные:
- Название CN: {name_cn}
- Ключевые слова RU: {keyword_ru}
- Описание CN: {description_cn[:500] if description_cn else ''}
- Вес: {weight_g} г

Структура описания:
1. Введение (что это за товар)
2. Основные характеристики
3. Преимущества
4. Применение
5. Комплектация

Верни только описание без заголовка."""

    try:
        desc = await client.chat(prompt)
        desc = desc.strip()
        # Just log if shorter than 500, don't add to warnings
        if len(desc) < 500:
            logger.warning("Description shorter than 500 chars")
        return desc
    except Exception as e:
        logger.error(f"Failed to generate description: {e}")
        return ""


async def _generate_selling_points(
    client: MiniMaxClient,
    name_cn: str,
    keyword_ru: str,
    description_cn: str,
) -> list[str]:
    """生成商品卖点"""
    prompt = f"""Ты маркетолог для Ozon. Создай 5-6 продающих характеристик товара на русском языке.

Правила:
- Каждая характеристика 1 строка, коротко и емко
- Фактические преимущества
- Без субъективных оценок ("лучший", "топ")
- Без цен и скидок

Исходные данные:
- Название CN: {name_cn}
- Ключевые слова RU: {keyword_ru}
- Описание: {description_cn[:300] if description_cn else ''}

Формат: JSON массив строк, например:
["Компактный размер", "Легкий вес", "Качественные материалы"]

Верни только JSON массив."""

    try:
        response = await client.chat(prompt)
        # 解析 JSON
        import re
        match = re.search(r'\[[\s\S]*\]', response)
        if match:
            points = json.loads(match.group())
            if isinstance(points, list):
                return [str(p).strip() for p in points if str(p).strip()]
    except Exception as e:
        logger.error(f"Failed to generate selling points: {e}")

    return []


async def suggest_attribute_values(
    client: MiniMaxClient,
    attribute_names: list[str],
    product_info: dict,
) -> dict[str, str]:
    """
    使用 AI 建议属性值

    Args:
        client: MiniMaxClient 实例
        attribute_names: 需要填充的属性名称列表
        product_info: 商品信息字典

    Returns:
        {属性名称: 建议值}
    """
    prompt = f"""Ты эксперт по товарам для Ozon. Предложи значения для атрибутов товара.

Товар: {product_info.get('name', '')}
Описание: {product_info.get('description', '')[:300]}
Категория: {product_info.get('category', '')}

Атрибуты для заполнения:
{chr(10).join(f'- {name}' for name in attribute_names)}

Правила:
- Значения на русском языке
- Фактические данные
- Соответствуют категории товара

Формат: JSON объект {{'имя_атрибута': 'значение'}}
Верни только JSON."""

    try:
        response = await client.chat(prompt)
        import re
        match = re.search(r'\{[\s\S]*\}', response)
        if match:
            return json.loads(match.group())
    except Exception as e:
        logger.error(f"Failed to suggest attributes: {e}")

    return {}


async def enrich_product_for_listing(
    product: Any,
    client: MiniMaxClient | None = None,
    fill_attributes: bool = True,
) -> dict:
    """
    完整的商品内容增强，用于上架

    Args:
        product: CollectedProduct 实例
        client: MiniMaxClient 实例
        fill_attributes: 是否填充属性

    Returns:
        完整的增强结果
    """
    if client is None:
        client = MiniMaxClient()

    # 生成基础内容
    content = await generate_professional_russian_content(product, client)

    # 如果需要，生成属性建议
    if fill_attributes:
        # 获取可选属性名称列表（需要从元数据获取）
        # 这里简化处理
        attr_names = [
            "Материал",
            "Цвет",
            "Назначение",
            "Особенности",
            "Возраст",
        ]

        product_info = {
            "name": product.name,
            "description": product.description,
            "category": product.category,
            "keyword_ru": product.keyword_ru,
        }

        content["attributes"] = await suggest_attribute_values(
            client, attr_names, product_info
        )
        content["report"]["attributes_suggested"] = len(content["attributes"])

    return content
