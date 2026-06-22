from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import httpx

from app.models.collected_product import CollectedProduct
from app.utils import safe_json_loads
from tools.run_semiauto_detail_image_vision_analysis import (
    API_KEY_ENV,
    BASE_URL_ENV,
    DEFAULT_BASE_URL,
    DEFAULT_HTTP_TIMEOUT_SECONDS,
    DEFAULT_MODEL,
    HttpPost,
    MINIMAX_IMAGE_CAPABLE_MODELS,
    MODEL_ENV,
    PROVIDER_ENV,
    SAFETY_FLAGS,
    MINIMAX_GLOBAL_API_KEY_ENV,
    _call_minimax_vision_with_key_fallback,
    _completed_image_result_count,
    _http_post_json,
    _minimax_api_key_candidates,
)


ALLOWED_IMAGE_HOST_PARTS = ("alicdn.com", "1688.com")
DETAIL_PACKET_KEYS = (
    "detail_image_urls",
    "rendered_image_urls",
    "scroll_seen_image_urls",
    "shadow_image_urls",
)


@dataclass(frozen=True)
class ImageCandidate:
    url: str
    role: str
    source_field: str
    source_role: str = ""
    width: int | None = None
    height: int | None = None

    def to_manifest_item(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "role": self.role,
            "source_field": self.source_field,
            "source_role": self.source_role,
            "width": self.width,
            "height": self.height,
            "download_status": "skipped",
            "local_path": "",
            "content_type": "",
            "error": "",
        }


def collect_image_candidates(product: CollectedProduct) -> list[ImageCandidate]:
    index_by_url: dict[str, int] = {}
    candidates: list[ImageCandidate] = []

    def add(url: Any, source_field: str, role: str, source_role: str = "", meta: dict[str, Any] | None = None) -> None:
        normalized = _normalize_url(url)
        if not normalized:
            return
        meta = meta or {}
        candidate = ImageCandidate(
            url=normalized,
            role=_classify_role(role, source_role, source_field, normalized),
            source_field=source_field,
            source_role=source_role or role,
            width=_positive_int(meta.get("natural_width") or meta.get("width")),
            height=_positive_int(meta.get("natural_height") or meta.get("height")),
        )
        existing_index = index_by_url.get(normalized)
        if existing_index is None:
            index_by_url[normalized] = len(candidates)
            candidates.append(candidate)
            return

        existing = candidates[existing_index]
        candidate_role_priority = _role_priority(candidate.role)
        existing_role_priority = _role_priority(existing.role)
        should_replace_source = candidate_role_priority > existing_role_priority or (
            candidate_role_priority == existing_role_priority
            and _source_priority(candidate.source_field) > _source_priority(existing.source_field)
        )
        if should_replace_source:
            candidates[existing_index] = ImageCandidate(
                url=existing.url,
                role=candidate.role,
                source_field=candidate.source_field,
                source_role=candidate.source_role,
                width=candidate.width or existing.width,
                height=candidate.height or existing.height,
            )
        elif (candidate.width and not existing.width) or (candidate.height and not existing.height):
            candidates[existing_index] = ImageCandidate(
                url=existing.url,
                role=existing.role,
                source_field=existing.source_field,
                source_role=existing.source_role,
                width=existing.width or candidate.width,
                height=existing.height or candidate.height,
            )

    add(product.main_image, "main_image", "main")

    for url in _json_list(product.images):
        add(url, "images", "gallery")

    for url in _json_list(product.sku_images):
        add(url, "sku_images", "sku")

    for item in _json_list(product.all_images):
        if isinstance(item, dict):
            source_role = _all_image_source_hint(item)
            add(item.get("url") or item.get("src"), "all_images", source_role, source_role, item)
        else:
            add(item, "all_images", "unknown")

    api_data = safe_json_loads(product.api_data, {})
    detail_packet = api_data.get("detailEvidencePacket") if isinstance(api_data, dict) else None
    if isinstance(detail_packet, dict):
        for key in DETAIL_PACKET_KEYS:
            for item in _json_list(detail_packet.get(key)):
                if isinstance(item, dict):
                    add(item.get("url") or item.get("src"), f"api_data.detailEvidencePacket.{key}", "detail", key, item)
                else:
                    add(item, f"api_data.detailEvidencePacket.{key}", "detail", key)

    return candidates


def select_ai_image_candidates(candidates: list[ImageCandidate], max_images: int = 8) -> list[ImageCandidate]:
    limit = max(0, int(max_images or 0))
    detail_candidates = [item for item in candidates if item.role == "detail" and not _is_known_tiny_image(item)]
    detail_candidates.sort(key=_detail_score, reverse=True)
    return detail_candidates[:limit]


def detail_items_for_manual_selection(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """Return downloaded detail candidates for the manual picker without the AI limit."""
    items = manifest.get("items") or []
    if not isinstance(items, list):
        return []

    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict) or item.get("role") != "detail":
            continue
        url = _normalize_url(item.get("url"))
        if not url or url in seen:
            continue
        local_path = str(item.get("local_path") or "")
        if item.get("download_status") not in {"downloaded", "skipped", None, ""} and not local_path:
            continue
        seen.add(url)
        candidates.append(
            {
                "url": url,
                "role": "detail",
                "source_field": str(item.get("source_field") or item.get("source") or ""),
                "source_role": str(item.get("source_role") or ""),
                "local_path": local_path,
                "download_status": str(item.get("download_status") or ""),
            }
        )
    return candidates


def merge_manual_asset_manifest(
    manifest: dict[str, Any],
    manual_asset_manifest: dict[str, Any],
) -> dict[str, Any]:
    """Expose manually downloaded assets to image-evidence consumers."""
    asset_items = manual_asset_manifest.get("items") if isinstance(manual_asset_manifest, dict) else []
    if not isinstance(asset_items, list) or not asset_items:
        return manifest

    updated = dict(manifest)
    items = [item for item in manifest.get("items") or [] if isinstance(item, dict)]
    by_url = {_normalize_url(item.get("url")): dict(item) for item in items if _normalize_url(item.get("url"))}

    for asset in asset_items:
        if not isinstance(asset, dict):
            continue
        url = _normalize_url(asset.get("url"))
        if not url:
            continue
        role = _manual_asset_role(str(asset.get("role") or "unknown"))
        merged = dict(by_url.get(url) or {})
        merged.update(
            {
                "url": url,
                "role": role,
                "source_field": str(asset.get("source") or asset.get("source_field") or "manual_asset_manifest"),
                "source_role": str(asset.get("source_role") or role),
                "download_status": str(asset.get("download_status") or merged.get("download_status") or ""),
                "local_path": str(asset.get("local_path") or merged.get("local_path") or ""),
                "content_type": str(asset.get("content_type") or merged.get("content_type") or ""),
                "error": str(asset.get("error") or merged.get("error") or ""),
                "manual_asset": True,
                "use_for_ai": bool(asset.get("use_for_ai")),
            }
        )
        by_url[url] = merged

    updated["items"] = list(by_url.values())
    counts = {"total": len(updated["items"]), "main": 0, "gallery": 0, "sku": 0, "detail": 0, "unknown": 0}
    for item in updated["items"]:
        role = str(item.get("role") or "unknown")
        counts[role] = counts.get(role, 0) + 1
    updated["counts"] = counts
    updated["manual_detail_candidates"] = detail_items_for_manual_selection(updated)

    manual_ai_images = [
        {
            "url": str(item.get("url") or ""),
            "role": str(item.get("role") or "detail"),
            "source_field": str(item.get("source_field") or item.get("source") or "manual_asset_manifest"),
            "local_path": str(item.get("local_path") or ""),
        }
        for item in updated["items"]
        if item.get("role") == "detail" and item.get("use_for_ai")
    ]
    if manual_ai_images:
        updated["selected_ai_images"] = manual_ai_images
        updated["manual_selection_applied"] = True
        updated["manual_selection_count"] = len(manual_ai_images)
        updated["blocker"] = ""

    return updated


def apply_manual_selection_to_manifest(
    manifest: dict[str, Any],
    selected_urls: list[str],
) -> dict[str, Any]:
    """Use saved manual detail-image picks as the AI input for this manifest."""
    normalized_urls = []
    seen: set[str] = set()
    for url in selected_urls or []:
        normalized = _normalize_url(url)
        if normalized and normalized not in seen:
            normalized_urls.append(normalized)
            seen.add(normalized)
    if not normalized_urls:
        return manifest

    by_url: dict[str, dict[str, Any]] = {}
    for item in manifest.get("items") or []:
        if not isinstance(item, dict):
            continue
        normalized = _normalize_url(item.get("url"))
        if normalized:
            by_url[normalized] = item

    selected_ai_images: list[dict[str, Any]] = []
    for url in normalized_urls:
        item = by_url.get(url, {})
        role = str(item.get("role") or "detail")
        selected_ai_images.append(
            {
                "url": url,
                "role": role,
                "source_field": str(item.get("source_field") or item.get("source") or "manual_selection"),
                "local_path": str(item.get("local_path") or ""),
            }
        )

    updated = dict(manifest)
    updated["selected_ai_images"] = selected_ai_images
    updated["manual_selection_applied"] = True
    updated["manual_selection_count"] = len(selected_ai_images)
    updated["blocker"] = "" if selected_ai_images else (manifest.get("blocker") or "detail_images_missing")
    return updated


def build_image_evidence_manifest(
    product: CollectedProduct,
    base_dir: Path | str,
    *,
    download: bool = True,
    max_ai_images: int = 8,
    fetcher: Callable[[str], tuple[bytes, str]] | None = None,
) -> dict[str, Any]:
    root = Path(base_dir) / str(product.id)
    root.mkdir(parents=True, exist_ok=True)

    candidates = collect_image_candidates(product)
    selected = select_ai_image_candidates(candidates, max_images=max_ai_images)
    selected_urls = {item.url for item in selected}
    counts = {"total": len(candidates), "main": 0, "gallery": 0, "sku": 0, "detail": 0, "unknown": 0}

    items: list[dict[str, Any]] = []
    for candidate in candidates:
        counts[candidate.role] = counts.get(candidate.role, 0) + 1
        item = candidate.to_manifest_item()
        item["selected_for_ai"] = candidate.url in selected_urls
        if download:
            _download_into_item(candidate, item, root, fetcher)
        items.append(item)

    manifest = {
        "product_id": product.id,
        "product_name": product.name,
        "manifest_path": str(root / "manifest.json"),
        "counts": counts,
        "items": items,
        "manual_detail_candidates": detail_items_for_manual_selection({"items": items}),
        "selected_ai_images": [
            {
                "url": item.url,
                "role": item.role,
                "source_field": item.source_field,
                "local_path": next((entry["local_path"] for entry in items if entry["url"] == item.url), ""),
            }
            for item in selected
        ],
        "blocker": "" if selected else "detail_images_missing",
    }

    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def build_manual_image_asset_manifest(
    *,
    product: CollectedProduct,
    base_dir: Path | str,
    selected_assets: list[dict[str, Any]],
    fetcher: Callable[[str], tuple[bytes, str]] | None = None,
) -> dict[str, Any]:
    root = Path(base_dir) / str(product.id) / "manual"
    root.mkdir(parents=True, exist_ok=True)
    counts = {"main": 0, "gallery": 0, "sku": 0, "detail": 0, "unknown": 0}
    items: list[dict[str, Any]] = []
    seen: set[str] = set()

    for index, asset in enumerate(selected_assets or []):
        url = _normalize_url(asset.get("url") if isinstance(asset, dict) else "")
        if not url or url in seen:
            continue
        seen.add(url)
        role = _manual_asset_role(str(asset.get("role") or "unknown"))
        counts[role] = counts.get(role, 0) + 1
        candidate = ImageCandidate(
            url=url,
            role=role,
            source_field=str(asset.get("source") or asset.get("source_field") or "manual_selection"),
            source_role=role,
            width=_positive_int(asset.get("width")),
            height=_positive_int(asset.get("height")),
        )
        item = {
            "url": url,
            "role": role,
            "source": str(asset.get("source") or asset.get("source_field") or "manual_selection"),
            "order": _positive_int(asset.get("order")) or index + 1,
            "selected": True,
            "use_for_ai": bool(asset.get("use_for_ai")),
            "use_for_translation": bool(asset.get("use_for_translation", True)),
            "width": candidate.width,
            "height": candidate.height,
            "download_status": "skipped",
            "local_path": "",
            "content_type": "",
            "error": "",
        }
        _download_into_item(candidate, item, root, fetcher)
        items.append(item)

    downloaded = sum(1 for item in items if item.get("download_status") == "downloaded")
    failed = sum(1 for item in items if item.get("download_status") in {"failed", "blocked"})
    failure_details = [
        {
            "url": item.get("url", ""),
            "role": item.get("role", ""),
            "source": item.get("source", ""),
            "error": item.get("error", ""),
        }
        for item in items
        if item.get("download_status") in {"failed", "blocked"}
    ]
    manifest = {
        "product_id": product.id,
        "product_name": product.name,
        "manifest_path": str(root / "asset_manifest.json"),
        "counts": counts,
        "downloaded": downloaded,
        "failed": failed,
        "failure_details": failure_details,
        "items": items,
        "selected_ai_images": [
            {
                "url": item["url"],
                "role": item["role"],
                "source": item["source"],
                "local_path": item["local_path"],
            }
            for item in items
            if item.get("role") == "detail" and item.get("use_for_ai")
        ],
        "rule": "manual_selected_assets_only",
    }
    (root / "asset_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def run_image_evidence_vision_analysis(
    *,
    product: CollectedProduct,
    manifest: dict[str, Any],
    http_post: HttpPost = _http_post_json,
    timeout_seconds: int = DEFAULT_HTTP_TIMEOUT_SECONDS,
    run_validation: bool = False,
) -> dict[str, Any]:
    """Run manual-gated vision analysis for manifest-selected detail images only."""
    selected_images = [
        str(item.get("url") or "").strip()
        for item in manifest.get("selected_ai_images") or []
        if isinstance(item, dict) and str(item.get("url") or "").strip()
    ]
    api_key_candidates = _minimax_api_key_candidates()
    provider = os.environ.get(PROVIDER_ENV, "").strip().lower()
    if not provider and api_key_candidates:
        provider = "minimax"
    base_url = os.environ.get(BASE_URL_ENV, "").strip() or DEFAULT_BASE_URL
    model = os.environ.get(MODEL_ENV, "").strip() or DEFAULT_MODEL
    safety_flags = dict(SAFETY_FLAGS)
    status = "vision_analysis_completed"
    blocker = None
    findings: list[dict[str, Any]] = []
    image_results: list[dict[str, Any]] = []
    analysis_performed = False
    api_key_env_used = api_key_candidates[0][0] if api_key_candidates else None
    auth_failed_api_key_envs: list[str] = []

    if manifest.get("blocker") == "detail_images_missing" or not selected_images:
        status = "no_detail_image_items_to_analyze"
        blocker = "no manifest-selected detail images were available"
    elif not provider or not api_key_candidates:
        status = "vision_not_configured"
        blocker = f"{PROVIDER_ENV}=minimax and {API_KEY_ENV} or {MINIMAX_GLOBAL_API_KEY_ENV} are required"
    elif provider != "minimax":
        status = "vision_provider_unsupported"
        blocker = "only SEMIAUTO_DETAIL_IMAGE_VISION_PROVIDER=minimax is implemented"
    elif model not in MINIMAX_IMAGE_CAPABLE_MODELS:
        status = "vision_model_unsupported_for_images"
        blocker = "MiniMax detail-image analysis requires MiniMax-M3; M2.x models do not support image input"
    else:
        items = [
            {
                "product_id": int(product.id),
                "name": product.name or "",
                "missing_facts": [],
                "image_urls": selected_images,
            }
        ]
        findings, image_results, api_key_env_used, auth_failed_api_key_envs = _call_minimax_vision_with_key_fallback(
            base_url=base_url,
            model=model,
            api_key_candidates=api_key_candidates,
            items=items,
            http_post=http_post,
            timeout_seconds=timeout_seconds,
        )
        safety_flags["ai_api_called"] = True
        completed_count = _completed_image_result_count(image_results)
        analysis_performed = completed_count > 0
        if completed_count == 0:
            if any(item.get("status") == "vision_provider_error" for item in image_results):
                status = "vision_provider_error"
                blocker = "all selected detail images failed at the vision provider request layer"
            else:
                status = "vision_response_invalid"
                blocker = "all selected detail images returned invalid vision JSON"
        elif any(item.get("status") != "completed" for item in image_results):
            status = "vision_analysis_completed_with_image_errors"
            blocker = "one or more detail images failed and were skipped"

    return {
        "status": status,
        "provider": provider or None,
        "model": model,
        "api_key_env": API_KEY_ENV,
        "api_key_env_used": api_key_env_used,
        "api_key_fallback_attempted": bool(auth_failed_api_key_envs),
        "auth_failed_api_key_envs": auth_failed_api_key_envs,
        "api_key_configured": bool(api_key_candidates),
        "selected_image_count": len(selected_images),
        "image_results": image_results,
        "findings": findings,
        "finding_count": len(findings),
        "analysis_performed": analysis_performed,
        "validator_status": None if not run_validation else "not_run_from_collection_image_evidence",
        "blocker": blocker,
        "safety_flags": safety_flags,
        "rule": "manual_gated_detail_images_only_no_product_field_writes",
    }


def _json_list(value: Any) -> list[Any]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    parsed = safe_json_loads(value, [])
    return parsed if isinstance(parsed, list) else []


def _normalize_url(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    url = value.strip()
    if not url:
        return ""
    if url.startswith("//"):
        url = "https:" + url
    return url.split("#", 1)[0]


def _classify_role(role: str, source_role: str, source_field: str, url: str) -> str:
    text = " ".join([role or "", source_role or "", source_field or "", url or ""]).lower()
    if "detail" in text:
        return "detail"
    if "sku" in text:
        return "sku"
    if "main" in text:
        return "main"
    if "gallery" in text or source_field == "images":
        return "gallery"
    return "unknown"


def _all_image_source_hint(item: dict[str, Any]) -> str:
    parts = [
        item.get("source_role"),
        item.get("role"),
        item.get("source"),
        item.get("image_role_reason"),
        item.get("selection_reason"),
        item.get("dom_context"),
    ]
    return " ".join(str(part) for part in parts if part)


def _role_priority(role: str) -> int:
    priorities = {
        "unknown": 0,
        "gallery": 1,
        "main": 2,
        "sku": 3,
        "detail": 4,
    }
    return priorities.get(role, 0)


def _manual_asset_role(role: str) -> str:
    normalized = (role or "").lower().replace("_image", "")
    if normalized in {"main", "gallery", "sku", "detail"}:
        return normalized
    return "unknown"


def _source_priority(source_field: str) -> int:
    if "detailEvidencePacket.detail_image_urls" in source_field:
        return 4
    if "detailEvidencePacket" in source_field:
        return 3
    if source_field == "all_images":
        return 2
    return 1


def _positive_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _detail_score(candidate: ImageCandidate) -> tuple[int, int, int, int, int, int]:
    height = candidate.height or 0
    width = candidate.width or 0
    trusted_detail_source_bonus = 1 if _is_trusted_detail_source(candidate.source_role) else 0
    product_image_bonus = 1 if _looks_like_product_detail_image(candidate.url) else 0
    tiny_penalty = -1 if _is_known_tiny_image(candidate) else 0
    tall_bonus = 1 if height > width and height >= 900 else 0
    packet_bonus = 1 if "detailEvidencePacket" in candidate.source_field else 0
    return (trusted_detail_source_bonus, packet_bonus, product_image_bonus, tiny_penalty, tall_bonus, height)


def _is_trusted_detail_source(source_role: str) -> bool:
    text = (source_role or "").lower()
    return (
        "shadowroot" in text
        or "1688_description_detail_url" in text
        or "description.fields.detailurl" in text
    )


def _looks_like_product_detail_image(url: str) -> bool:
    lowered = url.lower()
    return "cbu01.alicdn.com/img/ibank/" in lowered and "-0-cib" in lowered


def _is_known_tiny_image(candidate: ImageCandidate) -> bool:
    if candidate.width is None or candidate.height is None:
        return False
    return candidate.width <= 220 and candidate.height <= 220


def _download_into_item(
    candidate: ImageCandidate,
    item: dict[str, Any],
    root: Path,
    fetcher: Callable[[str], tuple[bytes, str]] | None,
) -> None:
    if not _is_allowed_image_url(candidate.url):
        item["download_status"] = "blocked"
        item["error"] = "image_host_not_allowed"
        return

    try:
        content, content_type = fetcher(candidate.url) if fetcher else _fetch_image(candidate.url)
        suffix = _suffix_for_content_type(content_type, candidate.url)
        role_dir = root / candidate.role
        role_dir.mkdir(parents=True, exist_ok=True)
        path = role_dir / f"{hashlib.sha1(candidate.url.encode('utf-8')).hexdigest()[:16]}{suffix}"
        path.write_bytes(content)
        item["download_status"] = "downloaded"
        item["local_path"] = str(path)
        item["content_type"] = content_type
    except Exception as exc:
        item["download_status"] = "failed"
        item["error"] = str(exc)


def _is_allowed_image_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    host = parsed.netloc.lower()
    return any(part in host for part in ALLOWED_IMAGE_HOST_PARTS)


def _fetch_image(url: str) -> tuple[bytes, str]:
    headers = {
        "Referer": "https://detail.1688.com/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    }
    with httpx.Client(timeout=20, follow_redirects=True, headers=headers) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.content, response.headers.get("content-type", "image/jpeg")


def _suffix_for_content_type(content_type: str, url: str) -> str:
    lowered = (content_type or "").lower()
    if "png" in lowered:
        return ".png"
    if "webp" in lowered:
        return ".webp"
    if "gif" in lowered:
        return ".gif"
    parsed_suffix = Path(urlparse(url).path).suffix.lower()
    if parsed_suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        return parsed_suffix
    return ".jpg"
