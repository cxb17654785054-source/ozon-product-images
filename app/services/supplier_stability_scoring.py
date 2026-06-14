"""Deterministic supplier stability scoring from collected 1688 facts."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlparse

from app.config import Settings, settings
from app.models.collected_product import CollectedProduct


@dataclass(frozen=True)
class SupplierStabilityThresholds:
    full_evidence_score: int
    limited_evidence_score: int
    min_sales_count: int
    min_store_age_years: int
    min_repurchase_rate: float
    min_service_score: float
    min_on_time_shipping_rate: float
    min_positive_review_rate: float
    warning_penalty: int

    @classmethod
    def from_settings(cls, config: Settings = settings) -> "SupplierStabilityThresholds":
        return cls(
            full_evidence_score=config.supplier_stability_full_evidence_score,
            limited_evidence_score=config.supplier_stability_limited_evidence_score,
            min_sales_count=config.supplier_stability_min_sales_count,
            min_store_age_years=config.supplier_stability_min_store_age_years,
            min_repurchase_rate=config.supplier_stability_min_repurchase_rate,
            min_service_score=config.supplier_stability_min_service_score,
            min_on_time_shipping_rate=config.supplier_stability_min_on_time_shipping_rate,
            min_positive_review_rate=config.supplier_stability_min_positive_review_rate,
            warning_penalty=config.supplier_stability_warning_penalty,
        )


HISTORY_PATTERNS = {
    "store_age_years": re.compile(r"商品入驻(\d+)年"),
    "repurchase_rate": re.compile(r"店铺回头率(\d+(?:\.\d+)?)%"),
    "service_score": re.compile(r"店铺服务分(\d+(?:\.\d+)?)分"),
    "on_time_shipping_rate": re.compile(r"准时发货率(\d+(?:\.\d+)?)%"),
    "positive_review_rate": re.compile(r"店铺好评率(\d+(?:\.\d+)?)\s*%"),
}


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _supplier_name(supplier: str) -> str:
    return re.split(r"关注客服|商品入驻|主营[：:]", supplier, maxsplit=1)[0].strip()


def _is_1688_detail_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and parsed.netloc.endswith("1688.com") and "/offer/" in parsed.path


def _history_metrics(supplier: str) -> dict[str, float | int]:
    metrics: dict[str, float | int] = {}
    for name, pattern in HISTORY_PATTERNS.items():
        match = pattern.search(supplier)
        if not match:
            continue
        value = float(match.group(1))
        metrics[name] = int(value) if name == "store_age_years" else value
    return metrics


def score_supplier_stability(
    product: CollectedProduct,
    thresholds: SupplierStabilityThresholds | None = None,
) -> dict:
    """Score supplier identity, link, sales, and collected shop-history evidence."""
    limits = thresholds or SupplierStabilityThresholds.from_settings()
    supplier = str(product.supplier or "").strip()
    url_1688 = str(product.url_1688 or "").strip()
    supplier_name = _supplier_name(supplier)
    sales_count = max(0, int(_number(product.sales_count)))
    metrics = _history_metrics(supplier)
    blockers: list[str] = []
    blocker_codes: list[str] = []
    warnings: list[str] = []
    warning_codes: list[str] = []

    def block(code: str, message: str) -> None:
        blocker_codes.append(code)
        blockers.append(message)

    def warn(code: str, message: str) -> None:
        warning_codes.append(code)
        warnings.append(message)

    if not supplier_name:
        block("supplier_identity_missing", "1688 supplier identity is missing.")
    if not _is_1688_detail_url(url_1688):
        block("supplier_1688_detail_url_invalid", "A valid 1688 detail URL is required for supplier review.")

    expected_metric_count = len(HISTORY_PATTERNS)
    history_is_complete = len(metrics) == expected_metric_count
    if not metrics:
        warn("supplier_history_metrics_missing", "Collected supplier shop-history metrics are missing.")
    elif not history_is_complete:
        warn("supplier_history_metrics_incomplete", "Collected supplier shop-history metrics are incomplete.")

    warning_rules = [
        ("supplier_sales_below_configured_minimum", sales_count, limits.min_sales_count, "1688 sales count"),
        (
            "supplier_store_age_below_configured_minimum",
            metrics.get("store_age_years"),
            limits.min_store_age_years,
            "supplier store age",
        ),
        (
            "supplier_repurchase_rate_below_configured_minimum",
            metrics.get("repurchase_rate"),
            limits.min_repurchase_rate,
            "supplier repurchase rate",
        ),
        (
            "supplier_service_score_below_configured_minimum",
            metrics.get("service_score"),
            limits.min_service_score,
            "supplier service score",
        ),
        (
            "supplier_on_time_shipping_rate_below_configured_minimum",
            metrics.get("on_time_shipping_rate"),
            limits.min_on_time_shipping_rate,
            "supplier on-time shipping rate",
        ),
        (
            "supplier_positive_review_rate_below_configured_minimum",
            metrics.get("positive_review_rate"),
            limits.min_positive_review_rate,
            "supplier positive-review rate",
        ),
    ]
    for code, actual, minimum, label in warning_rules:
        if actual is not None and actual < minimum:
            warn(code, f"Collected {label} {actual:g} is below configured minimum {minimum:g}.")

    if blocker_codes:
        score = 0
    else:
        base_score = limits.full_evidence_score if history_is_complete else limits.limited_evidence_score
        metric_warning_count = sum(code.endswith("_below_configured_minimum") for code in warning_codes)
        score = max(0, base_score - limits.warning_penalty * metric_warning_count)

    return {
        "passed": not blocker_codes,
        "score": score,
        "supplier_name": supplier_name,
        "url_1688": url_1688,
        "sales_count_1688": sales_count,
        "history_metrics": metrics,
        "thresholds": asdict(limits),
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
