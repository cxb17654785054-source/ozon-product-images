from app.config import Settings
from app.services.ozon_competition_scoring import (
    OzonCompetitionThresholds,
    score_ozon_competition,
)


def thresholds(**overrides):
    data = {
        "low_competition_seller_count": 40,
        "max_seller_count": 120,
        "low_competition_score": 100,
        "acceptable_score": 80,
        "saturated_score": 30,
        "missing_source_penalty": 20,
    }
    data.update(overrides)
    return OzonCompetitionThresholds(**data)


def test_low_ozon_competition_passes_with_source_explanation():
    result = score_ozon_competition(
        {
            "keyword": "лежанка для кошек",
            "seller_count": 22,
            "data_sources": ["ozon_seller_cdp"],
            "missing_fields": [],
            "topvisor_only": False,
        },
        thresholds(),
    )

    assert result["passed"] is True
    assert result["score"] == 100
    assert result["keyword"] == "лежанка для кошек"
    assert result["seller_count"] == 22
    assert result["competition_band"] == "low"
    assert result["data_sources"] == ["ozon_seller_cdp"]
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == []


def test_acceptable_competition_passes_with_lower_score():
    result = score_ozon_competition(
        {
            "keyword": "поилка для собак",
            "seller_count": 80,
            "data_sources": ["ozon_seller_cdp"],
            "missing_fields": [],
        },
        thresholds(),
    )

    assert result["passed"] is True
    assert result["score"] == 80
    assert result["competition_band"] == "acceptable"


def test_saturated_competition_is_blocked():
    result = score_ozon_competition(
        {
            "keyword": "щетка для кошек",
            "seller_count": 180,
            "data_sources": ["ozon_seller_cdp"],
            "missing_fields": [],
        },
        thresholds(max_seller_count=120),
    )

    assert result["passed"] is False
    assert result["score"] == 30
    assert result["competition_band"] == "saturated"
    assert result["blocker_codes"] == ["ozon_competition_above_configured_maximum"]


def test_missing_seller_count_is_blocked():
    result = score_ozon_competition(
        {
            "keyword": "лежанка для кошек",
            "seller_count": 0,
            "data_sources": ["ozon_seller_cdp"],
            "missing_fields": ["seller_count"],
        },
        thresholds(),
    )

    assert result["passed"] is False
    assert result["score"] == 0
    assert result["blocker_codes"] == ["ozon_seller_count_missing"]


def test_non_ozon_source_is_warned_and_penalized():
    result = score_ozon_competition(
        {
            "keyword": "лежанка для кошек",
            "seller_count": 22,
            "data_sources": ["topvisor"],
            "missing_fields": [],
            "topvisor_only": True,
        },
        thresholds(missing_source_penalty=20),
    )

    assert result["passed"] is True
    assert result["score"] == 80
    assert result["warning_codes"] == ["ozon_competition_source_not_ozon"]


def test_competition_thresholds_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("OZON_COMPETITION_LOW_SELLER_COUNT", "50")
    monkeypatch.setenv("OZON_COMPETITION_MAX_SELLER_COUNT", "150")
    monkeypatch.setenv("OZON_COMPETITION_MISSING_SOURCE_PENALTY", "9")

    configured = OzonCompetitionThresholds.from_settings(Settings(_env_file=None))

    assert configured.low_competition_seller_count == 50
    assert configured.max_seller_count == 150
    assert configured.missing_source_penalty == 9
