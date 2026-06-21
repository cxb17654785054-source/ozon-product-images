# -*- coding: utf-8 -*-
"""Pure in-memory collector review view model contract."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from app.services.collector_review_source_allowlist import (
    build_collector_review_source_allowlist_contract,
    build_collector_review_source_resolver_dry_run_decision,
)
from app.services.collector_review_source_contract import build_collector_review_latest_source_contract
from app.services.collector_review_source_resolver_plan import build_collector_review_source_resolver_plan

RAW_REQUIRED_FIELDS = ("title", "url_1688", "price_cny", "images", "supplier")
NORMALIZED_REQUIRED_FIELDS = ("title_ru", "weight_g", "length_cm", "width_cm", "height_cm")
OZON_CANDIDATE_FIELDS = (
    "title_ru",
    "description_ru",
    "price_rub",
    "weight_g",
    "length_cm",
    "width_cm",
    "height_cm",
    "attributes",
)
SAFETY_FLAGS = {
    "read_only": True,
    "execution_allowed": False,
    "ozon_write_allowed": False,
    "db_write_allowed": False,
    "external_collection_allowed": False,
    "image_provider_allowed": False,
}


def build_collector_review_view_model_v1(
    *,
    product_id: int | str | None,
    raw_collection: dict | None = None,
    normalized_facts: dict | None = None,
    source_evidence: list | None = None,
    blockers: list | None = None,
) -> dict:
    """Build a read-only review contract for collected product facts."""
    raw_fields = dict(raw_collection or {})
    normalized_fields = dict(normalized_facts or {})
    blocker_list = _as_list(blockers)
    evidence_list = _as_list(source_evidence)

    missing_fields = _missing_fields(raw_fields, normalized_fields)
    low_confidence_fields = _low_confidence_fields(normalized_fields)
    conflicting_fields = _conflicting_fields(normalized_fields)
    score = _quality_score(
        missing_count=len(missing_fields),
        low_confidence_count=len(low_confidence_fields),
        conflicting_count=len(conflicting_fields),
        blocker_count=len(blocker_list),
    )
    quality_status = _quality_status(blocker_list, missing_fields, low_confidence_fields, conflicting_fields)
    pipeline_entry_allowed = bool(quality_status == "ready_for_review")
    latest_source_contract = build_collector_review_latest_source_contract(
        requested_product_id=product_id,
    )
    source_allowlist_contract = build_collector_review_source_allowlist_contract()
    source_resolver_dry_run_decision = build_collector_review_source_resolver_dry_run_decision(
        source_allowlist_contract
    )

    return {
        "version": "collector_review_view_model_v1",
        "read_only": True,
        "execution_allowed": False,
        "ozon_write_allowed": False,
        "db_write_allowed": False,
        "product_id": product_id,
        "collector_quality_score": score,
        "quality_status": quality_status,
        "raw_fields": raw_fields,
        "normalized_fields": normalized_fields,
        "ozon_candidate_fields": _ozon_candidate_fields(normalized_fields),
        "missing_fields": missing_fields,
        "low_confidence_fields": low_confidence_fields,
        "conflicting_fields": conflicting_fields,
        "source_evidence": evidence_list,
        "blockers": blocker_list,
        "pipeline_entry_allowed": pipeline_entry_allowed,
        "latest_source_contract": latest_source_contract,
        "source_resolver_plan": build_collector_review_source_resolver_plan(latest_source_contract),
        "source_allowlist_contract": source_allowlist_contract,
        "source_resolver_dry_run_decision": source_resolver_dry_run_decision,
        "next_action": _next_action(quality_status, missing_fields, low_confidence_fields, conflicting_fields),
        "safety_flags": dict(SAFETY_FLAGS),
    }


def _as_list(value: list | None) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return list(value)
    return [value]


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, Mapping | Sequence) and not isinstance(value, str):
        return len(value) == 0
    return False


def _missing_fields(raw_fields: dict, normalized_fields: dict) -> list[str]:
    missing = []
    for field in RAW_REQUIRED_FIELDS:
        if _is_missing(raw_fields.get(field)):
            missing.append(field)
    for field in NORMALIZED_REQUIRED_FIELDS:
        if _is_missing(normalized_fields.get(field)):
            missing.append(field)
    return missing


def _low_confidence_fields(normalized_fields: dict) -> list[str]:
    field_confidence = normalized_fields.get("field_confidence") or normalized_fields.get("confidence_by_field") or {}
    if not isinstance(field_confidence, dict):
        return []
    result = []
    for field, confidence in field_confidence.items():
        try:
            numeric_confidence = float(confidence)
        except (TypeError, ValueError):
            continue
        if numeric_confidence < 0.7:
            result.append(str(field))
    return sorted(result)


def _conflicting_fields(normalized_fields: dict) -> list[str]:
    conflicts = normalized_fields.get("conflicting_fields") or normalized_fields.get("conflicts") or []
    if isinstance(conflicts, dict):
        return sorted(str(field) for field in conflicts)
    if isinstance(conflicts, list):
        return [str(field) for field in conflicts]
    if conflicts:
        return [str(conflicts)]
    return []


def _quality_score(
    *,
    missing_count: int,
    low_confidence_count: int,
    conflicting_count: int,
    blocker_count: int,
) -> int:
    score = 100
    score -= missing_count * 10
    score -= low_confidence_count * 5
    score -= conflicting_count * 15
    score -= blocker_count * 20
    return max(0, min(100, score))


def _quality_status(
    blockers: list,
    missing_fields: list[str],
    low_confidence_fields: list[str],
    conflicting_fields: list[str],
) -> str:
    if blockers:
        return "blocked"
    if missing_fields:
        return "missing_required_fields"
    if conflicting_fields:
        return "conflicting_evidence"
    if low_confidence_fields:
        return "needs_review"
    return "ready_for_review"


def _next_action(
    quality_status: str,
    missing_fields: list[str],
    low_confidence_fields: list[str],
    conflicting_fields: list[str],
) -> str:
    if quality_status == "blocked":
        return "resolve_blockers"
    if missing_fields:
        return "complete_missing_fields"
    if conflicting_fields:
        return "resolve_conflicting_evidence"
    if low_confidence_fields:
        return "review_low_confidence_fields"
    return "prepare_local_preflight_contract"


def _ozon_candidate_fields(normalized_fields: dict) -> dict:
    return {field: normalized_fields.get(field) for field in OZON_CANDIDATE_FIELDS}
