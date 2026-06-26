# -*- coding: utf-8 -*-
"""Pure in-memory adapter for candidate queue product view items."""
from __future__ import annotations

from typing import Any

FORBIDDEN_ACTIONS = (
    "publish_to_ozon",
    "update_stock",
    "update_price",
    "call_ozon_api",
    "write_database",
)
SAFE_ACTIONS = (
    "open_detail",
    "open_collector_review",
    "open_blockers",
    "open_authorization",
)
READY_VALUES = {"ready", "ok", "passed", "pass", "complete", "completed", "approved"}
BLOCKED_VALUES = {"blocked", "failed", "fail", "error", "invalid", "rejected", "missing"}
AUTH_REQUIRED_VALUES = {
    "required",
    "needs_authorization",
    "authorization_required",
    "approval_required",
    "not_authorized",
    "release_policy_not_satisfied",
    "release_policy_required",
}
AUTH_READY_VALUES = {"authorized", "approved", "not_required", "none", "ready", "release_policy_satisfied"}


def build_candidate_queue_view_item_v1(candidate: dict | None) -> dict:
    """Build one read-only product queue item from already loaded candidate facts."""
    source = candidate if isinstance(candidate, dict) else {}
    blockers = _normalize_blockers(source)
    authorization_status = _authorization_status(source)
    preflight_status = _preflight_status(source, blockers)
    image_status = _image_status(source)
    stage = _stage(source, blockers, authorization_status)

    return {
        "product_id": source.get("product_id", source.get("id")),
        "display_title": _display_title(source),
        "stage": stage,
        "collector_quality_score": _collector_quality_score(source),
        "preflight_status": preflight_status,
        "ozon_card_status": _status(source.get("ozon_card_status"), default="unknown"),
        "image_status": image_status,
        "price_status": _status(source.get("price_status"), default="unknown"),
        "attribute_status": _status(source.get("attribute_status"), default="unknown"),
        "authorization_status": authorization_status,
        "blocker_count": len(blockers),
        "blockers": blockers,
        "next_action": _next_action(
            source=source,
            blockers=blockers,
            authorization_status=authorization_status,
            preflight_status=preflight_status,
        ),
        "safe_actions": list(SAFE_ACTIONS),
        "forbidden_actions": list(FORBIDDEN_ACTIONS),
        "read_only": True,
        "execution_allowed": False,
        "ozon_write_allowed": False,
        "db_write_allowed": False,
    }


def normalize_candidate_queue_items_v1(candidate_items: list | None) -> list:
    """Normalize already available candidate queue dicts into read-only view items."""
    return [
        build_candidate_queue_view_item_v1(candidate)
        for candidate in candidate_items or []
        if candidate is None or isinstance(candidate, dict)
    ]


def _display_title(source: dict) -> str:
    for key in ("title_ru", "title", "name", "product_title"):
        value = source.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "Untitled product"


def _collector_quality_score(source: dict) -> int:
    value = source.get("collector_quality_score", source.get("confidence_score", 0))
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0
    if 0 < score <= 1:
        score *= 100
    return max(0, min(100, int(round(score))))


def _normalize_blockers(source: dict) -> list:
    blockers = source.get("blockers")
    if isinstance(blockers, list):
        return list(blockers)
    collected = []
    for key in ("failed_gates", "blocker_codes"):
        values = source.get(key)
        if isinstance(values, list):
            collected.extend(values)
    return collected


def _preflight_status(source: dict, blockers: list) -> str:
    explicit = source.get("preflight_status")
    if explicit is not None:
        return _status(explicit)
    readiness = source.get("readiness")
    if readiness is not None:
        return _status(readiness)
    if blockers:
        return "blocked"
    return "unknown"


def _image_status(source: dict) -> str:
    explicit = source.get("image_status")
    if explicit is not None:
        return _status(explicit)
    for key in ("image_execution_readiness", "manual_image_selection"):
        status = _nested_status(source.get(key))
        if status != "unknown":
            return status
    return "unknown"


def _authorization_status(source: dict) -> str:
    explicit = source.get("authorization_status")
    if explicit is not None:
        return _status(explicit)
    for key in ("authorization_gate", "approval_gate", "auto_approval_gate"):
        gate_status = _authorization_gate_status(source.get(key))
        if gate_status != "unknown":
            return gate_status
    return "not_authorized"


def _authorization_gate_status(value: Any) -> str:
    if isinstance(value, dict):
        for flag in ("required", "needs_authorization", "approval_required"):
            if value.get(flag) is True:
                return "REQUIRED"
        for flag in ("authorized", "approved", "not_required"):
            if value.get(flag) is True:
                return "authorized"
        return _status(
            value.get("status")
            or value.get("authorization_status")
            or value.get("approval_status"),
            default="unknown",
        )
    if value is True:
        return "REQUIRED"
    if value is False:
        return "authorized"
    return _status(value, default="unknown")


def _nested_status(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("status", "readiness", "image_status"):
            if value.get(key) is not None:
                return _status(value.get(key))
        if value.get("ready") is True:
            return "ready"
        if value.get("selected_count"):
            return "ready"
        return "unknown"
    return _status(value, default="unknown")


def _status(value: Any, *, default: str = "unknown") -> str:
    if isinstance(value, bool):
        return "ready" if value else "blocked"
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default


def _stage(source: dict, blockers: list, authorization_status: str) -> str:
    explicit = source.get("stage")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    if blockers:
        return "blocked"
    if _requires_authorization(authorization_status):
        return "authorization_required"
    return "candidate_review"


def _next_action(
    *,
    source: dict,
    blockers: list,
    authorization_status: str,
    preflight_status: str,
) -> str:
    explicit = source.get("next_action")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    if blockers:
        first = blockers[0]
        if isinstance(first, dict) and isinstance(first.get("next_action"), str):
            return first["next_action"]
        return "open_blockers"
    if _requires_authorization(authorization_status):
        return "request_authorization"
    if str(preflight_status).lower() in READY_VALUES:
        return "continue_review"
    return "open_detail"


def _requires_authorization(status: str) -> bool:
    return str(status).lower() in AUTH_REQUIRED_VALUES
