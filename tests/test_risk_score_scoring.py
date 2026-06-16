from app.config import Settings
from app.services.risk_score_scoring import RiskScoreThresholds, score_risk_score


def thresholds(**overrides):
    data = {
        "low_risk_min_score": 85,
        "medium_risk_min_score": 70,
        "high_risk_min_score": 50,
        "max_blocked_score": 30,
        "evidence_gap_penalty": 20,
        "warning_penalty": 5,
    }
    data.update(overrides)
    return RiskScoreThresholds(**data)


def evidence(**overrides):
    data = {
        "market_evidence": {
            "missing_fields": [],
            "core_missing_fields": [],
            "data_sources": ["ozon_seller_api"],
            "review_rating_source": "public_ozon_scrape",
        },
        "ozon_search_volume": {"passed": True, "score": 100, "warning_codes": []},
        "ozon_competition": {"passed": True, "score": 100, "warning_codes": []},
        "ozon_price_band": {"passed": True, "score": 100, "warning_codes": []},
        "ozon_review_risk": {"passed": True, "score": 80, "review_risk_band": "acceptable", "warning_codes": []},
        "profit_model": {"passed": True, "score": 100, "margin_rate": 35.0, "profit_rub": 420, "warning_codes": []},
        "blue_ocean": {"passed": True, "score": 90, "blue_ocean_band": "strong", "warning_codes": []},
        "content_difficulty": {"passed": True, "score": 20, "difficulty_band": "low", "warning_codes": []},
        "cost": {"passed": True, "score": 100, "warning_codes": []},
        "sku_stability": {"passed": True, "score": 100, "warning_codes": []},
        "supplier_stability": {"passed": True, "score": 80, "warning_codes": []},
        "logistics": {"risk_flags": []},
        "compliance_report": {"blockers": [], "warnings": []},
    }
    data.update(overrides)
    return data


def test_low_risk_candidate_passes_with_explainable_components():
    result = score_risk_score(evidence(), thresholds())

    assert result["passed"] is True
    assert result["score"] >= 85
    assert result["risk_band"] == "low"
    assert result["primary_risk_sources"] == []
    assert result["blocker_codes"] == []
    assert result["component_scores"]["profit_model"] == 100
    assert result["thresholds"]["low_risk_min_score"] == 85


def test_review_evidence_gaps_warn_without_blocking_risk_score():
    result = score_risk_score(
        evidence(
            market_evidence={
                "missing_fields": ["avg_review_count", "avg_rating"],
                "core_missing_fields": [],
                "data_sources": ["ozon_seller_api"],
            },
            ozon_review_risk={
                "passed": True,
                "score": 60,
                "review_risk_band": "unknown_moat",
                "warning_codes": ["ozon_review_count_missing", "ozon_rating_missing"],
            },
        ),
        thresholds(),
    )

    assert result["passed"] is True
    assert result["risk_band"] == "medium"
    assert result["blocker_codes"] == []
    assert "risk_score_review_evidence_gap" in result["warning_codes"]
    assert "review_evidence_gap" in result["primary_risk_sources"]


def test_known_review_moat_failure_warns_risk_score():
    result = score_risk_score(
        evidence(
            ozon_review_risk={
                "passed": False,
                "score": 40,
                "review_risk_band": "high_review_moat",
                "blocker_codes": ["ozon_review_count_above_configured_maximum"],
            },
        ),
        thresholds(),
    )

    assert result["passed"] is True
    assert result["risk_band"] == "medium"
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == ["risk_score_ozon_review_risk_failed"]
    assert result["primary_risk_sources"] == ["ozon_review_risk"]


def test_profit_blue_ocean_logistics_and_compliance_failures_are_primary_risks():
    result = score_risk_score(
        evidence(
            profit_model={
                "passed": False,
                "score": 30,
                "blocker_codes": ["profit_model_margin_below_configured_minimum"],
            },
            blue_ocean={
                "passed": False,
                "score": 30,
                "blocker_codes": ["blue_ocean_profit_model_failed"],
            },
            logistics={"risk_flags": ["shipping_fee_too_high"]},
            compliance_report={"blockers": ["Contact terms are not allowed in listing content."], "warnings": []},
        ),
        thresholds(),
    )

    assert result["passed"] is False
    assert result["risk_band"] == "blocked"
    assert result["blocker_codes"] == [
        "risk_score_profit_model_failed",
        "risk_score_blue_ocean_failed",
        "risk_score_logistics_risk",
        "risk_score_compliance_blockers",
    ]
    assert result["primary_risk_sources"] == ["profit_model", "blue_ocean", "logistics", "compliance"]


def test_warnings_penalize_but_do_not_block_medium_risk_candidate():
    result = score_risk_score(
        evidence(
            content_difficulty={"passed": True, "score": 60, "difficulty_band": "high", "warning_codes": ["content_difficulty_description_short"]},
            supplier_stability={"passed": True, "score": 70, "warning_codes": ["supplier_stability_limited_evidence"]},
            profit_model={"passed": True, "score": 80, "warning_codes": ["profit_model_default_return_rate_used"]},
        ),
        thresholds(),
    )

    assert result["passed"] is True
    assert result["risk_band"] == "medium"
    assert "risk_score_content_difficulty_high" in result["warning_codes"]
    assert "content_difficulty" in result["primary_risk_sources"]


def test_risk_score_thresholds_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("RISK_SCORE_LOW_RISK_MIN_SCORE", "90")
    monkeypatch.setenv("RISK_SCORE_MEDIUM_RISK_MIN_SCORE", "75")
    monkeypatch.setenv("RISK_SCORE_HIGH_RISK_MIN_SCORE", "55")

    configured = RiskScoreThresholds.from_settings(Settings(_env_file=None))

    assert configured.low_risk_min_score == 90
    assert configured.medium_risk_min_score == 75
    assert configured.high_risk_min_score == 55
