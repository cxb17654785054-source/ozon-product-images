# -*- coding: utf-8 -*-
"""Read-only reusable product-family mapping for Ozon category/type pairs."""
from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.services.ozon_category_metadata import DEFAULT_CACHE_DIR, OzonCategoryMetadataCache

logger = logging.getLogger("ozon.category_family_mapping")

DEFAULT_MAPPING_FILE_NAME = "category_family_mappings.json"
DEFAULT_AUTO_MAP_CONFIDENCE = 0.9
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
}

_TOKEN_RE = re.compile(r"[0-9A-Za-zА-Яа-яЁё]+", re.UNICODE)
_STOPWORDS = {
    "and",
    "by",
    "for",
    "of",
    "the",
    "with",
    "без",
    "в",
    "для",
    "из",
    "и",
    "или",
    "к",
    "на",
    "от",
    "по",
    "под",
    "при",
    "с",
    "см",
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _slug(value: Any) -> str:
    tokens = _TOKEN_RE.findall(str(value or "").casefold())
    return "_".join(
        token
        for token in tokens
        if token not in _STOPWORDS and len(token) > 1 and not token.isdigit()
    )


def _tokenize(value: Any) -> set[str]:
    text = str(value or "").casefold()
    return {
        token
        for token in _TOKEN_RE.findall(text)
        if token not in _STOPWORDS and len(token) > 1 and not token.isdigit()
    }


def _product_text(product_payload: dict) -> str:
    parts: list[str] = []
    for key in ("source_family", "source_category", "name", "title", "description"):
        value = product_payload.get(key)
        if value not in (None, ""):
            parts.append(str(value))
    for key in ("attributes", "facts", "listing_fact_package"):
        value = product_payload.get(key)
        if isinstance(value, dict):
            parts.extend(str(item) for item in value.values() if item not in (None, ""))
    return " ".join(parts)


def _load_mapping_document(mapping_path: Path) -> dict:
    if not mapping_path.exists():
        return {"version": 1, "mappings": []}
    try:
        data = json.loads(mapping_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to read Ozon family mapping file %s: %s", mapping_path, exc)
        return {"version": 1, "mappings": [], "load_error": str(exc)}
    return data if isinstance(data, dict) else {"version": 1, "mappings": [], "load_error": "mapping_file_not_object"}


def _write_mapping_document(mapping_path: Path, data: dict) -> None:
    mapping_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = mapping_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(mapping_path)


def _iter_mappings(mapping_document: dict) -> list[dict]:
    mappings = mapping_document.get("mappings")
    if not isinstance(mappings, list):
        return []
    return [item for item in mappings if isinstance(item, dict)]


def _mapping_family_key(mapping: dict) -> str:
    return _slug(mapping.get("family_key") or mapping.get("source_family") or mapping.get("source_category"))


def _payload_family_key(product_payload: dict, mappings: list[dict]) -> str:
    explicit = _slug(
        product_payload.get("source_family")
        or product_payload.get("product_family")
        or product_payload.get("family_key")
        or product_payload.get("source_category")
    )
    if explicit:
        return explicit

    product_tokens = _tokenize(_product_text(product_payload))
    for mapping in mappings:
        keywords = _tokenize(" ".join(str(item) for item in mapping.get("normalized_keywords") or []))
        if keywords and keywords.issubset(product_tokens):
            family_key = _mapping_family_key(mapping)
            if family_key:
                return family_key

    fallback = _slug(product_payload.get("name") or product_payload.get("title"))
    return fallback or "unknown_family"


def _find_mapping(family_key: str, mappings: list[dict]) -> dict | None:
    for mapping in mappings:
        if _mapping_family_key(mapping) == family_key:
            return mapping
    return None


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_positive_int(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _is_iso_datetime(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _as_non_empty_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if isinstance(item, str) and item.strip()]


def _review_item(family_key: str, source_family: str | None, reason: str) -> dict:
    return {
        "family_key": family_key,
        "source_family": source_family or family_key,
        "reason": reason,
        "required_evidence": [
            "exact_seller_ui_category_path",
            "exact_description_category_id",
            "exact_type_id",
            "positive_import_or_read_only_attribute_metadata",
        ],
    }


def _compact_mapping(mapping: dict) -> dict:
    return {
        "source_family": mapping.get("source_family"),
        "source_category": mapping.get("source_category"),
        "description_category_id": mapping.get("description_category_id"),
        "type_id": mapping.get("type_id"),
        "confidence": mapping.get("confidence"),
        "evidence_source": mapping.get("evidence_source"),
        "status": mapping.get("status"),
    }


def _approval_error(
    approval: dict,
    error_code: str,
    validation: dict | None = None,
    mapping_path: Path | None = None,
) -> dict:
    result = {
        "success": False,
        "status": "rejected",
        "error_code": error_code,
        "family_key": approval.get("family_key"),
        "source_family": approval.get("source_family"),
        "description_category_id": approval.get("description_category_id"),
        "type_id": approval.get("type_id"),
        "local_metadata_write_performed": False,
        "safety_flags": dict(SAFETY_FLAGS),
    }
    if validation:
        result["category_type_validation"] = validation
    if mapping_path:
        result["mapping_path"] = str(mapping_path)
    return result


def _build_approved_mapping(approval: dict, family_key: str, category_id: int, type_id: int) -> dict:
    seller_ui_category_path = _as_non_empty_string_list(approval.get("seller_ui_category_path"))
    normalized_keywords = _as_non_empty_string_list(approval.get("normalized_keywords"))
    if not normalized_keywords:
        normalized_keywords = sorted(_tokenize(f"{approval.get('source_family') or ''} {approval.get('source_category') or ''}"))
    mapping = {
        "family_key": family_key,
        "source_family": str(approval.get("source_family") or family_key).strip(),
        "description_category_id": category_id,
        "type_id": type_id,
        "confidence": _as_float(approval.get("confidence"), default=DEFAULT_AUTO_MAP_CONFIDENCE),
        "evidence_source": str(approval.get("evidence_source") or "").strip(),
        "checked_at": str(approval.get("checked_at") or "").strip(),
        "seller_ui_category_path": seller_ui_category_path,
        "normalized_keywords": normalized_keywords,
        "status": "approved",
        "approved_at": _utc_now(),
    }
    if approval.get("source_category"):
        mapping["source_category"] = str(approval["source_category"]).strip()
    if approval.get("type_name"):
        mapping["type_name"] = str(approval["type_name"]).strip()
    return mapping


def approve_family_mapping(
    approval: dict,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    mapping_path: Path | str | None = None,
    write: bool = False,
) -> dict:
    """Approve one reusable product-family category/type mapping in local metadata only.

    The approval never calls Ozon write endpoints. It only persists an approved
    family mapping after the category/type pair passes the existing official-tree
    and import-safety gates.
    """
    if not isinstance(approval, dict):
        approval = {}
    cache_path = Path(cache_dir)
    mappings_path = Path(mapping_path) if mapping_path else cache_path / DEFAULT_MAPPING_FILE_NAME

    family_key = _slug(approval.get("family_key") or approval.get("source_family") or approval.get("source_category"))
    if not family_key:
        return _approval_error(approval, "category_family_mapping_family_key_required", mapping_path=mappings_path)

    category_id = _parse_positive_int(approval.get("description_category_id"))
    type_id = _parse_positive_int(approval.get("type_id"))
    if category_id is None or type_id is None:
        return _approval_error(approval, "category_family_mapping_category_type_ids_required", mapping_path=mappings_path)

    if not _as_non_empty_string_list(approval.get("seller_ui_category_path")):
        return _approval_error(approval, "category_family_mapping_seller_ui_path_required", mapping_path=mappings_path)
    if not str(approval.get("evidence_source") or "").strip():
        return _approval_error(approval, "category_family_mapping_evidence_source_required", mapping_path=mappings_path)
    if not _is_iso_datetime(approval.get("checked_at")):
        return _approval_error(approval, "category_family_mapping_checked_at_must_be_iso_datetime", mapping_path=mappings_path)

    validation = OzonCategoryMetadataCache(cache_dir=cache_path).validate_category_type_pair(category_id, type_id)
    if not validation.get("valid") or validation.get("pair_safe_for_import") is not True:
        error_code = validation.get("error_code") or validation.get("import_safety_error_code")
        return _approval_error(
            approval,
            str(error_code or "category_family_mapping_pair_not_safe_for_import"),
            validation=validation,
            mapping_path=mappings_path,
        )

    mapping_document = _load_mapping_document(mappings_path)
    if mapping_document.get("load_error"):
        return _approval_error(
            approval,
            str(mapping_document["load_error"]),
            validation=validation,
            mapping_path=mappings_path,
        )

    mappings = _iter_mappings(mapping_document)
    existing = _find_mapping(family_key, mappings)
    if existing:
        existing_category_id = _parse_positive_int(existing.get("description_category_id"))
        existing_type_id = _parse_positive_int(existing.get("type_id"))
        if existing_category_id == category_id and existing_type_id == type_id and existing.get("status") == "approved":
            return {
                "success": True,
                "status": "unchanged",
                "read_only": not write,
                "mapping_path": str(mappings_path),
                "family_key": family_key,
                "approved_mapping": _compact_mapping(existing),
                "category_type_validation": validation,
                "local_metadata_write_performed": False,
                "safety_flags": dict(SAFETY_FLAGS),
            }
        return _approval_error(
            approval,
            "category_family_mapping_conflicts_with_existing_pair",
            validation=validation,
            mapping_path=mappings_path,
        )

    approved_mapping = _build_approved_mapping(approval, family_key, category_id, type_id)
    local_write_performed = False
    if write:
        mapping_document["version"] = mapping_document.get("version") or 1
        mapping_document["updated_at"] = _utc_now()
        mapping_document["mappings"] = mappings + [approved_mapping]
        _write_mapping_document(mappings_path, mapping_document)
        local_write_performed = True

    return {
        "success": True,
        "status": "created" if write else "validated",
        "read_only": not write,
        "mapping_path": str(mappings_path),
        "family_key": family_key,
        "approved_mapping": _compact_mapping(approved_mapping),
        "category_type_validation": validation,
        "local_metadata_write_performed": local_write_performed,
        "safety_flags": dict(SAFETY_FLAGS),
    }


def resolve_family_mapping(
    product_payload: dict,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    mapping_path: Path | str | None = None,
    auto_map_confidence: float = DEFAULT_AUTO_MAP_CONFIDENCE,
    validation_cache: dict[tuple[int | None, int | None], dict] | None = None,
) -> dict:
    """Resolve a local product payload through reusable product-family mappings.

    The resolver is read-only. It never writes to Ozon and only auto-maps an
    approved family when the category/type pair also passes the existing hard
    metadata and import-safety gates.
    """
    payload = product_payload if isinstance(product_payload, dict) else {}
    cache_path = Path(cache_dir)
    mappings_path = Path(mapping_path) if mapping_path else cache_path / DEFAULT_MAPPING_FILE_NAME
    mapping_document = _load_mapping_document(mappings_path)
    mappings = _iter_mappings(mapping_document)
    family_key = _payload_family_key(payload, mappings)
    source_family = payload.get("source_family") or payload.get("product_family") or family_key
    mapping = _find_mapping(family_key, mappings)

    base_result = {
        "success": True,
        "generated_at": _utc_now(),
        "read_only": True,
        "mapping_path": str(mappings_path),
        "source_family": source_family,
        "family_key": family_key,
        "recommended_mapping": None,
        "unsafe_mapping": None,
        "review_item": None,
        "blocking_reasons": [],
        "safety_flags": dict(SAFETY_FLAGS),
    }

    if not mapping:
        base_result["mapping_status"] = "needs_review"
        base_result["review_item"] = _review_item(
            family_key=family_key,
            source_family=str(source_family) if source_family else None,
            reason="category_family_mapping_missing",
        )
        return base_result

    confidence = _as_float(mapping.get("confidence"))
    if mapping.get("status") != "approved" or confidence < auto_map_confidence:
        base_result["mapping_status"] = "needs_review"
        base_result["review_item"] = _review_item(
            family_key=family_key,
            source_family=str(mapping.get("source_family") or source_family or family_key),
            reason="category_family_mapping_not_high_confidence",
        )
        return base_result

    category_id = mapping.get("description_category_id")
    type_id = mapping.get("type_id")
    validation_key = (category_id, type_id)
    if validation_cache is not None and validation_key in validation_cache:
        validation = validation_cache[validation_key]
    else:
        validation = OzonCategoryMetadataCache(cache_dir=cache_path).validate_category_type_pair(category_id, type_id)
        if validation_cache is not None:
            validation_cache[validation_key] = validation

    if not validation.get("valid") or validation.get("pair_safe_for_import") is not True:
        base_result["mapping_status"] = "blocked"
        base_result["unsafe_mapping"] = _compact_mapping(mapping)
        error_code = validation.get("error_code") or validation.get("import_safety_error_code")
        base_result["blocking_reasons"] = [error_code or "category_family_mapping_pair_not_safe_for_import"]
        base_result["category_type_validation"] = validation
        return base_result

    base_result["mapping_status"] = "auto_mapped"
    base_result["recommended_mapping"] = _compact_mapping(mapping)
    base_result["category_type_validation"] = validation
    return base_result
