"""Explainable Ozon review-count and rating risk scoring from local market evidence."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.config import Settings, settings


PUBLIC_REVIEW_SOURCE = "public_ozon_scrape"


@dataclass(frozen=True)
class OzonReviewRiskThresholds:
    max_average_review_count: int
    high_review_count: int
    strong_rating_pressure: float
    acceptable_rating_pressure: float
    opportunity_rating_ceiling: float
    low_risk_score: int
    acceptable_score: int
    high_risk_score: int
    missing_source_penalty: int
    public_min_sample_size: int
    missing_evidence_mode: str

    @classmethod
    def from_settings(cls, config: Settings = settings) -> "OzonReviewRiskThresholds":
        return cls(
            max_average_review_count=config.ozon_review_risk_max_average_review_count,
            high_review_count=config.ozon_review_risk_high_review_count,
            strong_rating_pressure=config.ozon_review_risk_strong_rating_pressure,
            acceptable_rating_pressure=config.ozon_review_risk_acceptable_rating_pressure,
            opportunity_rating_ceiling=config.ozon_review_risk_opportunity_rating_ceiling,
            low_risk_score=config.ozon_review_risk_low_risk_score,
            acceptable_score=config.ozon_review_risk_acceptable_score,
            high_risk_score=config.ozon_review_risk_high_risk_score,
            missing_source_penalty=config.ozon_review_risk_missing_source_penalty,
            public_min_sample_size=config.ozon_review_risk_public_min_sample_size,
            missing_evidence_mode=config.ozon_review_risk_missing_evidence_mode,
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


def _first_positive(*values: Any) -> float:
    for value in values:
        number = _positive_number(value)
        if number > 0:
            return number
    return 0.0


def _public_review_urls(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def score_ozon_review_risk(
    market_evidence: dict,
    thresholds: OzonReviewRiskThresholds | None = None,
) -> dict:
    """Score local Ozon review moat and rating pressure without network calls or writes."""
    limits = thresholds or OzonReviewRiskThresholds.from_settings()
    keyword = str(market_evidence.get("keyword") or "").strip()
    avg_review_count = _first_positive(
        market_evidence.get("avg_review_count"),
        market_evidence.get("avg_reviews"),
        market_evidence.get("review_count"),
        market_evidence.get("reviews_count"),
    )
    avg_rating = _first_positive(market_evidence.get("avg_rating"), market_evidence.get("rating"))
    data_sources = _as_sources(market_evidence.get("data_sources"))
    missing_fields = [str(item) for item in market_evidence.get("missing_fields") or []]
    review_rating_source = str(market_evidence.get("review_rating_source") or "").strip()
    review_rating_sample_size = round(_positive_number(market_evidence.get("review_rating_sample_size")))
    review_rating_scraped_at = str(market_evidence.get("review_rating_scraped_at") or "").strip()
    review_rating_urls = _public_review_urls(market_evidence.get("review_rating_urls"))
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

    def evidence_gap(code: str, message: str) -> None:
        if limits.missing_evidence_mode == "block":
            block(code, message)
            return
        warn(code, message)

    if avg_review_count <= 0 or any(item in missing_fields for item in ("avg_review_count", "avg_reviews", "review_count")):
        evidence_gap("ozon_review_count_missing", "Ozon review count is missing from local market evidence.")
    if avg_rating <= 0 or any(item in missing_fields for item in ("avg_rating", "rating")):
        evidence_gap("ozon_rating_missing", "Ozon rating is missing from local market evidence.")
    if review_rating_source == PUBLIC_REVIEW_SOURCE:
        if review_rating_sample_size < limits.public_min_sample_size:
            evidence_gap(
                "public_review_sample_too_small",
                f"Public Ozon review/rating evidence must include at least {limits.public_min_sample_size} products.",
            )
        if not review_rating_scraped_at:
            evidence_gap("public_review_scraped_at_missing", "Public Ozon review/rating evidence is missing scraped timestamp.")
        if len(review_rating_urls) < limits.public_min_sample_size:
            evidence_gap(
                "public_review_urls_too_few",
                f"Public Ozon review/rating evidence must include at least {limits.public_min_sample_size} product URLs.",
            )

    if blocker_codes:
        band = "missing"
        score = 0
    elif avg_review_count <= 0 or avg_rating <= 0:
        band = "unknown_moat"
        score = max(0, limits.acceptable_score - limits.missing_source_penalty)
    elif avg_review_count > limits.max_average_review_count:
        block(
            "ozon_review_count_above_configured_maximum",
            (
                f"Ozon average review count {avg_review_count:.0f} is above configured maximum "
                f"{limits.max_average_review_count}."
            ),
        )
        band = "high_review_moat"
        score = limits.high_risk_score
    elif avg_review_count >= limits.high_review_count:
        band = "review_moat"
        score = limits.acceptable_score
        warn(
            "ozon_review_count_high",
            f"Ozon average review count {avg_review_count:.0f} means a longer review accumulation cycle.",
        )
    elif avg_rating >= limits.strong_rating_pressure:
        band = "rating_pressure"
        score = limits.acceptable_score
        warn(
            "ozon_competitor_rating_pressure_high",
            f"Ozon average rating {avg_rating:.1f} leaves little quality gap for a new listing.",
        )
    elif avg_rating <= limits.opportunity_rating_ceiling:
        band = "opportunity"
        score = limits.low_risk_score
        warn(
            "ozon_competitor_rating_low_opportunity",
            f"Ozon average rating {avg_rating:.1f} suggests a possible quality gap if product facts are stronger.",
        )
    elif avg_rating >= limits.acceptable_rating_pressure:
        band = "acceptable"
        score = limits.acceptable_score
    else:
        band = "low"
        score = limits.low_risk_score

    if not blocker_codes and (topvisor_only or not has_ozon_source):
        warn(
            "ozon_review_risk_source_not_ozon",
            "Review and rating evidence is not backed by an Ozon market evidence source; verify before listing.",
        )
        score = max(0, score - limits.missing_source_penalty)

    return {
        "passed": not blocker_codes,
        "score": score,
        "keyword": keyword,
        "avg_review_count": round(avg_review_count),
        "avg_rating": round(avg_rating, 2),
        "review_risk_band": band,
        "data_sources": data_sources,
        "missing_fields": missing_fields,
        "review_rating_source": review_rating_source,
        "review_rating_sample_size": review_rating_sample_size,
        "review_rating_scraped_at": review_rating_scraped_at,
        "review_rating_urls": review_rating_urls,
        "thresholds": asdict(limits),
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
