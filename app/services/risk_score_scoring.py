"""Composite operational risk scoring from local pre-listing evidence."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from app.config import Settings, settings


@dataclass(frozen=True)
class RiskScoreThresholds:
    """Configured thresholds for the composite operational risk gate."""

    low_risk_min_score: int
    medium_risk_min_score: int
    high_risk_min_score: int
    max_blocked_score: int
    evidence_gap_penalty: int
    warning_penalty: int

    def __post_init__(self) -> None:
        ordered = self.low_risk_min_score >= self.medium_risk_min_score >= self.high_risk_min_score
        if not ordered:
            raise ValueError("risk score thresholds must be ordered from low to high risk")
        scores = [
            self.low_risk_min_score,
            self.medium_risk_min_score,
            self.high_risk_min_score,
            self.max_blocked_score,
        ]
        if not all(0 <= score <= 100 for score in scores):
            raise ValueError("risk score thresholds must be between 0 and 100")
        if self.evidence_gap_penalty < 0 or self.warning_penalty < 0:
            raise ValueError("risk score penalties must be non-negative")

    @classmethod
    def from_settings(cls, config: Settings = settings) -> "RiskScoreThresholds":
        return cls(
            low_risk_min_score=config.risk_score_low_risk_min_score,
            medium_risk_min_score=config.risk_score_medium_risk_min_score,
            high_risk_min_score=config.risk_score_high_risk_min_score,
            max_blocked_score=config.risk_score_max_blocked_score,
            evidence_gap_penalty=config.risk_score_evidence_gap_penalty,
            warning_penalty=config.risk_score_warning_penalty,
        )


WEIGHTS = {
    "market_evidence": 0.08,
    "ozon_search_volume": 0.08,
    "ozon_competition": 0.08,
    "ozon_price_band": 0.07,
    "ozon_review_risk": 0.12,
    "profit_model": 0.14,
    "blue_ocean": 0.14,
    "content_difficulty": 0.09,
    "cost": 0.06,
    "sku_stability": 0.05,
    "supplier_stability": 0.05,
    "logistics": 0.03,
    "compliance": 0.01,
}

GATED_COMPONENTS = (
    "ozon_search_volume",
    "ozon_competition",
    "ozon_price_band",
    "ozon_review_risk",
    "profit_model",
    "blue_ocean",
    "cost",
    "sku_stability",
    "supplier_stability",
)

SOFT_MARKET_COMPONENTS = {
    "ozon_search_volume",
    "ozon_competition",
    "ozon_price_band",
    "ozon_review_risk",
}

SOFT_BLUE_OCEAN_BLOCKER_PREFIXES = tuple(
    f"blue_ocean_{name}_failed" for name in SOFT_MARKET_COMPONENTS
) + ("blue_ocean_weighted_score_below_configured_minimum",)


def _score(component: dict, default: int = 0) -> int:
    try:
        value = int(round(float(component.get("score", default))))
    except (TypeError, ValueError):
        return default
    return min(100, max(0, value))


def _codes(component: dict, key: str) -> list[str]:
    codes = component.get(key) or []
    return [str(code) for code in codes if str(code).strip()] if isinstance(codes, list) else []


def _passed(component: dict) -> bool:
    return bool(component.get("passed"))


def _blue_ocean_failure_is_market_only(component: dict) -> bool:
    codes = _codes(component, "blocker_codes")
    return bool(codes) and all(code.startswith(SOFT_BLUE_OCEAN_BLOCKER_PREFIXES) for code in codes)


def score_risk_score(component_evidence: dict, thresholds: RiskScoreThresholds | None = None) -> dict:
    """Score overall local operational risk without external calls or side effects."""
    limits = thresholds or RiskScoreThresholds.from_settings()
    blockers: list[str] = []
    blocker_codes: list[str] = []
    warnings: list[str] = []
    warning_codes: list[str] = []
    primary_risk_sources: list[str] = []

    def add_source(source: str) -> None:
        if source not in primary_risk_sources:
            primary_risk_sources.append(source)

    def block(code: str, message: str, source: str) -> None:
        if code not in blocker_codes:
            blocker_codes.append(code)
            blockers.append(message)
        add_source(source)

    def warn(code: str, message: str, source: str) -> None:
        if code not in warning_codes:
            warning_codes.append(code)
            warnings.append(message)
        add_source(source)

    market = component_evidence.get("market_evidence") or {}
    review_gaps = [
        field
        for field in market.get("missing_fields") or []
        if field in {"avg_review_count", "avg_rating"}
    ]
    core_gaps = list(market.get("core_missing_fields") or [])
    if review_gaps:
        warn(
            "risk_score_review_evidence_gap",
            "Review/rating evidence gap needs monitoring before scaling.",
            "review_evidence_gap",
        )
    if core_gaps:
        warn(
            "risk_score_core_market_evidence_gap",
            "Core Ozon market evidence gap needs operator market review.",
            "market_evidence",
        )

    components = {name: component_evidence.get(name) or {} for name in GATED_COMPONENTS}
    for name, component in components.items():
        if not _passed(component):
            if name in SOFT_MARKET_COMPONENTS or (name == "blue_ocean" and _blue_ocean_failure_is_market_only(component)):
                warn(
                    f"risk_score_{name}_failed",
                    f"Risk component {name} needs operator market review.",
                    name,
                )
            else:
                block(
                    f"risk_score_{name}_failed",
                    f"Risk component {name} did not pass its local gate.",
                    name,
                )

    logistics = component_evidence.get("logistics") or {}
    logistics_flags = list(logistics.get("risk_flags") or [])
    if logistics_flags:
        block(
            "risk_score_logistics_risk",
            "Logistics risk flags are present: " + ", ".join(str(flag) for flag in logistics_flags) + ".",
            "logistics",
        )

    compliance = component_evidence.get("compliance_report") or {}
    compliance_blockers = list(compliance.get("blockers") or [])
    if compliance_blockers:
        block(
            "risk_score_compliance_blockers",
            "Compliance blockers are present and must be fixed before listing.",
            "compliance",
        )

    content = component_evidence.get("content_difficulty") or {}
    content_difficulty_score = _score(content)
    if content_difficulty_score >= 55 and not _codes(content, "blocker_codes"):
        warn(
            "risk_score_content_difficulty_high",
            "Content difficulty needs operator review before scaling.",
            "content_difficulty",
        )

    for name, component in components.items():
        for code in _codes(component, "warning_codes"):
            warn(f"risk_score_{code}", f"Risk component {name} emitted warning {code}.", name)
    for warning in compliance.get("warnings") or []:
        warn("risk_score_compliance_warning", str(warning), "compliance")

    market_score = max(0, 100 - (len(review_gaps) + len(core_gaps)) * limits.evidence_gap_penalty)
    component_scores = {
        "market_evidence": market_score,
        "ozon_search_volume": _score(components["ozon_search_volume"]),
        "ozon_competition": _score(components["ozon_competition"]),
        "ozon_price_band": _score(components["ozon_price_band"]),
        "ozon_review_risk": _score(components["ozon_review_risk"]),
        "profit_model": _score(components["profit_model"]),
        "blue_ocean": _score(components["blue_ocean"]),
        "content_difficulty": max(0, 100 - content_difficulty_score),
        "cost": _score(components["cost"]),
        "sku_stability": _score(components["sku_stability"]),
        "supplier_stability": _score(components["supplier_stability"]),
        "logistics": 40 if logistics_flags else 100,
        "compliance": 30 if compliance_blockers else 100,
    }
    raw_weighted_score = round(sum(component_scores[name] * WEIGHTS[name] for name in WEIGHTS))
    warning_penalty = len(warning_codes) * limits.warning_penalty
    weighted_score = max(0, raw_weighted_score - warning_penalty)
    if not blocker_codes and raw_weighted_score >= limits.medium_risk_min_score:
        weighted_score = max(weighted_score, limits.medium_risk_min_score)

    if blocker_codes:
        band = "blocked"
        score = min(weighted_score, limits.max_blocked_score)
    elif weighted_score >= limits.low_risk_min_score:
        band = "low"
        score = weighted_score
    elif weighted_score >= limits.medium_risk_min_score:
        band = "medium"
        score = weighted_score
    elif weighted_score >= limits.high_risk_min_score:
        band = "high"
        score = weighted_score
        warn("risk_score_high_overall_risk", "Overall risk score is high and needs operator review.", "overall")
    else:
        band = "high"
        score = weighted_score
        warn(
            "risk_score_weighted_score_below_configured_minimum",
            f"Risk score {weighted_score} is below configured high-risk minimum {limits.high_risk_min_score}.",
            "overall",
        )

    return {
        "passed": not blocker_codes,
        "score": score,
        "risk_band": band,
        "primary_risk_sources": primary_risk_sources,
        "component_scores": component_scores,
        "raw_weighted_score": raw_weighted_score,
        "weights": WEIGHTS,
        "thresholds": asdict(limits),
        "blocker_codes": blocker_codes,
        "blockers": blockers,
        "warning_codes": warning_codes,
        "warnings": warnings,
    }
