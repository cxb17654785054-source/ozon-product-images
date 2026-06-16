"""Explainable Ozon price-band scoring from local market and pricing evidence."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.config import Settings, settings


@dataclass(frozen=True)
class OzonPriceBandThresholds:
    min_market_ratio: float
    max_market_ratio: float
    strong_min_ratio: float
    strong_max_ratio: float
    strong_score: int
    acceptable_score: int
    outlier_score: int
    missing_source_penalty: int

    @classmethod
    def from_settings(cls, config: Settings = settings) -> "OzonPriceBandThresholds":
        return cls(
            min_market_ratio=config.ozon_price_band_min_market_ratio,
            max_market_ratio=config.ozon_price_band_max_market_ratio,
            strong_min_ratio=config.ozon_price_band_strong_min_ratio,
            strong_max_ratio=config.ozon_price_band_strong_max_ratio,
            strong_score=config.ozon_price_band_strong_score,
            acceptable_score=config.ozon_price_band_acceptable_score,
            outlier_score=config.ozon_price_band_outlier_score,
            missing_source_penalty=config.ozon_price_band_missing_source_penalty,
        )


def _positive_number(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if number > 0 else 0.0


def _as_sources(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if value in (None, ""):
        return []
    return [str(value)]


def score_ozon_price_band(
    market_evidence: dict,
    profit_evidence: dict,
    thresholds: OzonPriceBandThresholds | None = None,
) -> dict:
    """Score planned Ozon price against local market average without writes or network calls."""
    limits = thresholds or OzonPriceBandThresholds.from_settings()
    keyword = str(market_evidence.get("keyword") or "").strip()
    market_avg_price = _positive_number(market_evidence.get("market_avg_price"))
    sell_price_rub = _positive_number(profit_evidence.get("sell_price_rub"))
    profit_rub = _positive_number(profit_evidence.get("profit_rub"))
    data_sources = _as_sources(market_evidence.get("data_sources"))
    missing_fields = [str(item) for item in market_evidence.get("missing_fields") or []]
    has_ozon_source = any("ozon" in source.lower() for source in data_sources)
    topvisor_only = bool(market_evidence.get("topvisor_only"))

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

    if market_avg_price <= 0 or "market_avg_price" in missing_fields:
        warn("ozon_market_avg_price_missing", "Ozon market average price is missing from local market evidence.")
    if sell_price_rub <= 0:
        block("ozon_sell_price_missing", "Local sell price is missing from pricing evidence.")

    if blocker_codes:
        ratio = 0.0
        band = "missing"
        score = 0
    elif market_avg_price <= 0 or "ozon_market_avg_price_missing" in warning_codes:
        ratio = 0.0
        band = "missing"
        score = 0
    else:
        ratio = round(sell_price_rub / market_avg_price, 2)
        if ratio < limits.min_market_ratio:
            warn(
                "ozon_price_below_configured_market_band",
                (
                    f"Ozon sell price {sell_price_rub:.0f} RUB is below configured market band "
                    f"{limits.min_market_ratio:.2f}x of average {market_avg_price:.0f} RUB."
                ),
            )
            band = "too_low"
            score = limits.outlier_score
        elif ratio > limits.max_market_ratio:
            warn(
                "ozon_price_above_configured_market_band",
                (
                    f"Ozon sell price {sell_price_rub:.0f} RUB is above configured market band "
                    f"{limits.max_market_ratio:.2f}x of average {market_avg_price:.0f} RUB."
                ),
            )
            band = "too_high"
            score = limits.outlier_score
        elif limits.strong_min_ratio <= ratio <= limits.strong_max_ratio:
            band = "strong"
            score = limits.strong_score
        else:
            band = "acceptable"
            score = limits.acceptable_score

    if not blocker_codes and (topvisor_only or not has_ozon_source):
        warn(
            "ozon_price_band_source_not_ozon",
            "Market average price is not backed by an Ozon market evidence source; verify before listing.",
        )
        score = max(0, score - limits.missing_source_penalty)

    return {
        "passed": not blocker_codes,
        "score": score,
        "keyword": keyword,
        "market_avg_price": round(market_avg_price),
        "sell_price_rub": round(sell_price_rub),
        "profit_rub": round(profit_rub, 2),
        "price_to_market_ratio": ratio,
        "price_band": band,
        "data_sources": data_sources,
        "missing_fields": missing_fields,
        "thresholds": asdict(limits),
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
