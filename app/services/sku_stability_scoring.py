"""Deterministic SKU stability scoring from collected SQLite facts."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

from app.config import Settings, settings
from app.models.collected_product import CollectedProduct


@dataclass(frozen=True)
class SkuStabilityThresholds:
    full_evidence_score: int
    base_price_fallback_score: int
    price_spread_warning_ratio: float
    warning_penalty: int

    @classmethod
    def from_settings(cls, config: Settings = settings) -> "SkuStabilityThresholds":
        return cls(
            full_evidence_score=config.sku_stability_full_evidence_score,
            base_price_fallback_score=config.sku_stability_base_price_fallback_score,
            price_spread_warning_ratio=config.sku_stability_price_spread_warning_ratio,
            warning_penalty=config.sku_stability_warning_penalty,
        )


def _load_list(value: Any) -> list:
    if isinstance(value, list):
        return value
    if value in (None, ""):
        return []
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return []
    return parsed if isinstance(parsed, list) else []


def _positive_number(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if number > 0 else 0.0


def _valid_prices(values: list) -> list[float]:
    prices = [_positive_number(value) for value in values]
    return prices if all(prices) else []


def score_sku_stability(
    product: CollectedProduct,
    thresholds: SkuStabilityThresholds | None = None,
) -> dict:
    """Score collected SKU facts without external calls or writes."""
    limits = thresholds or SkuStabilityThresholds.from_settings()
    options = _load_list(product.sku_options)
    raw_prices = _load_list(product.sku_prices)
    prices = _valid_prices(raw_prices)
    yinliu_flags = _load_list(product.sku_yinliu_flags)
    selected_index = product.sku_selected_index
    effective_index = selected_index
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

    if product.needs_manual_selection:
        block("manual_sku_selection_required", "Collected SKU facts require manual operator selection.")

    if len(options) != len(raw_prices):
        block("sku_option_price_count_mismatch", "SKU option and price counts do not match.")
    elif raw_prices and not prices:
        block("invalid_sku_prices", "SKU prices must all be positive numbers.")

    if len(options) > 1 and selected_index is None:
        block("multi_sku_selection_required", "Multi-SKU products require an explicit selected SKU.")
    elif len(options) == 1 and selected_index is None:
        effective_index = 0

    if effective_index is not None and not 0 <= effective_index < len(options):
        block("selected_sku_index_out_of_range", "Selected SKU index is outside the collected SKU options.")

    base_price = _positive_number(product.price_cny)
    if not options and not raw_prices:
        if base_price:
            warn("sku_details_missing_using_base_price", "SKU details are missing; base purchase price is used.")
        else:
            block("sku_evidence_missing", "SKU details and base purchase price are both missing.")

    selected_price = prices[effective_index] if prices and effective_index is not None and effective_index < len(prices) else 0.0
    selected_name = str(options[effective_index]) if options and effective_index is not None and effective_index < len(options) else ""
    max_to_min_ratio = round(max(prices) / min(prices), 2) if prices else 0.0

    if max_to_min_ratio > limits.price_spread_warning_ratio:
        warn("sku_price_spread_high", "SKU price spread is high and needs operator review.")

    yinliu_count = sum(1 for flag in yinliu_flags if flag is True)
    if yinliu_count:
        warn("yinliu_sku_detected", "Collected SKU facts contain low-price traffic SKUs.")

    if selected_name and product.main_sku_name and selected_name != product.main_sku_name:
        warn("selected_main_sku_name_mismatch", "Selected SKU name differs from the collected main SKU name.")

    if blocker_codes:
        score = 0
    elif not options:
        score = limits.base_price_fallback_score
    else:
        score = max(0, limits.full_evidence_score - limits.warning_penalty * len(warning_codes))

    return {
        "passed": not blocker_codes,
        "score": score,
        "sku_count": len(options),
        "selected_index": effective_index,
        "selected_name": selected_name,
        "selected_price_cny": round(selected_price or base_price, 2),
        "max_to_min_price_ratio": max_to_min_ratio,
        "yinliu_sku_count": yinliu_count,
        "thresholds": asdict(limits),
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
