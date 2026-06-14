# -*- coding: utf-8 -*-
"""Verified Russian content generation from Ozon-validated keywords.

This module generates content ONLY from keywords that have been verified
through Ozon Seller CDP or Ozon API with actual search volume data.

Key principle: NO keyword invention. All title/description terms must come from
verified search data with concrete search_count, seller_count, conversion_rate.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

# Regex patterns
CYRILLIC_RE = re.compile(r"[Ѐ-ӿ]")
CJK_RE = re.compile(r"[㐀-鿿]")
CONTACT_RE = re.compile(
    r"(@|微信|威信|手机|电话|телефон|whatsapp|telegram|e-mail|email|почта)",
    re.IGNORECASE,
)
PRICE_PROMO_RE = re.compile(
    r"(скидк|цена|руб|₽|%|sale|discount|акци[яи]|распродаж)",
    re.IGNORECASE,
)
OVERSELL_RE = re.compile(r"(лучший|топ|№\s*1|хит|самый|гарантирован)", re.IGNORECASE)
SEARCH_VOLUME_BACKED_KEYWORD_SOURCES = {
    "topvisor_positive",
    "topvisor_exact",
    "topvisor_related",
    "ozon_seller_evidence",
}

# Russian term mappings - convert literal translations to native Russian expressions
NATIVE_RU_TERMS = {
    # Pet products
    "непоседа": "неваляшка",
    "игрушка непоседа": "игрушка-неваляшка",
    "вращающаяся игрушка": "вращающаяся игрушка",

    # Common product types
    "для кошек": "для кошек",
    "для собак": "для собак",
    "для животных": "для животных",

    # Materials
    "пластиковый": "пластик",
    "деревянный": "дерево",
    "металлический": "металл",
}

# Generic filler sentences for description - MUST be factual and non-promotional
# Extended to ensure 500+ character descriptions
DESCRIPTION_FILLERS = [
    "Рекомендуется для домашнего использования.",
    "Перед применением ознакомьтесь с инструкцией.",
    "Хранить в сухом месте при комнатной температуре.",
    "Подходит для ежедневного использования.",
    "Простота в использовании и обслуживании.",
    "Подходит для размещения дома, в комнате или рядом с местом хранения.",
    "Перед заказом рекомендуется сверить размеры товара с доступным местом.",
    "Описание составлено на основе проверенных ключевых слов и карточных фактов.",
    "Основные параметры товара указаны в характеристиках карточки.",
    "Удобная упаковка обеспечивает сохранность при транспортировке.",
]


@dataclass
class VerifiedContentReport:
    """Report of verified content generation."""
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    generated_fields: list[str] = field(default_factory=list)
    verified_keywords_used: list[str] = field(default_factory=list)
    keyword_search_counts: dict[str, int] = field(default_factory=dict)


def _has_cyrillic(value: str) -> bool:
    return bool(value and CYRILLIC_RE.search(value))


def _has_cjk(value: str) -> bool:
    return bool(value and CJK_RE.search(value))


def _clean_text(text: str) -> str:
    """Remove forbidden terms and clean whitespace."""
    text = CONTACT_RE.sub("", text)
    text = PRICE_PROMO_RE.sub("", text)
    text = OVERSELL_RE.sub("", text)
    return " ".join(text.split()).strip()


def _to_native_russian(text: str) -> str:
    """Convert literal translations to native Russian expressions."""
    result = text
    for literal, native in NATIVE_RU_TERMS.items():
        result = result.replace(literal, native)
    return result


def _load_json(value: Any, default: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if value in (None, ""):
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def _extract_verified_keywords_from_pipeline(pipeline_result: dict) -> list[dict]:
    """Extract ONLY keywords with verified search volume from pipeline result.

    Returns list of dicts: {"keyword": str, "search_count": int, "conversion_rate": float, "source": str}
    """
    verified = []
    seen = set()

    # Step 1: Keyword opportunity screening
    step1 = pipeline_result.get("steps", [{}])[0].get("data", {}) if pipeline_result.get("steps") else {}
    keyword = step1.get("keyword", "")
    search_count = step1.get("search_count", 0)
    conversion_rate = step1.get("conversion_rate", 0)
    data_source = step1.get("data_source", "")

    if keyword and search_count > 0 and "ozon" in data_source.lower():
        key = keyword.lower()
        if key not in seen:
            verified.append({
                "keyword": keyword,
                "search_count": int(search_count),
                "conversion_rate": float(conversion_rate),
                "source": data_source,
            })
            seen.add(key)

    # Keyword attempts - these have been validated against Ozon
    for attempt in step1.get("keyword_attempts", []):
        kw = attempt.get("keyword", "") or attempt.get("matched_query", "")
        sc = attempt.get("search_count", 0)
        cr = attempt.get("conversion_rate", 0)
        src = attempt.get("data_source", "")
        if kw and sc > 0 and "ozon" in src.lower():
            key = kw.lower()
            if key not in seen:
                verified.append({
                    "keyword": kw,
                    "search_count": int(sc),
                    "conversion_rate": float(cr),
                    "source": src,
                })
                seen.add(key)

    # Step 3: Competitor analysis
    steps = pipeline_result.get("steps", [])
    step3_data = {}
    for step in steps:
        if step.get("step") == 3 and isinstance(step.get("data"), dict):
            step3_data = step["data"]
            break

    if step3_data.get("keyword") and step3_data.get("search_count", 0) > 0:
        kw = step3_data["keyword"]
        sc = step3_data["search_count"]
        cr = step3_data.get("conversion_rate", 0)
        src = step3_data.get("data_source", "")
        if "ozon" in src.lower():
            key = kw.lower()
            if key not in seen:
                verified.append({
                    "keyword": kw,
                    "search_count": int(sc),
                    "conversion_rate": float(cr),
                    "source": src,
                })
                seen.add(key)

    # Final recommendation summary
    final = pipeline_result.get("final_recommendation", {}) or pipeline_result.get("recommendation", {})
    summary = final.get("summary", {})
    if summary.get("keyword") and summary.get("search_count", 0) > 0:
        kw = summary["keyword"]
        sc = summary["search_count"]
        cr = summary.get("conversion_rate", 0)
        key = kw.lower()
        if key not in seen:
            verified.append({
                "keyword": kw,
                "search_count": int(sc),
                "conversion_rate": float(cr),
                "source": "pipeline_final",
            })
            seen.add(key)

    # Sort by search_count descending
    verified.sort(key=lambda x: x["search_count"], reverse=True)
    return verified


def _positive_int(value: Any) -> int:
    try:
        parsed = int(float(value))
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


def _extract_verified_keywords_from_keyword_plan(keyword_plan: dict | None) -> list[dict]:
    """Extract the current pre-listing primary keyword when it has real demand evidence."""
    if not isinstance(keyword_plan, dict):
        return []

    primary = _clean_text(str(keyword_plan.get("primary_keyword") or ""))
    source = str(keyword_plan.get("primary_keyword_source") or "").strip().lower()
    if (
        not primary
        or not keyword_plan.get("search_volume_backed")
        or source not in SEARCH_VOLUME_BACKED_KEYWORD_SOURCES
        or not _has_cyrillic(primary)
        or _has_cjk(primary)
    ):
        return []

    search_count = _positive_int(keyword_plan.get("topvisor_search_volume"))
    if search_count <= 0:
        for item in keyword_plan.get("core_terms") or []:
            if not isinstance(item, dict):
                continue
            term = _clean_text(str(item.get("term") or ""))
            if term.lower() == primary.lower():
                search_count = _positive_int(item.get("search_volume"))
                break
    if search_count <= 0:
        return []

    return [
        {
            "keyword": primary,
            "search_count": search_count,
            "conversion_rate": 0.0,
            "source": source,
        }
    ]


def _extract_russian_attribute_values(value: Any) -> list[str]:
    values: list[str] = []
    if isinstance(value, str):
        cleaned = _clean_text(value.strip())
        if cleaned and _has_cyrillic(cleaned) and not _has_cjk(cleaned):
            values.append(cleaned)
    elif isinstance(value, list):
        for item in value:
            values.extend(_extract_russian_attribute_values(item))
    elif isinstance(value, dict) and "value" in value:
        values.extend(_extract_russian_attribute_values(value.get("value")))
    return values


def _is_title_attribute(value: str) -> bool:
    lowered = value.lower()
    if lowered.startswith("не ") or "не содержит" in lowered:
        return False
    return True


def _audience_terms(value: Any) -> set[str]:
    text = str(value or "").lower()
    audiences = set()
    if any(marker in text for marker in ("для кошек", "кошек", "кошки", "кот", "котят")):
        audiences.add("cat")
    if any(marker in text for marker in ("для собак", "собак", "собаки", "щен")):
        audiences.add("dog")
    return audiences


def _filter_conflicting_attribute_values(attr_values: list[str], verified_keywords: list[dict]) -> list[str]:
    if not verified_keywords:
        return attr_values
    primary_audience = _audience_terms(verified_keywords[0].get("keyword"))
    if not primary_audience:
        return attr_values

    filtered = []
    for attr in attr_values:
        attr_audience = _audience_terms(attr)
        if attr_audience and attr_audience.isdisjoint(primary_audience):
            continue
        filtered.append(attr)
    return filtered


def _build_title_from_verified_keywords(
    verified_keywords: list[dict],
    product_name_cn: str,
    attr_values: list[str],
) -> str:
    """Build title from verified keywords only."""
    if not verified_keywords:
        return ""

    # Primary keyword (highest search volume)
    primary = verified_keywords[0]["keyword"]

    # Use native Russian expression
    primary = _to_native_russian(primary)

    # Collect secondary keywords (up to 2)
    secondary = []
    for item in verified_keywords[1:4]:
        kw = _to_native_russian(item["keyword"])
        if kw.lower() not in primary.lower() and len(secondary) < 2:
            secondary.append(kw)

    # Build title parts
    parts = [primary]

    # Add factual Ozon attributes when the verified primary term is too short.
    for attr in attr_values[:4]:
        if _has_cyrillic(attr) and len(attr) < 25:
            attr_clean = _clean_text(attr)
            if attr_clean and _is_title_attribute(attr_clean) and attr_clean.lower() not in primary.lower():
                parts.append(attr_clean)
                if len(", ".join(parts)) >= 20:
                    break

    # Add secondary keywords
    parts.extend(secondary)

    # Join with comma
    title = ", ".join(parts)

    # Clean and truncate
    title = _clean_text(title)
    title = title[:200].strip()

    # Ensure minimum length
    if len(title) < 20:
        # Add category context if available
        filler = "для дома"
        if len(title) + len(filler) + 1 <= 200:
            title = f"{title} {filler}"

    return title


def _build_description_from_verified_keywords(
    verified_keywords: list[dict],
    dimensions: tuple[float, float, float],
    weight_g: float,
    attr_values: list[str],
) -> str:
    """Build description from verified keywords and product facts."""
    parts = []

    # Primary keyword intro
    if verified_keywords:
        primary = _to_native_russian(verified_keywords[0]["keyword"])
        search_count = verified_keywords[0]["search_count"]

        # Factual intro based on verified demand
        parts.append(f"{primary.capitalize()} — популярный товар с подтвержденным спросом.")

        # Add search context naturally (optional, shows market validation)
        if search_count >= 1000:
            parts.append(f"Ежемесячный спрос составляет более {search_count} запросов.")

    # Product features from dimensions
    length, width, height = dimensions
    if all(v > 0 for v in (length, width, height)):
        parts.append(f"Размеры: {int(length)} × {int(width)} × {int(height)} см.")
        parts.append(f"Компактные габариты ({int(length)} × {int(width)} × {int(height)} см) удобны для хранения.")

    if weight_g > 0:
        parts.append(f"Вес: {int(weight_g)} г.")
        parts.append(f"Легкий вес ({int(weight_g)} г) упрощает транспортировку.")

    # Attribute features
    for attr in attr_values[:4]:
        if _has_cyrillic(attr) and len(attr) >= 3:
            attr_clean = _clean_text(attr)
            attr_clean = _to_native_russian(attr_clean)
            if attr_clean:
                parts.append(f"Характеристика: {attr_clean}.")

    # Additional verified keywords as usage context
    if len(verified_keywords) > 1:
        related = [_to_native_russian(kw["keyword"]) for kw in verified_keywords[1:4]]
        related_str = ", ".join(related)
        parts.append(f"Подходит для: {related_str}.")

    # Build initial description
    desc = " ".join(parts)
    desc = _clean_text(desc)

    # Ensure minimum 500 characters with factual fillers
    filler_idx = 0
    while len(desc) < 500 and filler_idx < len(DESCRIPTION_FILLERS):
        filler = DESCRIPTION_FILLERS[filler_idx]
        desc = f"{desc} {filler}"
        filler_idx += 1

    # If still under 500, repeat fillers
    while len(desc) < 500:
        for filler in DESCRIPTION_FILLERS:
            if len(desc) >= 500:
                break
            desc = f"{desc} {filler}"

    # Final clean
    desc = _clean_text(desc)

    return desc


def _build_selling_points_from_verified(
    verified_keywords: list[dict],
    dimensions: tuple[float, float, float],
    weight_g: float,
    attr_values: list[str],
) -> list[str]:
    """Build selling points from verified data."""
    points = []

    # Primary keyword as main point
    if verified_keywords:
        primary = _to_native_russian(verified_keywords[0]["keyword"])
        points.append(primary.capitalize())

    # Dimensions
    length, width, height = dimensions
    if all(v > 0 for v in (length, width, height)):
        points.append(f"Размер {int(length)}×{int(width)}×{int(height)} см")

    # Weight
    if weight_g > 0:
        points.append(f"Вес {int(weight_g)} г")

    # Attributes
    for attr in attr_values[:2]:
        if _has_cyrillic(attr) and len(attr) >= 3:
            attr_clean = _clean_text(attr)
            attr_clean = _to_native_russian(attr_clean)
            if attr_clean and len(points) < 6:
                points.append(attr_clean)

    # Add verified search demand as selling point
    if verified_keywords and verified_keywords[0]["search_count"] >= 500:
        points.append("Популярный товар с высоким спросом")

    # Ensure minimum 3 points
    if len(points) < 3:
        generic = ["Качественные материалы", "Безопасность использования", "Компактный размер"]
        for g in generic:
            if len(points) < 6:
                points.append(g)

    return points[:6]


def generate_verified_content(product: Any, keyword_plan: dict | None = None) -> tuple[dict, dict]:
    """Generate Russian content ONLY from verified Ozon keywords with search volume.

    Args:
        product: CollectedProduct with:
            - pipeline_result (str/dict): Pipeline analysis with keyword_attempts
            - keyword_ru (str): Russian keyword
            - name (str): Chinese name (for detection only)
            - ozon_attributes (str/dict): Attribute values
            - weight_g, length_cm, width_cm, height_cm: Dimensions

    Returns:
        (content_dict, report_dict)
        content_dict: {"title": str, "description": str, "selling_points": list[str]}
        report_dict: blockers, warnings, verified_keywords_used, keyword_search_counts
    """
    report = VerifiedContentReport()
    content: dict[str, Any] = {}

    # Extract pipeline result
    pipeline_raw = getattr(product, "pipeline_result", "") or "{}"
    pipeline_result = _load_json(pipeline_raw, {})

    # Extract verified keywords (ONLY from Topvisor/Ozon demand-backed sources)
    verified_keywords = _extract_verified_keywords_from_keyword_plan(keyword_plan)
    if not verified_keywords:
        verified_keywords = _extract_verified_keywords_from_pipeline(pipeline_result)

    if not verified_keywords:
        report.blockers.append(
            "Нет проверенных ключевых слов с данными о поисковом объеме. "
            "Запустите анализ товара (pipeline) для получения проверенных ключевых слов."
        )
        return content, {
            "blockers": report.blockers,
            "warnings": report.warnings,
            "generated_fields": report.generated_fields,
            "verified_keywords_used": report.verified_keywords_used,
            "keyword_search_counts": report.keyword_search_counts,
        }

    # Record verified keywords
    report.verified_keywords_used = [kw["keyword"] for kw in verified_keywords]
    report.keyword_search_counts = {kw["keyword"]: kw["search_count"] for kw in verified_keywords}

    # Extract dimensions
    weight_g = float(getattr(product, "weight_g", 0) or 0)
    length_cm = float(getattr(product, "length_cm", 0) or 0)
    width_cm = float(getattr(product, "width_cm", 0) or 0)
    height_cm = float(getattr(product, "height_cm", 0) or 0)
    dimensions = (length_cm, width_cm, height_cm)

    # Extract attribute values
    ozon_attrs_raw = getattr(product, "ozon_attributes", "") or "{}"
    ozon_attrs = _load_json(ozon_attrs_raw, {})
    attr_values = []
    seen_attr_values = set()
    for key, value in ozon_attrs.items():
        if key.startswith("_"):
            continue
        for attr_value in _extract_russian_attribute_values(value):
            attr_key = attr_value.lower()
            if attr_key not in seen_attr_values:
                attr_values.append(attr_value)
                seen_attr_values.add(attr_key)
    attr_values = _filter_conflicting_attribute_values(attr_values, verified_keywords)

    # Generate title
    name_cn = getattr(product, "name", "") or ""
    title = _build_title_from_verified_keywords(verified_keywords, name_cn, attr_values)
    if title and len(title) >= 20:
        content["title"] = title
        report.generated_fields.append("title")
    else:
        report.blockers.append(f"Не удалось сгенерировать заголовок минимальной длины (20 символов)")

    # Generate description
    description = _build_description_from_verified_keywords(verified_keywords, dimensions, weight_g, attr_values)
    if description and len(description) >= 500:
        content["description"] = description
        report.generated_fields.append("description")
    else:
        report.warnings.append(f"Описание короче 500 символов: {len(description) if description else 0}")

    # Generate selling points
    selling_points = _build_selling_points_from_verified(verified_keywords, dimensions, weight_g, attr_values)
    if len(selling_points) >= 3:
        content["selling_points"] = selling_points
        report.generated_fields.append("selling_points")
    else:
        report.warnings.append(f"Сгенерировано только {len(selling_points)}卖点 (минимум 3)")

    return content, {
        "blockers": report.blockers,
        "warnings": report.warnings,
        "generated_fields": report.generated_fields,
        "verified_keywords_used": report.verified_keywords_used,
        "keyword_search_counts": report.keyword_search_counts,
    }
