from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _load_json(value: Any, default: Any) -> Any:
    if value in (None, ""):
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        return default


def _clean_url(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _image_item(url: str, *, source: str, order: int, purpose: str) -> dict[str, Any]:
    return {
        "url": url,
        "source": source,
        "order": order,
        "purpose": purpose,
    }


def _append_unique(items: list[dict[str, Any]], url: str, *, source: str, purpose: str) -> None:
    cleaned = _clean_url(url)
    if not cleaned:
        return
    if any(item["url"] == cleaned for item in items):
        return
    items.append(_image_item(cleaned, source=source, order=len(items), purpose=purpose))


def _role_from_item(item: dict[str, Any]) -> str:
    return str(item.get("source_role") or item.get("role") or "").lower()


def _source_from_item(item: dict[str, Any]) -> str:
    return str(
        item.get("source")
        or item.get("source_field")
        or item.get("selection_reason")
        or item.get("image_role_reason")
        or "all_images"
    )


def _add_role_aware_images(
    *,
    all_images: Any,
    main_images: list[dict[str, Any]],
    sku_images: list[dict[str, Any]],
    detail_images: list[dict[str, Any]],
) -> None:
    data = _load_json(all_images, [])
    if not isinstance(data, list):
        return

    for item in data:
        if isinstance(item, str):
            _append_unique(main_images, item, source="all_images.legacy", purpose="listing_gallery")
            continue
        if not isinstance(item, dict):
            continue

        url = _clean_url(item.get("url") or item.get("src"))
        if not url:
            continue

        role = _role_from_item(item)
        source = _source_from_item(item)
        if role in {"detail_image", "detail"} or "detail" in source.lower():
            _append_unique(detail_images, url, source=source, purpose="detail_fact_evidence")
        elif role in {"sku_image", "sku"}:
            _append_unique(sku_images, url, source=source, purpose="sku_judgement")
        elif role in {"main_image", "main", "gallery_image", "selling_point_image"}:
            _append_unique(main_images, url, source=source, purpose="listing_gallery")


def _build_detail_evidence_candidates(api_data: Any) -> list[dict[str, Any]]:
    data = _load_json(api_data, {})
    if not isinstance(data, dict):
        return []

    packet = data.get("detailEvidencePacket") or data.get("detail_evidence_packet") or {}
    if not isinstance(packet, dict):
        return []

    candidates: list[dict[str, Any]] = []
    for field in (
        "detail_image_urls",
        "rendered_image_urls",
        "scroll_seen_image_urls",
        "shadow_image_urls",
    ):
        values = packet.get(field) or []
        if not isinstance(values, list):
            continue
        for value in values:
            url = value.get("url") if isinstance(value, dict) else value
            _append_unique(
                candidates,
                url,
                source=f"api_data.detailEvidencePacket.{field}",
                purpose="detail_evidence_candidate",
            )
    return candidates


def build_collection_package_v2(
    *,
    source_url: str,
    title: str,
    price: float,
    sku_candidates: list[dict[str, Any]],
    main_image: str = "",
    images: list[str] | None = None,
    sku_images: list[str] | None = None,
    all_images: Any = "[]",
    api_data: Any = "",
    collected_at: str | None = None,
) -> dict[str, Any]:
    main_group: list[dict[str, Any]] = []
    sku_group: list[dict[str, Any]] = []
    detail_group: list[dict[str, Any]] = []

    _append_unique(main_group, main_image, source="main_image", purpose="listing_gallery")
    for url in images or []:
        _append_unique(main_group, url, source="images", purpose="listing_gallery")
    for url in sku_images or []:
        _append_unique(sku_group, url, source="sku_images", purpose="sku_judgement")

    _add_role_aware_images(
        all_images=all_images,
        main_images=main_group,
        sku_images=sku_group,
        detail_images=detail_group,
    )
    detail_evidence_candidates = _build_detail_evidence_candidates(api_data)

    package = {
        "source_url": source_url,
        "title": title,
        "price": price,
        "sku_candidates": sku_candidates,
        "main_images": main_group,
        "sku_images": sku_group,
        "detail_images": detail_group,
        "detail_evidence_candidates": detail_evidence_candidates,
        "collected_at": collected_at or _utc_iso(),
    }
    if not detail_group:
        package["quality_gate_hints"] = ["detail_images_missing"]
    return package


def attach_collection_package_v2(api_data: Any, package: dict[str, Any]) -> str:
    payload = _load_json(api_data, {})
    if not isinstance(payload, dict):
        payload = {"rawApiData": payload}
    payload["collection_package_v2"] = package
    return json.dumps(payload, ensure_ascii=False)
