"""Explainable, local-only profit model for Ozon pre-listing decisions."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.config import Settings, settings
from app.models.collected_product import CollectedProduct


@dataclass(frozen=True)
class ProfitModelThresholds:
    """Configured profit thresholds and default cost assumptions."""

    min_margin_rate: float
    min_profit_rub: float
    strong_margin_rate: float
    exchange_rate_cny_rub: float
    default_return_rate: float
    default_exchange_loss_rate: float
    default_domestic_shipping_cny: float
    default_packaging_cost_cny: float
    default_commission_rate: float
    strong_score: int
    acceptable_score: int
    weak_score: int

    def __post_init__(self) -> None:
        if self.min_margin_rate < 0 or self.strong_margin_rate < self.min_margin_rate:
            raise ValueError("profit margin thresholds must be ordered and non-negative")
        if self.min_profit_rub < 0:
            raise ValueError("min_profit_rub must be non-negative")
        if self.exchange_rate_cny_rub <= 0:
            raise ValueError("exchange_rate_cny_rub must be positive")
        rates = [self.default_return_rate, self.default_exchange_loss_rate, self.default_commission_rate]
        if not all(0 <= rate <= 1 for rate in rates):
            raise ValueError("profit model rates must be between 0 and 1")
        costs = [self.default_domestic_shipping_cny, self.default_packaging_cost_cny]
        if not all(cost >= 0 for cost in costs):
            raise ValueError("default CNY costs must be non-negative")
        scores = [self.strong_score, self.acceptable_score, self.weak_score]
        if not all(0 <= score <= 100 for score in scores):
            raise ValueError("profit model scores must be between 0 and 100")

    @classmethod
    def from_settings(cls, config: Settings = settings) -> "ProfitModelThresholds":
        return cls(
            min_margin_rate=config.profit_model_min_margin_rate,
            min_profit_rub=config.profit_model_min_profit_rub,
            strong_margin_rate=config.profit_model_strong_margin_rate,
            exchange_rate_cny_rub=config.default_exchange_rate_cny_rub,
            default_return_rate=config.profit_model_default_return_rate,
            default_exchange_loss_rate=config.profit_model_default_exchange_loss_rate,
            default_domestic_shipping_cny=config.profit_model_default_domestic_shipping_cny,
            default_packaging_cost_cny=config.profit_model_default_packaging_cost_cny,
            default_commission_rate=config.profit_model_default_commission_rate,
            strong_score=config.profit_model_strong_score,
            acceptable_score=config.profit_model_acceptable_score,
            weak_score=config.profit_model_weak_score,
        )


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _positive_number(value: Any) -> float:
    number = _number(value)
    return number if number > 0 else 0.0


def _has_key(data: dict, *keys: str) -> bool:
    return any(key in data and data.get(key) not in (None, "") for key in keys)


def _first_positive(data: dict, *keys: str) -> float:
    for key in keys:
        value = _positive_number(data.get(key))
        if value:
            return value
    return 0.0


def _selected_purchase_price(product: CollectedProduct) -> tuple[float, str]:
    if product.sku_selected_index is not None and _positive_number(product.main_sku_price):
        return _positive_number(product.main_sku_price), "main_sku_price"
    return _positive_number(product.price_cny), "price_cny"


def _commission_rate_for_product(product: CollectedProduct, limits: ProfitModelThresholds) -> float:
    rates = settings.ozon_commission_rates or {}
    category = str(product.category or "").strip()
    return _positive_number(rates.get(category)) or limits.default_commission_rate


def score_profit_model(
    product: CollectedProduct,
    profit_evidence: dict,
    thresholds: ProfitModelThresholds | None = None,
) -> dict:
    """Calculate a local, explainable profit model without network calls or writes."""
    limits = thresholds or ProfitModelThresholds.from_settings()
    cost_breakdown = profit_evidence.get("cost_breakdown") or {}
    if not isinstance(cost_breakdown, dict):
        cost_breakdown = {}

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

    negative_keys = [
        key
        for key in (
            "purchase_cny",
            "logistics_cny",
            "logistics_rub",
            "domestic_shipping_cny",
            "packaging_cost_cny",
            "commission_rate",
            "return_rate",
            "exchange_loss_rate",
        )
        if key in cost_breakdown and _number(cost_breakdown.get(key)) < 0
    ]
    if negative_keys:
        block("profit_model_negative_cost_value", "Profit model cost facts cannot contain negative values.")

    sell_price_rub = _positive_number(profit_evidence.get("sell_price_rub")) or _positive_number(product.sell_price_rub)
    if sell_price_rub <= 0:
        block("profit_model_sell_price_missing", "Ozon sell price is required for profit modeling.")

    purchase_cny = _first_positive(cost_breakdown, "purchase_cny", "purchase_price_cny")
    purchase_source = "cost_breakdown"
    if purchase_cny <= 0:
        purchase_cny, purchase_source = _selected_purchase_price(product)
    if purchase_cny <= 0:
        block("profit_model_purchase_cost_missing", "1688 purchase cost is required for profit modeling.")

    logistics_cny = _first_positive(cost_breakdown, "logistics_cny", "international_logistics_cny")
    logistics_rub = _first_positive(cost_breakdown, "logistics_rub", "shipping_fee_rub")
    logistics_source = "cost_breakdown"
    if logistics_cny <= 0 and logistics_rub <= 0 and _positive_number(product.shipping_fee) > 0:
        logistics_rub = _positive_number(product.shipping_fee)
        logistics_source = "shipping_fee"
    if logistics_cny <= 0 and logistics_rub <= 0 and "profit_model_negative_cost_value" not in blocker_codes:
        block("profit_model_logistics_cost_missing", "Logistics cost is required for profit modeling.")

    commission_rate = _first_positive(cost_breakdown, "commission_rate")
    if not _has_key(cost_breakdown, "commission_rate"):
        commission_rate = _commission_rate_for_product(product, limits)
        warn("profit_model_default_commission_rate_used", "Commission rate was not provided; configured default was used.")

    return_rate = _first_positive(cost_breakdown, "return_rate")
    if not _has_key(cost_breakdown, "return_rate"):
        return_rate = limits.default_return_rate
        warn("profit_model_default_return_rate_used", "Return-loss rate was not provided; configured default was used.")

    exchange_loss_rate = _first_positive(cost_breakdown, "exchange_loss_rate")
    if not _has_key(cost_breakdown, "exchange_loss_rate"):
        exchange_loss_rate = limits.default_exchange_loss_rate
        warn("profit_model_default_exchange_loss_rate_used", "Exchange-loss rate was not provided; configured default was used.")

    domestic_shipping_cny = _first_positive(cost_breakdown, "domestic_shipping_cny")
    if not _has_key(cost_breakdown, "domestic_shipping_cny"):
        domestic_shipping_cny = limits.default_domestic_shipping_cny
        warn("profit_model_default_domestic_shipping_used", "Domestic shipping cost was not provided; configured default was used.")

    packaging_cost_cny = _first_positive(cost_breakdown, "packaging_cost_cny")
    if not _has_key(cost_breakdown, "packaging_cost_cny"):
        packaging_cost_cny = limits.default_packaging_cost_cny
        warn("profit_model_default_packaging_cost_used", "Packaging cost was not provided; configured default was used.")

    cny_cost_rub = (purchase_cny + logistics_cny + domestic_shipping_cny + packaging_cost_cny) * limits.exchange_rate_cny_rub
    purchase_cost_rub = purchase_cny * limits.exchange_rate_cny_rub
    logistics_cost_rub = logistics_rub or logistics_cny * limits.exchange_rate_cny_rub
    domestic_shipping_rub = domestic_shipping_cny * limits.exchange_rate_cny_rub
    packaging_cost_rub = packaging_cost_cny * limits.exchange_rate_cny_rub
    exchange_loss_rub = cny_cost_rub * exchange_loss_rate
    commission_rub = sell_price_rub * commission_rate
    return_loss_rub = sell_price_rub * return_rate

    total_cost_rub = (
        purchase_cost_rub
        + logistics_cost_rub
        + domestic_shipping_rub
        + packaging_cost_rub
        + exchange_loss_rub
        + commission_rub
        + return_loss_rub
    )
    profit_rub = sell_price_rub - total_cost_rub
    margin_rate = profit_rub / sell_price_rub * 100 if sell_price_rub > 0 else 0.0

    if not blocker_codes and profit_rub < limits.min_profit_rub:
        block(
            "profit_model_profit_below_configured_minimum",
            f"Profit {profit_rub:.2f} RUB is below configured minimum {limits.min_profit_rub:.2f} RUB.",
        )
    if not blocker_codes or "profit_model_profit_below_configured_minimum" in blocker_codes:
        if margin_rate < limits.min_margin_rate:
            block(
                "profit_model_margin_below_configured_minimum",
                f"Margin {margin_rate:.2f}% is below configured minimum {limits.min_margin_rate:.2f}%.",
            )

    passed = not blocker_codes
    if not passed and any(code in blocker_codes for code in {
        "profit_model_profit_below_configured_minimum",
        "profit_model_margin_below_configured_minimum",
    }):
        score = limits.weak_score
    elif passed and margin_rate >= limits.strong_margin_rate:
        score = limits.strong_score
    elif passed:
        score = limits.acceptable_score
    else:
        score = 0

    return {
        "passed": passed,
        "score": score,
        "sell_price_rub": round(sell_price_rub),
        "profit_rub": round(profit_rub, 2),
        "margin_rate": round(margin_rate, 2),
        "total_cost_rub": round(total_cost_rub, 2),
        "cost_breakdown": {
            "purchase_cost_rub": round(purchase_cost_rub, 2),
            "logistics_cost_rub": round(logistics_cost_rub, 2),
            "domestic_shipping_rub": round(domestic_shipping_rub, 2),
            "packaging_cost_rub": round(packaging_cost_rub, 2),
            "commission_rub": round(commission_rub, 2),
            "return_loss_rub": round(return_loss_rub, 2),
            "exchange_loss_rub": round(exchange_loss_rub, 2),
        },
        "cost_facts": {
            "purchase_cny": round(purchase_cny, 2),
            "purchase_source": purchase_source,
            "logistics_cny": round(logistics_cny, 2),
            "logistics_rub": round(logistics_rub, 2),
            "logistics_source": logistics_source,
            "domestic_shipping_cny": round(domestic_shipping_cny, 2),
            "packaging_cost_cny": round(packaging_cost_cny, 2),
            "commission_rate": round(commission_rate, 4),
            "return_rate": round(return_rate, 4),
            "exchange_loss_rate": round(exchange_loss_rate, 4),
        },
        "thresholds": asdict(limits),
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
