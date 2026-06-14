"""Explainable Ozon search-volume scoring from local market evidence."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.config import Settings, settings


@dataclass(frozen=True)
class OzonSearchVolumeThresholds:
    strong_search_count: int
    minimum_search_count: int
    strong_score: int
    acceptable_score: int
    weak_score: int
    missing_source_penalty: int

    @classmethod
    def from_settings(cls, config: Settings = settings) -> "OzonSearchVolumeThresholds":
        return cls(
            strong_search_count=config.ozon_search_volume_strong_search_count,
            minimum_search_count=config.ozon_search_volume_minimum_search_count,
            strong_score=config.ozon_search_volume_strong_score,
            acceptable_score=config.ozon_search_volume_acceptable_score,
            weak_score=config.ozon_search_volume_weak_score,
            missing_source_penalty=config.ozon_search_volume_missing_source_penalty,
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


def score_ozon_search_volume(
    market_evidence: dict,
    thresholds: OzonSearchVolumeThresholds | None = None,
) -> dict:
    """Score keyword search volume without network calls or write operations."""
    limits = thresholds or OzonSearchVolumeThresholds.from_settings()
    keyword = str(market_evidence.get("keyword") or "").strip()
    search_count = _positive_int(market_evidence.get("search_count"))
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

    if search_count <= 0 or "search_count" in missing_fields:
        block("ozon_search_count_missing", "Ozon search count is missing from local market evidence.")
        band = "missing"
        score = 0
    elif search_count < limits.minimum_search_count:
        block(
            "ozon_search_volume_below_configured_minimum",
            f"Ozon search count {search_count} is below configured minimum {limits.minimum_search_count}.",
        )
        band = "weak"
        score = limits.weak_score
    elif search_count >= limits.strong_search_count:
        band = "strong"
        score = limits.strong_score
    else:
        band = "acceptable"
        score = limits.acceptable_score

    if not blocker_codes and (topvisor_only or not has_ozon_source):
        warn(
            "ozon_search_volume_source_not_ozon",
            "Search volume is not backed by an Ozon market evidence source; verify before listing.",
        )
        score = max(0, score - limits.missing_source_penalty)

    return {
        "passed": not blocker_codes,
        "score": score,
        "keyword": keyword,
        "search_count": search_count,
        "search_volume_band": band,
        "data_sources": data_sources,
        "missing_fields": missing_fields,
        "thresholds": asdict(limits),
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
