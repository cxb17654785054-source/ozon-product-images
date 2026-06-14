# -*- coding: utf-8 -*-
"""Deterministic Ozon attribute autofill from cached metadata and product facts."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AutofillReport:
    """Report of what was done during autofill."""

    filled_attribute_ids: list[int] = field(default_factory=list)
    preserved_attribute_ids: list[int] = field(default_factory=list)
    unresolved_required_attribute_ids: list[int] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AttributeFill:
    """A deterministic attribute value plus its audit source."""

    value: Any
    source_type: str
    source_field: str
    confidence: float


COLOR_WORDS_EN_RU = {
    "white": "\u0431\u0435\u043b\u044b\u0439",
    "black": "\u0447\u0435\u0440\u043d\u044b\u0439",
    "red": "\u043a\u0440\u0430\u0441\u043d\u044b\u0439",
    "blue": "\u0441\u0438\u043d\u0438\u0439",
    "green": "\u0437\u0435\u043b\u0435\u043d\u044b\u0439",
    "yellow": "\u0436\u0435\u043b\u0442\u044b\u0439",
    "orange": "\u043e\u0440\u0430\u043d\u0436\u0435\u0432\u044b\u0439",
    "pink": "\u0440\u043e\u0437\u043e\u0432\u044b\u0439",
    "purple": "\u0444\u0438\u043e\u043b\u0435\u0442\u043e\u0432\u044b\u0439",
    "gray": "\u0441\u0435\u0440\u044b\u0439",
    "grey": "\u0441\u0435\u0440\u044b\u0439",
    "brown": "\u043a\u043e\u0440\u0438\u0447\u043d\u0435\u0432\u044b\u0439",
    "beige": "\u0431\u0435\u0436\u0435\u0432\u044b\u0439",
    "gold": "\u0437\u043e\u043b\u043e\u0442\u043e\u0439",
    "silver": "\u0441\u0435\u0440\u0435\u0431\u0440\u044f\u043d\u044b\u0439",
}

MATERIAL_PATTERNS = [
    (r"polyester|\u043f\u043e\u043b\u0438\u044d\u0441\u0442\u0435\u0440", "\u043f\u043e\u043b\u0438\u044d\u0441\u0442\u0435\u0440"),
    (r"cotton|\u0445\u043b\u043e\u043f\u043e\u043a|\u68c9", "\u0445\u043b\u043e\u043f\u043e\u043a"),
    (r"fabric|\u0442\u043a\u0430\u043d|\u5e03", "\u0442\u043a\u0430\u043d\u044c"),
    (r"wood|\u6750\u8d28\u6728|\u6728|\u0434\u0435\u0440\u0435\u0432", "\u0434\u0435\u0440\u0435\u0432\u043e"),
    (r"plastic|\u5851\u6599|\u043f\u043b\u0430\u0441\u0442\u0438\u043a", "\u043f\u043b\u0430\u0441\u0442\u0438\u043a"),
    (r"rubber|\u6a61\u80f6|\u0440\u0435\u0437\u0438\u043d", "\u0440\u0435\u0437\u0438\u043d\u0430"),
    (r"silicone|\u7845\u80f6|\u0441\u0438\u043b\u0438\u043a\u043e\u043d", "\u0441\u0438\u043b\u0438\u043a\u043e\u043d"),
    (r"metal|\u91d1\u5c5e|\u043c\u0435\u0442\u0430\u043b\u043b", "\u043c\u0435\u0442\u0430\u043b\u043b"),
]


def _normalize_name(name: str) -> str:
    return (name or "").strip().lower()


def _name_has_any(name: str, needles: tuple[str, ...]) -> bool:
    normalized = _normalize_name(name)
    return any(needle in normalized for needle in needles)


def _is_empty_value(value: Any) -> bool:
    if isinstance(value, AttributeFill):
        return _is_empty_value(value.value)
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, dict):
        return not value or value.get("dictionary_value_id") in (None, "")
    if isinstance(value, list):
        return len(value) == 0
    return False


def _extract_material_from_text(text: str) -> str | None:
    if not text:
        return None
    for pattern, material in MATERIAL_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return material
    return None


def _extract_material_fill(product: Any) -> AttributeFill | None:
    source_fields = [
        ("name", getattr(product, "name", "") or ""),
        ("description", getattr(product, "description", "") or ""),
        ("main_sku_name", getattr(product, "main_sku_name", "") or ""),
    ]
    sku_text = "\n".join(str(option) for option in (getattr(product, "sku_options", None) or []))
    source_fields.append(("sku_options", sku_text))
    for source_field, text in source_fields:
        material = _extract_material_from_text(text)
        if material:
            return AttributeFill(
                value=material,
                source_type="collected_product",
                source_field=source_field,
                confidence=0.75,
            )
    return None


def _extract_color_from_text(text: str) -> str | None:
    if not text:
        return None
    text_lower = text.lower().strip()
    if text_lower in COLOR_WORDS_EN_RU:
        return COLOR_WORDS_EN_RU[text_lower]
    for word in re.split(r"[\s,;/_-]+", text_lower):
        if word in COLOR_WORDS_EN_RU:
            return COLOR_WORDS_EN_RU[word]
    return None


def _find_dictionary_value_id(value: str, dictionary_values: list[dict]) -> int | None:
    if not value or not dictionary_values:
        return None
    value_lower = value.strip().lower()
    for item in dictionary_values:
        dict_value = str(item.get("value", ""))
        if dict_value and dict_value.strip().lower() == value_lower:
            return item.get("id")
    return None


def _find_dictionary_value_ids(values: list[str], dictionary_values: list[dict]) -> list[int]:
    ids: list[int] = []
    for value in values:
        dict_id = _find_dictionary_value_id(value, dictionary_values)
        if dict_id and dict_id not in ids:
            ids.append(dict_id)
    return ids


def _dictionary_id_by_id(dictionary_values: list[dict], value_id: int | None) -> int | None:
    if value_id is None:
        return None
    for item in dictionary_values:
        if item.get("id") == value_id:
            return int(value_id)
    return None


def _get_attribute_dict_values(metadata: dict, attr_id: int) -> list[dict]:
    return metadata.get("dictionary_values", {}).get(str(attr_id), [])


def _get_source_text(product: Any) -> str:
    parts = [
        getattr(product, "name", "") or "",
        getattr(product, "description", "") or "",
        getattr(product, "main_sku_name", "") or "",
    ]
    parts.extend(str(option) for option in (getattr(product, "sku_options", None) or []))
    return "\n".join(parts)


def _iter_product_text_fields(product: Any) -> list[tuple[str, str]]:
    fields = [
        ("name", getattr(product, "name", "") or ""),
        ("description", getattr(product, "description", "") or ""),
        ("main_sku_name", getattr(product, "main_sku_name", "") or ""),
    ]
    sku_text = "\n".join(str(option) for option in (getattr(product, "sku_options", None) or []))
    fields.append(("sku_options", sku_text))
    api_data = getattr(product, "api_data", None) or {}
    if isinstance(api_data, dict):
        for key in ("specSnapshot", "spec_snapshot", "skuInfo", "sku_info"):
            value = api_data.get(key)
            if value:
                fields.append((f"api_data.{key}", str(value)))
    return fields


def _extract_article_number_fill(product: Any) -> AttributeFill | None:
    patterns = [
        (r"(?:货号|商品货号|产品货号|款号|型号|编号)\s*[:：]?\s*([A-Za-z0-9][A-Za-z0-9._/-]{2,})", "article_number"),
        (r"(?:артикул|модель|код модели|model|article|item\s*no\.?|sku)\s*[:：#-]?\s*([A-Za-z0-9][A-Za-z0-9._/-]{2,})", "article_number"),
    ]
    for source_field, text in _iter_product_text_fields(product):
        if not text:
            continue
        for pattern, suffix in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                value = match.group(1).strip(" .,:;，。；")
                if value:
                    return AttributeFill(
                        value=value,
                        source_type="collected_product",
                        source_field=f"{source_field}.{suffix}",
                        confidence=0.9,
                    )
    return None


def _preserve_existing_value(
    result: dict[str, Any],
    report: AutofillReport,
    source_meta: dict[str, dict],
    attr_id: int,
    attr_name: str,
    existing_value: Any,
    has_dictionary: bool,
    is_required: bool,
    dict_values: list[dict],
) -> bool:
    if _is_empty_value(existing_value):
        return False
    attr_id_str = str(attr_id)
    existing_source = source_meta.get(attr_id_str)
    if has_dictionary and isinstance(existing_value, str):
        dict_id = _find_dictionary_value_id(existing_value, dict_values)
        if dict_id:
            result[attr_id_str] = {"dictionary_value_id": dict_id}
            if existing_source:
                result["_attribute_sources"][attr_id_str] = existing_source
            else:
                result["_attribute_sources"][attr_id_str] = {
                    "source_type": "ozon_attribute",
                    "source_field": f"ozon_attributes.{attr_id_str}",
                    "confidence": 0.8,
                }
            report.preserved_attribute_ids.append(attr_id)
        elif is_required:
            report.unresolved_required_attribute_ids.append(attr_id)
            report.warnings.append(
                f"Required attribute '{attr_name}' (id={attr_id}) has value "
                f"'{existing_value}' that does not match any dictionary option"
            )
        return True
    result[attr_id_str] = existing_value
    if existing_source:
        result["_attribute_sources"][attr_id_str] = existing_source
    else:
        result["_attribute_sources"][attr_id_str] = {
            "source_type": "ozon_attribute",
            "source_field": f"ozon_attributes.{attr_id_str}",
            "confidence": 0.8,
        }
    report.preserved_attribute_ids.append(attr_id)
    return True


def _fill_special_attribute(product: Any, metadata: dict, attr_id: int, attr_name: str) -> AttributeFill | None:
    name = _normalize_name(attr_name)
    dict_values = _get_attribute_dict_values(metadata, attr_id)

    # Brand (id=85) - always use "\u041d\u0435\u0442 \u0431\u0440\u0435\u043d\u0434\u0430" (No brand) for cross-border sellers
    if attr_id == 85 or _name_has_any(name, ("\u0431\u0440\u0435\u043d\u0434", "brand", "\u0442\u043e\u0440\u0433\u043e\u0432\u0430\u044f \u043c\u0430\u0440\u043a\u0430")):
        # Find "\u041d\u0435\u0442 \u0431\u0440\u0435\u043d\u0434\u0430" in dictionary values
        no_brand_id = _find_no_brand_dictionary_id(dict_values)
        if no_brand_id:
            return AttributeFill(
                value={"dictionary_value_id": no_brand_id},
                source_type="ozon_official_dictionary",
                source_field=f"metadata.dictionary_values.{attr_id}",
                confidence=0.95,
            )
        # Fallback: search for common no-brand patterns
        for pattern in ["\u043d\u0435\u0442 \u0431\u0440\u0435\u043d\u0434\u0430", "no brand", "\u0431\u0435\u0437 \u0431\u0440\u0435\u043d\u0434\u0430", "unbranded", "\u043d\u0435\u0438\u0437\u0432\u0435\u0441\u0442\u043d\u044b\u0439", "generic"]:
            dict_id = _find_dictionary_value_id(pattern, dict_values)
            if dict_id:
                return AttributeFill(
                    value={"dictionary_value_id": dict_id},
                    source_type="ozon_official_dictionary",
                    source_field=f"metadata.dictionary_values.{attr_id}",
                    confidence=0.95,
                )
        return AttributeFill(
            value="\u041d\u0435\u0442 \u0431\u0440\u0435\u043d\u0434\u0430",
            source_type="operator_no_brand_policy",
            source_field="brand_policy.no_brand",
            confidence=1.0,
        )

    if _name_has_any(name, ("type", "\u0442\u0438\u043f")):
        type_dict_id = _dictionary_id_by_id(dict_values, metadata.get("type_id"))
        if type_dict_id:
            return AttributeFill(
                value={"dictionary_value_id": type_dict_id},
                source_type="ozon_official_dictionary",
                source_field="metadata.type_id",
                confidence=0.95,
            )

    if _name_has_any(name, ("model", "\u043c\u043e\u0434\u0435\u043b\u044c", "\u043d\u0430\u0437\u0432\u0430\u043d\u0438\u0435 \u043c\u043e\u0434\u0435\u043b\u0438")):
        article_fill = _extract_article_number_fill(product)
        if article_fill:
            return article_fill
        product_id = getattr(product, "id", None)
        if product_id:
            return AttributeFill(
                value=f"PLATFORM-{product_id}",
                source_type="system_deterministic",
                source_field="product.id",
                confidence=0.9,
            )

    if _name_has_any(name, ("\u0435\u0434\u0438\u043d\u0438\u0446", "quantity", "units")):
        return AttributeFill(value="1", source_type="system_deterministic", source_field="unit_count_default", confidence=0.75)

    if _name_has_any(name, ("\u043f\u0440\u0435\u0434\u043d\u0430\u0437\u043d\u0430\u0447\u0435\u043d\u043e", "for pets", "animal")):
        source_text = _get_source_text(product).lower()
        candidates = []
        if "\u72d7" in source_text or "\u0441\u043e\u0431\u0430\u043a" in source_text or "dog" in source_text:
            candidates.append("\u0414\u043b\u044f \u0441\u043e\u0431\u0430\u043a")
        if "\u732b" in source_text or "\u043a\u043e\u0448" in source_text or "cat" in source_text:
            candidates.append("\u0414\u043b\u044f \u043a\u043e\u0448\u0435\u043a")
        dict_ids = _find_dictionary_value_ids(candidates, dict_values)
        if dict_ids:
            return AttributeFill(
                value=[{"dictionary_value_id": dict_id} for dict_id in dict_ids],
                source_type="collected_product",
                source_field="name,description,main_sku_name,sku_options",
                confidence=0.8,
            )

    return None


def _find_no_brand_dictionary_id(dict_values: list[dict]) -> int | None:
    """Find the '\u041d\u0435\u0442 \u0431\u0440\u0435\u043d\u0434\u0430' (No brand) dictionary value ID.

    Only explicit no-brand dictionary values are safe. Guessing a real brand
    would create false product facts and may publish an invalid listing.
    """
    if not dict_values:
        return None

    # Priority 1: Exact match for common no-brand patterns
    exact_patterns = [
        "\u043d\u0435\u0442 \u0431\u0440\u0435\u043d\u0434\u0430",
        "\u041d\u0435\u0442 \u0431\u0440\u0435\u043d\u0434\u0430",
        "NO BRAND",
        "No Brand",
        "no brand",
        "Unbranded",
        "Generic",
        "Other",
        "N/A",
        "---",
    ]

    for pattern in exact_patterns:
        for item in dict_values:
            val = str(item.get("value", "")).strip()
            if val.lower() == pattern.lower():
                return item.get("id")

    return None


def _fill_generic_attribute(product: Any, attr_name: str) -> AttributeFill | None:
    """\u6839\u636e\u5c5e\u6027\u540d\u79f0\u81ea\u52a8\u586b\u5145\u901a\u7528\u5c5e\u6027"""
    name = _normalize_name(attr_name)

    # \u5c3a\u5bf8
    if _name_has_any(name, ("size", "dimension", "dimensions", "\u0440\u0430\u0437\u043c\u0435\u0440", "\u0433\u0430\u0431\u0430\u0440\u0438\u0442")):
        length = float(getattr(product, "length_cm", 0) or 0)
        width = float(getattr(product, "width_cm", 0) or 0)
        height = float(getattr(product, "height_cm", 0) or 0)
        if length > 0 and width > 0 and height > 0:
            return AttributeFill(
                value=f"{int(length)} x {int(width)} x {int(height)} \u0441\u043c",
                source_type="collected_product",
                source_field="length_cm,width_cm,height_cm",
                confidence=0.95,
            )

    # \u91cd\u91cf
    if _name_has_any(name, ("weight", "\u0432\u0435\u0441", "\u043c\u0430\u0441\u0441\u0430")):
        weight = float(getattr(product, "weight_g", 0) or 0)
        if weight > 0:
            return AttributeFill(
                value=int(weight),
                source_type="collected_product",
                source_field="weight_g",
                confidence=0.95,
            )

    # \u6750\u8d28
    if _name_has_any(name, ("material", "\u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b", "\u0441\u043e\u0441\u0442\u0430\u0432")):
        return _extract_material_fill(product)

    # \u989c\u8272
    if _name_has_any(name, ("color", "colour", "\u0446\u0432\u0435\u0442")):
        color = _extract_color_from_text(getattr(product, "main_sku_name", "") or "")
        if color:
            return AttributeFill(
                value=color,
                source_type="collected_product",
                source_field="main_sku_name",
                confidence=0.8,
            )
        for option in getattr(product, "sku_options", None) or []:
            color = _extract_color_from_text(str(option))
            if color:
                return AttributeFill(
                    value=color,
                    source_type="collected_product",
                    source_field="sku_options",
                    confidence=0.8,
                )

    # \u539f\u4ea7\u56fd
    if _name_has_any(name, ("country", "\u0441\u0442\u0440\u0430\u043d\u0430")):
        if "1688.com" in (getattr(product, "url_1688", "") or ""):
            return AttributeFill(
                value="\u041a\u0438\u0442\u0430\u0439",
                source_type="collected_product",
                source_field="url_1688",
                confidence=0.9,
            )

    # \u5ba0\u7269\u73a9\u5177\u7279\u5b9a\u5c5e\u6027
    # \u9002\u7528\u5ba0\u7269\u7c7b\u578b (\u041f\u0440\u0435\u0434\u043d\u0430\u0437\u043d\u0430\u0447\u0435\u043d\u043e)
    if _name_has_any(name, ("\u043f\u0440\u0435\u0434\u043d\u0430\u0437\u043d\u0430\u0447\u0435\u043d", "\u0434\u043b\u044f \u0436\u0438\u0432\u043e\u0442\u043d\u044b\u0445", "\u0434\u043b\u044f \u043f\u0438\u0442\u043e\u043c\u0446", "\u043d\u0430\u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435")):
        source_text = _get_source_text(product).lower()
        candidates = []
        if "\u72d7" in source_text or "\u0441\u043e\u0431\u0430\u043a" in source_text or "dog" in source_text:
            candidates.append("\u0414\u043b\u044f \u0441\u043e\u0431\u0430\u043a")
        if "\u732b" in source_text or "\u043a\u043e\u0448" in source_text or "cat" in source_text:
            candidates.append("\u0414\u043b\u044f \u043a\u043e\u0448\u0435\u043a")
        if candidates:
            return AttributeFill(
                value=", ".join(candidates),
                source_type="collected_product",
                source_field="name,description,main_sku_name,sku_options",
                confidence=0.8,
            )

    # \u73a9\u5177\u7c7b\u578b (\u0412\u0438\u0434 \u0438\u0433\u0440\u0443\u0448\u043a\u0438)
    if _name_has_any(name, ("\u0432\u0438\u0434 \u0438\u0433\u0440\u0443\u0448\u043a\u0438", "\u0442\u0438\u043f \u0438\u0433\u0440\u0443\u0448\u043a\u0438", "\u0442\u0438\u043f \u0442\u043e\u0432\u0430\u0440\u0430")):
        source_text = _get_source_text(product).lower()
        # \u6839\u636e\u5173\u952e\u8bcd\u5224\u65ad\u73a9\u5177\u7c7b\u578b
        if "\u043c\u044f\u0447" in source_text or "\u7403" in source_text or "ball" in source_text:
            return AttributeFill("\u041c\u044f\u0447", "collected_product", "name,description,main_sku_name,sku_options", 0.75)
        if "\u0434\u0440\u0430\u0437\u043d\u0438\u043b\u043a\u0430" in source_text or "\u9017\u732b" in source_text:
            return AttributeFill(
                "\u0423\u0434\u043e\u0447\u043a\u0430-\u0434\u0440\u0430\u0437\u043d\u0438\u043b\u043a\u0430",
                "collected_product",
                "name,description,main_sku_name,sku_options",
                0.75,
            )
        if "\u043a\u0430\u043d\u0430\u0442" in source_text or "\u0432\u0435\u0440\u0435\u0432\u043a" in source_text or "\u7ef3" in source_text:
            return AttributeFill(
                "\u041a\u0430\u043d\u0430\u0442, \u0432\u0435\u0440\u0435\u0432\u043a\u0430",
                "collected_product",
                "name,description,main_sku_name,sku_options",
                0.75,
            )
        if "\u043a\u043e\u0433\u0442\u0435\u0442\u043e\u0447\u043a" in source_text or "\u732b\u6293" in source_text:
            return AttributeFill(
                "\u041a\u043e\u0433\u0442\u0435\u0442\u043e\u0447\u043a\u0430",
                "collected_product",
                "name,description,main_sku_name,sku_options",
                0.75,
            )
        return AttributeFill(
            "\u0418\u043d\u0442\u0435\u0440\u0430\u043a\u0442\u0438\u0432\u043d\u0430\u044f \u0438\u0433\u0440\u0443\u0448\u043a\u0430",
            "category_default",
            "attribute_name",
            0.55,
        )

    # \u5305\u88c5\u7c7b\u578b (\u0422\u0438\u043f \u0443\u043f\u0430\u043a\u043e\u0432\u043a\u0438)
    if _name_has_any(name, ("\u0442\u0438\u043f \u0443\u043f\u0430\u043a\u043e\u0432\u043a\u0438", "\u0443\u043f\u0430\u043a\u043e\u0432\u043a\u0430")):
        return AttributeFill(
            "\u041f\u043e\u043b\u0438\u044d\u0442\u0438\u043b\u0435\u043d\u043e\u0432\u044b\u0439 \u043f\u0430\u043a\u0435\u0442",
            "category_default",
            "attribute_name",
            0.55,
        )

    # \u9002\u7528\u573a\u666f (\u041c\u0435\u0441\u0442\u043e \u0438\u0441\u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u043d\u0438\u044f)
    if _name_has_any(name, ("\u043c\u0435\u0441\u0442\u043e \u0438\u0441\u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u043d\u0438\u044f", "\u043c\u0435\u0441\u0442\u043e")):
        return AttributeFill("\u0414\u043e\u043c", "category_default", "attribute_name", 0.55)

    # \u7279\u70b9 (\u041e\u0441\u043e\u0431\u0435\u043d\u043d\u043e\u0441\u0442\u0438)
    if _name_has_any(name, ("\u043e\u0441\u043e\u0431\u0435\u043d\u043d\u043e\u0441\u0442", "\u043e\u0441\u043e\u0431\u0435\u043d\u043d\u043e\u0441\u0442\u0438", "\u0441\u0432\u043e\u0439\u0441\u0442\u0432")):
        features = []
        source_text = _get_source_text(product).lower()
        if "\u0437\u0432\u0443\u043a" in source_text or "\u53d1\u58f0" in source_text:
            features.append("\u0417\u0432\u0443\u043a\u043e\u0432\u0430\u044f")
        if "\u043c\u044f\u0442" in source_text or "\u732b\u8584\u8377" in source_text:
            features.append("\u0421 \u043a\u043e\u0448\u0430\u0447\u044c\u0435\u0439 \u043c\u044f\u0442\u043e\u0439")
        if "\u0438\u043d\u0442\u0435\u0440\u0430\u043a\u0442\u0438\u0432" in source_text or "\u81ea\u52a8" in source_text:
            features.append("\u0418\u043d\u0442\u0435\u0440\u0430\u043a\u0442\u0438\u0432\u043d\u0430\u044f")
        if features:
            return AttributeFill(
                ", ".join(features),
                "collected_product",
                "name,description,main_sku_name,sku_options",
                0.75,
            )
        return None

    # \u6750\u8d28\u8be6\u7ec6 (\u041c\u0430\u0442\u0435\u0440\u0438\u0430\u043b \u0434\u0435\u0442\u0430\u043b\u0435\u0439)
    if _name_has_any(name, ("\u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b \u0434\u0435\u0442\u0430\u043b\u0435\u0439", "\u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b \u0438\u0437\u0434\u0435\u043b\u0438\u044f")):
        source_text = _get_source_text(product).lower()
        if "\u043f\u043b\u0430\u0441\u0442\u0438\u043a" in source_text or "\u5851\u6599" in source_text:
            return AttributeFill("\u041f\u043b\u0430\u0441\u0442\u0438\u043a", "collected_product", "name,description,main_sku_name,sku_options", 0.75)
        if "\u0434\u0435\u0440\u0435\u0432" in source_text or "\u6728" in source_text:
            return AttributeFill("\u0414\u0435\u0440\u0435\u0432\u043e", "collected_product", "name,description,main_sku_name,sku_options", 0.75)
        if "\u0442\u043a\u0430\u043d" in source_text or "\u68c9" in source_text or "\u5e03" in source_text:
            return AttributeFill("\u0422\u043a\u0430\u043d\u044c", "collected_product", "name,description,main_sku_name,sku_options", 0.75)
        if "\u043a\u0430\u0440\u0442\u043e\u043d" in source_text or "\u74e6\u695e\u7eb8" in source_text:
            return AttributeFill("\u041a\u0430\u0440\u0442\u043e\u043d", "collected_product", "name,description,main_sku_name,sku_options", 0.75)
        return None

    # \u5e74\u9f84 (\u0412\u043e\u0437\u0440\u0430\u0441\u0442)
    if _name_has_any(name, ("\u0432\u043e\u0437\u0440\u0430\u0441\u0442", "\u0432\u043e\u0437\u0440\u0430\u0441\u0442\u043d")):
        return AttributeFill("\u0414\u043b\u044f \u0432\u0441\u0435\u0445 \u0432\u043e\u0437\u0440\u0430\u0441\u0442\u043e\u0432", "category_default", "attribute_name", 0.55)

    # \u590d\u6742\u6027/\u96be\u5ea6 (\u0421\u043b\u043e\u0436\u043d\u043e\u0441\u0442\u044c)
    if _name_has_any(name, ("\u0441\u043b\u043e\u0436\u043d\u043e\u0441\u0442\u044c", "\u0443\u0440\u043e\u0432\u0435\u043d\u044c \u0441\u043b\u043e\u0436\u043d\u043e\u0441\u0442")):
        return AttributeFill("\u041b\u0435\u0433\u043a\u0438\u0439", "category_default", "attribute_name", 0.55)

    return None


def _write_filled_value(
    result: dict[str, Any],
    report: AutofillReport,
    attr_id: int,
    attr_name: str,
    filled_value: Any,
    has_dictionary: bool,
    is_required: bool,
    dict_values: list[dict],
) -> None:
    attr_id_str = str(attr_id)
    source = filled_value if isinstance(filled_value, AttributeFill) else None
    raw_value = filled_value.value if source else filled_value
    if _is_empty_value(filled_value):
        if is_required:
            report.unresolved_required_attribute_ids.append(attr_id)
            report.warnings.append(f"Required attribute '{attr_name}' (id={attr_id}) could not be autofilled")
        return

    def write_source() -> None:
        if source:
            result["_attribute_sources"][attr_id_str] = {
                "source_type": source.source_type,
                "source_field": source.source_field,
                "confidence": round(float(source.confidence), 2),
            }

    if isinstance(raw_value, list) and all(isinstance(item, dict) and "dictionary_value_id" in item for item in raw_value):
        result[attr_id_str] = raw_value
        write_source()
        report.filled_attribute_ids.append(attr_id)
        return

    if isinstance(raw_value, dict) and "dictionary_value_id" in raw_value:
        result[attr_id_str] = raw_value
        write_source()
        report.filled_attribute_ids.append(attr_id)
        return

    if has_dictionary:
        dict_id = _find_dictionary_value_id(str(raw_value), dict_values)
        if dict_id:
            result[attr_id_str] = {"dictionary_value_id": dict_id}
            write_source()
            report.filled_attribute_ids.append(attr_id)
        elif (
            attr_id == 85
            and source
            and source.source_type == "operator_no_brand_policy"
            and str(raw_value).strip().lower() == "\u043d\u0435\u0442 \u0431\u0440\u0435\u043d\u0434\u0430"
        ):
            result[attr_id_str] = raw_value
            write_source()
            report.filled_attribute_ids.append(attr_id)
        elif is_required:
            report.unresolved_required_attribute_ids.append(attr_id)
            report.warnings.append(
                f"Required attribute '{attr_name}' (id={attr_id}) could not match "
                f"derived value '{raw_value}' to dictionary options"
            )
        return

    result[attr_id_str] = raw_value
    write_source()
    report.filled_attribute_ids.append(attr_id)


def autofill_ozon_attributes(product: Any, metadata: dict) -> tuple[dict, AutofillReport]:
    """Autofill Ozon attributes from product facts and cached official metadata."""
    report = AutofillReport()
    result: dict[str, Any] = {
        "_type_id": metadata.get("type_id"),
        "_required_attribute_ids": list(metadata.get("required_attribute_ids", [])),
        "_attribute_sources": {},
    }

    existing_attrs_raw = getattr(product, "ozon_attributes", {}) or "{}"
    existing_attrs = existing_attrs_raw
    # Parse JSON string if needed
    if isinstance(existing_attrs_raw, str):
        import json
        try:
            existing_attrs = json.loads(existing_attrs_raw) if existing_attrs_raw.strip() else {}
        except json.JSONDecodeError:
            existing_attrs = {}
    source_meta = existing_attrs.get("_attribute_sources") if isinstance(existing_attrs.get("_attribute_sources"), dict) else {}

    attributes_by_id: dict[int, dict] = {}
    for attr in metadata.get("attributes", []):
        attr_id = attr.get("id")
        if attr_id:
            attributes_by_id[int(attr_id)] = attr

    for attr_id_str, existing_value in existing_attrs.items():
        if attr_id_str.startswith("_"):
            continue
        if attr_id_str not in {str(aid) for aid in attributes_by_id} and not _is_empty_value(existing_value):
            result[attr_id_str] = existing_value
            if attr_id_str in source_meta:
                result["_attribute_sources"][attr_id_str] = source_meta[attr_id_str]
            try:
                report.preserved_attribute_ids.append(int(attr_id_str))
            except (TypeError, ValueError):
                pass

    for attr_id, attr_info in attributes_by_id.items():
        attr_id_str = str(attr_id)
        attr_name = attr_info.get("name", "")
        has_dictionary = bool(attr_info.get("has_dictionary"))
        is_required = bool(attr_info.get("is_required")) or attr_id in set(metadata.get("required_attribute_ids", []))
        dict_values = _get_attribute_dict_values(metadata, attr_id)
        existing_value = existing_attrs.get(attr_id_str)

        if attr_id == 85:
            filled_value = _fill_special_attribute(product, metadata, attr_id, attr_name)
            if not _is_empty_value(filled_value):
                _write_filled_value(
                    result,
                    report,
                    attr_id,
                    attr_name,
                    filled_value,
                    has_dictionary,
                    is_required,
                    dict_values,
                )
                continue

        if _name_has_any(_normalize_name(attr_name), ("type", "\u0442\u0438\u043f")):
            filled_value = _fill_special_attribute(product, metadata, attr_id, attr_name)
            if not _is_empty_value(filled_value):
                _write_filled_value(
                    result,
                    report,
                    attr_id,
                    attr_name,
                    filled_value,
                    has_dictionary,
                    is_required,
                    dict_values,
                )
                continue

        if _preserve_existing_value(
            result, report, source_meta, attr_id, attr_name, existing_value, has_dictionary, is_required, dict_values
        ):
            continue

        filled_value = _fill_special_attribute(product, metadata, attr_id, attr_name)
        if _is_empty_value(filled_value):
            filled_value = _fill_generic_attribute(product, attr_name)

        _write_filled_value(result, report, attr_id, attr_name, filled_value, has_dictionary, is_required, dict_values)

    return result, report
