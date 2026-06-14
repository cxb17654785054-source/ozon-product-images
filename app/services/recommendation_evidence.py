# -*- coding: utf-8 -*-
"""Deterministic operator recommendation evidence for local listing packages."""
from __future__ import annotations

from typing import Any


REPAIR_ACTIONS = {
    "ozon_review_count_missing": {
        "action": "collect_review_rating_evidence",
        "reason": "Ozon review count is missing from local evidence.",
    },
    "ozon_rating_missing": {
        "action": "collect_review_rating_evidence",
        "reason": "Ozon rating is missing from local evidence.",
    },
    "ozon_search_volume_missing": {
        "action": "collect_market_evidence",
        "reason": "Ozon search volume is missing from local evidence.",
    },
    "ozon_competition_missing": {
        "action": "collect_market_evidence",
        "reason": "Ozon competition count is missing from local evidence.",
    },
    "profit_model_logistics_missing": {
        "action": "fill_logistics_cost",
        "reason": "Logistics cost is required before profit approval.",
    },
}


def _as_number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _unique_dicts(items: list[dict]) -> list[dict]:
    seen = set()
    result = []
    for item in items:
        key = (item.get("code"), item.get("action"))
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _collect_blocker_codes(package: dict) -> list[str]:
    codes: list[str] = []
    for key in (
        "risk_score_evidence",
        "blue_ocean_evidence",
        "ozon_review_risk_evidence",
        "profit_model_evidence",
        "ozon_search_volume_evidence",
        "ozon_competition_evidence",
        "ozon_price_band_evidence",
        "content_difficulty_evidence",
        "cost_evidence",
        "sku_stability_evidence",
        "supplier_stability_evidence",
    ):
        evidence = package.get(key) or {}
        for code in evidence.get("blocker_codes") or []:
            if code not in codes:
                codes.append(str(code))
    return codes


def _reject_reasons(package: dict, blocker_codes: list[str]) -> list[dict]:
    reasons: list[dict] = []
    if any("ozon_review_risk" in code for code in blocker_codes):
        reasons.append(
            {
                "code": "ozon_review_risk_failed",
                "severity": "blocker",
                "summary": "Ozon review moat or missing review evidence blocks the candidate.",
            }
        )
    risk = package.get("risk_score_evidence") or {}
    for source in risk.get("primary_risk_sources") or []:
        code = str(source)
        reasons.append(
            {
                "code": code,
                "severity": "blocker",
                "summary": f"Primary risk source: {code}.",
            }
        )

    gates = package.get("gates") or {}
    for gate, passed in gates.items():
        if not passed and len(reasons) < 5:
            reasons.append(
                {
                    "code": f"{gate}_gate_failed",
                    "severity": "blocker",
                    "summary": f"Gate failed: {gate}.",
                }
            )
    return _unique_dicts(reasons)[:5]


def _recommend_reasons(package: dict) -> list[dict]:
    market = package.get("market_evidence") or {}
    profit = package.get("profit_model_evidence") or package.get("profit_evidence") or {}
    blue_ocean = package.get("blue_ocean_evidence") or {}
    risk = package.get("risk_score_evidence") or {}
    reasons = [
        {
            "code": "market_demand_supported",
            "summary": f"Ozon search count is {market.get('search_count', 0)}.",
        },
        {
            "code": "competition_acceptable",
            "summary": f"Ozon seller count is {market.get('seller_count', 0)}.",
        },
        {
            "code": "profit_model_supported",
            "summary": f"Profit model score is {profit.get('score', 0)}.",
        },
        {
            "code": "blue_ocean_supported",
            "summary": f"Blue ocean band is {blue_ocean.get('blue_ocean_band', 'unknown')}.",
        },
        {
            "code": "risk_band_acceptable",
            "summary": f"Risk band is {risk.get('risk_band', 'unknown')}.",
        },
    ]
    return [reason for reason in reasons if reason["summary"]][:5]


def _repair_suggestions(package: dict, blocker_codes: list[str]) -> list[dict]:
    suggestions = [REPAIR_ACTIONS[code] for code in blocker_codes if code in REPAIR_ACTIONS]
    market = package.get("market_evidence") or {}
    avg_review_count = _as_number(market.get("avg_review_count"))
    review_evidence_missing = any(code in {"ozon_review_count_missing", "ozon_rating_missing"} for code in blocker_codes)
    if avg_review_count >= 1000 or (
        not review_evidence_missing and any("review" in code and "missing" not in code for code in blocker_codes)
    ):
        suggestions.append(
            {
                "action": "replace_market_keyword_or_candidate",
                "reason": "Review moat is too high for a low-risk first listing candidate.",
            }
        )
    if not suggestions and blocker_codes:
        suggestions.append(
            {
                "action": "operator_manual_review",
                "reason": "Review blocker codes and decide whether to repair or reject.",
            }
        )
    return _unique_dicts(suggestions)[:5]


def build_recommendation_evidence(package: dict) -> dict:
    """Build sortable recommendation evidence without network or AI calls."""
    blocker_codes = _collect_blocker_codes(package)
    repair_suggestions = _repair_suggestions(package, blocker_codes)
    reject_reasons = _reject_reasons(package, blocker_codes) if blocker_codes or package.get("blockers") else []

    if package.get("ready_for_preflight"):
        recommendation = "recommend"
        next_action = "run_guarded_preflight"
        reject_reasons = []
        repair_suggestions = []
    elif any(item.get("action") == "replace_market_keyword_or_candidate" for item in repair_suggestions):
        recommendation = "reject"
        next_action = "reject_candidate"
    elif repair_suggestions:
        recommendation = "needs_repair"
        next_action = "collect_missing_evidence"
    else:
        recommendation = "needs_repair"
        next_action = "operator_manual_review"

    return {
        "recommendation": recommendation,
        "top_recommend_reasons": _recommend_reasons(package) if recommendation == "recommend" else [],
        "top_reject_reasons": reject_reasons,
        "repair_suggestions": repair_suggestions,
        "next_operator_action": next_action,
        "blocker_codes": blocker_codes,
    }
