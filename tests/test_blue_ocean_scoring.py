from app.config import Settings
from app.services.blue_ocean_scoring import BlueOceanThresholds, score_blue_ocean


def thresholds(**overrides):
    data = {
        "minimum_weighted_score": 75,
        "strong_weighted_score": 90,
        "max_content_difficulty_score": 70,
        "high_content_difficulty_score": 55,
        "high_content_difficulty_penalty": 15,
        "strong_score": 100,
        "acceptable_score": 80,
        "weak_score": 30,
    }
    data.update(overrides)
    return BlueOceanThresholds(**data)


def evidence(**overrides):
    data = {
        "ozon_search_volume": {"passed": True, "score": 100, "search_volume_band": "strong"},
        "ozon_competition": {"passed": True, "score": 100, "competition_band": "low"},
        "ozon_price_band": {"passed": True, "score": 100, "price_band": "strong"},
        "ozon_review_risk": {"passed": True, "score": 80, "review_risk_band": "acceptable"},
        "profit_model": {"passed": True, "score": 100, "margin_rate": 50.0, "profit_rub": 700},
        "content_difficulty": {"passed": True, "score": 20, "difficulty_band": "low"},
    }
    data.update(overrides)
    return data


def test_strong_blue_ocean_passes_with_weighted_evidence():
    result = score_blue_ocean(evidence(), thresholds())

    assert result["passed"] is True
    assert result["score"] == 96
    assert result["blue_ocean_band"] == "strong"
    assert result["component_scores"]["ozon_search_volume"] == 100
    assert result["component_scores"]["content_difficulty"] == 80
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == []


def test_weak_search_demand_warns_blue_ocean():
    result = score_blue_ocean(
        evidence(ozon_search_volume={"passed": False, "score": 40, "blocker_codes": ["ozon_search_volume_below_configured_minimum"]}),
        thresholds(),
    )

    assert result["passed"] is True
    assert result["blue_ocean_band"] == "acceptable"
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == ["blue_ocean_ozon_search_volume_failed"]


def test_saturated_competition_or_review_moat_warns_blue_ocean():
    result = score_blue_ocean(
        evidence(
            ozon_competition={"passed": False, "score": 30, "blocker_codes": ["ozon_competition_above_configured_maximum"]},
            ozon_review_risk={"passed": False, "score": 40, "blocker_codes": ["ozon_review_count_above_configured_maximum"]},
        ),
        thresholds(),
    )

    assert result["passed"] is True
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == [
        "blue_ocean_ozon_competition_failed",
        "blue_ocean_ozon_review_risk_failed",
    ]


def test_failed_profit_model_blocks_blue_ocean():
    result = score_blue_ocean(
        evidence(profit_model={"passed": False, "score": 30, "blocker_codes": ["profit_model_margin_below_configured_minimum"]}),
        thresholds(),
    )

    assert result["passed"] is False
    assert result["blocker_codes"] == ["blue_ocean_profit_model_failed"]


def test_high_content_difficulty_warns_and_penalizes_but_can_pass():
    result = score_blue_ocean(
        evidence(content_difficulty={"passed": True, "score": 60, "difficulty_band": "high"}),
        thresholds(),
    )

    assert result["passed"] is True
    assert result["score"] == 86
    assert result["blue_ocean_band"] == "acceptable"
    assert result["warning_codes"] == ["blue_ocean_content_difficulty_high"]


def test_excessive_content_difficulty_blocks_blue_ocean():
    result = score_blue_ocean(
        evidence(content_difficulty={"passed": False, "score": 85, "difficulty_band": "excessive"}),
        thresholds(),
    )

    assert result["passed"] is False
    assert result["blocker_codes"] == ["blue_ocean_content_difficulty_failed"]


def test_blue_ocean_thresholds_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("BLUE_OCEAN_MINIMUM_WEIGHTED_SCORE", "82")
    monkeypatch.setenv("BLUE_OCEAN_STRONG_WEIGHTED_SCORE", "94")
    monkeypatch.setenv("BLUE_OCEAN_MAX_CONTENT_DIFFICULTY_SCORE", "65")

    configured = BlueOceanThresholds.from_settings(Settings(_env_file=None))

    assert configured.minimum_weighted_score == 82
    assert configured.strong_weighted_score == 94
    assert configured.max_content_difficulty_score == 65
