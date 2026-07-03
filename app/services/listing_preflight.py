# -*- coding: utf-8 -*-
"""Local Ozon listing preflight.

This module is intentionally write-safe: it builds and audits a local dry-run
payload only. It never mutates Ozon price, stock, inventory, or published goods.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.models.collected_product import CollectedProduct
from app.services.ozon_category_metadata import validate_category_type_pair
from app.services.pre_listing_optimization import (
    PreListingOptimizationError,
    assert_pre_listing_ready,
    build_pre_listing_optimization_package,
)
from app.services.pipeline_validator import _load_valid_vision_report


SCORE_VERSION = "3.0.0-ozon-official"
TARGET_SCORE = 90
NO_BRAND_VALUE_RU = "Нет бренда"
OZON_BRAND_ATTRIBUTE_ID = 85
COLLECTION_IMAGES_ROOT = Path(__file__).resolve().parents[2] / "data" / "collection_images"


CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
CJK_RE = re.compile(r"[\u3400-\u9FFF]")
CONTACT_RE = re.compile(r"(@|微信|威信|手机|电话|телефон|whatsapp|telegram|e-mail|email|почта)", re.IGNORECASE)
PRICE_PROMO_RE = re.compile(r"(скидк|цена|руб|₽|%|sale|discount|акци[яи]|распродаж)", re.IGNORECASE)
OVERSELL_RE = re.compile(r"(лучший|топ|№\s*1|хит|самый|гарантирован)", re.IGNORECASE)


def _load_json(value: str | None, default: Any) -> Any:
    if not value:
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


def _positive(value: Any) -> bool:
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def _listing_price(product: CollectedProduct, pipeline_result: dict | None = None) -> str:
    if _positive(product.sell_price_rub):
        return str(int(round(product.sell_price_rub)))

    result = pipeline_result if isinstance(pipeline_result, dict) else _extract_pipeline_result(product)
    for step in result.get("steps", []):
        if not isinstance(step, dict) or step.get("pass") is not True:
            continue
        data = step.get("data") or {}
        if not isinstance(data, dict):
            continue
        sell_price = data.get("sell_price") or data.get("sell_price_rub")
        if _positive(sell_price):
            return str(int(round(float(sell_price))))
    return ""


def _has_cyrillic(value: str) -> bool:
    return bool(value and CYRILLIC_RE.search(value))


def _has_cjk(value: str) -> bool:
    return bool(value and CJK_RE.search(value))


def _extract_pipeline_result(product: CollectedProduct) -> dict:
    result = _load_json(product.pipeline_result, {})
    return result if isinstance(result, dict) else {}


def _extract_content(product: CollectedProduct, pipeline_result: dict) -> dict:
    content = {}
    for step in pipeline_result.get("steps", []):
        data = step.get("data") or {}
        if isinstance(data, dict) and data.get("content"):
            content = data["content"]
            break
    if not content:
        content = pipeline_result.get("content") or {}
    recommendation = pipeline_result.get("recommendation") or {}

    # Try existing fields first
    title = (
        product.title_ru_seo
        or content.get("title_ru_seo")
        or recommendation.get("俄文标题")
        or product.keyword_ru
    )

    description = (
        product.rich_description
        or content.get("rich_description")
        or content.get("description_ru")
        or recommendation.get("description")
        or ""
    )

    # If no title or description, generate from verified content
    if not title or not description:
        from app.services.verified_content_generator import generate_verified_content

        optimization_package = build_pre_listing_optimization_package(product)
        generated, gen_report = generate_verified_content(
            product,
            keyword_plan=optimization_package.get("keyword_plan") or {},
        )
        if not title and generated.get("title"):
            title = generated["title"]
        if not description and generated.get("description"):
            description = generated["description"]

    return {
        "title": title or "",
        "description": description,
        "tags": _as_list(_load_json(product.topic_tags, [])) or _as_list(content.get("theme_tags")),
    }


def _extract_attributes(product: CollectedProduct) -> tuple[dict, list[int], int | None]:
    raw = _load_json(product.ozon_attributes, {})
    if not isinstance(raw, dict):
        return {}, [], None

    attrs = dict(raw)
    required = attrs.pop("_required_attribute_ids", attrs.pop("required_attribute_ids", []))
    type_id = attrs.pop("_type_id", attrs.pop("type_id", None))
    try:
        type_id = int(type_id) if type_id not in (None, "") else None
    except (TypeError, ValueError):
        type_id = None

    parsed_required = []
    for item in _as_list(required):
        try:
            parsed_required.append(int(item))
        except (TypeError, ValueError):
            continue
    return attrs, parsed_required, type_id


def _category_resolver_payload(
    product: CollectedProduct,
    category_id: int | None,
    type_id: int | None,
) -> dict:
    attributes, _, _ = _extract_attributes(product)
    description_parts = [
        product.rich_description or "",
        product.description or "",
        product.category or "",
        product.keyword_ru or "",
    ]
    return {
        "name": product.name or "",
        "title": product.title_ru_seo or product.keyword_ru or "",
        "description": " ".join(part for part in description_parts if part),
        "attributes": attributes,
        "facts": {
            "source_category": product.category,
            "keyword_ru": product.keyword_ru,
            "supplier": product.supplier,
        },
        "description_category_id": category_id,
        "type_id": type_id,
    }


def _recommended_category_type_pair(resolver_result: dict) -> tuple[int, int] | None:
    if not isinstance(resolver_result, dict) or resolver_result.get("selection_status") != "recommended":
        return None
    candidate = resolver_result.get("recommended_candidate")
    if not isinstance(candidate, dict) or candidate.get("pair_safe_for_import") is not True:
        return None
    try:
        category_id = int(candidate.get("description_category_id"))
        type_id = int(candidate.get("type_id"))
    except (TypeError, ValueError):
        return None
    return category_id, type_id


def _resolve_listing_category_type(product: CollectedProduct, type_id: int | None) -> tuple[int | None, int | None]:
    category_id = product.ozon_category_id
    if category_id and type_id:
        validation = validate_category_type_pair(category_id, type_id)
        if (
            validation.get("valid")
            and validation.get("verified")
            and validation.get("pair_safe_for_import") is True
        ):
            return category_id, type_id

    from app.services import ozon_category_type_resolver

    resolved_pair = _recommended_category_type_pair(
        ozon_category_type_resolver.resolve_category_type(
            _category_resolver_payload(product, category_id, type_id)
        )
    )
    if resolved_pair:
        return resolved_pair

    return category_id, type_id


def _build_attribute_items(attributes: dict) -> list[dict]:
    items = []
    for attr_id, value in attributes.items():
        if value in (None, "", [], {}):
            continue
        try:
            numeric_id = int(attr_id)
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict) and "dictionary_value_id" in value:
            values = [{"dictionary_value_id": int(value["dictionary_value_id"])}]
        elif isinstance(value, list):
            values = []
            for item in value:
                if isinstance(item, dict) and "dictionary_value_id" in item:
                    values.append({"dictionary_value_id": int(item["dictionary_value_id"])})
                elif str(item).strip():
                    values.append({"value": str(item).strip()})
        else:
            values = [{"value": str(value).strip()}]
        if values:
            if numeric_id == OZON_BRAND_ATTRIBUTE_ID:
                values = [{"value": NO_BRAND_VALUE_RU}]
            items.append({"id": numeric_id, "values": values})
    return items


def _normalize_no_brand_attribute(attribute_items: list[dict]) -> list[dict]:
    normalized = []
    has_brand = False
    for item in attribute_items:
        if item.get("id") == OZON_BRAND_ATTRIBUTE_ID:
            if not has_brand:
                normalized.append({
                    "id": OZON_BRAND_ATTRIBUTE_ID,
                    "values": [{"value": NO_BRAND_VALUE_RU}],
                })
                has_brand = True
            continue
        normalized.append(item)
    if not has_brand:
        normalized.append({
            "id": OZON_BRAND_ATTRIBUTE_ID,
            "values": [{"value": NO_BRAND_VALUE_RU}],
        })
    return normalized


def _build_rich_content_json(product: CollectedProduct, description: str) -> dict | None:
    """Build Rich-content JSON for Ozon content rating.

    Rich-content (id=11254) is a structured JSON that enhances product display.
    It includes image galleries, text blocks, and key features.
    """
    images = _as_list(_load_json(product.images, []))
    if product.main_image and product.main_image not in images:
        images.insert(0, product.main_image)

    # Extract product facts for key features
    weight = product.weight_g
    dimensions = []
    if product.length_cm:
        dimensions.append(f"{product.length_cm:.0f}")
    if product.width_cm:
        dimensions.append(f"{product.width_cm:.0f}")
    if product.height_cm:
        dimensions.append(f"{product.height_cm:.0f}")

    features = []
    if weight:
        features.append({"title": "Вес", "text": f"{int(weight)} г"})
    if len(dimensions) == 3:
        features.append({"title": "Размеры", "text": " × ".join(dimensions) + " см"})
    # Material from ozon_attributes if available
    material = None
    attrs_raw = _load_json(getattr(product, "ozon_attributes", None) or "{}", {})
    if isinstance(attrs_raw, dict):
        # Try to find material attribute
        for key, val in attrs_raw.items():
            if str(key).startswith("_"):
                continue
            if isinstance(val, str) and val and "материал" in val.lower():
                material = val
                break
    if material:
        features.append({"title": "Материал", "text": material})

    # Build rich content structure
    content = []

    # 1. Image gallery (if we have images)
    if images:
        img_items = [{"url": img} for img in images[:8]]  # Max 8 images in gallery
        content.append({
            "widget": "imageGallery",
            "images": img_items
        })

    # 2. Description text block
    if description and len(description) >= 100:
        # Truncate if too long (Ozon has limits)
        text = description[:5000] if len(description) > 5000 else description
        content.append({
            "widget": "textBlock",
            "text": text
        })

    # 3. Key features (if we have them)
    if features:
        content.append({
            "widget": "keyFeatures",
            "features": features
        })

    if not content:
        return None

    return {"content": content}


def _payload_texts(payload: dict) -> list[str]:
    values = [payload.get("name", "")]
    for item in payload.get("attributes", []):
        for value in item.get("values", []):
            values.extend(str(v) for v in value.values())
    return values


def _vision_evidence_for_preflight(product_id: int) -> dict:
    vision_evidence = _load_valid_vision_report(product_id)
    return {
        "vision_evidence_recognized": bool(vision_evidence),
        "vision_evidence": vision_evidence,
    }


def _manual_image_selection_for_preflight(product_id: int) -> tuple[dict, dict]:
    selection_path = COLLECTION_IMAGES_ROOT / str(product_id) / "manual_selection.json"
    summary = {
        "recognized": False,
        "selected_count": 0,
        "updated_at": None,
        "path": str(selection_path),
    }
    try:
        selection = json.loads(selection_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        selection = {}

    if isinstance(selection, dict):
        selected_urls = selection.get("selected_urls")
        if isinstance(selected_urls, list):
            summary["selected_count"] = len([url for url in selected_urls if str(url).strip()])
        updated_at = selection.get("updated_at")
        if isinstance(updated_at, str) and updated_at.strip():
            summary["updated_at"] = updated_at
        summary["recognized"] = summary["selected_count"] > 0

    report_fields = {
        "manual_image_selection_recognized": summary["recognized"],
        "manual_image_selection_selected_count": summary["selected_count"],
        "manual_image_selection_updated_at": summary["updated_at"],
        "manual_image_selection_path": summary["path"],
    }
    return report_fields, summary


def _listing_image_package_preview_for_preflight(product_id: int) -> tuple[dict, dict]:
    """Load listing_image_package_v1_preview for preflight image gate.

    Searches in:
    1. data/test_output/pipeline_test/{timestamp}/listing_image_package_v1_preview.json (latest)
    2. data/collection_images/{product_id}/listing_image_package_v1_preview.json

    Returns (report_fields, summary) tuple.
    """
    summary = {
        "recognized": False,
        "path": None,
        "main_image_generated": False,
        "supporting_images_count": 0,
        "excluded_images_count": 0,
        "needs_review_count": 0,
        "risk_flags": [],
        "ready_for_human_review": False,
    }

    # Search for preview file - try latest test_output first
    preview_path = None
    test_output_root = COLLECTION_IMAGES_ROOT.parent / "test_output" / "pipeline_test"
    if test_output_root.exists():
        # Find latest directory with preview file
        candidates = sorted(
            [d for d in test_output_root.iterdir() if d.is_dir()],
            key=lambda d: d.name,
            reverse=True,
        )
        for candidate_dir in candidates:
            candidate_path = candidate_dir / "listing_image_package_v1_preview.json"
            if candidate_path.exists():
                # Check if product_id matches
                try:
                    preview_data = json.loads(candidate_path.read_text(encoding="utf-8"))
                    if str(preview_data.get("product_id")) == str(product_id):
                        preview_path = candidate_path
                        break
                except (json.JSONDecodeError, KeyError):
                    continue

    # Fallback to collection_images directory
    if not preview_path:
        fallback_path = COLLECTION_IMAGES_ROOT / str(product_id) / "listing_image_package_v1_preview.json"
        if fallback_path.exists():
            preview_path = fallback_path

    if not preview_path:
        return {"listing_image_package_preview_recognized": False}, summary

    try:
        preview = json.loads(preview_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {"listing_image_package_preview_recognized": False}, summary

    if not isinstance(preview, dict):
        return {"listing_image_package_preview_recognized": False}, summary

    summary["recognized"] = True
    summary["path"] = str(preview_path)
    summary["risk_flags"] = preview.get("risk_flags") or []

    # Main image status
    main_image = preview.get("main_image")
    if isinstance(main_image, dict):
        summary["main_image_generated"] = main_image.get("status") in [
            "GENERATED_AI_MAIN",
            "SUCCESS",
            "VALID",
        ]

    # Supporting images
    supporting = preview.get("supporting_images") or []
    summary["supporting_images_count"] = len(supporting)
    summary["needs_review_count"] = sum(
        1 for img in supporting
        if isinstance(img, dict) and img.get("ocr_review_needed")
    )

    # Excluded images
    excluded = preview.get("excluded_images") or []
    summary["excluded_images_count"] = len(excluded)

    # Human review status
    summary["ready_for_human_review"] = preview.get("ready_for_human_review", False)

    report_fields = {
        "listing_image_package_preview_recognized": summary["recognized"],
        "listing_image_package_preview_path": summary["path"],
        "listing_image_package_preview_main_image_generated": summary["main_image_generated"],
        "listing_image_package_preview_supporting_images_count": summary["supporting_images_count"],
        "listing_image_package_preview_excluded_images_count": summary["excluded_images_count"],
        "listing_image_package_preview_needs_review_count": summary["needs_review_count"],
        "listing_image_package_preview_risk_flags": summary["risk_flags"],
        "listing_image_package_preview_ready_for_human_review": summary["ready_for_human_review"],
    }
    return report_fields, summary


def _detail_image_ocr_queue_for_preflight(product_id: int) -> tuple[dict, dict]:
    """Load detail image OCR queue status from image_asset_manifest_v1.

    Returns (report_fields, summary) tuple with OCR queue preview data.
    """
    from app.services.detail_image_fact_extractor import (
        build_detail_image_ocr_queue_preview_from_manifest,
        DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
    )

    summary = {
        "recognized": False,
        "manifest_path": None,
        "queued_count": 0,
        "excluded_count": 0,
        "corrupted_count": 0,
        "detail_images_total": 0,
    }

    # Load image_asset_manifest_v1
    manifest_path = COLLECTION_IMAGES_ROOT / str(product_id) / "manifest.json"
    if not manifest_path.exists():
        return {"detail_image_ocr_queue_recognized": False}, summary

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {"detail_image_ocr_queue_recognized": False}, summary

    if not isinstance(manifest, dict):
        return {"detail_image_ocr_queue_recognized": False}, summary

    # Build OCR queue preview from manifest
    queue_preview = build_detail_image_ocr_queue_preview_from_manifest(manifest)

    summary["recognized"] = queue_preview.get("version") == DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION
    summary["manifest_path"] = str(manifest_path)

    queue_summary = queue_preview.get("summary") or {}
    summary["queued_count"] = queue_summary.get("queued_count", 0)
    summary["excluded_count"] = queue_summary.get("excluded_count", 0)
    summary["corrupted_count"] = queue_summary.get("corrupted_count", 0)
    summary["detail_images_total"] = queue_summary.get("detail_images_total", 0)

    report_fields = {
        "detail_image_ocr_queue_recognized": summary["recognized"],
        "detail_image_ocr_queue_manifest_path": summary["manifest_path"],
        "detail_image_ocr_queue_queued_count": summary["queued_count"],
        "detail_image_ocr_queue_excluded_count": summary["excluded_count"],
        "detail_image_ocr_queue_corrupted_count": summary["corrupted_count"],
        "detail_image_ocr_queue_detail_images_total": summary["detail_images_total"],
    }
    return report_fields, summary


@dataclass(frozen=True)
class ListingPreflightResult:
    run_id: str
    package_dir: Path
    payload: dict
    report: dict

    def to_response(self) -> dict:
        response = {
            "success": True,
            "run_id": self.run_id,
            "package_dir": str(self.package_dir),
            "payload": self.payload,
            "report": self.report,
        }
        # C1.1: Include one_click_listing_action_plan at top level
        if "one_click_listing_action_plan" in self.report:
            response["one_click_listing_action_plan"] = self.report["one_click_listing_action_plan"]
        # C2.1: Include one_click_guarded_executor_dry_run at top level
        if "one_click_guarded_executor_dry_run" in self.report:
            response["one_click_guarded_executor_dry_run"] = self.report["one_click_guarded_executor_dry_run"]
        return response


async def build_listing_payload_async(
    product: CollectedProduct,
    metadata: dict | None = None,
    *,
    use_ai_enrichment: bool = False,
) -> dict:
    """
    Build listing payload with AI content enrichment.

    This is the enhanced version that:
    1. Generates professional Russian content via AI
    2. Fills ALL available attributes (not just required)
    3. Creates SEO-optimized titles and descriptions

    If metadata is None and cannot be loaded, falls back to sync version.
    """
    pipeline_result = _extract_pipeline_result(product)

    # Step 1: Get metadata if not provided
    if metadata is None:
        from app.services.ozon_category_metadata import get_cached_metadata
        _, _, type_id = _extract_attributes(product)
        category_id, type_id = _resolve_listing_category_type(product, type_id)
        # Only try to load metadata if we have both category_id and type_id
        if category_id and type_id:
            metadata = get_cached_metadata(category_id, type_id)
    else:
        category_id = metadata.get("description_category_id") or product.ozon_category_id

    # If metadata is still None, fall back to sync version
    if metadata is None:
        return _build_listing_payload_sync(product)

    # Step 2: Enrich content with AI
    from app.services.content_enrichment import enrich_product_content
    enriched_attrs, enrichment_report = await enrich_product_content(
        product, metadata, use_ai=use_ai_enrichment
    )

    # Step 3: Build payload with enriched content
    images = _as_list(_load_json(product.images, []))
    if product.main_image and product.main_image not in images:
        images.insert(0, product.main_image)

    # Use enriched title and description
    title = product.title_ru_seo or product.keyword_ru or product.name or ""
    description = product.rich_description or product.description or ""

    # Build final attributes list
    from app.services.content_enrichment import build_final_attributes
    attributes = _normalize_no_brand_attribute(build_final_attributes(enriched_attrs, metadata))

    # Add Аннотация (id=4191) for content rating - Ozon uses this for description scoring
    if description and len(description) >= 100:
        has_annotation = any(item.get("id") == 4191 for item in attributes)
        if not has_annotation:
            attributes.append({
                "id": 4191,
                "values": [{"value": description}]
            })

    # NOTE: Rich-content (id=11254) is NOT added.
    # Ozon rejects custom JSON format - requires their sandbox at https://rich-content.ozon.ru/sandbox

    type_id = enriched_attrs.pop("_type_id", None) or metadata.get("type_id")
    category_id = metadata.get("description_category_id") or category_id

    payload = {
        "offer_id": f"PLATFORM-{product.id}",
        "name": title[:200],
        "description_category_id": category_id,
        "type_id": type_id,
        "price": _listing_price(product, pipeline_result),
        "currency_code": "CNY",
        "vat": "0",
        "depth": int(round(product.length_cm)) if _positive(product.length_cm) else 0,
        "width": int(round(product.width_cm)) if _positive(product.width_cm) else 0,
        "height": int(round(product.height_cm)) if _positive(product.height_cm) else 0,
        "dimension_unit": "cm",
        "weight": int(round(product.weight_g)) if _positive(product.weight_g) else 0,
        "weight_unit": "g",
        "images": images[:15],
        "primary_image": product.main_image or (images[0] if images else ""),
        "attributes": attributes,
        "description": description,
        "source": {
            "collected_product_id": product.id,
            "url_1688": product.url_1688,
            "pipeline_status": product.pipeline_status,
            "selection_verdict": product.verdict,
            "enrichment": {
                "title_enriched": enrichment_report.title_enriched,
                "description_enriched": enrichment_report.description_enriched,
                "selling_points_added": enrichment_report.selling_points_added,
                "attributes_filled": enrichment_report.total_attributes_filled,
            },
        },
    }
    return payload


def build_listing_payload(product: CollectedProduct, *, use_ai_enrichment: bool = False) -> dict:
    """Synchronous wrapper for backward compatibility."""
    import asyncio
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        # We're in an async context, use sync version
        return _build_listing_payload_sync(product)
    else:
        # We can run async
        return asyncio.run(
            build_listing_payload_async(product, use_ai_enrichment=use_ai_enrichment)
        )


def _build_listing_payload_sync(product: CollectedProduct) -> dict:
    """Synchronous payload building with attribute autofill."""
    pipeline_result = _extract_pipeline_result(product)
    content = _extract_content(product, pipeline_result)

    # Try to get metadata for attribute autofill
    from app.services.ozon_category_metadata import get_cached_metadata
    _, _, type_id_from_attrs = _extract_attributes(product)
    category_id, type_id = _resolve_listing_category_type(product, type_id_from_attrs)
    metadata = None

    if category_id and type_id:
        metadata = get_cached_metadata(category_id, type_id)

    # Build attributes list
    if metadata:
        # Use autofill to populate attributes
        from app.services.ozon_attribute_autofill import autofill_ozon_attributes
        autofill_result, autofill_report = autofill_ozon_attributes(product, metadata)
        base_attribute_items = _build_attribute_items(autofill_result)
        type_id = autofill_result.get("_type_id") or type_id
        category_id = metadata.get("description_category_id") or category_id
    else:
        # Fallback: use existing attributes only
        attributes, _, type_id_fallback = _extract_attributes(product)
        base_attribute_items = _build_attribute_items(attributes)
        type_id = type_id_fallback

    images = _as_list(_load_json(product.images, []))
    if product.main_image and product.main_image not in images:
        images.insert(0, product.main_image)

    # Add Аннотация (id=4191) for content rating - Ozon uses this for description scoring
    description = content["description"]
    if description and len(description) >= 100:
        # Check if Аннотация already exists in attributes
        has_annotation = any(item.get("id") == 4191 for item in base_attribute_items)
        if not has_annotation:
            base_attribute_items.append({
                "id": 4191,
                "values": [{"value": description}]
            })

    # NOTE: Rich-content (id=11254) is intentionally NOT added here.
    # Ozon rejects custom JSON format - requires using their sandbox at:
    # https://rich-content.ozon.ru/sandbox
    # Attempting to submit custom JSON results in "erased_attribute_value" error.

    payload = {
        "offer_id": f"PLATFORM-{product.id}",
        "name": content["title"][:200] if content["title"] else "",
        "description_category_id": category_id,
        "type_id": type_id,
        "price": _listing_price(product, pipeline_result),
        "currency_code": "CNY",  # Use CNY for Chinese sellers (contract currency)
        "vat": "0",
        "depth": int(round(product.length_cm)) if _positive(product.length_cm) else 0,
        "width": int(round(product.width_cm)) if _positive(product.width_cm) else 0,
        "height": int(round(product.height_cm)) if _positive(product.height_cm) else 0,
        "dimension_unit": "cm",
        "weight": int(round(product.weight_g)) if _positive(product.weight_g) else 0,
        "weight_unit": "g",
        "images": images[:15],
        "primary_image": product.main_image or (images[0] if images else ""),
        "attributes": _normalize_no_brand_attribute(base_attribute_items),
        "description": content["description"],
        "source": {
            "collected_product_id": product.id,
            "url_1688": product.url_1688,
            "pipeline_status": product.pipeline_status,
            "selection_verdict": product.verdict,
        },
    }
    return payload


def build_listing_publish_authorization_gate(
    product_id: int,
    preflight_report: dict,
    *,
    warehouse_ready: bool = False,
    stock_ready: bool = False,
    release_policy_satisfied: bool = False,
    image_quality_gate_failed: bool = False,
    # Deprecated: kept for backward compatibility
    image_human_review_required: bool = False,
    # Deprecated: mapped to release_policy_satisfied
    operator_authorization: bool = False,
    warehouse_stock_readiness_contract: dict | None = None,
    release_policy_snapshot: dict | None = None,
    listing_release_policy_contract: dict | None = None,
) -> dict:
    """Build authorization gate for real Ozon publication.

    This gate determines whether a product is allowed to proceed to real
    Ozon publication, even if dry-run passes.

    The gate is intentionally strict: it blocks real publication unless
    ALL conditions are explicitly met.

    B4: Now consumes warehouse_stock_readiness_contract for warehouse/stock status.
    If contract is provided, it overrides the warehouse_ready/stock_ready parameters.

    B5.2: Replaced operator_authorization with release_policy_satisfied.
    Real publish is blocked by automatic release policy, not manual authorization.

    B7: Now consumes listing_release_policy_contract for card/sellable release policy.
    If contract is provided, it provides sellable_release_policy_satisfied status.

    Args:
        product_id: Product ID for reference.
        preflight_report: The preflight audit report.
        warehouse_ready: (Deprecated) Whether warehouse is configured and ready.
        stock_ready: (Deprecated) Whether stock is set and ready.
        release_policy_satisfied: (Deprecated) Whether automatic release policy is satisfied.
        image_quality_gate_failed: Whether automated image quality gate failed.
        image_human_review_required: (Deprecated) Legacy field, mapped to image_quality_gate_failed.
        operator_authorization: (Deprecated) Legacy field, mapped to release_policy_satisfied.
        warehouse_stock_readiness_contract: B4 contract from warehouse_stock_readiness builder.
        release_policy_snapshot: (Deprecated) Release policy snapshot for sellable release check.
        listing_release_policy_contract: B7 contract from listing_release_policy builder.

    Returns:
        Authorization gate dict with publish_allowed, authorization_status, and blockers.
    """
    from app.services.warehouse_stock_readiness import build_warehouse_stock_readiness_contract

    blockers = []

    # 1. Check base preflight blockers
    base_blockers = preflight_report.get("blockers") or []
    blockers.extend(base_blockers)

    # 2. Check automated image quality gate
    # A1.1: Replace IMAGE_HUMAN_REVIEW_REQUIRED with IMAGE_QUALITY_GATE_NOT_PASSED
    # Legacy field image_human_review_required is mapped to new field for compatibility
    image_gate_failed = image_quality_gate_failed or image_human_review_required
    if image_gate_failed:
        blockers.append("IMAGE_QUALITY_GATE_NOT_PASSED")

    # B4: Build or use warehouse_stock_readiness_contract
    if warehouse_stock_readiness_contract is None:
        # Build default contract from legacy parameters or defaults
        # In dry-run phase, defaults are: warehouse_id=None, stock=0
        warehouse_stock_readiness_contract = build_warehouse_stock_readiness_contract(
            product_snapshot={"ozon_product_id_exists": False},
            warehouse_config_snapshot={"warehouse_id": None},
            stock_snapshot={"stock": 0},
            release_policy_snapshot=release_policy_snapshot,
        )

    # Extract readiness from contract
    wr_warehouse_ready = warehouse_stock_readiness_contract.get("warehouse_ready", False)
    wr_stock_ready = warehouse_stock_readiness_contract.get("stock_ready", False)
    wr_can_publish_card = warehouse_stock_readiness_contract.get("can_publish_card", True)
    wr_can_make_sellable = warehouse_stock_readiness_contract.get("can_make_sellable", False)
    wr_blockers = warehouse_stock_readiness_contract.get("blockers", [])

    # Use contract values (override legacy parameters)
    final_warehouse_ready = wr_warehouse_ready
    final_stock_ready = wr_stock_ready

    # 3. Check stock/warehouse readiness (B4: use contract blockers)
    if not final_warehouse_ready or not final_stock_ready:
        blockers.append("STOCK_OR_WAREHOUSE_NOT_READY")

    # B7: Determine sellable release policy satisfaction from listing_release_policy_contract
    # If contract is provided, use its sellable_release_policy_satisfied field
    # Otherwise, fall back to legacy release_policy_satisfied/operator_authorization
    if listing_release_policy_contract is not None:
        sellable_release_policy_satisfied = listing_release_policy_contract.get(
            "sellable_release_policy_satisfied", False
        )
        card_publish_policy_satisfied = listing_release_policy_contract.get(
            "card_publish_policy_satisfied", False
        )
        policy_status = listing_release_policy_contract.get("policy_status", "BLOCKED")
    else:
        # Legacy fallback: use release_policy_satisfied or operator_authorization
        sellable_release_policy_satisfied = release_policy_satisfied or operator_authorization
        card_publish_policy_satisfied = False  # Unknown without release policy contract
        policy_status = "BLOCKED"

    # B5.2: Check release policy (replaces operator authorization)
    # Real publish is blocked if sellable release policy is not satisfied
    if not sellable_release_policy_satisfied:
        blockers.append("REAL_PUBLISH_RELEASE_POLICY_NOT_SATISFIED")

    # Determine authorization status
    if blockers:
        authorization_status = "BLOCKED"
        publish_allowed = False
    else:
        authorization_status = "READY"
        publish_allowed = True

    # Determine dry_run_ready
    dry_run_ready = preflight_report.get("ready_for_dry_run", False)

    # Deduplicate blockers (stable order, first occurrence wins)
    seen = set()
    unique_blockers = []
    for b in blockers:
        if b not in seen:
            seen.add(b)
            unique_blockers.append(b)

    return {
        "version": "listing_publish_authorization_gate_v1",
        "read_only": True,
        "product_id": product_id,
        "dry_run_ready": dry_run_ready,
        "publish_allowed": publish_allowed,
        "release_policy_enforced": True,
        "release_policy_satisfied": sellable_release_policy_satisfied,
        "authorization_status": authorization_status,
        "ozon_api_allowed": False,
        "would_publish": False,
        "blockers": unique_blockers,
        "real_publish_blockers": unique_blockers.copy(),
        "warehouse_ready": final_warehouse_ready,
        "stock_ready": final_stock_ready,
        # B4: Add warehouse_stock_readiness contract details
        "warehouse_stock_readiness": {
            "warehouse_ready": wr_warehouse_ready,
            "stock_ready": wr_stock_ready,
            "can_publish_card": wr_can_publish_card,
            "can_make_sellable": wr_can_make_sellable,
            "blockers": wr_blockers,
        },
        # B7: Add listing release policy details
        "listing_release_policy_status": {
            "policy_status": policy_status,
            "card_publish_policy_satisfied": card_publish_policy_satisfied,
            "sellable_release_policy_satisfied": sellable_release_policy_satisfied,
        },
        # A1.1: New automated gate field (legacy field kept for compatibility)
        "image_quality_gate_failed": image_gate_failed,
        "image_human_review_required": image_gate_failed,  # Deprecated, maps to new field
        "safety_flags": {
            "ozon_api_allowed": False,
            "would_publish": False,
            "ozon_write_performed": False,
            "stock_write_performed": False,
            "price_write_performed": False,
            "warehouse_write_performed": False,
            "provider_calls_allowed": False,
            "db_write_allowed": False,
        },
    }


def audit_listing_payload(product: CollectedProduct, payload: dict) -> dict:
    """Audit a listing payload for quality and compliance.

    Returns a report with:
        - score: 0-100 quality score
        - quality_level: HIGH/MEDIUM/LOW
        - ready_for_high_quality_submit: True if score >= 90 and no blockers
        - blockers: List of blocking issues
        - warnings: List of warning issues
        - checks: List of individual check results
        - official_basis: List of Ozon policy references
        - score_breakdown: Dict of dimension -> {earned, max, status, detail}
        - recommendations: List of actionable remediation strings
        - gate_summary: Dict of gate_name -> bool (all must be True for readiness)
        - target_score: 90
        - score_version: Current scoring version string
    """
    from app.services.ozon_image_compliance import build_image_prompt_plan

    # 从 payload 提取属性，而不是从 product 提取
    # payload 中的 attributes 是经过 autofill 处理后的完整属性列表
    payload_attrs = {}
    for attr in payload.get("attributes", []):
        attr_id = attr.get("id")
        if attr_id:
            values = attr.get("values", [])
            if values:
                # 提取第一个值
                val = values[0]
                if "dictionary_value_id" in val:
                    payload_attrs[str(attr_id)] = val["dictionary_value_id"]
                elif "value" in val:
                    payload_attrs[str(attr_id)] = val["value"]

    # 从 product 提取元数据用于审计
    _, required_attr_ids_from_product, type_id_from_product = _extract_attributes(product)

    # 使用 payload 中的 type_id，而不是从 product 提取
    type_id = payload.get("type_id") or type_id_from_product

    # 尝试从缓存获取必填属性列表
    required_attr_ids = required_attr_ids_from_product
    description_category_id = payload.get("description_category_id") or product.ozon_category_id
    if not required_attr_ids and description_category_id and type_id:
        from app.services.ozon_category_metadata import get_cached_metadata
        metadata = get_cached_metadata(description_category_id, type_id)
        if metadata:
            required_attr_ids = metadata.get("required_attribute_ids", [])

    images = payload.get("images") or []
    description = payload.get("description") or ""
    title = payload.get("name") or ""
    all_text = "\n".join(_payload_texts(payload) + [description])

    checks: list[dict] = []
    blockers: list[str] = []
    warnings: list[str] = []
    score_breakdown: dict[str, dict] = {}
    recommendations: list[str] = []

    def add(code: str, label: str, status: str, detail: str, points: int, max_points: int) -> int:
        checks.append({"code": code, "label": label, "status": status, "detail": detail, "points": points})
        score_breakdown[code] = {
            "earned": points,
            "max": max_points,
            "status": status,
            "detail": detail,
        }
        if status == "FAIL":
            blockers.append(detail)
            recommendations.append(f"[{label}] {detail} - 需要修复后重新检查")
        elif status == "WARN":
            warnings.append(detail)
            recommendations.append(f"[{label}] {detail} - 建议优化以提高质量评分")
        return points

    score = 0

    # =========================================================================
    # Ozon 官方内容评分标准 (满分 100 分)
    # 参考: https://global-help.ozon.com/en/products/selling/pdp/content-rating
    # =========================================================================
    #
    # 评分等级:
    #   - 低 (0-39分): 信息不完整
    #   - 标准 (40-79分): 基本信息已填写
    #   - 高 (80-100分): 信息完善
    #
    # 评分组成:
    #   - 媒体 (最高 45 分): 图片数量 + 视频
    #   - 特性 (最高 30 分): 属性填充率
    #   - 描述 (最高 25 分): 描述字符数 + Rich Content
    # =========================================================================

    # -------------------------------------------------------------------------
    # 1. 媒体评分 (最高 45 分) - Ozon 官方标准
    # -------------------------------------------------------------------------
    # 评分规则:
    #   - 8张图片 + 1个视频 = 45 分
    #   - 仅 8 张以上图片 = 27 分
    #   - 5-7 张图片 = 22.5 分
    #   - 仅 1 个视频 = 18 分
    #   - 3-4 张图片 = 13.5 分
    #   - 1-2 张图片 = 4.5 分
    #   - 无图片或视频 = 0 分
    # -------------------------------------------------------------------------
    has_video = bool(payload.get("video") or payload.get("videos"))
    image_count = len(images)

    if image_count >= 8 and has_video:
        media_score = 45
        media_status = "PASS"
        media_detail = f"媒体评分满分: {image_count} 张图片 + 1 个视频"
    elif image_count >= 8:
        media_score = 27
        media_status = "WARN"
        media_detail = f"图片达标但缺少视频: {image_count} 张图片，建议添加视频以达到 45 分"
    elif image_count >= 5:
        media_score = 22.5
        media_status = "WARN"
        media_detail = f"图片数量中等: {image_count} 张图片，建议补充到 8 张以上并添加视频"
    elif has_video and image_count == 0:
        media_score = 18
        media_status = "WARN"
        media_detail = "仅有视频无图片，建议补充图片以达到更高分数"
    elif image_count >= 3:
        media_score = 13.5
        media_status = "WARN"
        media_detail = f"图片数量较少: {image_count} 张图片，建议补充到 8 张以上并添加视频"
    elif image_count >= 1:
        media_score = 4.5
        media_status = "FAIL"
        media_detail = f"图片严重不足: 仅 {image_count} 张图片，需要至少 5 张图片"
    else:
        media_score = 0
        media_status = "FAIL"
        media_detail = "无图片或视频，无法通过内容评分"

    score += add("media", "媒体 (Ozon官方)", media_status, media_detail, media_score, 45)

    # -------------------------------------------------------------------------
    # 2. 特性评分 (最高 30 分) - Ozon 官方标准
    # -------------------------------------------------------------------------
    # 评分规则 (基于属性填充率):
    #   - >70% 特性已填写 = 30 分
    #   - 50%-70% 特性已填写 = 15 分
    #   - 15%-50% 特性已填写 = 7.5 分
    #   - <15% 特性已填写 = 0 分
    #
    # 注意: 强制性特性不计入评分，因为缺少它们产品无法通过审核
    # -------------------------------------------------------------------------
    # 计算总属性数和已填充属性数
    total_attr_ids = set(required_attr_ids) if required_attr_ids else set()
    # 从 payload 中获取所有属性 ID
    payload_attr_ids = set(str(k) for k in payload_attrs.keys() if payload_attrs.get(k) not in (None, "", [], {}))

    # 如果有元数据中的属性列表，使用它
    if description_category_id and type_id:
        from app.services.ozon_category_metadata import get_cached_metadata
        metadata = get_cached_metadata(description_category_id, type_id)
        if metadata:
            # 优先使用 all_attribute_ids，如果没有则合并 required 和 optional
            all_attr_ids = metadata.get("all_attribute_ids", [])
            if not all_attr_ids:
                required_ids = metadata.get("required_attribute_ids", [])
                optional_ids = metadata.get("optional_attribute_ids", [])
                all_attr_ids = list(set(required_ids + optional_ids))
            if all_attr_ids:
                total_attr_ids = set(str(aid) for aid in all_attr_ids)

    # 如果没有元数据，使用 payload 中的属性数量作为基准
    if not total_attr_ids:
        # 估算: 假设至少需要 10 个属性才能达到高质量
        total_attr_ids = set(str(k) for k in payload_attrs.keys())
        # 如果少于 5 个属性，添加一些常见的必需属性 ID 作为参考
        if len(total_attr_ids) < 5:
            total_attr_ids.update(["estimated_attr_1", "estimated_attr_2", "estimated_attr_3", "estimated_attr_4", "estimated_attr_5"])

    filled_count = len(payload_attr_ids.intersection(total_attr_ids)) if total_attr_ids else 0
    total_count = len(total_attr_ids) if total_attr_ids else 1
    fill_rate = filled_count / total_count if total_count > 0 else 0

    if fill_rate > 0.70:
        attr_score = 30
        attr_status = "PASS"
        attr_detail = f"属性填充率 {fill_rate*100:.1f}% ({filled_count}/{total_count})，达到高质量标准"
    elif fill_rate >= 0.50:
        attr_score = 15
        attr_status = "WARN"
        attr_detail = f"属性填充率 {fill_rate*100:.1f}% ({filled_count}/{total_count})，建议填充更多属性"
    elif fill_rate >= 0.15:
        attr_score = 7.5
        attr_status = "WARN"
        attr_detail = f"属性填充率 {fill_rate*100:.1f}% ({filled_count}/{total_count})，需要补充更多属性"
    else:
        attr_score = 0
        attr_status = "FAIL"
        attr_detail = f"属性填充率 {fill_rate*100:.1f}% ({filled_count}/{total_count})，严重不足"

    score += add("attributes", "特性 (Ozon官方)", attr_status, attr_detail, attr_score, 30)

    # -------------------------------------------------------------------------
    # 3. 描述评分 (最高 25 分) - Ozon 官方标准
    # -------------------------------------------------------------------------
    # 评分规则:
    #   - 101-500 字符 (无 Rich Content) = 25 分
    #   - 501+ 字符 (无 Rich Content) = 12.5 分 (过长反而分数低)
    #   - 有 Rich Content = 12.5 分
    #   - <101 字符且无 Rich Content = 0 分
    #
    # 注意: Ozon 官方对描述长度的评分是反直觉的:
    #   - 短描述 (101-500字符) 反而得分更高
    #   - 长描述或有 Rich Content 得分反而低
    # 这可能是因为 Ozon 更看重简洁有效的描述
    # -------------------------------------------------------------------------
    has_rich_content = bool(payload.get("rich_content") or "rich" in description.lower() or "<" in description)
    desc_len = len(description)

    if has_rich_content:
        desc_score = 12.5
        desc_status = "WARN"
        desc_detail = f"描述包含 Rich Content (长度 {desc_len} 字符)，得分 12.5 分"
    elif desc_len >= 501:
        desc_score = 12.5
        desc_status = "WARN"
        desc_detail = f"描述过长 ({desc_len} 字符)，建议精简到 101-500 字符以获得更高分数"
    elif desc_len >= 101:
        desc_score = 25
        desc_status = "PASS"
        desc_detail = f"描述长度适中 ({desc_len} 字符)，达到满分标准"
    else:
        desc_score = 0
        desc_status = "FAIL"
        desc_detail = f"描述过短 ({desc_len} 字符)，需要至少 101 字符"

    score += add("description", "描述 (Ozon官方)", desc_status, desc_detail, desc_score, 25)

    # Image compliance guard integration
    img_plan, img_report = build_image_prompt_plan(product)
    if img_report.get("blockers"):
        img_compliance_status = "FAIL"
        img_compliance_detail = f"图片合规检查失败: {'; '.join(img_report['blockers'][:2])}"
        img_compliance_points = 0
        for b in img_report["blockers"]:
            if b not in blockers:
                blockers.append(b)
                recommendations.append(f"[图片合规] {b} - 需要提供有效的主图或修复图片问题")
    else:
        img_compliance_status = "PASS"
        img_compliance_detail = f"图片合规检查通过，共 {img_report.get('image_count', 0)} 张图片"
        img_compliance_points = 0  # No additional points, just a gate
    img_check = {
        "code": "image_compliance",
        "label": "图片合规",
        "status": img_compliance_status,
        "detail": img_compliance_detail,
        "points": img_compliance_points,
    }
    checks.append(img_check)
    score_breakdown["image_compliance"] = {
        "earned": img_compliance_points,
        "max": 0,
        "status": img_compliance_status,
        "detail": img_compliance_detail,
    }

    # P1: Image package preview gate check
    img_preview_report, img_preview_summary = _listing_image_package_preview_for_preflight(product.id)
    img_preview_recognized = img_preview_summary.get("recognized", False)
    img_preview_main_generated = img_preview_summary.get("main_image_generated", False)
    img_preview_risk_flags = img_preview_summary.get("risk_flags", [])
    img_preview_needs_review = img_preview_summary.get("needs_review_count", 0)
    img_preview_excluded = img_preview_summary.get("excluded_images_count", 0)

    if img_preview_recognized:
        # Check risk flags
        if "NO_MAIN_IMAGE_GENERATED" in img_preview_risk_flags:
            img_preview_status = "FAIL"
            img_preview_detail = "图片包预览显示主图未生成，需要完成 AI 主图生成"
            img_preview_points = 0
            blockers.append(img_preview_detail)
            recommendations.append(f"[图片包预览] {img_preview_detail} - 先生成主图再上架")
        elif img_preview_excluded > 0 and img_preview_excluded >= len(images):
            # All images were excluded - critical failure
            img_preview_status = "FAIL"
            img_preview_detail = f"图片包预览显示 {img_preview_excluded} 张图片被排除，无可用图片"
            img_preview_points = 0
            blockers.append(img_preview_detail)
            recommendations.append(f"[图片包预览] {img_preview_detail} - 检查图片质量或重新采集")
        elif "IMAGE_OCR_RISK_DETECTED" in img_preview_risk_flags and img_preview_needs_review > 0:
            # A2.2: Only OCR risk triggers blocker, not no-text images
            img_preview_status = "WARN"
            img_preview_detail = f"图片包预览显示 {img_preview_needs_review} 张图片检测到风险文字"
            img_preview_points = 0
            warnings.append(img_preview_detail)
            recommendations.append(f"[图片包预览] {img_preview_detail} - 建议检查图片文字内容或重新处理")
        elif not img_preview_main_generated:
            img_preview_status = "WARN"
            img_preview_detail = "图片包预览显示主图未生成（但有其他可用图片）"
            img_preview_points = 0
            warnings.append(img_preview_detail)
            recommendations.append(f"[图片包预览] {img_preview_detail} - 建议生成主图以提升上架质量")
        else:
            img_preview_status = "PASS"
            img_preview_detail = f"图片包预览通过：主图已生成，支持图 {img_preview_summary.get('supporting_images_count', 0)} 张"
            img_preview_points = 0
    else:
        # No preview available - not a blocker, just informational
        img_preview_status = "WARN"
        img_preview_detail = "未找到图片包预览，无法执行图片 gate 检查"
        img_preview_points = 0
        warnings.append(img_preview_detail)
        recommendations.append(f"[图片包预览] 建议先运行图片处理流程生成图片包预览")

    img_preview_check = {
        "code": "image_package_preview_gate",
        "label": "图片包预览 Gate",
        "status": img_preview_status,
        "detail": img_preview_detail,
        "points": img_preview_points,
    }
    checks.append(img_preview_check)
    score_breakdown["image_package_preview_gate"] = {
        "earned": img_preview_points,
        "max": 0,
        "status": img_preview_status,
        "detail": img_preview_detail,
    }

    # P1: Detail image OCR queue gate check
    ocr_queue_report, ocr_queue_summary = _detail_image_ocr_queue_for_preflight(product.id)
    ocr_queue_recognized = ocr_queue_summary.get("recognized", False)
    ocr_queue_corrupted = ocr_queue_summary.get("corrupted_count", 0)
    ocr_queue_queued = ocr_queue_summary.get("queued_count", 0)
    ocr_queue_detail_total = ocr_queue_summary.get("detail_images_total", 0)

    if ocr_queue_recognized:
        if ocr_queue_corrupted > 0:
            ocr_queue_status = "WARN"
            ocr_queue_detail = f"OCR 预览显示 {ocr_queue_corrupted} 张详情图损坏"
            ocr_queue_points = 0
            warnings.append(ocr_queue_detail)
            recommendations.append(f"[OCR 预览] {ocr_queue_detail} - 检查损坏图片是否影响上架卖点特征提取")
        elif ocr_queue_queued > 0 and ocr_queue_queued < ocr_queue_detail_total:
            ocr_queue_status = "WARN"
            ocr_queue_detail = f"OCR 预览显示仅 {ocr_queue_queued}/{ocr_queue_detail_total} 张详情图进入队列"
            ocr_queue_points = 0
            warnings.append(ocr_queue_detail)
            recommendations.append(f"[OCR 预览] {ocr_queue_detail} - 部分详情图可能存在问题")
        else:
            ocr_queue_status = "PASS"
            ocr_queue_detail = f"OCR 预览通过：{ocr_queue_queued} 张详情图进入 OCR 队列"
            ocr_queue_points = 0
    else:
        ocr_queue_status = "WARN"
        ocr_queue_detail = "未找到 OCR 预览，无法执行 OCR gate 检查"
        ocr_queue_points = 0
        warnings.append(ocr_queue_detail)
        recommendations.append(f"[OCR 预览] 建议先运行图片 manifest 验证流程")

    ocr_queue_check = {
        "code": "detail_image_ocr_queue_gate",
        "label": "详情图 OCR 预览 Gate",
        "status": ocr_queue_status,
        "detail": ocr_queue_detail,
        "points": ocr_queue_points,
    }
    checks.append(ocr_queue_check)
    score_breakdown["detail_image_ocr_queue_gate"] = {
        "earned": ocr_queue_points,
        "max": 0,
        "status": ocr_queue_status,
        "detail": ocr_queue_detail,
    }

    # =========================================================================
    # Gate 检查（不计入 Ozon 官方评分，但影响上架资格）
    # 这些检查是平台自身的质量门槛，不是 Ozon 官方内容评分的一部分
    # =========================================================================

    # Gate 1: 类目与商品类型校验
    category_type_validation = {
        "valid": False,
        "verified": False,
        "error_code": "category_type_pair_missing",
    }
    if description_category_id and type_id:
        category_type_validation = validate_category_type_pair(description_category_id, type_id)
    category_ok = bool(
        category_type_validation.get("valid")
        and category_type_validation.get("verified")
        and category_type_validation.get("pair_safe_for_import") is True
    )
    category_detail = (
        "类目校验通过"
        if category_ok
        else f"类目校验失败: description_category_id={description_category_id}, type_id={type_id}"
    )
    category_check = {
        "code": "category_type_gate",
        "label": "类目校验 Gate",
        "status": "PASS" if category_ok else "FAIL",
        "detail": category_detail,
        "points": 0,
    }
    checks.append(category_check)
    score_breakdown["category_type_gate"] = {
        "earned": 0,
        "max": 0,
        "status": "PASS" if category_ok else "FAIL",
        "detail": category_detail,
    }
    if not category_ok:
        blockers.append(category_detail)
        recommendations.append("[类目校验] 需要正确的类目和商品类型配对")

    # Gate 2: 俄文标题检查
    title_ok = 20 <= len(title) <= 200 and _has_cyrillic(title) and not _has_cjk(title)
    title_check = {
        "code": "title_gate",
        "label": "俄文标题 Gate",
        "status": "PASS" if title_ok else "FAIL",
        "detail": "俄文标题合格" if title_ok else "标题必须是俄文、20-200字符且无中文",
        "points": 0,
    }
    checks.append(title_check)
    score_breakdown["title_gate"] = {
        "earned": 0,
        "max": 0,
        "status": "PASS" if title_ok else "FAIL",
        "detail": title_check["detail"],
    }
    if not title_ok:
        blockers.append("标题不符合俄文要求")
        recommendations.append("[标题] 标题必须是俄文、20-200字符且无中文")

    # Gate 3: 物流/价格/尺寸检查
    dims_ok = all(_positive(payload.get(k)) for k in ("depth", "width", "height", "weight"))
    logistics_ok = dims_ok and payload.get("price")
    logistics_check = {
        "code": "logistics_gate",
        "label": "物流信息 Gate",
        "status": "PASS" if logistics_ok else "FAIL",
        "detail": "价格、重量、尺寸完整" if logistics_ok else "缺少价格、重量或尺寸",
        "points": 0,
    }
    checks.append(logistics_check)
    score_breakdown["logistics_gate"] = {
        "earned": 0,
        "max": 0,
        "status": "PASS" if logistics_ok else "FAIL",
        "detail": logistics_check["detail"],
    }
    if not logistics_ok:
        blockers.append("缺少物流信息")
        recommendations.append("[物流] 需要完整的价格、重量和尺寸信息")

    # Gate 4: SKU 选择检查
    sku_options = _load_json(product.sku_options, [])
    sku_ok = not sku_options or len(sku_options) == 1 or product.sku_selected_index is not None
    sku_check = {
        "code": "sku_gate",
        "label": "SKU 选择 Gate",
        "status": "PASS" if sku_ok else "FAIL",
        "detail": "SKU 已唯一或已选择" if sku_ok else "多 SKU 商品必须先选择要上架的 SKU",
        "points": 0,
    }
    checks.append(sku_check)
    score_breakdown["sku_gate"] = {
        "earned": 0,
        "max": 0,
        "status": "PASS" if sku_ok else "FAIL",
        "detail": sku_check["detail"],
    }
    if not sku_ok:
        blockers.append("SKU 未选择")
        recommendations.append("[SKU] 多 SKU 商品需要先选择要上架的 SKU")

    # Gate 5: 禁词与平台规则检查
    forbidden_hits = []
    if _has_cjk(all_text):
        forbidden_hits.append("中文残留")
    if CONTACT_RE.search(all_text):
        forbidden_hits.append("联系方式")
    if PRICE_PROMO_RE.search(all_text):
        forbidden_hits.append("价格/折扣词")
    if OVERSELL_RE.search(all_text):
        forbidden_hits.append("夸张营销词")
    forbidden_check = {
        "code": "forbidden_text_gate",
        "label": "禁词检查 Gate",
        "status": "PASS" if not forbidden_hits else "FAIL",
        "detail": "、".join(forbidden_hits) if forbidden_hits else "未发现禁词",
        "points": 0,
    }
    checks.append(forbidden_check)
    score_breakdown["forbidden_text_gate"] = {
        "earned": 0,
        "max": 0,
        "status": "PASS" if not forbidden_hits else "FAIL",
        "detail": forbidden_check["detail"],
    }
    if forbidden_hits:
        blockers.append(f"发现禁词: {', '.join(forbidden_hits)}")
        recommendations.append("[禁词] 清理中文、联系方式、价格折扣词或夸张营销词")

    # Gate 6: 库存安全检查（不应在 payload 中包含库存）
    stock_keys = {"stock", "stocks", "warehouse_id", "warehouse"}
    has_stock = any(key in payload for key in stock_keys)
    stock_check = {
        "code": "stock_safety_gate",
        "label": "库存安全 Gate",
        "status": "PASS" if not has_stock else "FAIL",
        "detail": "payload 不包含库存字段" if not has_stock else "payload 不应包含库存字段",
        "points": 0,
    }
    checks.append(stock_check)
    score_breakdown["stock_safety_gate"] = {
        "earned": 0,
        "max": 0,
        "status": "PASS" if not has_stock else "FAIL",
        "detail": stock_check["detail"],
    }

    # Cap score at 100 (Ozon 官方评分满分 100 分)
    score = max(0, min(100, score))

    # Gate summary: all gates must pass for ready_for_high_quality_submit
    # 这些是平台自身的质量门槛，不是 Ozon 官方内容评分的一部分
    gate_summary = {
        "category_type": category_ok,
        "russian_content": title_ok,
        "logistics": logistics_ok,
        "sku": sku_ok,
        "forbidden_text": len(forbidden_hits) == 0,
        "no_stock_mutation": not has_stock,
        "media_quality": media_status != "FAIL",
        "attributes_quality": attr_status != "FAIL",
        "description_quality": desc_status != "FAIL",
        # Image gates
        "image_compliance": img_compliance_status == "PASS",
        "image_package_preview": img_preview_status != "FAIL",
        "detail_image_ocr_queue": ocr_queue_status != "FAIL",
    }

    # Quality level determination
    # Forbidden text/CJK/promo/contact blocks readiness even if score is high
    all_gates_passed = all(gate_summary.values())
    quality_level = "HIGH" if score >= TARGET_SCORE and all_gates_passed else ("MEDIUM" if score >= 70 else "LOW")
    ready = quality_level == "HIGH"

    # P2: Build authorization gate for real publication
    # A2.2: Only OCR risk triggers blocker, not no-text images
    # B4: Build warehouse/stock readiness contract from empty snapshots in dry-run phase
    # B7: Build listing release policy contract from preflight, image gate, and warehouse readiness
    from app.services.warehouse_stock_readiness import build_warehouse_stock_readiness_contract
    from app.services.listing_release_policy import build_listing_release_policy_contract

    image_human_review_required = "IMAGE_OCR_RISK_DETECTED" in img_preview_risk_flags and img_preview_needs_review > 0
    image_quality_gate_failed = image_human_review_required
    warehouse_stock_readiness = build_warehouse_stock_readiness_contract()

    # B7: Build listing release policy contract
    listing_release_policy = build_listing_release_policy_contract(
        preflight_snapshot={
            "score": score,
            "quality_level": quality_level,
            "blockers": blockers,
            "ready_for_high_quality_submit": ready,
        },
        image_gate_snapshot={
            "image_quality_gate_failed": image_quality_gate_failed,
            "blockers": ["IMAGE_QUALITY_GATE_NOT_PASSED"] if image_quality_gate_failed else [],
        },
        warehouse_stock_readiness_contract=warehouse_stock_readiness,
    )

    # B10: Build product real state no-op contract
    # B10.2: Resolve real state from local artifacts first
    from app.services.product_real_state_noop import build_product_real_state_noop_contract
    from app.services.product_real_state_snapshot_resolver import resolve_product_real_state_snapshot

    real_state_snapshot = resolve_product_real_state_snapshot(product_id=product.id)

    # Merge resolver output with product snapshot
    product_snapshot_for_noop = {
        "product_id": product.id,
        "offer_id": real_state_snapshot.get("offer_id") or f"PLATFORM-{product.id}",
        "ozon_product_id": real_state_snapshot.get("ozon_product_id"),
        "sku": real_state_snapshot.get("sku"),
    }
    product_real_state_noop = build_product_real_state_noop_contract(
        product_snapshot=product_snapshot_for_noop,
        listing_release_policy_contract=listing_release_policy,
        authorization_gate_snapshot=None,  # Not built yet at this point
    )
    # Add resolver source info to inputs for debugging
    product_real_state_noop["inputs"]["real_state_resolver"] = {
        "source": real_state_snapshot.get("source"),
        "source_kind": real_state_snapshot.get("source_kind"),
        "card_exists": real_state_snapshot.get("card_exists"),
        "warnings": real_state_snapshot.get("warnings"),
    }

    authorization_gate = build_listing_publish_authorization_gate(
        product_id=product.id,
        preflight_report={
            "score": score,
            "ready_for_dry_run": not blockers,
            "ready_for_high_quality_submit": ready,
            "blockers": blockers,
            "warnings": warnings,
            "gate_summary": gate_summary,
        },
        warehouse_stock_readiness_contract=warehouse_stock_readiness,
        listing_release_policy_contract=listing_release_policy,
        image_quality_gate_failed=image_quality_gate_failed,
    )

    # C1.1: Build one-click listing action plan
    from app.services.one_click_listing_action_plan import build_one_click_listing_action_plan

    # C2.1: Build guarded executor dry-run
    from app.services.one_click_guarded_executor_dry_run import build_one_click_guarded_executor_dry_run

    # Build product identity snapshot from real state resolver
    product_identity_snapshot = {
        "product_id": product.id,
        "offer_id": real_state_snapshot.get("offer_id") or f"PLATFORM-{product.id}",
        "ozon_product_id": real_state_snapshot.get("ozon_product_id"),
        "sku": real_state_snapshot.get("sku"),
    }

    # Build pricing snapshot from payload
    pricing_snapshot = {
        "price": payload.get("price"),
        "currency_code": payload.get("currency_code", "CNY"),
        "price_ready": payload.get("price") is not None and float(payload.get("price") or 0) > 0,
    }

    # Build image readiness snapshot from image package preview
    images = payload.get("images") or []
    image_readiness_snapshot = {
        "images_ready": len(images) >= 3 and bool(payload.get("primary_image")),
        "main_image_ready": bool(payload.get("primary_image")),
        "images_imported": img_preview_main_generated,  # Use existing image gate status
        "image_count": len(images),
    }

    one_click_listing_action_plan = build_one_click_listing_action_plan(
        product_identity_snapshot=product_identity_snapshot,
        preflight_snapshot={
            "score": score,
            "quality_level": quality_level,
            "ready_for_high_quality_submit": ready,
            "blockers": blockers,
        },
        listing_release_policy_snapshot=listing_release_policy,
        product_real_state_snapshot={
            "real_state_status": real_state_snapshot.get("real_state_status") or product_real_state_noop.get("real_state_status"),
            "has_real_ozon_product": real_state_snapshot.get("card_exists") or product_real_state_noop.get("product_identity", {}).get("has_real_ozon_product", False),
            "has_real_sku": product_real_state_noop.get("product_identity", {}).get("has_real_sku", False),
        },
        warehouse_stock_readiness_snapshot=warehouse_stock_readiness,
        pricing_snapshot=pricing_snapshot,
        image_readiness_snapshot=image_readiness_snapshot,
        authorization_snapshot={
            "publish_allowed": authorization_gate.get("publish_allowed", False),
            "authorization_status": authorization_gate.get("authorization_status", "BLOCKED"),
        },
    )

    # C2.1: Build guarded executor dry-run from action plan
    one_click_guarded_executor_dry_run = build_one_click_guarded_executor_dry_run(
        action_plan=one_click_listing_action_plan
    )

    return {
        "score": score,
        "quality_level": quality_level,
        "ready_for_dry_run": not blockers,
        "ready_for_high_quality_submit": ready,
        "blockers": blockers,
        "warnings": warnings,
        "checks": checks,
        "official_basis": [
            "Ozon import payload must be built from category/type attributes, not guessed generic fields.",
            "Content rating is driven by searchable characteristics, rich content, multimedia, and attributes.",
            "description_category_id/type_id must exist as a pair in Ozon description-category tree.",
        ],
        "category_type_validation": category_type_validation,
        "score_breakdown": score_breakdown,
        "recommendations": recommendations,
        "gate_summary": gate_summary,
        "target_score": TARGET_SCORE,
        "score_version": SCORE_VERSION,
        "authorization_gate": authorization_gate,
        "listing_release_policy": listing_release_policy,
        "product_real_state_noop": product_real_state_noop,
        "one_click_listing_action_plan": one_click_listing_action_plan,
        "one_click_guarded_executor_dry_run": one_click_guarded_executor_dry_run,
    }


def build_preflight_package(product: CollectedProduct, base_dir: Path) -> ListingPreflightResult:
    operational_package = assert_pre_listing_ready(product)
    now = datetime.now(UTC)
    run_id = f"LP-{product.id}-{now.strftime('%Y%m%d%H%M%S')}"
    package_dir = base_dir / run_id
    package_dir.mkdir(parents=True, exist_ok=True)

    payload = build_listing_payload(product, use_ai_enrichment=False)
    report = audit_listing_payload(product, payload)
    report["run_id"] = run_id
    report["product_id"] = product.id
    report["generated_at"] = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    report["payload_generated"] = True
    report["ozon_write_performed"] = False
    report["price_write_performed"] = False
    report["stock_write_performed"] = False
    report["warehouse_write_performed"] = False
    vision_evidence = _vision_evidence_for_preflight(product.id)
    manual_selection_report, manual_selection_summary = _manual_image_selection_for_preflight(product.id)
    # P1: Load image package preview and OCR queue for image gate
    image_package_report, image_package_summary = _listing_image_package_preview_for_preflight(product.id)
    ocr_queue_report, ocr_queue_summary = _detail_image_ocr_queue_for_preflight(product.id)

    report.update(vision_evidence)
    report.update(manual_selection_report)
    report.update(image_package_report)
    report.update(ocr_queue_report)

    operational_package.update(vision_evidence)
    operational_package["manual_image_selection"] = manual_selection_summary
    operational_package["listing_image_package_preview"] = image_package_summary
    operational_package["detail_image_ocr_queue"] = ocr_queue_summary

    report["operational_optimization"] = {
        "ready_for_preflight": operational_package["ready_for_preflight"],
        "diff_classification": operational_package["diff_classification"],
        "gates": operational_package["gates"],
        "blockers": operational_package["blockers"],
        "package_version": operational_package["package_version"],
        "attribute_package": operational_package["attribute_package"],
        "listing_fact_package": operational_package["listing_fact_package"],
        "keyword_plan": operational_package["keyword_plan"],
        "title_quality": operational_package["title_quality"],
        "image_plan": operational_package["image_plan"],
        "content_keyword_alignment": operational_package["content_keyword_alignment"],
        "recommendation_evidence": operational_package["recommendation_evidence"],
        "manual_image_selection": operational_package["manual_image_selection"],
        "listing_image_package_preview": operational_package["listing_image_package_preview"],
        "detail_image_ocr_queue": operational_package["detail_image_ocr_queue"],
    }

    (package_dir / "payload.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (package_dir / "preflight_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (package_dir / "operational_package.json").write_text(
        json.dumps(operational_package, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return ListingPreflightResult(run_id=run_id, package_dir=package_dir, payload=payload, report=report)


def _operational_report_subset(operational_package: dict) -> dict:
    return {
        "ready_for_preflight": operational_package.get("ready_for_preflight", False),
        "diff_classification": operational_package.get("diff_classification"),
        "gates": operational_package.get("gates", {}),
        "blockers": operational_package.get("blockers", []),
        "package_version": operational_package.get("package_version"),
        "attribute_package": operational_package.get("attribute_package", {}),
        "listing_fact_package": operational_package.get("listing_fact_package", {}),
        "keyword_plan": operational_package.get("keyword_plan", {}),
        "title_quality": operational_package.get("title_quality", {}),
        "image_plan": operational_package.get("image_plan", {}),
        "content_keyword_alignment": operational_package.get("content_keyword_alignment", {}),
        "recommendation_evidence": operational_package.get("recommendation_evidence", {}),
        "manual_image_selection": operational_package.get("manual_image_selection", {}),
        "listing_image_package_preview": operational_package.get("listing_image_package_preview", {}),
        "detail_image_ocr_queue": operational_package.get("detail_image_ocr_queue", {}),
    }


def build_preflight_attempt_package(product: CollectedProduct, base_dir: Path) -> ListingPreflightResult:
    """Write a local preflight attempt for ready and blocked collected products."""
    try:
        return build_preflight_package(product, base_dir)
    except PreListingOptimizationError:
        operational_package = build_pre_listing_optimization_package(product)

    now = datetime.now(UTC)
    run_id = f"LP-{product.id}-{now.strftime('%Y%m%d%H%M%S')}"
    package_dir = base_dir / run_id
    package_dir.mkdir(parents=True, exist_ok=True)

    vision_evidence = _vision_evidence_for_preflight(product.id)
    manual_selection_report, manual_selection_summary = _manual_image_selection_for_preflight(product.id)
    operational_package.update(vision_evidence)
    operational_package["manual_image_selection"] = manual_selection_summary
    blockers = list(operational_package.get("blockers") or [])
    report = {
        "run_id": run_id,
        "product_id": product.id,
        "generated_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "score": 0,
        "quality_level": "BLOCKED",
        "ready_for_dry_run": False,
        "ready_for_high_quality_submit": False,
        "payload_generated": False,
        "blockers": blockers,
        "warnings": list(operational_package.get("warnings") or []),
        "checks": {},
        "recommendations": [
            {
                "severity": "BLOCK",
                "code": "operational_package_not_ready",
                "message": "先修复运营包阻断项，再生成 Ozon payload。",
                "blockers": blockers,
            }
        ],
        "gate_summary": {
            "operational_package": False,
            "no_stock_mutation": True,
        },
        "target_score": TARGET_SCORE,
        "score_version": SCORE_VERSION,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        **vision_evidence,
        **manual_selection_report,
        "operational_optimization": _operational_report_subset(operational_package),
        # C1.1: Add safe one-click listing action plan for blocked products
        "one_click_listing_action_plan": {
            "version": "one_click_listing_action_plan_v1",
            "read_only": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "product_identity": {
                "product_id": product.id,
                "offer_id": f"PLATFORM-{product.id}",
                "ozon_product_id": None,
                "sku": None,
            },
            "actions": [
                {"action": "CREATE_CARD", "status": "BLOCKED", "reason": "OPERATIONAL_PACKAGE_NOT_READY", "execution_allowed": False, "ozon_api_allowed": False, "real_write_allowed": False},
                {"action": "IMPORT_IMAGES", "status": "BLOCKED", "reason": "OPERATIONAL_PACKAGE_NOT_READY", "execution_allowed": False, "ozon_api_allowed": False, "real_write_allowed": False},
                {"action": "UPDATE_PRICE", "status": "BLOCKED", "reason": "OPERATIONAL_PACKAGE_NOT_READY", "execution_allowed": False, "ozon_api_allowed": False, "real_write_allowed": False},
                {"action": "UPDATE_STOCK", "status": "BLOCKED", "reason": "OPERATIONAL_PACKAGE_NOT_READY", "execution_allowed": False, "ozon_api_allowed": False, "real_write_allowed": False},
                {"action": "MAKE_SELLABLE", "status": "BLOCKED", "reason": "OPERATIONAL_PACKAGE_NOT_READY", "execution_allowed": False, "ozon_api_allowed": False, "real_write_allowed": False},
            ],
            "summary": {"ready_count": 0, "noop_count": 0, "blocked_count": 5, "total": 5},
            "final_decision": "BLOCKED",
        },
    }

    (package_dir / "preflight_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (package_dir / "operational_package.json").write_text(
        json.dumps(operational_package, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (package_dir / "payload_skipped.json").write_text(
        json.dumps(
            {
                "payload_generated": False,
                "reason": "operational_package_not_ready",
                "blockers": blockers,
                "ozon_write_performed": False,
                "price_write_performed": False,
                "stock_write_performed": False,
                "warehouse_write_performed": False,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return ListingPreflightResult(run_id=run_id, package_dir=package_dir, payload={}, report=report)
