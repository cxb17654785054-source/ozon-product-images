# -*- coding: utf-8 -*-
"""Auditable listing fact package for professional Ozon card readiness."""
from __future__ import annotations

import re
from typing import Any


REQUIRED_LISTING_FACT_GROUPS = ("brand", "material", "size", "season", "target_audience")
UNTRUSTED_SOURCE_TYPES = {"ai", "ai_generated", "generated", "llm", "model_generated", "rule_generated"}
NO_BRAND_VALUE_RU = "Нет бренда"
NO_BRAND_SOURCE_TYPE = "operator_no_brand_policy"
NO_BRAND_SOURCE_FIELD = "brand_policy.no_brand"

GROUP_MARKERS = {
    "brand": ("бренд", "brand", "марка", "ownbrand", "нет бренда", "no brand"),
    "material": ("материал", "полиэстер", "хлопок", "ткань", "пластик", "дерево", "металл", "резина"),
    "size": ("размер", "см", "mm", "мм", "cm", " x ", " х ", "×"),
    "season": ("сезон", "всесезон", "лето", "зима", "демисезон"),
    "target_audience": ("для кошек", "для собак", "муж", "жен", "дет", "унисекс"),
}

ATTRIBUTE_GROUP_BY_ID = {
    "85": "brand",
    "470": "target_audience",
    "4958": "target_audience",
}

MATERIAL_PATTERNS = [
    (r"полиэстер|polyester", "полиэстер"),
    (r"хлопок|cotton|棉", "хлопок"),
    (r"ткань|fabric|布", "ткань"),
    (r"пластик|plastic|塑料", "пластик"),
    (r"дерев|wood|材质木|木", "дерево"),
    (r"силикон|silicone|硅胶", "силикон"),
    (r"резин|rubber|橡胶", "резина"),
    (r"металл|metal|金属", "металл"),
]

COLLECTION_TASKS = {
    "brand": "Apply operator no-brand policy; raw supplier brand may be kept only as audit evidence.",
    "material": "Collect product material/composition from 1688 title, details, SKU, or supplier table.",
    "size": "Collect length, width, height, and size specification from 1688 logistics/SKU facts.",
    "season": "Collect season/applicability facts from supplier details or Ozon category attributes.",
    "target_audience": "Collect target audience/use object from product title, details, SKU, or category attributes.",
}


def _attribute_value_text(value: Any) -> str:
    if isinstance(value, dict):
        if value.get("value"):
            return str(value["value"]).strip()
        if value.get("dictionary_value_id"):
            return f"dictionary_value_id:{value['dictionary_value_id']}"
        return ""
    if isinstance(value, list):
        return ", ".join(_attribute_value_text(item) for item in value if _attribute_value_text(item))
    return str(value or "").strip()


def _normalize_source_meta(raw: Any, default_field: str) -> dict:
    if not isinstance(raw, dict):
        return {
            "source_field": default_field,
            "source_type": "ozon_attribute",
            "confidence": 0.8,
        }
    confidence_raw = raw.get("confidence", 0.8)
    try:
        confidence = float(confidence_raw)
    except (TypeError, ValueError):
        confidence = 0.0
    return {
        "source_field": str(raw.get("source_field") or default_field),
        "source_type": str(raw.get("source_type") or raw.get("source") or "ozon_attribute").strip().lower(),
        "confidence": round(confidence, 2),
    }


def _trusted(source_type: str, confidence: float) -> bool:
    return bool(source_type) and source_type not in UNTRUSTED_SOURCE_TYPES and confidence >= 0.7


def _fact(
    *,
    group: str,
    value: str,
    source_field: str,
    source_type: str,
    confidence: float,
) -> dict:
    return {
        "group": group,
        "value": value,
        "source_field": source_field,
        "source_type": source_type,
        "confidence": round(confidence, 2),
        "trusted_for_listing": _trusted(source_type, confidence),
    }


def _infer_collected_product_facts(product: Any) -> dict[str, dict]:
    facts: dict[str, dict] = {}

    length = float(getattr(product, "length_cm", 0) or 0)
    width = float(getattr(product, "width_cm", 0) or 0)
    height = float(getattr(product, "height_cm", 0) or 0)
    if length > 0 and width > 0 and height > 0:
        facts["size"] = _fact(
            group="size",
            value=f"{length:g} x {width:g} x {height:g} cm",
            source_field="length_cm,width_cm,height_cm",
            source_type="collected_product",
            confidence=0.95,
        )

    source_text_fields = [
        ("name", getattr(product, "name", "")),
        ("description", getattr(product, "description", "")),
        ("title_ru_seo", getattr(product, "title_ru_seo", "")),
        ("rich_description", getattr(product, "rich_description", "")),
        ("keyword_ru", getattr(product, "keyword_ru", "")),
    ]
    text = "\n".join(str(item or "") for _, item in source_text_fields).lower()
    material = None
    material_source_field = ""
    for source_field, source_text in source_text_fields:
        material = _extract_material_from_text(str(source_text or "").lower())
        if material:
            material_source_field = source_field
            break
    if material:
        facts.setdefault(
            "material",
            _fact(
                group="material",
                value=material,
                source_field=material_source_field,
                source_type="collected_product",
                confidence=0.75,
            ),
        )
    if re.search(r"(коше|кошек|кот|猫)", text):
        facts.setdefault(
            "target_audience",
            _fact(
                group="target_audience",
                value="для кошек",
                source_field="name/title_ru_seo/keyword_ru",
                source_type="collected_product",
                confidence=0.8,
            ),
        )
    elif re.search(r"(соба|собак|щен|狗)", text):
        facts.setdefault(
            "target_audience",
            _fact(
                group="target_audience",
                value="для собак",
                source_field="name/title_ru_seo/keyword_ru",
                source_type="collected_product",
                confidence=0.8,
            ),
        )

    return facts


def _extract_material_from_text(text: str) -> str | None:
    for pattern, material in MATERIAL_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return material
    return None


def _best_fact(current: dict | None, candidate: dict) -> dict:
    if current is None:
        return candidate
    if candidate["trusted_for_listing"] and not current["trusted_for_listing"]:
        return candidate
    if candidate["confidence"] > current["confidence"]:
        return candidate
    return current


def build_listing_fact_package(
    product: Any,
    attribute_values: dict[str, Any],
    required_groups: list[str] | tuple[str, ...] | None = None,
) -> dict:
    """Build auditable facts required before automated listing can continue."""
    attrs = dict(attribute_values or {})
    active_required_groups = tuple(required_groups or REQUIRED_LISTING_FACT_GROUPS)
    source_meta = attrs.get("_attribute_sources") if isinstance(attrs.get("_attribute_sources"), dict) else {}
    facts: dict[str, dict] = {}

    if "brand" in active_required_groups:
        facts["brand"] = _fact(
            group="brand",
            value=NO_BRAND_VALUE_RU,
            source_field=NO_BRAND_SOURCE_FIELD,
            source_type=NO_BRAND_SOURCE_TYPE,
            confidence=1.0,
        )

    for attr_id, value in attrs.items():
        if str(attr_id).startswith("_"):
            continue
        text = _attribute_value_text(value)
        if not text:
            continue
        semantic_group = ATTRIBUTE_GROUP_BY_ID.get(str(attr_id))
        if semantic_group:
            if semantic_group == "brand":
                continue
            meta = _normalize_source_meta(source_meta.get(str(attr_id)), f"ozon_attributes.{attr_id}")
            candidate = _fact(
                group=semantic_group,
                value=text,
                source_field=meta["source_field"],
                source_type=meta["source_type"],
                confidence=meta["confidence"],
            )
            facts[semantic_group] = _best_fact(facts.get(semantic_group), candidate)
        text_lower = f" {text.lower()} "
        for group, markers in GROUP_MARKERS.items():
            if group == "brand":
                continue
            if any(marker in text_lower for marker in markers):
                meta = _normalize_source_meta(source_meta.get(str(attr_id)), f"ozon_attributes.{attr_id}")
                candidate = _fact(
                    group=group,
                    value=text,
                    source_field=meta["source_field"],
                    source_type=meta["source_type"],
                    confidence=meta["confidence"],
                )
                facts[group] = _best_fact(facts.get(group), candidate)

    for group, fact in _infer_collected_product_facts(product).items():
        facts[group] = _best_fact(facts.get(group), fact)

    missing_groups = [group for group in active_required_groups if group not in facts]
    untrusted_groups = [
        group
        for group in active_required_groups
        if group in facts and not facts[group]["trusted_for_listing"]
    ]
    incomplete_groups = missing_groups + untrusted_groups
    collection_gap_tasks = [
        {
            "group": group,
            "action": COLLECTION_TASKS[group],
            "read_only": True,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        }
        for group in incomplete_groups
    ]
    manual_completion_tasks = [
        {
            "group": group,
            "reason": "missing_source_backed_fact" if group in missing_groups else "ai_or_generated_source_not_allowed",
            "required_action": "Fill or confirm this attribute from collected source facts before guarded preflight.",
        }
        for group in incomplete_groups
    ]
    passed_count = len(active_required_groups) - len(incomplete_groups)

    return {
        "passed": not incomplete_groups,
        "required_groups": list(active_required_groups),
        "facts": facts,
        "missing_groups": missing_groups,
        "untrusted_groups": untrusted_groups,
        "completeness_percent": round(passed_count / len(active_required_groups) * 100) if active_required_groups else 100,
        "collection_gap_tasks": collection_gap_tasks,
        "manual_completion_tasks": manual_completion_tasks,
    }
