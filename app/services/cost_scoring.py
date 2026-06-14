"""Explainable, local-only scoring for collected 1688 purchase costs."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.config import Settings, settings
from app.models.collected_product import CollectedProduct


@dataclass(frozen=True)
class CostScoringThresholds:
    """Configured bounds and scores for evaluating local purchase-cost facts."""

    min_plausible_cny: float
    max_plausible_cny: float
    selected_sku_score: int
    base_price_score: int
    range_mismatch_penalty: int

    def __post_init__(self) -> None:
        if self.min_plausible_cny <= 0:
            raise ValueError("min_plausible_cny must be positive")
        if self.max_plausible_cny <= self.min_plausible_cny:
            raise ValueError("max_plausible_cny must be greater than min_plausible_cny")
        scores = [self.selected_sku_score, self.base_price_score, self.range_mismatch_penalty]
        if not all(0 <= score <= 100 for score in scores):
            raise ValueError("cost scores must be between 0 and 100")

    @classmethod
    def from_settings(cls, configured: Settings) -> "CostScoringThresholds":
        return cls(
            min_plausible_cny=configured.cost_score_min_plausible_cny,
            max_plausible_cny=configured.cost_score_max_plausible_cny,
            selected_sku_score=configured.cost_score_selected_sku_score,
            base_price_score=configured.cost_score_base_price_score,
            range_mismatch_penalty=configured.cost_score_range_mismatch_penalty,
        )


def _positive_number(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if number > 0 else 0.0


def _sku_prices(value: Any) -> list[float]:
    if isinstance(value, list):
        raw_prices = value
    else:
        try:
            raw_prices = json.loads(value or "[]")
        except (TypeError, json.JSONDecodeError):
            return []
    if not isinstance(raw_prices, list):
        return []
    return [_positive_number(item) for item in raw_prices]


def _select_purchase_price(product: CollectedProduct) -> tuple[float, str]:
    selected_index = product.sku_selected_index
    main_sku_price = _positive_number(product.main_sku_price)
    if selected_index is not None and main_sku_price:
        return main_sku_price, "main_sku_price"

    prices = _sku_prices(product.sku_prices)
    if selected_index is not None and 0 <= selected_index < len(prices) and prices[selected_index]:
        return prices[selected_index], "sku_prices[selected_index]"

    return _positive_number(product.price_cny), "price_cny"


def score_1688_cost(
    product: CollectedProduct,
    thresholds: CostScoringThresholds | None = None,
) -> dict:
    """Score locally collected purchase-cost evidence without network or write operations."""
    configured = thresholds or CostScoringThresholds.from_settings(settings)
    purchase_price_cny, source = _select_purchase_price(product)
    blockers = []
    blocker_codes = []
    warnings = []
    warning_codes = []
    price_range_min = _positive_number(product.price_range_min)
    price_range_max = _positive_number(product.price_range_max)

    if purchase_price_cny <= 0:
        blocker_codes.append("missing_purchase_cost")
        blockers.append("1688 purchase cost is missing: a positive collected price is required.")
    elif purchase_price_cny < configured.min_plausible_cny:
        blocker_codes.append("purchase_cost_below_configured_minimum")
        blockers.append(
            f"1688 purchase cost {purchase_price_cny:g} CNY is below configured minimum "
            f"{configured.min_plausible_cny:g} CNY."
        )
    elif purchase_price_cny > configured.max_plausible_cny:
        blocker_codes.append("purchase_cost_above_configured_maximum")
        blockers.append(
            f"1688 purchase cost {purchase_price_cny:g} CNY is above configured maximum "
            f"{configured.max_plausible_cny:g} CNY."
        )

    outside_collected_range = (
        purchase_price_cny > 0
        and price_range_min > 0
        and price_range_max > 0
        and not price_range_min <= purchase_price_cny <= price_range_max
    )
    if outside_collected_range:
        warning_codes.append("purchase_cost_outside_collected_range")
        warnings.append(
            f"Selected 1688 purchase cost {purchase_price_cny:g} CNY is outside collected range "
            f"{price_range_min:g}..{price_range_max:g} CNY; verify the selected SKU before listing."
        )

    uses_selected_sku = source != "price_cny"
    base_score = configured.selected_sku_score if uses_selected_sku else configured.base_price_score
    score = max(0, base_score - configured.range_mismatch_penalty) if warnings else base_score
    return {
        "passed": not blockers,
        "score": score if not blockers else 0,
        "purchase_price_cny": round(purchase_price_cny, 2),
        "selected_price_source": source,
        "price_range_cny": {
            "min": round(price_range_min, 2),
            "max": round(price_range_max, 2),
        },
        "thresholds": {
            "min_plausible_cny": configured.min_plausible_cny,
            "max_plausible_cny": configured.max_plausible_cny,
        },
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
