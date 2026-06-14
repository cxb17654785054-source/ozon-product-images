# -*- coding: utf-8 -*-
"""Deterministic candidate queue for operator acceptance reports."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Iterable


RECOMMENDATION_ORDER = {"recommend": 0, "needs_repair": 1, "reject": 2}


def _risk_score(item: dict) -> float:
    evidence = (item.get("operational_package") or {}).get("risk_score_evidence") or {}
    try:
        return float(evidence.get("score") or 0)
    except (TypeError, ValueError):
        return 0.0


def _risk_band(item: dict) -> str:
    evidence = (item.get("operational_package") or {}).get("risk_score_evidence") or {}
    return str(evidence.get("risk_band") or "unknown")


def _recommendation(item: dict) -> str:
    evidence = item.get("recommendation_evidence") or {}
    value = str(evidence.get("recommendation") or "needs_repair")
    return value if value in RECOMMENDATION_ORDER else "needs_repair"


def _next_operator_action(item: dict) -> str:
    evidence = item.get("recommendation_evidence") or {}
    return str(evidence.get("next_operator_action") or "operator_manual_review")


def _entry(item: dict) -> dict:
    evidence = item.get("recommendation_evidence") or {}
    package = item.get("operational_package") or {}
    market_evidence = package.get("market_evidence") or {}
    keyword_plan = package.get("keyword_plan") or {}
    return {
        "product_id": item.get("product_id"),
        "name": item.get("name"),
        "keyword": market_evidence.get("keyword") or keyword_plan.get("primary_keyword"),
        "recommendation": _recommendation(item),
        "next_operator_action": _next_operator_action(item),
        "confidence_score": item.get("confidence_score") or 0,
        "risk_score": _risk_score(item),
        "risk_band": _risk_band(item),
        "failed_gates": item.get("failed_gates") or [],
        "blocker_codes": evidence.get("blocker_codes") or [],
        "repair_suggestions": evidence.get("repair_suggestions") or [],
        "ready_for_guarded_dry_run": bool(item.get("ready_for_guarded_dry_run")),
    }


def _sort_key(entry: dict) -> tuple:
    return (
        RECOMMENDATION_ORDER.get(entry["recommendation"], 99),
        -float(entry["confidence_score"] or 0),
        -float(entry["risk_score"] or 0),
        len(entry["failed_gates"]),
        int(entry["product_id"] or 0),
    )


def _top_repair_tasks(entries: list[dict]) -> list[dict]:
    grouped: dict[str, dict] = {}
    for entry in entries:
        if entry["recommendation"] == "reject":
            continue
        for suggestion in entry.get("repair_suggestions") or []:
            action = str(suggestion.get("action") or "").strip()
            if not action:
                continue
            task = grouped.setdefault(
                action,
                {
                    "action": action,
                    "count": 0,
                    "product_ids": [],
                    "reasons": [],
                    "blocker_codes": [],
                },
            )
            task["count"] += 1
            task["product_ids"].append(entry["product_id"])
            reason = str(suggestion.get("reason") or "").strip()
            if reason and reason not in task["reasons"]:
                task["reasons"].append(reason)
            for code in entry.get("blocker_codes") or []:
                if code not in task["blocker_codes"]:
                    task["blocker_codes"].append(code)

    tasks = list(grouped.values())
    for task in tasks:
        task["product_ids"] = sorted(task["product_ids"])
        task["reasons"] = task["reasons"][:3]
        task["blocker_codes"] = task["blocker_codes"][:10]
    return sorted(tasks, key=lambda task: (-task["count"], task["action"]))[:10]


def build_candidate_queue(items: Iterable[dict]) -> dict:
    """Build grouped operator queues from already computed acceptance items."""
    entries = sorted((_entry(item) for item in items), key=_sort_key)
    queues: dict[str, list[dict]] = defaultdict(list)
    for entry in entries:
        queues[entry["recommendation"]].append(entry)

    recommendation_counts = Counter(entry["recommendation"] for entry in entries)
    action_counts = Counter(entry["next_operator_action"] for entry in entries)
    next_batch = [
        entry["product_id"]
        for entry in entries
        if entry["recommendation"] in {"recommend", "needs_repair"}
    ][:20]

    return {
        "total_candidates": len(entries),
        "group_counts_by_recommendation": {
            "recommend": recommendation_counts.get("recommend", 0),
            "needs_repair": recommendation_counts.get("needs_repair", 0),
            "reject": recommendation_counts.get("reject", 0),
        },
        "group_counts_by_next_operator_action": dict(action_counts),
        "candidate_order": [entry["product_id"] for entry in entries],
        "next_batch_product_ids": next_batch,
        "top_repair_tasks": _top_repair_tasks(entries),
        "queues": {
            "recommend": queues.get("recommend", []),
            "needs_repair": queues.get("needs_repair", []),
            "reject": queues.get("reject", []),
        },
    }
