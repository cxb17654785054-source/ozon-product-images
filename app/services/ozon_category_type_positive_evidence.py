# -*- coding: utf-8 -*-
"""Validate auditable positive Ozon category/type import-safety evidence."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from app.services.ozon_category_metadata import DEFAULT_CACHE_DIR, POSITIVE_CATEGORY_TYPE_PAIRS_FILE
from app.services.ozon_category_metadata import validate_category_type_pair

SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _parse_positive_int(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _is_non_empty_string_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(item, str) and item.strip() for item in value)


def _is_iso_datetime(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _reject(item: dict, error_code: str, validation: dict | None = None) -> dict:
    rejected = {
        "description_category_id": item.get("description_category_id"),
        "type_id": item.get("type_id"),
        "error_code": error_code,
    }
    if validation:
        rejected["category_type_validation"] = validation
    return rejected


def _resolve_existing_path(raw_path: Any, input_path: Path) -> Path | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    path = Path(raw_path.strip())
    candidates = [path] if path.is_absolute() else [Path.cwd() / path, input_path.parent / path]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _extract_import_status_item(import_status: Any, offer_id: str) -> dict | None:
    result = import_status.get("result", import_status) if isinstance(import_status, dict) else None
    items = result.get("items") if isinstance(result, dict) else None
    if not isinstance(items, list):
        return None
    for item in items:
        if isinstance(item, dict) and str(item.get("offer_id") or "").strip() == offer_id:
            return item
    return None


def _validate_successful_import_evidence(
    item: dict,
    input_path: Path,
    description_category_id: int,
    type_id: int,
) -> dict | None:
    offer_id = str(item.get("offer_id") or "").strip()
    run_id = str(item.get("run_id") or "").strip()
    item_status = str(item.get("item_status") or "").strip()
    if not offer_id or not run_id or item_status != "imported":
        return _reject(item, "positive_evidence_missing_successful_import_fields")

    payload_path = _resolve_existing_path(item.get("payload_path"), input_path)
    import_status_path = _resolve_existing_path(item.get("import_status_path"), input_path)
    if payload_path is None or import_status_path is None:
        return _reject(item, "positive_evidence_successful_import_artifact_missing")

    try:
        payload = _load_json(payload_path)
        import_status = _load_json(import_status_path)
    except (OSError, json.JSONDecodeError):
        return _reject(item, "positive_evidence_successful_import_artifact_invalid")

    if not isinstance(payload, dict):
        return _reject(item, "positive_evidence_payload_must_be_object")
    try:
        payload_category_id = int(payload.get("description_category_id") or 0)
        payload_type_id = int(payload.get("type_id") or 0)
    except (TypeError, ValueError):
        return _reject(item, "positive_evidence_payload_category_type_invalid")
    if payload_category_id != description_category_id or payload_type_id != type_id:
        return _reject(item, "positive_evidence_payload_category_type_mismatch")
    if str(payload.get("offer_id") or "").strip() != offer_id:
        return _reject(item, "positive_evidence_payload_offer_id_mismatch")

    status_item = _extract_import_status_item(import_status, offer_id)
    if not status_item:
        return _reject(item, "positive_evidence_import_status_item_missing")
    if str(status_item.get("status") or "").strip() != "imported":
        return _reject(item, "positive_evidence_import_status_not_imported")
    if status_item.get("errors"):
        return _reject(item, "positive_evidence_import_status_has_errors")
    return None


def _validate_pair_item(
    item: Any,
    input_path: Path,
    cache_dir: Path,
    seen_pairs: set[tuple[int, int]],
) -> tuple[dict | None, dict | None]:
    if not isinstance(item, dict):
        return None, {"error_code": "positive_evidence_pair_must_be_object"}

    description_category_id = _parse_positive_int(item.get("description_category_id"))
    type_id = _parse_positive_int(item.get("type_id"))
    if description_category_id is None or type_id is None:
        return None, _reject(item, "positive_evidence_invalid_category_type_ids")

    pair_key = (description_category_id, type_id)
    if pair_key in seen_pairs:
        return None, _reject(item, "positive_evidence_duplicate_category_type_pair")
    seen_pairs.add(pair_key)

    evidence_source = item.get("evidence_source")
    if not isinstance(evidence_source, str) or not evidence_source.strip():
        return None, _reject(item, "positive_evidence_missing_evidence_source")
    evidence_source = evidence_source.strip()

    successful_import_evidence = evidence_source == "successful_import"
    if not successful_import_evidence and not _is_non_empty_string_list(item.get("seller_ui_category_path")):
        return None, _reject(item, "positive_evidence_missing_seller_ui_category_path")
    if not _is_iso_datetime(item.get("checked_at")):
        return None, _reject(item, "positive_evidence_invalid_checked_at")
    if successful_import_evidence:
        import_error = _validate_successful_import_evidence(
            item,
            input_path=input_path,
            description_category_id=description_category_id,
            type_id=type_id,
        )
        if import_error:
            return None, import_error

    validation = validate_category_type_pair(description_category_id, type_id, cache_dir=cache_dir)
    if not validation.get("valid"):
        return None, _reject(item, str(validation.get("error_code") or "category_type_pair_not_valid"), validation)

    accepted = {
        "description_category_id": description_category_id,
        "type_id": type_id,
        "evidence_source": evidence_source,
        "checked_at": str(item["checked_at"]).strip(),
        "source": str(item.get("source") or "seller_ui_manual_evidence"),
        "category_type_validation": validation,
    }
    if _is_non_empty_string_list(item.get("seller_ui_category_path")):
        accepted["seller_ui_category_path"] = [str(part).strip() for part in item["seller_ui_category_path"]]
    if successful_import_evidence:
        accepted["run_id"] = str(item["run_id"]).strip()
        accepted["offer_id"] = str(item["offer_id"]).strip()
        accepted["item_status"] = str(item["item_status"]).strip()
        accepted["import_status_path"] = str(item["import_status_path"]).strip()
        accepted["payload_path"] = str(item["payload_path"]).strip()
    if item.get("evidence_id"):
        accepted["evidence_id"] = str(item["evidence_id"]).strip()
    if item.get("type_name"):
        accepted["type_name"] = str(item["type_name"]).strip()
    return accepted, None


def validate_positive_category_type_pairs(
    input_path: Path | str,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
    output_path: Path | str | None = None,
    write: bool = False,
) -> dict:
    """Validate and optionally persist positive category/type import-safety evidence.

    This is local metadata only. It never calls Ozon write, price, stock, warehouse, or batch endpoints.
    """
    input_path = Path(input_path)
    cache_dir = Path(cache_dir)
    output_path = Path(output_path) if output_path else cache_dir / POSITIVE_CATEGORY_TYPE_PAIRS_FILE
    data = _load_json(input_path)
    pairs = data.get("pairs") if isinstance(data, dict) else None
    source = data.get("source") if isinstance(data, dict) else None

    accepted_pairs: list[dict] = []
    rejected_pairs: list[dict] = []
    seen_pairs: set[tuple[int, int]] = set()

    if not isinstance(pairs, list) or not pairs:
        rejected_pairs.append({"error_code": "positive_evidence_pairs_must_be_non_empty_list"})
    else:
        for item in pairs:
            accepted, rejected = _validate_pair_item(
                item,
                input_path=input_path,
                cache_dir=cache_dir,
                seen_pairs=seen_pairs,
            )
            if accepted:
                accepted_pairs.append(accepted)
            if rejected:
                rejected_pairs.append(rejected)

    success = bool(accepted_pairs) and not rejected_pairs
    normalized = {
        "source": source or "seller_ui_manual_evidence",
        "pairs": [
            {key: value for key, value in pair.items() if key != "category_type_validation"}
            for pair in accepted_pairs
        ],
    }
    local_write_performed = False
    if write and success:
        _write_json_atomic(output_path, normalized)
        local_write_performed = True

    return {
        "success": success,
        "read_only": not write,
        "input_path": str(input_path),
        "output_path": str(output_path),
        "accepted_count": len(accepted_pairs),
        "rejected_count": len(rejected_pairs),
        "accepted_pairs": accepted_pairs,
        "rejected_pairs": rejected_pairs,
        "local_metadata_write_performed": local_write_performed,
        "safety_flags": dict(SAFETY_FLAGS),
    }
