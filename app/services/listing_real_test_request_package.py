# -*- coding: utf-8 -*-
"""Read-only contracts for listing real-test preparation.

This module builds local preparation packages only. It does not read files,
write the database, call providers, import images, or call Ozon APIs.
"""
from __future__ import annotations

from typing import Any


PENDING_AUTHORIZATION = "PENDING_AUTHORIZATION"
BLOCKED_WAITING_FOR_AUTHORIZATION = "BLOCKED_WAITING_FOR_AUTHORIZATION"


def build_listing_payload_preview_v1(snapshot: dict[str, Any] | None) -> dict[str, Any]:
    """Build a frozen read-only payload preview for later human review."""
    product = snapshot or {}
    references = _image_references(product)

    return {
        "version": "listing_payload_preview_v1",
        "read_only": True,
        "execution_allowed": False,
        "offer_id": _first_text(product, ("offer_id", "offerId", "sku", "product_id", "id")),
        "title": _first_text(product, ("title", "name", "display_title")),
        "description": _first_text(product, ("description", "rich_description", "description_text")),
        "category": {
            "category_id": _first_text(
                product,
                ("category_id", "ozon_category_id", "description_category_id", "category"),
            ),
            "type_id": _first_text(product, ("type_id", "type", "ozon_type_id", "description_type_id")),
        },
        "attributes": product.get("attributes") or product.get("attribute_values") or {},
        "price": product.get("price") or product.get("target_price") or product.get("ozon_price"),
        "weight": product.get("weight_g") or product.get("weight") or product.get("package_weight_g"),
        "dimensions": _dimensions(product),
        "image_references": references,
        "inventory_policy": _inventory_policy(),
        "safety_flags": _safety_flags(),
    }


def build_single_item_real_test_request_package_v1(
    snapshot: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build a blocked-by-default request package for a single real-test review."""
    payload_preview = build_listing_payload_preview_v1(snapshot)
    image_readiness = build_image_real_test_readiness_v1(payload_preview)

    return {
        "version": "single_item_real_test_request_package_v1",
        "real_test_allowed": False,
        "operator_authorization_required": True,
        "scope": "single_item_only",
        "batch_allowed": False,
        "stock_write_allowed": False,
        "price_update_allowed": False,
        "image_import_allowed": PENDING_AUTHORIZATION,
        "listing_create_allowed": PENDING_AUTHORIZATION,
        "ozon_api_call_allowed": False,
        "execution_allowed": False,
        "manual_confirmation_required": [
            "only_one_item",
            "stock_must_be_zero",
            "batch_forbidden",
            "stock_write_forbidden",
            "price_update_api_forbidden",
            "allowed_apis_must_be_listed",
            "payload_must_be_shown_before_execution",
            "response_must_be_recorded",
            "stop_immediately_on_failure",
        ],
        "allowed_api_candidates": {
            "/v3/product/import": PENDING_AUTHORIZATION,
            "v1/product/pictures/import": PENDING_AUTHORIZATION,
        },
        "payload_preview": payload_preview,
        "image_real_test_readiness": image_readiness,
    }


def build_image_real_test_readiness_v1(snapshot_or_payload: dict[str, Any] | None) -> dict[str, Any]:
    """Check image readiness from the supplied snapshot only."""
    source = snapshot_or_payload or {}
    references = _image_references(source)
    candidates = references["candidates"]
    primary_image = references["primary_image"]
    has_image_references = bool(primary_image or candidates)
    has_image_urls = any(_contains_url(value) for value in [primary_image, *candidates])
    has_primary_image = bool(primary_image)

    return {
        "version": "image_real_test_readiness_v1",
        "real_image_import_allowed": False,
        "separate_authorization_required": True,
        "has_primary_image": has_primary_image,
        "has_image_urls": has_image_urls,
        "has_image_references": has_image_references,
        "ozon_payload_image_ready": has_primary_image and has_image_references,
        "image_import_status": BLOCKED_WAITING_FOR_AUTHORIZATION,
        "provider_calls_allowed": False,
        "ocr_allowed": False,
        "vision_allowed": False,
        "image_generation_allowed": False,
        "ozon_picture_import_api_allowed": False,
    }


def _inventory_policy() -> dict[str, Any]:
    return {
        "stock_write_allowed": False,
        "warehouse_write_allowed": False,
        "stock_value": 0,
        "stock_api_allowed": False,
    }


def _safety_flags() -> dict[str, bool]:
    return {
        "ozon_api_call_allowed": False,
        "would_publish": False,
        "would_update_price": False,
        "would_update_stock": False,
        "would_import_images": False,
        "provider_calls_allowed": False,
        "ocr_allowed": False,
        "vision_allowed": False,
        "image_generation_allowed": False,
        "db_write_allowed": False,
    }


def _image_references(source: dict[str, Any]) -> dict[str, Any]:
    payload_images = _dict_value(source, "image_references") or _dict_value(source, "images")
    readiness = _dict_value(source, "image_readiness")

    candidates = _first_list(
        payload_images,
        readiness,
        source,
        ("candidates", "images", "selected_images", "image_candidates"),
    )
    primary_image = _first_value(
        payload_images,
        readiness,
        source,
        ("primary_image", "main_image", "cover_image"),
    )

    if not primary_image:
        primary_image = _candidate_primary_image(candidates)

    return {
        "primary_image": primary_image,
        "candidates": candidates,
    }


def _dimensions(product: dict[str, Any]) -> Any:
    dimensions = product.get("dimensions") or product.get("package_dimensions")
    if dimensions:
        return dimensions

    length = product.get("length_mm") or product.get("length")
    width = product.get("width_mm") or product.get("width")
    height = product.get("height_mm") or product.get("height")
    if length or width or height:
        return {"length": length, "width": width, "height": height}
    return {}


def _first_text(product: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = product.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if value is not None and not isinstance(value, (dict, list, tuple, set)):
            return str(value).strip()
    return ""


def _dict_value(source: dict[str, Any], key: str) -> dict[str, Any]:
    value = source.get(key)
    return value if isinstance(value, dict) else {}


def _first_list(
    first: dict[str, Any],
    second: dict[str, Any],
    third: dict[str, Any],
    keys: tuple[str, ...],
) -> list[Any]:
    for source in (first, second, third):
        for key in keys:
            value = source.get(key)
            if isinstance(value, list) and value:
                return value
    return []


def _first_value(
    first: dict[str, Any],
    second: dict[str, Any],
    third: dict[str, Any],
    keys: tuple[str, ...],
) -> Any:
    for source in (first, second, third):
        for key in keys:
            value = source.get(key)
            if value:
                return value
    return None


def _candidate_primary_image(candidates: list[Any]) -> Any:
    for candidate in candidates:
        if isinstance(candidate, dict) and (
            candidate.get("is_primary") or candidate.get("primary") or candidate.get("role") == "main"
        ):
            return candidate
    return None


def _contains_url(value: Any) -> bool:
    if isinstance(value, str):
        return value.startswith(("http://", "https://"))
    if isinstance(value, dict):
        return any(_contains_url(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_url(item) for item in value)
    return False
