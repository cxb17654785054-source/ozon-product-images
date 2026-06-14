"""Explainable Ozon competition scoring from local market evidence."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.config import Settings, settings


@dataclass(frozen=True)
class OzonCompetitionThresholds:
    low_competition_seller_count: int
    max_seller_count: int
    low_competition_score: int
    acceptable_score: int
    saturated_score: int
    missing_source_penalty: int

    @classmethod
    def from_settings(cls, config: Settings = settings) -> "OzonCompetitionThresholds":
        return cls(
            low_competition_seller_count=config.ozon_competition_low_seller_count,
            max_seller_count=config.ozon_competition_max_seller_count,
            low_competition_score=config.ozon_competition_low_competition_score,
            acceptable_score=config.ozon_competition_acceptable_score,
            saturated_score=config.ozon_competition_saturated_score,
            missing_source_penalty=config.ozon_competition_missing_source_penalty,
        )


def _positive_int(value: Any) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _as_sources(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if value in (None, ""):
        return []
    return [str(value)]


def score_ozon_competition(
    market_evidence: dict,
    thresholds: OzonCompetitionThresholds | None = None,
) -> dict:
    """Score Ozon seller-count competition without network calls or write operations."""
    limits = thresholds or OzonCompetitionThresholds.from_settings()
    keyword = str(market_evidence.get("keyword") or "").strip()
    seller_count = _positive_int(market_evidence.get("seller_count"))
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

    if seller_count <= 0 or "seller_count" in missing_fields:
        block("ozon_seller_count_missing", "Ozon seller count is missing from local market evidence.")
        band = "missing"
        score = 0
    elif seller_count > limits.max_seller_count:
        block(
            "ozon_competition_above_configured_maximum",
            f"Ozon seller count {seller_count} is above configured maximum {limits.max_seller_count}.",
        )
        band = "saturated"
        score = limits.saturated_score
    elif seller_count <= limits.low_competition_seller_count:
        band = "low"
        score = limits.low_competition_score
    else:
        band = "acceptable"
        score = limits.acceptable_score

    if not blocker_codes and (topvisor_only or not has_ozon_source):
        warn(
            "ozon_competition_source_not_ozon",
            "Seller count is not backed by an Ozon market evidence source; verify before listing.",
        )
        score = max(0, score - limits.missing_source_penalty)

    return {
        "passed": not blocker_codes,
        "score": score,
        "keyword": keyword,
        "seller_count": seller_count,
        "competition_band": band,
        "data_sources": data_sources,
        "missing_fields": missing_fields,
        "thresholds": asdict(limits),
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
