# -*- coding: utf-8 -*-
"""Professional operator acceptance matrix for real collected products.

The report is intentionally strict: it records missing evidence as blockers
instead of treating a runnable pipeline as a completed listing workflow.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterable

from app.models.collected_product import CollectedProduct
from app.services.candidate_queue import build_candidate_queue
from app.services.listing_preflight import audit_listing_payload, build_listing_payload
from app.services.pre_listing_optimization import build_pre_listing_optimization_package

REQUIRED_SAMPLE_COUNT = 12
MARKET_FIELDS = {
    "keyword",
    "search_count",
    "seller_count",
    "conversion_rate",
    "market_avg_price",
    "data_source",
    "avg_review_count",
    "avg_reviews",
    "review_count",
    "reviews_count",
    "avg_rating",
    "rating",
}
PROFIT_FIELDS = {"sell_price", "profit_rub", "margin_rate", "cost_breakdown"}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _failed_gates(gates: dict) -> list[str]:
    return [name for name, passed in gates.items() if not passed]


def _scenario_from_package(package: dict) -> str:
    gates = package.get("gates") or {}
    if package.get("ready_for_preflight"):
        return "good"
    if not gates.get("market_evidence", False):
        return "needs_market_data"
    if not gates.get("competition", False):
        return "red_ocean"
    if not gates.get("profit", False):
        return "low_profit"
    if not gates.get("logistics", False):
        return "logistics_risk"
    if not gates.get("content", False) or not gates.get("image_plan", False):
        return "content_or_image_hard"
    return "operator_reject"


def _operator_verdict(package: dict) -> str:
    if package.get("ready_for_preflight"):
        return "operator_accept"
    scenario = _scenario_from_package(package)
    if scenario == "needs_market_data":
        return "operator_needs_more_data"
    return "operator_reject"


def _confidence_score(package: dict, preflight_report: dict | None) -> float:
    market = package.get("market_evidence") or {}
    profit = package.get("profit_evidence") or {}
    score = 0.0
    score += min(float(market.get("search_count") or 0) / 100.0, 40.0)
    score += max(0.0, 25.0 - min(float(market.get("seller_count") or 0) / 5.0, 25.0))
    score += min(float(market.get("conversion_rate") or 0) * 4.0, 15.0)
    score += min(float(profit.get("margin_rate") or 0) / 2.0, 15.0)
    if preflight_report:
        score += min(float(preflight_report.get("score") or 0) / 20.0, 5.0)
    return round(score, 2)


def _build_preflight_preview(product: CollectedProduct, package: dict) -> dict | None:
    if not package.get("ready_for_preflight"):
        return None
    payload = build_listing_payload(product, use_ai_enrichment=False)
    report = audit_listing_payload(product, payload)
    return {
        "payload": payload,
        "report": report,
        "payload_has_stock_or_warehouse": any(
            key in json.dumps(payload, ensure_ascii=False).lower()
            for key in ("stock", "warehouse", "warehouse_id")
        ),
    }


def _item_report(product: CollectedProduct) -> dict:
    package = build_pre_listing_optimization_package(product)
    preflight = _build_preflight_preview(product, package)
    preflight_report = preflight["report"] if preflight else None
    ready_for_guarded_dry_run = bool(
        package.get("ready_for_preflight")
        and preflight_report
        and preflight_report.get("ready_for_high_quality_submit")
        and not preflight.get("payload_has_stock_or_warehouse")
    )

    return {
        "product_id": product.id,
        "name": product.name,
        "url_1688": product.url_1688,
        "system_verdict": product.verdict,
        "operator_verdict": _operator_verdict(package),
        "scenario": _scenario_from_package(package),
        "diff_classification": package.get("diff_classification"),
        "failed_gates": _failed_gates(package.get("gates") or {}),
        "blockers": package.get("blockers") or [],
        "recommendation_evidence": package.get("recommendation_evidence") or {},
        "operational_package": package,
        "payload_preview": preflight["payload"] if preflight else None,
        "preflight_report": preflight_report,
        "ready_for_preflight": bool(package.get("ready_for_preflight")),
        "ready_for_guarded_dry_run": ready_for_guarded_dry_run,
        "confidence_score": _confidence_score(package, preflight_report),
    }


def _load_json(value: str | None, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def _product_key(product: CollectedProduct) -> str:
    return str(product.id or product.url_1688 or product.name)


def _find_override(product: CollectedProduct, evidence_overrides: dict | None) -> dict:
    if not evidence_overrides:
        return {}
    products = evidence_overrides.get("products", evidence_overrides)
    if not isinstance(products, dict):
        return {}
    for key in (str(product.id), product.url_1688, product.name):
        if key and isinstance(products.get(key), dict):
            return products[key]
    return {}


def _pipeline_step(product: CollectedProduct, step_number: int, name: str) -> dict:
    pipeline = _load_json(product.pipeline_result, {})
    if not isinstance(pipeline, dict):
        pipeline = {}
    steps = pipeline.setdefault("steps", [])
    if not isinstance(steps, list):
        steps = []
        pipeline["steps"] = steps
    target = None
    for step in steps:
        if isinstance(step, dict) and step.get("step") == step_number:
            target = step
            break
    if target is None:
        target = {"step": step_number, "name": name, "pass": True, "data": {}}
        steps.append(target)
    return pipeline, target


def _merge_market_evidence(product: CollectedProduct, override: dict) -> None:
    market = override.get("market_evidence") or {}
    if not isinstance(market, dict):
        return
    usable_market = {key: market[key] for key in MARKET_FIELDS if key in market}
    if not usable_market:
        return
    pipeline, target = _pipeline_step(product, 3, "Ozon market evidence")
    data = target.setdefault("data", {})
    if isinstance(data, dict):
        data.update(usable_market)
        if "market_avg_price" in usable_market:
            data.setdefault("avg_price_rub", usable_market["market_avg_price"])
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)


def _merge_profit_evidence(product: CollectedProduct, override: dict) -> None:
    profit = override.get("profit_evidence") or {}
    if not isinstance(profit, dict):
        return
    usable_profit = {key: profit[key] for key in PROFIT_FIELDS if key in profit}
    if not usable_profit:
        return
    pipeline, target = _pipeline_step(product, 4, "Profit evidence")
    data = target.setdefault("data", {})
    if isinstance(data, dict):
        data.update(usable_profit)
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)


def _apply_product_overrides(product: CollectedProduct, override: dict) -> CollectedProduct:
    if not override:
        return product
    for field in (
        "keyword_ru",
        "sell_price_rub",
        "shipping_fee",
        "weight_g",
        "length_cm",
        "width_cm",
        "height_cm",
        "title_ru_seo",
        "rich_description",
        "topic_tags",
        "ozon_category_id",
        "ozon_attributes",
        "verdict",
    ):
        if field in override:
            value = override[field]
            if field in {"topic_tags", "ozon_attributes"} and not isinstance(value, str):
                value = json.dumps(value, ensure_ascii=False)
            setattr(product, field, value)
    _merge_market_evidence(product, override)
    _merge_profit_evidence(product, override)
    return product


def build_operator_acceptance_report(products: Iterable[CollectedProduct], evidence_overrides: dict | None = None) -> dict:
    """Build the 12-sample professional operator acceptance report."""
    prepared = []
    override_count = 0
    for product in products:
        override = _find_override(product, evidence_overrides)
        if override:
            override_count += 1
        prepared.append(_apply_product_overrides(product, override))
    items = [_item_report(product) for product in prepared]
    sample_count = len(items)
    scenario_counts = Counter(item["scenario"] for item in items)
    diff_summary = Counter(item["diff_classification"] for item in items)
    ready_items = [item for item in items if item["ready_for_guarded_dry_run"]]
    highest = max(ready_items, key=lambda item: (item["confidence_score"], -int(item["product_id"] or 0)), default=None)

    global_blockers: list[str] = []
    if sample_count < REQUIRED_SAMPLE_COUNT:
        global_blockers.append("real_sample_count_below_12")
    if not any(item["scenario"] == "good" for item in items):
        global_blockers.append("no_operator_accepted_product")
    if not ready_items:
        global_blockers.append("no_guarded_dry_run_candidate")

    return {
        "generated_at": _utc_now(),
        "required_sample_count": REQUIRED_SAMPLE_COUNT,
        "sample_count": sample_count,
        "pass": sample_count >= REQUIRED_SAMPLE_COUNT and not global_blockers,
        "global_blockers": global_blockers,
        "scenario_counts": dict(scenario_counts),
        "diff_summary": dict(diff_summary),
        "ready_for_preflight_count": sum(1 for item in items if item["ready_for_preflight"]),
        "ready_for_guarded_dry_run_count": len(ready_items),
        "highest_confidence_product_id": highest["product_id"] if highest else None,
        "evidence_override_applied_count": override_count,
        "candidate_queue": build_candidate_queue(items),
        "items": items,
    }


def write_operator_acceptance_report(
    products: Iterable[CollectedProduct],
    output_path: Path,
    evidence_overrides: dict | None = None,
) -> dict:
    """Persist the operator acceptance report as UTF-8 JSON."""
    report = build_operator_acceptance_report(products, evidence_overrides=evidence_overrides)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def write_operator_acceptance_artifacts(
    products: Iterable[CollectedProduct],
    output_dir: Path,
    evidence_overrides: dict | None = None,
) -> dict:
    """Persist the report plus one artifact directory per sampled product."""
    report = build_operator_acceptance_report(products, evidence_overrides=evidence_overrides)
    output_dir.mkdir(parents=True, exist_ok=True)
    for item in report["items"]:
        product_dir = output_dir / f"product_{item['product_id']}"
        product_dir.mkdir(parents=True, exist_ok=True)
        (product_dir / "operational_package.json").write_text(
            json.dumps(item["operational_package"], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if item["preflight_report"]:
            (product_dir / "preflight_report.json").write_text(
                json.dumps(item["preflight_report"], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        payload = item.get("payload_preview")
        if payload:
            (product_dir / "payload_preview.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
    (output_dir / "operator_acceptance_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report
