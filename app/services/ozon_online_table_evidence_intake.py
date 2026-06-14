# -*- coding: utf-8 -*-
"""Read-only intake gate for LP-7 Online Table / official XLS evidence."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

LP7_FAMILY_ID = "FM-004"
LP7_FAMILY_KEY = "игрушка_собак"
REJECTED_DESCRIPTION_CATEGORY_ID = 17028968
REJECTED_TYPE_ID = 95238
REJECTED_PAIR_ERROR_CODE = "description_category_has_no_description_type"
SUPPORTED_SOURCE_TYPES = {"online_table", "official_xls"}
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "batch_write_performed": False,
    "final_upload_performed": False,
}
FORBIDDEN_DATA_KEYS = ("cookie", "token", "localStorage", "session", "api_key", "password")
SECRET_NOTE_TERMS = ("cookie", "token", "localStorage", "session", "api key", "api_key", "password")


def validate_lp7_online_table_evidence(evidence: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate LP-7 Seller Online Table / official XLS evidence without external writes."""
    data = evidence if isinstance(evidence, Mapping) else {}
    blockers: list[str] = []

    source_type = _clean_str(data.get("source_type"))
    family_id = _clean_str(data.get("family_id"))
    family_key = _clean_str(data.get("family_key"))
    visible_fields = _clean_list(data.get("visible_field_names"))
    required_fields = _clean_list(data.get("required_field_names"))
    dynamic_errors = _clean_list(data.get("dynamic_validation_errors"))
    page_path = _clean_str(data.get("seller_backend_page_path"))
    entry_name = _clean_str(data.get("entry_name"))
    category_path = _clean_str(data.get("lp7_dog_toy_category_path"))
    template_file = _clean_str(data.get("official_xls_template_file"))
    xls_seen = bool(data.get("official_xls_download_entry_seen"))
    candidate_category_id = _to_int(data.get("candidate_description_category_id"))
    candidate_type_id = _to_int(data.get("candidate_type_id"))

    if source_type not in SUPPORTED_SOURCE_TYPES:
        blockers.append("unsupported_source_type")
    if family_id != LP7_FAMILY_ID or family_key != LP7_FAMILY_KEY:
        blockers.append("unsupported_family")
    if not page_path:
        blockers.append("seller_backend_page_path_missing")
    if not entry_name:
        blockers.append("entry_name_missing")
    if not category_path:
        blockers.append("lp7_dog_toy_category_path_missing")
    if not visible_fields:
        blockers.append("visible_field_names_missing")
    if not required_fields:
        blockers.append("required_field_names_missing")
    if not dynamic_errors and not xls_seen and not template_file:
        blockers.append("dynamic_validation_or_official_xls_evidence_missing")
    if candidate_category_id is None or candidate_type_id is None:
        blockers.append("candidate_pair_missing")
    elif candidate_category_id == REJECTED_DESCRIPTION_CATEGORY_ID and candidate_type_id == REJECTED_TYPE_ID:
        blockers.append("candidate_pair_rejected_by_ozon_import")

    blockers.extend(_safety_blockers(data.get("safety_flags")))
    blockers.extend(_forbidden_access_blockers(data.get("forbidden_data_accessed")))
    blockers.extend(_secret_note_blockers(_clean_str(data.get("notes"))))

    result = {
        "status": "blocked" if blockers else "accepted",
        "blockers": _unique(blockers),
        "normalized": {
            "source_type": source_type,
            "observed_at": _clean_str(data.get("observed_at")),
            "observer": _clean_str(data.get("observer")),
            "family_id": family_id,
            "family_key": family_key,
            "seller_backend_page_path": page_path,
            "entry_name": entry_name,
            "lp7_dog_toy_category_path": category_path,
            "visible_field_names": visible_fields,
            "required_field_names": required_fields,
            "dynamic_validation_errors": dynamic_errors,
            "official_xls_download_entry_seen": xls_seen,
            "official_xls_template_file": template_file,
            "candidate_pair": {
                "description_category_id": candidate_category_id,
                "type_id": candidate_type_id,
            },
        },
        "rejected_pair": {
            "description_category_id": REJECTED_DESCRIPTION_CATEGORY_ID,
            "type_id": REJECTED_TYPE_ID,
            "error_code": REJECTED_PAIR_ERROR_CODE,
        },
        "safety_flags": _normalized_safety_flags(data.get("safety_flags")),
        "forbidden_data_accessed": _normalized_forbidden_access(data.get("forbidden_data_accessed")),
        "read_only": True,
    }
    return result


def _clean_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _clean_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in (_clean_str(raw) for raw in value) if item]


def _to_int(value: Any) -> int | None:
    if isinstance(value, bool) or value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalized_safety_flags(value: Any) -> dict[str, bool]:
    supplied = value if isinstance(value, Mapping) else {}
    return {key: bool(supplied.get(key, expected)) for key, expected in SAFETY_FLAGS.items()}


def _safety_blockers(value: Any) -> list[str]:
    flags = _normalized_safety_flags(value)
    return [f"unsafe_flag_{key}" for key, expected in SAFETY_FLAGS.items() if flags[key] is not expected]


def _normalized_forbidden_access(value: Any) -> dict[str, bool]:
    supplied = value if isinstance(value, Mapping) else {}
    return {key: bool(supplied.get(key, False)) for key in FORBIDDEN_DATA_KEYS}


def _forbidden_access_blockers(value: Any) -> list[str]:
    flags = _normalized_forbidden_access(value)
    return [f"forbidden_data_access_{key}" for key, accessed in flags.items() if accessed]


def _secret_note_blockers(notes: str) -> list[str]:
    lower_notes = notes.lower()
    if any(term.lower() in lower_notes for term in SECRET_NOTE_TERMS):
        return ["secret_term_present_in_notes"]
    return []


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result
