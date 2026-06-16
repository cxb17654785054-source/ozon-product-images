"""Composite blue-ocean scoring from local pre-listing evidence."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from app.config import Settings, settings


@dataclass(frozen=True)
class BlueOceanThresholds:
    """Configured thresholds for the composite blue-ocean gate."""

    minimum_weighted_score: int
    strong_weighted_score: int
    max_content_difficulty_score: int
    high_content_difficulty_score: int
    high_content_difficulty_penalty: int
    strong_score: int
    acceptable_score: int
    weak_score: int

    def __post_init__(self) -> None:
        if self.minimum_weighted_score < 0 or self.strong_weighted_score < self.minimum_weighted_score:
            raise ValueError("blue ocean weighted-score thresholds must be ordered and non-negative")
        if self.max_content_difficulty_score < self.high_content_difficulty_score:
            raise ValueError("content difficulty thresholds must be ordered")
        scores = [self.strong_score, self.acceptable_score, self.weak_score]
        if not all(0 <= score <= 100 for score in scores):
            raise ValueError("blue ocean scores must be between 0 and 100")

    @classmethod
    def from_settings(cls, config: Settings = settings) -> "BlueOceanThresholds":
        return cls(
            minimum_weighted_score=config.blue_ocean_minimum_weighted_score,
            strong_weighted_score=config.blue_ocean_strong_weighted_score,
            max_content_difficulty_score=config.blue_ocean_max_content_difficulty_score,
            high_content_difficulty_score=config.blue_ocean_high_content_difficulty_score,
            high_content_difficulty_penalty=config.blue_ocean_high_content_difficulty_penalty,
            strong_score=config.blue_ocean_strong_score,
            acceptable_score=config.blue_ocean_acceptable_score,
            weak_score=config.blue_ocean_weak_score,
        )


WEIGHTS = {
    "ozon_search_volume": 0.25,
    "ozon_competition": 0.20,
    "ozon_price_band": 0.15,
    "ozon_review_risk": 0.15,
    "profit_model": 0.20,
    "content_difficulty": 0.05,
}


REQUIRED_COMPONENTS = (
    "ozon_search_volume",
    "ozon_competition",
    "ozon_price_band",
    "ozon_review_risk",
    "profit_model",
    "content_difficulty",
)

SOFT_MARKET_COMPONENTS = {
    "ozon_search_volume",
    "ozon_competition",
    "ozon_price_band",
    "ozon_review_risk",
}


def _score(component: dict) -> int:
    try:
        value = int(round(float(component.get("score", 0))))
    except (TypeError, ValueError):
        return 0
    return min(100, max(0, value))


def _passed(component: dict) -> bool:
    return bool(component.get("passed"))


def score_blue_ocean(
    component_evidence: dict,
    thresholds: BlueOceanThresholds | None = None,
) -> dict:
    """Score whether a local candidate is an explainable blue-ocean opportunity."""
    limits = thresholds or BlueOceanThresholds.from_settings()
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

    components = {name: component_evidence.get(name) or {} for name in REQUIRED_COMPONENTS}
    for name in REQUIRED_COMPONENTS:
        if not _passed(components[name]):
            if name in SOFT_MARKET_COMPONENTS:
                warn(f"blue_ocean_{name}_failed", f"Blue ocean component {name} needs operator market review.")
            else:
                block(f"blue_ocean_{name}_failed", f"Blue ocean component {name} did not pass its local gate.")

    content_difficulty_score = _score(components["content_difficulty"])
    if content_difficulty_score > limits.max_content_difficulty_score:
        if "blue_ocean_content_difficulty_failed" not in blocker_codes:
            block(
                "blue_ocean_content_difficulty_failed",
                (
                    f"Content difficulty {content_difficulty_score} is above configured maximum "
                    f"{limits.max_content_difficulty_score}."
                ),
            )
    elif content_difficulty_score >= limits.high_content_difficulty_score:
        warn(
            "blue_ocean_content_difficulty_high",
            f"Content difficulty {content_difficulty_score} needs extra operator review before scaling.",
        )

    component_scores = {
        "ozon_search_volume": _score(components["ozon_search_volume"]),
        "ozon_competition": _score(components["ozon_competition"]),
        "ozon_price_band": _score(components["ozon_price_band"]),
        "ozon_review_risk": _score(components["ozon_review_risk"]),
        "profit_model": _score(components["profit_model"]),
        "content_difficulty": max(0, 100 - content_difficulty_score),
    }
    weighted_score = round(sum(component_scores[name] * WEIGHTS[name] for name in WEIGHTS))
    if "blue_ocean_content_difficulty_high" in warning_codes:
        weighted_score = max(0, weighted_score - round(limits.high_content_difficulty_penalty / 2))

    if not blocker_codes and weighted_score < limits.minimum_weighted_score:
        warn(
            "blue_ocean_weighted_score_below_configured_minimum",
            (
                f"Blue ocean weighted score {weighted_score} is below configured minimum "
                f"{limits.minimum_weighted_score}."
            ),
        )

    if blocker_codes:
        band = "blocked"
        score = limits.weak_score
    elif warning_codes and weighted_score < limits.minimum_weighted_score:
        band = "weak"
        score = weighted_score
    elif weighted_score >= limits.strong_weighted_score:
        band = "strong"
        score = limits.strong_score
    else:
        band = "acceptable"
        score = limits.acceptable_score

    return {
        "passed": not blocker_codes,
        "score": weighted_score if not blocker_codes else score,
        "blue_ocean_band": band,
        "component_scores": component_scores,
        "weights": WEIGHTS,
        "content_difficulty": components["content_difficulty"],
        "thresholds": asdict(limits),
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
