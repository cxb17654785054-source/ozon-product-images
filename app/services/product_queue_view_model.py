# -*- coding: utf-8 -*-
"""Pure in-memory product queue view model contract."""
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
    "review_collector_view_model",
    "inspect_local_preflight_status",
    "prepare_operator_acceptance_packet",
)
SAFETY_FLAGS = {
    "read_only": True,
    "execution_allowed": False,
    "ozon_write_allowed": False,
    "db_write_allowed": False,
    "external_collection_allowed": False,
    "image_provider_allowed": False,
}


def build_product_queue_view_model_v1(
    *,
    candidate_items: list | None = None,
    safety_flags: dict | None = None,
) -> dict:
    """Build a read-only queue contract from already available candidate facts."""
    items = [_build_item(item) for item in candidate_items or []]
    return {
        "version": "product_queue_view_model_v1",
        "read_only": True,
        "execution_allowed": False,
        "ozon_write_allowed": False,
        "db_write_allowed": False,
        "summary": _summary(items),
        "items": items,
        "forbidden_actions": list(FORBIDDEN_ACTIONS),
        "safety_flags": _safety_flags(safety_flags),
    }


def _build_item(item: Any) -> dict:
    source = item if isinstance(item, dict) else {}
    statuses = {
        "preflight_status": source.get("preflight_status", "unknown"),
        "ozon_card_status": source.get("ozon_card_status", "unknown"),
        "image_status": source.get("image_status", "unknown"),
        "price_status": source.get("price_status", "unknown"),
        "attribute_status": source.get("attribute_status", "unknown"),
        "authorization_status": source.get("authorization_status", "not_authorized"),
    }
    blockers = source.get("blockers") or []
    blocker_count = int(source.get("blocker_count") if source.get("blocker_count") is not None else len(blockers))
    next_action = source.get("next_action") or _next_action(statuses, blocker_count)

    return {
        "product_id": source.get("product_id"),
        "offer_id": source.get("offer_id"),
        "ozon_product_id": source.get("ozon_product_id"),
        "sku": source.get("sku"),
        "display_title": source.get("display_title") or source.get("title") or source.get("name") or "",
        "stage": source.get("stage", "collector_review"),
        "status": source.get("status") or source.get("stage", "collector_review"),
        "collector_quality_score": int(source.get("collector_quality_score") or 0),
        "preflight_status": statuses["preflight_status"],
        "ozon_card_status": statuses["ozon_card_status"],
        "image_status": statuses["image_status"],
        "price_status": statuses["price_status"],
        "attribute_status": statuses["attribute_status"],
        "authorization_status": statuses["authorization_status"],
        "blocker_count": blocker_count,
        "blockers": list(blockers),
        "next_action": next_action,
        "warehouse_configured": bool(source.get("warehouse_configured", False)),
        "warehouse_id": source.get("warehouse_id"),
        "real_stock_publish_allowed": bool(source.get("real_stock_publish_allowed", False)),
        "readiness_note": source.get("readiness_note", ""),
        "safe_actions": list(source.get("safe_actions") or SAFE_ACTIONS),
        "forbidden_actions": list(FORBIDDEN_ACTIONS),
        "read_only": True,
        "execution_allowed": False,
        "ozon_write_allowed": False,
        "db_write_allowed": False,
    }


def _summary(items: list[dict]) -> dict:
    blocked = 0
    can_continue = 0
    needs_review = 0
    needs_authorization = 0

    for item in items:
        is_blocked = _is_blocked(item)
        is_needs_authorization = _needs_authorization(item)
        is_needs_review = _needs_review(item, is_blocked, is_needs_authorization)
        if is_blocked:
            blocked += 1
        if is_needs_authorization:
            needs_authorization += 1
        if is_needs_review:
            needs_review += 1
        if not is_blocked and not is_needs_authorization and not is_needs_review:
            can_continue += 1

    return {
        "total": len(items),
        "blocked": blocked,
        "can_continue": can_continue,
        "needs_review": needs_review,
        "needs_authorization": needs_authorization,
    }


def _is_blocked(item: dict) -> bool:
    if item["blocker_count"] > 0:
        return True
    blocked_values = {"blocked", "failed", "error", "invalid"}
    status_values = (
        item["preflight_status"],
        item["ozon_card_status"],
        item["image_status"],
        item["price_status"],
        item["attribute_status"],
    )
    return any(str(status).lower() in blocked_values for status in status_values)


def _needs_authorization(item: dict) -> bool:
    return str(item["authorization_status"]).lower() in {
        "needs_authorization",
        "required",
        "authorization_required",
        "approval_required",
        "not_authorized",
        "release_policy_not_satisfied",
        "release_policy_required",
    }


def _needs_review(item: dict, is_blocked: bool, is_needs_authorization: bool) -> bool:
    if is_blocked or is_needs_authorization:
        return False
    review_values = {"unknown", "needs_review", "pending", "missing", "low_confidence"}
    status_values = (
        item["preflight_status"],
        item["ozon_card_status"],
        item["image_status"],
        item["price_status"],
        item["attribute_status"],
    )
    return any(str(status).lower() in review_values for status in status_values)


def _next_action(statuses: dict, blocker_count: int) -> str:
    if blocker_count > 0:
        return "resolve_blockers"
    if str(statuses["authorization_status"]).lower() in {
        "needs_authorization",
        "required",
        "authorization_required",
        "approval_required",
        "not_authorized",
        "release_policy_not_satisfied",
        "release_policy_required",
    }:
        return "check_release_policy_requirements"
    review_values = {"unknown", "needs_review", "pending", "missing", "low_confidence"}
    for status in statuses.values():
        if str(status).lower() in review_values:
            return "review_candidate_contract"
    return "continue_local_preflight_only"


def _safety_flags(user_flags: dict | None) -> dict:
    flags = dict(user_flags or {})
    flags.update(SAFETY_FLAGS)
    return flags
