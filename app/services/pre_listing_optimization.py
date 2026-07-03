# -*- coding: utf-8 -*-
"""Professional pre-listing optimization gate for Ozon cards.

This module is local and deterministic. It builds an operator-facing package
from already collected facts and pipeline evidence; it does not call Ozon, does
not generate images, and never mutates stock, warehouse, or price endpoints.
"""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

from app.models.collected_product import CollectedProduct
from app.services.blue_ocean_scoring import score_blue_ocean
from app.services.cost_scoring import score_1688_cost
from app.services.listing_fact_package import build_listing_fact_package
from app.services.ozon_category_metadata import get_cached_metadata
from app.services.ozon_image_compliance import audit_image_prompt, build_image_prompt_plan
from app.services.ozon_competition_scoring import score_ozon_competition
from app.services.ozon_price_band_scoring import score_ozon_price_band
from app.services.ozon_review_risk_scoring import score_ozon_review_risk
from app.services.ozon_search_volume_scoring import score_ozon_search_volume
from app.services.profit_model_scoring import score_profit_model
from app.services.product_search_keyword_planner import russian_keyword_candidates_for_title
from app.services.recommendation_evidence import build_recommendation_evidence
from app.services.sku_stability_scoring import score_sku_stability
from app.services.supplier_stability_scoring import score_supplier_stability
from app.services.risk_score_scoring import score_risk_score


PACKAGE_VERSION = "1.0.0"
MIN_MARGIN_RATE = 20.0
MIN_DESCRIPTION_CHARS = 500
MIN_OZON_SEARCH_COUNT = 300
MAX_SELLER_COUNT = 120
MIN_CONVERSION_RATE = 1.5
MAX_LISTING_WEIGHT_G = 30000
MAX_SIDE_CM = 120
MAX_VOLUME_CM3 = 300000
RECOMMEND_VERDICTS = {"approved", "recommend", "strong_recommend", "test"}
FORBIDDEN_KEYWORD_TERMS = [
    "скидка",
    "акция",
    "цена",
    "распродажа",
    "телефон",
    "whatsapp",
    "telegram",
    "wechat",
    "email",
]
TOPVISOR_SEARCH_VOLUME_SOURCES = {"topvisor_positive", "topvisor_exact", "topvisor_related"}
SOFT_TITLE_QUALITY_CODES = {
    "title_primary_keyword_not_at_front",
    "title_audience_conflicts_with_verified_keyword",
}
PROFESSIONAL_ATTRIBUTE_GROUPS = {
    "brand": ("бренд", "brand", "марка", "ownbrand"),
    "material": ("материал", "полиэстер", "хлопок", "ткань", "пластик", "дерево", "металл"),
    "size": ("размер", "см", "mm", "мм", "cm", "x", "х", "×"),
    "season": ("сезон", "всесезон", "лето", "зима", "демисезон"),
    "target_audience": ("для кошек", "для собак", "муж", "жен", "дет", "унисекс"),
}
METADATA_ATTRIBUTE_GROUP_MARKERS = {
    "brand": ("бренд", "brand", "марка"),
    "material": ("материал", "composition", "состав"),
    "size": ("размер", "габарит", "длина", "ширина", "высота"),
    "season": ("сезон", "лето", "зима", "демисезон"),
    "target_audience": ("предназначено для", "пол", "возраст", "для кого", "audience"),
}

CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
CJK_RE = re.compile(r"[\u3400-\u9FFF]")
CONTACT_RE = re.compile(r"(@|phone|tel|whatsapp|telegram|wechat|email|e-mail|contact)", re.IGNORECASE)
PROMO_RE = re.compile(r"(sale|discount|promo|promotion|скидк|акци[яи]|цен[аы]|распродаж|%|руб)", re.IGNORECASE)
OVERSELL_RE = re.compile(r"(best|top|bestseller|number\s*1|лучший|самый|хит|гарант)", re.IGNORECASE)


class PreListingOptimizationError(Exception):
    """Expected pre-listing optimization failure with stable error code."""

    def __init__(self, code: str, message: str, status_code: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _load_json(value: Any, default: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if value in (None, ""):
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def _as_list(value: Any) -> list:
    if isinstance(value, list):
        return value
    if value in (None, ""):
        return []
    return [value]


def _positive_number(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if number > 0 else 0.0


def _has_cyrillic(value: str) -> bool:
    return bool(value and CYRILLIC_RE.search(value))


def _has_cjk(value: str) -> bool:
    """Check if string contains CJK characters."""
    return bool(value and CJK_RE.search(value))


def _remove_cjk(value: str) -> str:
    """Remove CJK characters from text for Ozon-facing output.

    Preserves DB original fields - only sanitizes output-facing content.
    Returns empty string if only CJK/symbols remain after cleaning.
    """
    if not value:
        return ""
    cleaned = CJK_RE.sub("", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;:-–—·•")
    return cleaned


def _clean_term(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("value") or value.get("keyword") or value.get("text") or value.get("phrase") or ""
    text = " ".join(str(value or "").split())
    text = PROMO_RE.sub("", text)
    text = CONTACT_RE.sub("", text)
    return " ".join(text.split()).strip(" ,.;:-")


def _normalize_keyword(value: Any) -> str:
    return " ".join(str(value or "").lower().split())


def _positive_int(value: Any) -> int:
    return int(_positive_number(value))


def _candidate_keyword(value: dict) -> str:
    return _clean_term(value.get("keyword") or value.get("query_ru") or value.get("phrase") or "")


def _keyword_record(term: str, source: str, volume: int, backed: bool, role: str) -> dict:
    return {
        "term": term,
        "role": role,
        "source": source,
        "search_volume": volume,
        "search_volume_backed": backed,
    }


def _looks_like_dimension_term(term: str) -> bool:
    return bool(re.search(r"(\d+\s*(x|х|×)\s*\d+|\d+\s*(см|mm|мм|cm|г|kg|кг))", term, re.IGNORECASE))


def _looks_like_attribute_term(term: str) -> bool:
    text = f" {term.lower()} "
    attribute_markers = (
        " с ",
        "для ",
        "мягк",
        "бортик",
        "материал",
        "полиэстер",
        "цвет",
        "размер",
        "кошек",
        "собак",
    )
    return any(marker in text for marker in attribute_markers)


def _has_listing_product_intent(term: str) -> bool:
    text = _normalize_keyword(term)
    product_markers = (
        "игруш",
        "лежанк",
        "когтеточ",
        "поил",
        "кормуш",
        "щетк",
        "расчес",
        "чесал",
        "домик",
        "миска",
        "лоток",
        "повод",
        "ошейн",
        "переноск",
        "коврик",
        "мяч",
        "мыш",
    )
    return any(marker in text for marker in product_markers)


def _looks_like_scenario_term(term: str) -> bool:
    text = f" {term.lower()} "
    scenario_markers = (
        " для дома",
        " в дом",
        " дома",
        " для спальни",
        " спальн",
        " гостин",
        " кухн",
        " улиц",
        " прогул",
        " поезд",
        " путеше",
        " автомобиль",
    )
    return any(marker in text for marker in scenario_markers)


def _looks_like_pain_point_term(term: str) -> bool:
    text = f" {term.lower()} "
    pain_markers = (
        " от ",
        " против ",
        " тревог",
        " запах",
        " гряз",
        " пыл",
        " скольз",
        " линьк",
        " стресс",
        " царап",
        " укус",
        " боль",
    )
    return any(marker in text for marker in pain_markers)


def _audience_terms(value: Any) -> set[str]:
    text = _normalize_keyword(value)
    audiences = set()
    if any(marker in text for marker in ("для кошек", "кошек", "кошки", "кот", "котят")):
        audiences.add("cat")
    if any(marker in text for marker in ("для собак", "собак", "собаки", "щен")):
        audiences.add("dog")
    return audiences


def _audience_conflicts_with_primary(term: Any, primary_keyword: Any) -> bool:
    primary_audience = _audience_terms(primary_keyword)
    term_audience = _audience_terms(term)
    return bool(primary_audience and term_audience and primary_audience.isdisjoint(term_audience))


def _strip_conflicting_audience_terms(text: Any, primary_keyword: Any) -> str:
    value = str(text or "")
    primary_audience = _audience_terms(primary_keyword)
    if not primary_audience:
        return value

    phrase_groups = {
        "cat": ("для кошек", "кошек", "кошки", "котят"),
        "dog": ("для собак", "собак", "собаки", "щенков"),
    }
    for audience, phrases in phrase_groups.items():
        if audience in primary_audience:
            continue
        for phrase in phrases:
            value = re.sub(re.escape(phrase), "", value, flags=re.IGNORECASE)
    value = re.sub(r"\s{2,}", " ", value)
    value = re.sub(r"\s+([,.;:])", r"\1", value)
    value = re.sub(r"([,.;:])\s*([,.;:])+", r"\1", value)
    return value.strip(" ,.;:")


def _market_keyword_alignment(product: CollectedProduct, market_keyword: str) -> dict:
    expected_keywords = russian_keyword_candidates_for_title(product.name or "")
    actual_keyword = _normalize_keyword(market_keyword)
    normalized_expected = [_normalize_keyword(item) for item in expected_keywords]
    if not normalized_expected:
        return {
            "passed": True,
            "actual_keyword": market_keyword,
            "expected_keywords": [],
            "reason": "No deterministic title mapping is available; manual evidence review remains required.",
        }

    passed = bool(actual_keyword) and any(
        actual_keyword == expected
        or actual_keyword in expected
        or expected in actual_keyword
        for expected in normalized_expected
    )
    return {
        "passed": passed,
        "actual_keyword": market_keyword,
        "expected_keywords": expected_keywords,
        "reason": (
            "Market keyword matches a deterministic title-derived candidate."
            if passed
            else "Market keyword is outside deterministic title-derived candidates."
        ),
    }


def _extract_pipeline_result(product: CollectedProduct) -> dict:
    data = _load_json(product.pipeline_result, {})
    return data if isinstance(data, dict) else {}


def _step_data(pipeline_result: dict, step_number: int) -> dict:
    for step in pipeline_result.get("steps") or []:
        if step.get("step") == step_number and isinstance(step.get("data"), dict):
            return step["data"]
    return {}


def _extract_attrs(product: CollectedProduct) -> tuple[dict, list[int], int | None]:
    raw = _load_json(product.ozon_attributes, {})
    if not isinstance(raw, dict):
        return {}, [], None

    attrs = dict(raw)
    required_raw = attrs.pop("_required_attribute_ids", attrs.pop("required_attribute_ids", []))
    type_raw = attrs.pop("_type_id", attrs.pop("type_id", None))

    required_ids: list[int] = []
    for item in _as_list(required_raw):
        try:
            required_ids.append(int(item))
        except (TypeError, ValueError):
            continue

    try:
        type_id = int(type_raw) if type_raw not in (None, "") else None
    except (TypeError, ValueError):
        type_id = None

    # Auto-match type_id if missing using RussianCategoryIndex
    if not type_id and product.ozon_category_id:
        type_id = _auto_match_type_id(product)

    return attrs, required_ids, type_id


def _auto_match_type_id(product: CollectedProduct) -> int | None:
    """Auto-match type_id using RussianCategoryIndex when missing.

    This ensures products without explicit type_id get automatically matched
    based on product name, description, and Russian title.
    """
    try:
        from app.services.russian_category_index import RussianCategoryIndex

        index = RussianCategoryIndex()
        index.build_index()

        # Build search keywords from product data
        keywords = []

        # Use Russian title if available
        if product.title_ru_seo:
            keywords.append(product.title_ru_seo)

        # Use original title
        if product.title:
            keywords.append(product.title)

        # Use category name hints
        if product.category_name:
            keywords.append(product.category_name)

        if not keywords:
            return None

        # Search for matching types
        matches = index.search_by_keywords(keywords)

        if matches:
            # Prefer the shortest type_name (more generic)
            matches.sort(key=lambda x: len(x.type_name))
            best_match = matches[0]

            # Store the matched type info for reference
            import logging
            logger = logging.getLogger("services.pre_listing_optimization")
            logger.info(
                f"Auto-matched type_id={best_match.type_id} ({best_match.type_name}) "
                f"for product {product.offer_id or product.id} from keywords: {keywords[:2]}"
            )

            return best_match.type_id

    except Exception as e:
        import logging
        logger = logging.getLogger("services.pre_listing_optimization")
        logger.warning(f"Failed to auto-match type_id: {e}")

    return None


def _load_category_metadata(product: CollectedProduct, type_id: int | None) -> dict | None:
    if not product.ozon_category_id or not type_id:
        return None
    return get_cached_metadata(product.ozon_category_id, type_id)


def _metadata_supported_professional_groups(metadata: dict | None) -> list[str]:
    if not isinstance(metadata, dict):
        return []
    attributes = metadata.get("attributes")
    if not isinstance(attributes, list):
        return []

    supported: list[str] = []
    for attribute in attributes:
        if not isinstance(attribute, dict):
            continue
        name = str(attribute.get("name") or attribute.get("attribute_name") or "").lower()
        for group, markers in METADATA_ATTRIBUTE_GROUP_MARKERS.items():
            if group not in supported and any(marker in name for marker in markers):
                supported.append(group)
    return [group for group in PROFESSIONAL_ATTRIBUTE_GROUPS if group in supported]


def _professional_groups_for_product(
    metadata: dict | None,
    fact_package: dict,
) -> tuple[list[str], list[str], str]:
    metadata_groups = _metadata_supported_professional_groups(metadata)
    fact_groups = [
        group
        for group in PROFESSIONAL_ATTRIBUTE_GROUPS
        if group in fact_package.get("facts", {})
    ]
    if metadata_groups:
        active_set = set(metadata_groups + fact_groups)
        active = [group for group in PROFESSIONAL_ATTRIBUTE_GROUPS if group in active_set]
        not_applicable = [group for group in PROFESSIONAL_ATTRIBUTE_GROUPS if group not in active_set]
        return active, not_applicable, "ozon_category_metadata"
    return list(PROFESSIONAL_ATTRIBUTE_GROUPS), [], "metadata_missing_fallback"


def _attribute_value_text(value: Any) -> str:
    if isinstance(value, dict):
        return ""
    if isinstance(value, list):
        return ", ".join(str(item) for item in value if str(item).strip())
    return str(value or "").strip()


def _market_evidence(product: CollectedProduct, pipeline_result: dict) -> dict:
    step1 = _step_data(pipeline_result, 1)
    step3 = _step_data(pipeline_result, 3)
    legacy = pipeline_result.get("competitors") or {}
    final_summary = (pipeline_result.get("final_recommendation") or {}).get("summary") or {}

    search_count = (
        _positive_number(step3.get("search_count"))
        or _positive_number(step1.get("search_count"))
        or _positive_number(final_summary.get("search_count"))
        or _positive_number(legacy.get("search_volume"))
    )
    seller_count = (
        _positive_number(step3.get("seller_count"))
        or _positive_number(step3.get("competitor_count"))
        or _positive_number(step1.get("seller_count"))
        or _positive_number(final_summary.get("seller_count"))
        or _positive_number(legacy.get("seller_count"))
        or _positive_number(legacy.get("competitor_count"))
    )
    conversion_rate = (
        _positive_number(step3.get("conversion_rate"))
        or _positive_number(step1.get("conversion_rate"))
        or _positive_number(legacy.get("conversion_rate"))
    )
    market_avg_price = (
        _positive_number(step3.get("market_avg_price"))
        or _positive_number(step3.get("avg_price_rub"))
        or _positive_number(step1.get("avg_price_rub"))
        or _positive_number(legacy.get("market_avg_price"))
        or _positive_number(legacy.get("avg_price"))
    )
    avg_review_count = (
        _positive_number(step3.get("avg_review_count"))
        or _positive_number(step3.get("avg_reviews"))
        or _positive_number(step3.get("review_count"))
        or _positive_number(step3.get("reviews_count"))
        or _positive_number(step1.get("avg_review_count"))
        or _positive_number(step1.get("avg_reviews"))
        or _positive_number(final_summary.get("avg_review_count"))
        or _positive_number(final_summary.get("avg_reviews"))
        or _positive_number(legacy.get("avg_reviews"))
        or _positive_number(legacy.get("review_count"))
    )
    avg_rating = (
        _positive_number(step3.get("avg_rating"))
        or _positive_number(step3.get("rating"))
        or _positive_number(step1.get("avg_rating"))
        or _positive_number(step1.get("rating"))
        or _positive_number(final_summary.get("avg_rating"))
        or _positive_number(final_summary.get("rating"))
        or _positive_number(legacy.get("avg_rating"))
        or _positive_number(legacy.get("rating"))
    )

    data_sources = [
        str(item)
        for item in [
            step3.get("data_source"),
            step1.get("data_source"),
            legacy.get("data_source"),
        ]
        if item
    ]
    review_rating_source = str(
        step3.get("review_rating_source") or step1.get("review_rating_source") or legacy.get("review_rating_source") or ""
    ).strip()
    review_rating_sample_size = (
        _positive_number(step3.get("review_rating_sample_size"))
        or _positive_number(step1.get("review_rating_sample_size"))
        or _positive_number(legacy.get("review_rating_sample_size"))
    )
    review_rating_scraped_at = str(
        step3.get("review_rating_scraped_at") or step1.get("review_rating_scraped_at") or legacy.get("review_rating_scraped_at") or ""
    ).strip()
    review_rating_urls = (
        step3.get("review_rating_urls")
        or step1.get("review_rating_urls")
        or legacy.get("review_rating_urls")
        or []
    )
    if not isinstance(review_rating_urls, list):
        review_rating_urls = []
    missing = []
    if search_count <= 0:
        missing.append("search_count")
    if seller_count <= 0:
        missing.append("seller_count")
    if conversion_rate <= 0:
        missing.append("conversion_rate")
    if market_avg_price <= 0:
        missing.append("market_avg_price")
    if avg_review_count <= 0:
        missing.append("avg_review_count")
    if avg_rating <= 0:
        missing.append("avg_rating")

    keyword = (
        step3.get("keyword")
        or step1.get("keyword")
        or final_summary.get("keyword")
        or product.keyword_ru
        or product.name
        or ""
    )
    core_missing = [field for field in missing if field in {"search_count", "seller_count", "conversion_rate", "market_avg_price"}]
    topvisor_only = bool(search_count) and bool(core_missing) and not any("ozon" in source.lower() for source in data_sources)
    return {
        "keyword": keyword,
        "search_count": int(search_count),
        "seller_count": int(seller_count),
        "conversion_rate": round(conversion_rate, 2),
        "market_avg_price": round(market_avg_price),
        "avg_review_count": round(avg_review_count),
        "avg_rating": round(avg_rating, 2),
        "data_sources": data_sources,
        "missing_fields": missing,
        "core_missing_fields": core_missing,
        "topvisor_only": topvisor_only,
        "legacy_data_unavailable": bool(legacy.get("data_unavailable")),
        "review_rating_source": review_rating_source,
        "review_rating_sample_size": round(review_rating_sample_size),
        "review_rating_scraped_at": review_rating_scraped_at,
        "review_rating_urls": [str(url).strip() for url in review_rating_urls if str(url).strip()],
    }


def _profit_evidence(product: CollectedProduct, pipeline_result: dict) -> dict:
    step4 = _step_data(pipeline_result, 4)
    final_summary = (pipeline_result.get("final_recommendation") or {}).get("summary") or {}
    legacy_pricing = pipeline_result.get("pricing") or {}

    margin_rate = (
        _positive_number(step4.get("margin_rate"))
        or _positive_number(final_summary.get("margin_rate"))
        or _positive_number(legacy_pricing.get("margin_rate"))
    )
    profit_rub = (
        _positive_number(step4.get("profit_rub"))
        or _positive_number(final_summary.get("profit_rub"))
        or _positive_number(legacy_pricing.get("profit_rub"))
    )
    sell_price = (
        _positive_number(step4.get("sell_price"))
        or _positive_number(final_summary.get("sell_price"))
        or _positive_number(legacy_pricing.get("suggested_price"))
        or _positive_number(product.sell_price_rub)
    )
    return {
        "margin_rate": round(margin_rate, 2),
        "profit_rub": round(profit_rub, 2),
        "sell_price_rub": round(sell_price),
        "cost_breakdown": step4.get("cost_breakdown") or legacy_pricing.get("cost_breakdown") or {},
    }


def _supply_evidence(product: CollectedProduct, pipeline_result: dict) -> dict:
    step5 = _step_data(pipeline_result, 5)
    sku_options = _load_json(product.sku_options, [])
    return {
        "url_1688": step5.get("url_1688") or product.url_1688 or "",
        "supplier": step5.get("supplier") or product.supplier or "",
        "purchase_price_cny": _positive_number(step5.get("current_price_cny")) or _positive_number(product.price_cny),
        "sku_count": int(_positive_number(step5.get("sku_count")) or len(sku_options) or 1),
        "sku_selected_index": product.sku_selected_index,
        "sales_count_1688": int(_positive_number(product.sales_count)),
    }


def _logistics_evidence(product: CollectedProduct, profit: dict) -> dict:
    weight_g = _positive_number(product.weight_g)
    length_cm = _positive_number(product.length_cm)
    width_cm = _positive_number(product.width_cm)
    height_cm = _positive_number(product.height_cm)
    dimensions = [length_cm, width_cm, height_cm]
    max_side_cm = max(dimensions) if all(dimensions) else 0
    volume_cm3 = length_cm * width_cm * height_cm if all(dimensions) else 0
    missing_fields = []
    if weight_g <= 0:
        missing_fields.append("weight_g")
    if not all(dimensions):
        missing_fields.append("dimensions_cm")

    too_heavy = weight_g > MAX_LISTING_WEIGHT_G
    too_large = max_side_cm > MAX_SIDE_CM or volume_cm3 > MAX_VOLUME_CM3
    price_rub = _positive_number(profit.get("sell_price_rub"))
    logistics_fee = _positive_number(product.shipping_fee)
    if logistics_fee <= 0:
        cost_breakdown = profit.get("cost_breakdown") or {}
        logistics_fee = _positive_number(cost_breakdown.get("logistics_rub"))
    fee_to_price_rate = round(logistics_fee / price_rub * 100, 2) if logistics_fee and price_rub else 0
    fee_too_high = bool(fee_to_price_rate and fee_to_price_rate > 35)

    return {
        "weight_g": round(weight_g),
        "dimensions_cm": {
            "length": round(length_cm, 2),
            "width": round(width_cm, 2),
            "height": round(height_cm, 2),
        },
        "volume_cm3": round(volume_cm3),
        "max_side_cm": round(max_side_cm, 2),
        "shipping_fee": round(logistics_fee, 2),
        "shipping_fee_to_price_rate": fee_to_price_rate,
        "missing_fields": missing_fields,
        "too_heavy": too_heavy,
        "too_large": too_large,
        "fee_too_high": fee_too_high,
        "risk_flags": [
            name
            for name, failed in {
                "missing_logistics_facts": bool(missing_fields),
                "too_heavy": too_heavy,
                "too_large": too_large,
                "shipping_fee_too_high": fee_too_high,
            }.items()
            if failed
        ],
    }


def _pricing_readiness_evidence(product: CollectedProduct, profit: dict, market: dict) -> dict:
    missing_inputs: list[str] = []

    if _positive_number(product.weight_g) <= 0:
        missing_inputs.append("weight_g")
    if _positive_number(product.price_cny) <= 0 and _positive_number(product.main_sku_price) <= 0:
        missing_inputs.append("purchase_price_cny")
    if _positive_number(product.shipping_fee) <= 0:
        cost_breakdown = profit.get("cost_breakdown") or {}
        if _positive_number(cost_breakdown.get("logistics_rub")) <= 0 and _positive_number(
            cost_breakdown.get("logistics_cny")
        ) <= 0:
            missing_inputs.append("shipping_fee")
    if _positive_number(market.get("market_avg_price")) <= 0:
        missing_inputs.append("market_avg_price")

    missing_inputs = list(dict.fromkeys(missing_inputs))
    pricing_ready = not missing_inputs
    if "weight_g" in missing_inputs:
        reason = "missing weight_g blocks reliable pricing suggestion"
    elif missing_inputs:
        reason = "missing required pricing inputs: " + ", ".join(missing_inputs)
    else:
        reason = "pricing inputs are present; suggested_price_rub is not generated by pre-listing evidence"

    return {
        "pricing_ready": pricing_ready,
        "pricing_input_missing": missing_inputs,
        "suggested_price_rub": None,
        "reason": reason,
        "existing_sell_price_rub": round(_positive_number(profit.get("sell_price_rub")) or _positive_number(product.sell_price_rub)),
    }


def _attribute_package(product: CollectedProduct) -> dict:
    attrs, required_ids, type_id = _extract_attrs(product)
    metadata = _load_category_metadata(product, type_id)
    preliminary_fact_package = build_listing_fact_package(product, attrs)
    professional_groups, not_applicable_groups, professional_group_source = _professional_groups_for_product(
        metadata,
        preliminary_fact_package,
    )
    fact_package = build_listing_fact_package(product, attrs, required_groups=professional_groups)
    filled_required = [
        attr_id
        for attr_id in required_ids
        if str(attr_id) in attrs and attrs.get(str(attr_id)) not in (None, "", [], {})
    ]
    filled_optional = [
        {"id": key, "value": _attribute_value_text(value)}
        for key, value in attrs.items()
        if key not in {str(item) for item in required_ids}
        and _attribute_value_text(value)
    ]
    present_professional_groups = [
        group
        for group in professional_groups
        if (
            group in fact_package["facts"]
            and fact_package["facts"][group]["trusted_for_listing"]
        )
    ]
    missing_professional_groups = [
        group for group in professional_groups if group not in present_professional_groups
    ]
    completeness_percent = round(
        len(present_professional_groups) / len(professional_groups) * 100
    ) if professional_groups else 100
    return {
        "description_category_id": product.ozon_category_id,
        "type_id": type_id,
        "category_metadata_available": metadata is not None,
        "professional_attribute_group_source": professional_group_source,
        "required_attribute_ids": required_ids,
        "filled_required_attribute_ids": filled_required,
        "missing_required_attribute_ids": [item for item in required_ids if item not in filled_required],
        "professional_attribute_groups": professional_groups,
        "present_professional_attribute_groups": present_professional_groups,
        "missing_professional_attribute_groups": missing_professional_groups,
        "not_applicable_professional_attribute_groups": not_applicable_groups,
        "professional_completeness_percent": completeness_percent,
        "optional_attributes": filled_optional[:20],
        "attribute_values": attrs,
        "listing_fact_package": fact_package,
    }


def _build_selling_points(product: CollectedProduct, attrs_package: dict) -> list[dict]:
    points: list[dict] = []

    def add(text: str, source_fields: list[str]) -> None:
        clean = _clean_term(text)
        # CJK cleanup: prevent CJK from entering Ozon-facing selling points
        clean = _remove_cjk(clean)
        if not clean or any(item["text"].lower() == clean.lower() for item in points):
            return
        points.append({"text": clean[:160], "source_fields": source_fields})

    for tag in _as_list(_load_json(product.topic_tags, [])):
        add(str(tag), ["topic_tags"])

    if product.length_cm and product.width_cm and product.height_cm:
        add(
            f"{int(product.length_cm)} x {int(product.width_cm)} x {int(product.height_cm)} cm size",
            ["length_cm", "width_cm", "height_cm"],
        )
    if product.weight_g:
        add(f"{int(product.weight_g)} g packed weight", ["weight_g"])

    for item in attrs_package["optional_attributes"]:
        add(item["value"], [f"ozon_attributes.{item['id']}"])

    if product.main_sku_name:
        add(str(product.main_sku_name), ["main_sku_name"])

    return points[:6]


def _build_keyword_plan(product: CollectedProduct, market: dict, pipeline_result: dict, attrs_package: dict) -> dict:
    step1 = _step_data(pipeline_result, 1)
    step3 = _step_data(pipeline_result, 3)
    candidates = []
    candidate_records = []
    topvisor_backed_candidates = []
    for item in _as_list(step1.get("keyword_candidates")):
        if isinstance(item, dict):
            keyword = _candidate_keyword(item)
            source = str(item.get("source") or "").strip().lower()
            topvisor_search_volume = _positive_int(item.get("topvisor_search_volume"))
            candidates.append(keyword)
            if keyword:
                candidate_records.append(
                    {
                        "term": keyword,
                        "source": source or "unknown",
                        "search_volume": topvisor_search_volume,
                        "search_volume_backed": topvisor_search_volume > 0 and source in TOPVISOR_SEARCH_VOLUME_SOURCES,
                    }
                )
            if keyword and topvisor_search_volume > 0 and source in TOPVISOR_SEARCH_VOLUME_SOURCES:
                topvisor_backed_candidates.append(
                    {
                        "keyword": keyword,
                        "source": source,
                        "topvisor_search_volume": topvisor_search_volume,
                    }
                )
        else:
            candidates.append(str(item))
    for competitor in _as_list(step3.get("competitors")):
        if isinstance(competitor, dict):
            candidates.append(competitor.get("title", ""))
    candidates.extend([market.get("keyword", ""), product.keyword_ru or ""])
    for item in attrs_package["optional_attributes"]:
        candidates.append(item["value"])

    cleaned = []
    seen_terms = set()
    for term in candidates:
        clean = _clean_term(term)
        normalized = clean.lower()
        if len(clean) >= 3 and normalized not in seen_terms:
            cleaned.append(clean)
            seen_terms.add(normalized)

    search_volume_backed = False
    primary_source = "unverified_fallback"
    evidence_source = ""
    topvisor_search_volume = 0

    topvisor_backed_candidates.sort(
        key=lambda item: (
            not _has_listing_product_intent(item["keyword"]),
            -item["topvisor_search_volume"],
            len(item["keyword"]),
        )
    )
    market_primary = _clean_term(market.get("keyword") or product.keyword_ru or "")
    market_sources = [str(source).lower() for source in market.get("data_sources") or []]
    market_is_search_volume_backed = (
        bool(market_primary)
        and market.get("search_count", 0) > 0
        and any("ozon" in source for source in market_sources)
    )
    selected = topvisor_backed_candidates[0] if topvisor_backed_candidates else None
    if (
        selected
        and _has_listing_product_intent(selected["keyword"])
        or (selected and not market_is_search_volume_backed)
    ):
        primary = selected["keyword"]
        primary_source = selected["source"]
        evidence_source = "topvisor"
        topvisor_search_volume = selected["topvisor_search_volume"]
        search_volume_backed = True
    else:
        primary = market_primary
        if market_is_search_volume_backed:
            primary_source = "ozon_seller_evidence"
            evidence_source = "ozon_seller"
            search_volume_backed = True
            candidate_records.append(
                {
                    "term": primary,
                    "source": primary_source,
                    "search_volume": _positive_int(market.get("search_count")),
                    "search_volume_backed": True,
                }
            )
        elif not primary and cleaned:
            primary = cleaned[0]

    attribute_values = []
    for item in attrs_package["optional_attributes"][:8]:
        value = _clean_term(item.get("value"))
        if value:
            attribute_values.append(value)

    core_terms = []
    if primary and search_volume_backed:
        core_terms.append(
            _keyword_record(
                primary,
                primary_source,
                topvisor_search_volume or _positive_int(market.get("search_count")),
                True,
                "core",
            )
        )

    attribute_terms = []
    modifier_terms = []
    scenario_terms = []
    pain_point_terms = []
    seen_classified = {_normalize_keyword(primary)} if primary else set()
    for record in sorted(
        candidate_records,
        key=lambda item: (not item.get("search_volume_backed"), -int(item.get("search_volume") or 0), len(item["term"])),
    ):
        term = _clean_term(record["term"])
        normalized = _normalize_keyword(term)
        if not term or normalized in seen_classified:
            continue
        seen_classified.add(normalized)
        source = record.get("source") or "unknown"
        volume = _positive_int(record.get("search_volume"))
        backed = bool(record.get("search_volume_backed"))
        if not backed:
            continue
        if _looks_like_pain_point_term(term):
            pain_point_terms.append(_keyword_record(term, source, volume, backed, "pain_point"))
        elif _looks_like_scenario_term(term):
            scenario_terms.append(_keyword_record(term, source, volume, backed, "scenario"))
        elif _looks_like_dimension_term(term):
            modifier_terms.append(_keyword_record(term, source, volume, backed, "modifier"))
        elif _looks_like_attribute_term(term):
            attribute_terms.append(_keyword_record(term, source, volume, backed, "attribute"))
        else:
            modifier_terms.append(_keyword_record(term, source, volume, backed, "modifier"))

    title_asset_terms = [
        item["term"] for item in attribute_terms if not _audience_conflicts_with_primary(item["term"], primary)
    ]
    modifier_asset_terms = [
        item["term"] for item in modifier_terms if not _audience_conflicts_with_primary(item["term"], primary)
    ]
    scenario_asset_terms = [
        item["term"] for item in scenario_terms if not _audience_conflicts_with_primary(item["term"], primary)
    ]
    pain_asset_terms = [
        item["term"] for item in pain_point_terms if not _audience_conflicts_with_primary(item["term"], primary)
    ]

    title_terms = [primary] + title_asset_terms[:2] if primary else []
    description_terms = [
        item
        for item in cleaned[:8]
        if item and item != primary and not _audience_conflicts_with_primary(item, primary)
    ]
    if primary:
        description_terms.insert(0, primary)
    description_terms = list(dict.fromkeys(description_terms[:8]))
    image_text_terms = [item for item in [primary] + title_asset_terms[:2] + modifier_asset_terms[:1] if item]
    detail_terms = title_asset_terms[:4] + modifier_asset_terms[:4] + scenario_asset_terms[:3] + pain_asset_terms[:3]

    return {
        "primary_keyword": primary,
        "long_tail_keywords": [item for item in cleaned if item != primary][:8],
        "title_terms": title_terms,
        "description_terms": description_terms,
        "core_terms": core_terms,
        "attribute_terms": attribute_terms[:8],
        "modifier_terms": modifier_terms[:8],
        "scenario_terms": scenario_terms[:8],
        "pain_point_terms": pain_point_terms[:8],
        "listing_asset_usage": {
            "title": title_terms,
            "description": description_terms,
            "details": detail_terms[:12],
            "image_text": image_text_terms[:4],
        },
        "forbidden_terms": FORBIDDEN_KEYWORD_TERMS,
        "sources": market.get("data_sources") or ["collected_product"],
        "primary_keyword_source": primary_source,
        "topvisor_search_volume": topvisor_search_volume,
        "search_volume_backed": search_volume_backed,
        "search_volume_evidence_source": evidence_source,
    }


def _build_content_plan(product: CollectedProduct, keyword_plan: dict, selling_points: list[dict]) -> dict:
    title = product.title_ru_seo or product.keyword_ru or ""
    description = product.rich_description or ""
    return {
        "title": title,
        "title_terms_present": [
            term for term in keyword_plan.get("title_terms", []) if term and term.lower() in title.lower()
        ],
        "description_terms_present": [
            term for term in keyword_plan.get("description_terms", []) if term and term.lower() in description.lower()
        ],
        "description_chars": len(description),
        "selling_point_texts": [item["text"] for item in selling_points],
    }


def _content_keyword_alignment(product: CollectedProduct, keyword_plan: dict) -> dict:
    primary_keyword = _normalize_keyword(keyword_plan.get("primary_keyword"))
    title = _normalize_keyword(product.title_ru_seo)
    description = _normalize_keyword(product.rich_description)
    title_contains_primary = bool(primary_keyword and primary_keyword in title)
    description_contains_primary = bool(primary_keyword and primary_keyword in description)
    return {
        "passed": title_contains_primary and description_contains_primary,
        "primary_keyword": keyword_plan.get("primary_keyword") or "",
        "title_contains_primary_keyword": title_contains_primary,
        "description_contains_primary_keyword": description_contains_primary,
    }


def _title_quality(product: CollectedProduct, keyword_plan: dict) -> dict:
    primary_keyword = _normalize_keyword(keyword_plan.get("primary_keyword"))
    title = _normalize_keyword(product.title_ru_seo)
    blocker_codes: list[str] = []
    blockers: list[str] = []
    warnings: list[str] = []

    if primary_keyword and title and not title.startswith(primary_keyword):
        blocker_codes.append("title_primary_keyword_not_at_front")
        blockers.append("Title must start with the verified core keyword for search weight.")

    primary_audience = _audience_terms(primary_keyword)
    title_audience = _audience_terms(title)
    if primary_audience and title_audience and primary_audience.isdisjoint(title_audience):
        blocker_codes.append("title_audience_conflicts_with_verified_keyword")
        blockers.append("Title audience conflicts with the verified market keyword.")

    words = [word for word in re.split(r"\W+", title) if len(word) >= 3]
    repeated_words = sorted({word for word in words if words.count(word) >= 3})
    if repeated_words:
        blocker_codes.append("title_keyword_stuffing_detected")
        blockers.append("Title repeats the same keyword fragments too many times.")

    if len(title) > 140:
        warnings.append("Title is long; check readability before publishing.")

    return {
        "passed": not blocker_codes,
        "primary_keyword_at_front": bool(primary_keyword and title.startswith(primary_keyword)),
        "primary_audience": sorted(primary_audience),
        "title_audience": sorted(title_audience),
        "repeated_words": repeated_words,
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warnings": warnings,
    }


def _content_difficulty_evidence(content_plan: dict, content_keyword_alignment: dict, compliance: dict) -> dict:
    title_terms = content_plan.get("title_terms_present") or []
    description_terms = content_plan.get("description_terms_present") or []
    description_chars = int(content_plan.get("description_chars") or 0)
    difficulty = 0
    blocker_codes: list[str] = []
    blockers: list[str] = []
    warning_codes: list[str] = []
    warnings: list[str] = []

    if not content_keyword_alignment.get("passed"):
        difficulty += 40
        warning_codes.append("content_difficulty_keyword_alignment_failed")
        warnings.append("Verified market keyword is missing from Russian title or description.")
    if not title_terms:
        difficulty += 15
        warning_codes.append("content_difficulty_title_terms_missing")
        warnings.append("Russian title has no planned keyword terms.")
    if len(description_terms) < 2:
        difficulty += 15
        warning_codes.append("content_difficulty_description_terms_thin")
        warnings.append("Russian description has too few planned keyword terms.")
    if description_chars < MIN_DESCRIPTION_CHARS:
        difficulty += 20
        warning_codes.append("content_difficulty_description_short")
        warnings.append("Russian description is below the professional length target.")
    if compliance.get("blockers"):
        difficulty += 40
        blocker_codes.append("content_difficulty_compliance_failed")
        blockers.append("Content compliance blockers must be fixed before listing.")

    difficulty = min(100, difficulty)
    if difficulty >= 80:
        band = "excessive"
    elif difficulty >= 55:
        band = "high"
    elif difficulty >= 25:
        band = "medium"
    else:
        band = "low"

    return {
        "passed": not blocker_codes and difficulty <= 70,
        "score": difficulty,
        "difficulty_band": band,
        "title_terms_present_count": len(title_terms),
        "description_terms_present_count": len(description_terms),
        "description_chars": description_chars,
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }


def _build_image_plan(product: CollectedProduct, keyword_plan: dict, selling_points: list[dict]) -> tuple[dict, list[str]]:
    base_plan, image_report = build_image_prompt_plan(product)
    blockers = list(image_report.get("blockers") or [])
    # Defensive CJK cleanup for Ozon-facing image prompts; fallback to "product" if CJK-only
    keyword = _remove_cjk(keyword_plan.get("primary_keyword")) or "product"
    safe_points = [
        item["text"] for item in selling_points[:3] if not _audience_conflicts_with_primary(item.get("text"), keyword)
    ]
    # Additional defensive cleanup: ensure no CJK leaks into feature_text
    safe_points = [_remove_cjk(p) for p in safe_points if _remove_cjk(p)]
    feature_text = ", ".join(safe_points) if safe_points else "factual product features"
    overlay_terms = list(keyword_plan.get("listing_asset_usage", {}).get("image_text") or [])
    if keyword and keyword not in overlay_terms:
        overlay_terms.insert(0, keyword)
    hero_prompt = _strip_conflicting_audience_terms(base_plan.get("base_prompt", ""), keyword)
    detail_images = [
        {
            "type": "selling_point",
            "purpose": "Turn factual advantages into a clear visual reason to buy.",
            "prompt": f"{keyword} visual feature story: {feature_text}, premium marketplace detail image style, no exaggerated claims",
        },
        {
            "type": "size",
            "purpose": "Explain dimensions before purchase.",
            "prompt": f"{keyword} with clear size composition and neutral measurement layout, clean marketplace composition",
        },
        {
            "type": "scenario",
            "purpose": "Show real use context and improve click intent.",
            "prompt": f"{keyword} in a realistic home use scene, warm lifestyle lighting, clean marketplace composition",
        },
        {
            "type": "comparison",
            "purpose": "Show the differentiated feature against a generic alternative without competitor branding.",
            "prompt": f"{keyword} factual side-by-side feature layout, generic alternative silhouette, brand-free composition",
        },
        {
            "type": "material",
            "purpose": "Make material and structure visible.",
            "prompt": f"{keyword} close-up material and structure details, studio lighting, natural background, no pure white backdrop",
        },
    ]
    for image in detail_images:
        audit = audit_image_prompt(image["prompt"])
        blockers.extend(audit.get("blockers") or [])
    plan = {
        "hero_image": {
            "source_image": base_plan.get("image_source", ""),
            "prompt": hero_prompt,
            "keyword_context": keyword,
            "overlay_text_terms": overlay_terms[:3],
            "hot_selling_features": [
                "clear product subject",
                "real use scene",
                "visible factual feature",
                "premium lighting",
                "no copied competitor creative",
            ],
        },
        "detail_images": detail_images,
        "closed_loop": {
            "recommendation_signal": "attribute-complete searchable product card",
            "click_signal": "differentiated hero image with verified keyword context",
            "conversion_signal": "detail images answer use, size, material, comparison",
        },
        "style_constraints": base_plan.get("style_constraints", []),
        "source_report": image_report,
    }
    return plan, blockers


def _compliance_report(product: CollectedProduct, keyword_plan: dict, image_blockers: list[str]) -> dict:
    blockers = list(dict.fromkeys(image_blockers))
    warnings = []
    title = product.title_ru_seo or ""
    description = product.rich_description or ""
    combined_text = "\n".join([title, description, " ".join(keyword_plan.get("description_terms", []))])
    if _has_cjk(title) or _has_cjk(description):
        blockers.append("Chinese/CJK residue is not allowed in title or description.")
    if CONTACT_RE.search(combined_text):
        blockers.append("Contact terms are not allowed in listing content.")
    if PROMO_RE.search(combined_text):
        blockers.append("Price, discount, or promotion terms are not allowed in content.")
    if OVERSELL_RE.search(combined_text):
        blockers.append("Oversell or unsupported superiority claims are not allowed.")
    if len(description) < MIN_DESCRIPTION_CHARS:
        warnings.append("Description is shorter than the professional optimization target.")
    return {"blockers": list(dict.fromkeys(blockers)), "warnings": warnings}


def _operator_review(market: dict, profit: dict, supply: dict, image_plan: dict) -> dict:
    return {
        "why_russian_user_needs_it": (
            f"Search demand is {market['search_count']} with conversion {market['conversion_rate']}%, "
            "so the keyword has observable buyer intent."
        ),
        "why_now_can_sell": (
            f"Market average price is {market['market_avg_price']} RUB and seller count is {market['seller_count']}, "
            "which gives a concrete benchmark instead of guessing."
        ),
        "why_we_can_compete": (
            f"Planned price {profit['sell_price_rub']} RUB keeps margin {profit['margin_rate']}% "
            f"with supplier evidence from {supply['supplier'] or supply['url_1688']}."
        ),
        "why_images_can_convert": (
            f"Image plan includes {len(image_plan['detail_images'])} detail images covering scene, size, material, selling point, and usage."
        ),
    }


def build_pre_listing_optimization_package(product: CollectedProduct) -> dict:
    """Build and audit the professional operator package before preflight."""
    pipeline_result = _extract_pipeline_result(product)
    market = _market_evidence(product, pipeline_result)
    ozon_search_volume = score_ozon_search_volume(market)
    ozon_competition = score_ozon_competition(market)
    ozon_review_risk = score_ozon_review_risk(market)
    market_keyword_alignment = _market_keyword_alignment(product, market["keyword"])
    profit = _profit_evidence(product, pipeline_result)
    profit_model = score_profit_model(product, profit)
    ozon_price_band = score_ozon_price_band(market, profit)
    pricing_readiness = _pricing_readiness_evidence(product, profit, market)
    supply = _supply_evidence(product, pipeline_result)
    cost = score_1688_cost(product)
    sku_stability = score_sku_stability(product)
    supplier_stability = score_supplier_stability(product)
    logistics = _logistics_evidence(product, profit)
    attrs_package = _attribute_package(product)
    listing_fact_package = attrs_package["listing_fact_package"]
    selling_points = _build_selling_points(product, attrs_package)
    keyword_plan = _build_keyword_plan(product, market, pipeline_result, attrs_package)
    content_plan = _build_content_plan(product, keyword_plan, selling_points)
    content_keyword_alignment = _content_keyword_alignment(product, keyword_plan)
    title_quality = _title_quality(product, keyword_plan)
    image_plan, image_blockers = _build_image_plan(product, keyword_plan, selling_points)
    compliance = _compliance_report(product, keyword_plan, image_blockers)
    content_difficulty = _content_difficulty_evidence(content_plan, content_keyword_alignment, compliance)
    blue_ocean = score_blue_ocean(
        {
            "ozon_search_volume": ozon_search_volume,
            "ozon_competition": ozon_competition,
            "ozon_price_band": ozon_price_band,
            "ozon_review_risk": ozon_review_risk,
            "profit_model": profit_model,
            "content_difficulty": content_difficulty,
        }
    )
    risk_score = score_risk_score(
        {
            "market_evidence": market,
            "ozon_search_volume": ozon_search_volume,
            "ozon_competition": ozon_competition,
            "ozon_price_band": ozon_price_band,
            "ozon_review_risk": ozon_review_risk,
            "profit_model": profit_model,
            "blue_ocean": blue_ocean,
            "content_difficulty": content_difficulty,
            "cost": cost,
            "sku_stability": sku_stability,
            "supplier_stability": supplier_stability,
            "logistics": logistics,
            "compliance_report": compliance,
        }
    )

    has_ozon_market_source = any("ozon" in source.lower() for source in market["data_sources"])
    core_market_missing = market.get("core_missing_fields") or []
    market_demand_ok = not core_market_missing and market["search_count"] >= MIN_OZON_SEARCH_COUNT
    competition_ok = not core_market_missing and market["seller_count"] <= MAX_SELLER_COUNT
    conversion_ok = not core_market_missing and market["conversion_rate"] >= MIN_CONVERSION_RATE
    logistics_ok = not logistics["risk_flags"]

    blockers: list[str] = []
    warnings: list[str] = []
    market_risk: list[str] = []
    ops_risk: list[str] = []
    ignored_by_listing_gate: list[str] = []

    def warn_market(message: str) -> None:
        market_risk.append(message)
        warnings.append(message)

    if core_market_missing:
        warn_market(
            "Ozon market evidence is incomplete: missing "
            + ", ".join(core_market_missing)
            + ". Operator should treat this as market risk, not a dry-run hard blocker."
        )
    elif not has_ozon_market_source:
        warn_market("Ozon market evidence source is not Ozon-backed; verify before real listing.")
    if not market_keyword_alignment["passed"]:
        warn_market(
            "Ozon market keyword does not match collected product facts: "
            f"{market_keyword_alignment['actual_keyword']!r} is outside locally mapped candidates."
        )
    if not core_market_missing and not market_demand_ok:
        warn_market(
            f"Market demand is too weak: search_count {market['search_count']} is below {MIN_OZON_SEARCH_COUNT}."
        )
    warnings.extend(ozon_search_volume["warnings"])
    market_risk.extend(ozon_search_volume["warnings"])
    if not core_market_missing and not competition_ok:
        warn_market(
            f"Competition is too saturated: seller_count {market['seller_count']} is above {MAX_SELLER_COUNT}."
        )
    warnings.extend(ozon_competition["blockers"])
    warnings.extend(ozon_competition["warnings"])
    market_risk.extend(ozon_competition["blockers"])
    market_risk.extend(ozon_competition["warnings"])
    warnings.extend(ozon_review_risk["blockers"])
    warnings.extend(ozon_review_risk["warnings"])
    market_risk.extend(ozon_review_risk["blockers"])
    market_risk.extend(ozon_review_risk["warnings"])
    if not core_market_missing and not conversion_ok:
        warn_market(
            f"Conversion evidence is too weak: conversion_rate {market['conversion_rate']}% is below {MIN_CONVERSION_RATE}%."
        )
    if profit["margin_rate"] < MIN_MARGIN_RATE or profit["profit_rub"] <= 0:
        ops_risk.append(
            "Profit evidence is not strong enough for listing: margin/profit is below operator threshold."
        )
    if not profit_model["passed"]:
        ignored_by_listing_gate.append(
            "Profit model rejected local cost stack: "
            + ", ".join(profit_model["blocker_codes"])
            + "."
        )
    blockers.extend(ozon_price_band["blockers"])
    warnings.extend(ozon_price_band["warnings"])
    market_risk.extend(ozon_price_band["warnings"])
    if not supply["url_1688"] or not supply["supplier"] or supply["purchase_price_cny"] <= 0:
        blockers.append("Supply evidence is incomplete: 1688 URL, supplier, and purchase price are required.")
    blockers.extend(cost["blockers"])
    blockers.extend(sku_stability["blockers"])
    blockers.extend(supplier_stability["blockers"])
    if not logistics_ok:
        blockers.append(
            "Logistics risk is too high for listing: "
            + ", ".join(logistics["risk_flags"])
            + "."
        )
    if (
        not product.ozon_category_id
        or not attrs_package["type_id"]
        or attrs_package["missing_required_attribute_ids"]
    ):
        blockers.append("Ozon attributes are incomplete: category, type_id, and required attributes must be filled.")
    if attrs_package["professional_completeness_percent"] < 100:
        blockers.append(
            "Ozon 100% professional attributes are incomplete: missing "
            + ", ".join(attrs_package["missing_professional_attribute_groups"])
            + "."
        )
    if not listing_fact_package["passed"]:
        fact_gap_parts = []
        if listing_fact_package["missing_groups"]:
            fact_gap_parts.append("missing " + ", ".join(listing_fact_package["missing_groups"]))
        if listing_fact_package["untrusted_groups"]:
            fact_gap_parts.append("untrusted " + ", ".join(listing_fact_package["untrusted_groups"]))
        blockers.append(
            "source-backed listing facts are incomplete or untrusted: "
            + "; ".join(fact_gap_parts)
            + "."
        )
    if not (3 <= len(selling_points) <= 6) or not all(item.get("source_fields") for item in selling_points):
        blockers.append("Selling points must contain 3-6 factual points with source fields.")
    if not keyword_plan["primary_keyword"] or not keyword_plan["title_terms"] or not keyword_plan["description_terms"]:
        blockers.append("Keyword plan is incomplete: primary, title, and description terms are required.")
    elif not keyword_plan.get("search_volume_backed"):
        warn_market(
            "Keyword plan requires a search-volume-backed keyword from Topvisor or Ozon Seller evidence."
        )
    if not content_keyword_alignment["passed"]:
        warnings.append("Russian title and description must contain the verified market keyword.")
    title_quality_hard_blockers = [
        blocker
        for code, blocker in zip(title_quality["blocker_codes"], title_quality["blockers"], strict=False)
        if code not in SOFT_TITLE_QUALITY_CODES
    ]
    title_quality_soft_warnings = [
        blocker
        for code, blocker in zip(title_quality["blocker_codes"], title_quality["blockers"], strict=False)
        if code in SOFT_TITLE_QUALITY_CODES
    ]
    blockers.extend(title_quality_hard_blockers)
    warnings.extend(title_quality_soft_warnings)
    if not blue_ocean["passed"]:
        ignored_by_listing_gate.append(
            "Blue ocean score rejected this candidate: "
            + ", ".join(blue_ocean["blocker_codes"])
            + "."
        )
    warnings.extend(blue_ocean["warnings"])
    market_risk.extend(
        warning
        for code, warning in zip(blue_ocean["warning_codes"], blue_ocean["warnings"], strict=False)
        if code.startswith("blue_ocean_ozon_") or code == "blue_ocean_weighted_score_below_configured_minimum"
    )
    if not risk_score["passed"]:
        ignored_by_listing_gate.append(
            "Risk score rejected this candidate: "
            + ", ".join(risk_score["blocker_codes"])
            + "."
        )
    warnings.extend(risk_score["warnings"])
    market_risk.extend(
        warning
        for code, warning in zip(risk_score["warning_codes"], risk_score["warnings"], strict=False)
        if code.startswith("risk_score_ozon_")
        or code in {"risk_score_core_market_evidence_gap", "risk_score_blue_ocean_failed"}
    )
    title = product.title_ru_seo or ""
    description = product.rich_description or ""
    if not _has_cyrillic(title) or not _has_cyrillic(description) or len(description) < MIN_DESCRIPTION_CHARS:
        blockers.append("Russian title and description must be complete before preflight.")
    if len(image_plan["detail_images"]) < 5 or image_blockers:
        blockers.append("Image plan is incomplete or not compliant.")
    blockers.extend(compliance["blockers"])
    blockers = list(dict.fromkeys(blockers))
    warnings = list(dict.fromkeys(warnings))
    market_risk = list(dict.fromkeys(market_risk))
    ops_risk = list(dict.fromkeys(ops_risk))
    ignored_by_listing_gate = list(dict.fromkeys(ignored_by_listing_gate))

    gates = {
        "market_evidence": True,
        "market_keyword_alignment": True,
        "content_keyword_alignment": True,
        "ozon_search_volume": ozon_search_volume["passed"],
        "ozon_competition": True,
        "ozon_price_band": ozon_price_band["passed"],
        "ozon_review_risk": True,
        "market_demand": True,
        "competition": True,
        "conversion": True,
        "profit": profit["margin_rate"] >= MIN_MARGIN_RATE and profit["profit_rub"] > 0,
        "profit_model": profit_model["passed"],
        "blue_ocean": blue_ocean["passed"],
        "risk_score": risk_score["passed"],
        "supply": bool(supply["url_1688"] and supply["supplier"] and supply["purchase_price_cny"] > 0),
        "cost": cost["passed"],
        "sku_stability": sku_stability["passed"],
        "supplier_stability": supplier_stability["passed"],
        "logistics": logistics_ok,
        "attributes": bool(
            product.ozon_category_id
            and attrs_package["type_id"]
            and not attrs_package["missing_required_attribute_ids"]
            and attrs_package["professional_completeness_percent"] == 100
        ),
        "listing_facts": listing_fact_package["passed"],
        "selling_points": 3 <= len(selling_points) <= 6 and all(item.get("source_fields") for item in selling_points),
        "keywords": bool(
            keyword_plan["primary_keyword"]
            and keyword_plan["title_terms"]
            and keyword_plan["description_terms"]
        ),
        "title_quality": not title_quality_hard_blockers,
        "content": bool(_has_cyrillic(title) and _has_cyrillic(description) and len(description) >= MIN_DESCRIPTION_CHARS),
        "image_plan": len(image_plan["detail_images"]) >= 5 and not image_blockers,
        "compliance": not compliance["blockers"],
    }
    listing_gate_names = (
        "ozon_price_band",
        "supply",
        "cost",
        "sku_stability",
        "supplier_stability",
        "logistics",
        "attributes",
        "listing_facts",
        "selling_points",
        "keywords",
        "title_quality",
        "content",
        "image_plan",
        "compliance",
    )
    ready = all(gates[name] for name in listing_gate_names) and not blockers

    diff_classification = "ready_to_list" if ready else "needs_operator_fix"
    if not ready and (product.verdict or "").lower() in RECOMMEND_VERDICTS:
        diff_classification = "false_positive_recheck"
    elif not ready and (product.verdict or "").lower() in {"rejected", "not_recommended"}:
        diff_classification = "rejected_by_analysis"
    elif core_market_missing:
        diff_classification = "needs_market_data"

    package = {
        "package_version": PACKAGE_VERSION,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "product_id": product.id,
        "ready_for_preflight": ready,
        "diff_classification": diff_classification,
        "gates": gates,
        "blockers": blockers,
        "market_evidence": market,
        "ozon_search_volume_evidence": ozon_search_volume,
        "ozon_competition_evidence": ozon_competition,
        "ozon_price_band_evidence": ozon_price_band,
        "ozon_review_risk_evidence": ozon_review_risk,
        "market_keyword_alignment": market_keyword_alignment,
        "profit_evidence": profit,
        "profit_model_evidence": profit_model,
        "pricing_readiness_evidence": pricing_readiness,
        "blue_ocean_evidence": blue_ocean,
        "risk_score_evidence": risk_score,
        "content_difficulty_evidence": content_difficulty,
        "supply_evidence": supply,
        "cost_evidence": cost,
        "sku_stability_evidence": sku_stability,
        "supplier_stability_evidence": supplier_stability,
        "logistics_evidence": logistics,
        "attribute_package": attrs_package,
        "listing_fact_package": listing_fact_package,
        "selling_points": selling_points,
        "keyword_plan": keyword_plan,
        "content_plan": content_plan,
        "content_keyword_alignment": content_keyword_alignment,
        "title_quality": title_quality,
        "image_plan": image_plan,
        "compliance_report": compliance,
        "operator_review": _operator_review(market, profit_model, supply, image_plan),
        "warnings": warnings,
        "market_risk": market_risk,
        "ops_risk": ops_risk,
        "ignored_by_listing_gate": ignored_by_listing_gate,
    }
    package["recommendation_evidence"] = build_recommendation_evidence(package)
    return package


def assert_pre_listing_ready(product: CollectedProduct) -> dict:
    package = build_pre_listing_optimization_package(product)
    if not package["ready_for_preflight"]:
        message = "; ".join(package["blockers"] or ["Pre-listing optimization package is not ready."])
        raise PreListingOptimizationError("operational_package_not_ready", message, 409)
    return package
