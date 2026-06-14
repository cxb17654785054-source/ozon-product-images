# -*- coding: utf-8 -*-
"""
Complete product enrichment for Ozon listing.
Integrates AI content generation with attribute autofill.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger("services.content_enrichment")


@dataclass
class EnrichmentReport:
    """Report of content enrichment process."""
    title_enriched: bool = False
    description_enriched: bool = False
    selling_points_added: int = 0
    attributes_ai_suggested: int = 0
    attributes_autofilled: int = 0
    total_attributes_filled: int = 0
    required_filled: int = 0
    optional_filled: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


async def enrich_product_content(
    product: Any,
    metadata: dict,
    use_ai: bool = True,
    client: Any = None,
) -> tuple[dict, EnrichmentReport]:
    """
    Enrich product content for Ozon listing.

    Args:
        product: CollectedProduct instance
        metadata: Ozon category metadata (from cache)
        use_ai: Whether to use AI for content generation
        client: MiniMaxClient instance (optional)

    Returns:
        Tuple of (enriched_attributes_dict, report)
    """
    report = EnrichmentReport()

    # Step 1: Deterministic attribute autofill
    from app.services.ozon_attribute_autofill import autofill_ozon_attributes

    # Ensure ozon_attributes is parsed from JSON if string
    if isinstance(getattr(product, "ozon_attributes", None), str):
        import json
        product.ozon_attributes = json.loads(product.ozon_attributes or "{}")

    autofill_result, autofill_report = autofill_ozon_attributes(product, metadata)

    report.attributes_autofilled = len(autofill_report.filled_attribute_ids)
    report.required_filled = len([
        aid for aid in autofill_report.filled_attribute_ids
        if aid in metadata.get("required_attribute_ids", [])
    ])
    report.warnings.extend(autofill_report.warnings)
    report.errors.extend(autofill_report.blockers)

    # Step 2: AI content enrichment (if enabled)
    if use_ai:
        try:
            ai_content = await _generate_ai_content(product, client)
            if ai_content.get("title"):
                product.title_ru_seo = ai_content["title"]
                report.title_enriched = True
            if ai_content.get("description"):
                product.rich_description = ai_content["description"]
                report.description_enriched = True
            if ai_content.get("selling_points"):
                product.selling_points = json.dumps(ai_content["selling_points"], ensure_ascii=False)
                report.selling_points_added = len(ai_content["selling_points"])

            # AI attribute suggestions
            if ai_content.get("attributes"):
                for attr_name, attr_value in ai_content["attributes"].items():
                    # Try to match AI suggestion to actual attribute
                    attr_id = _find_attribute_id_by_name(metadata, attr_name)
                    if attr_id and attr_id not in autofill_report.filled_attribute_ids:
                        dict_id = _find_dictionary_value_id(
                            attr_value,
                            metadata.get("dictionary_values", {}).get(str(attr_id), [])
                        )
                        if dict_id:
                            autofill_result[str(attr_id)] = {"dictionary_value_id": dict_id}
                            report.attributes_ai_suggested += 1
                        elif attr_value:
                            autofill_result[str(attr_id)] = attr_value
                            report.attributes_ai_suggested += 1

        except Exception as e:
            logger.error(f"AI content generation failed: {e}")
            report.warnings.append(f"AI enrichment failed: {str(e)}")

    # Step 3: Fill missing required attributes with smart defaults
    required_ids = set(metadata.get("required_attribute_ids", []))
    for attr_id in required_ids:
        attr_id_str = str(attr_id)
        if attr_id_str not in autofill_result or not autofill_result.get(attr_id_str):
            default_value = _get_smart_default(product, metadata, attr_id)
            if default_value is not None:
                autofill_result[attr_id_str] = default_value
                report.required_filled += 1

    # Step 4: Count total filled
    report.total_attributes_filled = sum(
        1 for v in autofill_result.values()
        if v and v not in ("", [], {})
    )
    report.optional_filled = report.total_attributes_filled - report.required_filled

    return autofill_result, report


async def _generate_ai_content(product: Any, client: Any = None) -> dict:
    """Generate AI content for product."""
    from app.services.ai_content_generator import generate_professional_russian_content

    try:
        content = await generate_professional_russian_content(product, client)
        return content
    except Exception as e:
        logger.error(f"AI content generation error: {e}")
        return {}


def _find_attribute_id_by_name(metadata: dict, attr_name: str) -> int | None:
    """Find attribute ID by name (case-insensitive, Russian or English)."""
    if not attr_name:
        return None

    attr_name_lower = attr_name.lower().strip()
    for attr in metadata.get("attributes", []):
        name = (attr.get("name") or "").lower().strip()
        if name == attr_name_lower:
            return attr.get("id")

        # Also check common translations
        translations = {
            "материал": ["material", "материал", "состав"],
            "цвет": ["color", "цвет", "colour"],
            "вес": ["weight", "вес", "масса"],
            "размер": ["size", "размер", "габариты"],
            "назначение": ["purpose", "назначение", "для кого"],
            "тип": ["type", "тип", "вид"],
            "бренд": ["brand", "бренд", "торговая марка"],
        }
        for key, aliases in translations.items():
            if attr_name_lower in aliases and name in aliases:
                return attr.get("id")

    return None


def _find_dictionary_value_id(value: str, dictionary_values: list[dict]) -> int | None:
    """Find dictionary value ID by value text."""
    if not value or not dictionary_values:
        return None

    value_lower = value.lower().strip()
    for item in dictionary_values:
        dict_value = str(item.get("value", "")).lower().strip()
        if dict_value == value_lower:
            return item.get("id")

    # Partial match
    for item in dictionary_values:
        dict_value = str(item.get("value", "")).lower().strip()
        if value_lower in dict_value or dict_value in value_lower:
            return item.get("id")

    return None


def _get_smart_default(product: Any, metadata: dict, attr_id: int) -> Any:
    """Get smart default value for unfilled required attribute."""
    attr_info = None
    for attr in metadata.get("attributes", []):
        if attr.get("id") == attr_id:
            attr_info = attr
            break

    if not attr_info:
        return None

    attr_name = (attr_info.get("name") or "").lower()
    has_dictionary = attr_info.get("has_dictionary", False)
    dict_values = metadata.get("dictionary_values", {}).get(str(attr_id), [])

    # Brand - default to "Нет бренда" (No brand) for cross-border sellers
    if "бренд" in attr_name or "brand" in attr_name:
        if has_dictionary and dict_values:
            # Try to find "Нет бренда" or "No brand"
            for val in ["нет бренда", "Нет бренда", "NO BRAND", "No Brand", "no brand", "unbranded"]:
                dict_id = _find_dictionary_value_id(val, dict_values)
                if dict_id:
                    return {"dictionary_value_id": dict_id}
        return None  # Don't set a text value for dictionary attributes

    # Type - try to match from metadata
    if "тип" in attr_name or "type" in attr_name:
        type_id = metadata.get("type_id")
        if type_id and dict_values:
            for dv in dict_values:
                if dv.get("id") == type_id:
                    return {"dictionary_value_id": type_id}

    # Quantity units - default to "1"
    if "единиц" in attr_name or "quantity" in attr_name or "units" in attr_name:
        return "1"

    # Country - default to China
    if "стран" in attr_name or "country" in attr_name:
        if has_dictionary and dict_values:
            dict_id = _find_dictionary_value_id("китай", dict_values)
            if dict_id:
                return {"dictionary_value_id": dict_id}
        return "Китай"

    # Age - default to "All ages"
    if "возраст" in attr_name or "age" in attr_name:
        if has_dictionary and dict_values:
            for val in ["для всех возрастов", "взрослый", "14+"]:
                dict_id = _find_dictionary_value_id(val, dict_values)
                if dict_id:
                    return {"dictionary_value_id": dict_id}

    # Packaging - default to "Polybag"
    if "упаковк" in attr_name or "packaging" in attr_name:
        if has_dictionary and dict_values:
            dict_id = _find_dictionary_value_id("полиэтиленовый пакет", dict_values)
            if dict_id:
                return {"dictionary_value_id": dict_id}
        return "Полимерный пакет"

    return None


def build_final_attributes(
    autofill_result: dict,
    metadata: dict,
) -> list[dict]:
    """
    Build final attributes list for Ozon API from autofill result.

    Args:
        autofill_result: Dict from enrich_product_content
        metadata: Ozon category metadata

    Returns:
        List of attribute items in Ozon API format
    """
    items = []

    for attr_id_str, value in autofill_result.items():
        if attr_id_str.startswith("_"):
            continue
        if value in (None, "", [], {}):
            continue

        try:
            numeric_id = int(attr_id_str)
        except (TypeError, ValueError):
            continue

        # Convert to Ozon API format
        if isinstance(value, dict) and "dictionary_value_id" in value:
            values = [{"dictionary_value_id": int(value["dictionary_value_id"])}]
        elif isinstance(value, list):
            values = []
            for item in value:
                if isinstance(item, dict) and "dictionary_value_id" in item:
                    values.append({"dictionary_value_id": int(item["dictionary_value_id"])})
                elif isinstance(item, str) and item.strip():
                    # Try to match to dictionary
                    dict_values = metadata.get("dictionary_values", {}).get(attr_id_str, [])
                    dict_id = _find_dictionary_value_id(str(item), dict_values)
                    if dict_id:
                        values.append({"dictionary_value_id": dict_id})
                    else:
                        values.append({"value": str(item).strip()})
        elif isinstance(value, (int, float)):
            values = [{"value": str(value)}]
        else:
            values = [{"value": str(value).strip()}]

        if values:
            items.append({"id": numeric_id, "values": values})

    return items


def save_enrichment_report(
    product_id: int,
    report: EnrichmentReport,
    base_dir: Path,
) -> Path:
    """Save enrichment report to file."""
    report_dir = base_dir / f"enrichment_{product_id}"
    report_dir.mkdir(parents=True, exist_ok=True)

    report_path = report_dir / "enrichment_report.json"
    report_data = {
        "product_id": product_id,
        "title_enriched": report.title_enriched,
        "description_enriched": report.description_enriched,
        "selling_points_added": report.selling_points_added,
        "attributes_ai_suggested": report.attributes_ai_suggested,
        "attributes_autofilled": report.attributes_autofilled,
        "total_attributes_filled": report.total_attributes_filled,
        "required_filled": report.required_filled,
        "optional_filled": report.optional_filled,
        "warnings": report.warnings,
        "errors": report.errors,
    }

    report_path.write_text(
        json.dumps(report_data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    return report_path
