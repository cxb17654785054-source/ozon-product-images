from app.config import Settings
from app.services.ozon_search_volume_scoring import (
    OzonSearchVolumeThresholds,
    score_ozon_search_volume,
)


def thresholds(**overrides):
    data = {
        "strong_search_count": 3000,
        "minimum_search_count": 300,
        "strong_score": 100,
        "acceptable_score": 80,
        "weak_score": 40,
        "missing_source_penalty": 20,
    }
    data.update(overrides)
    return OzonSearchVolumeThresholds(**data)


def test_strong_ozon_search_volume_passes_with_source_explanation():
    result = score_ozon_search_volume(
        {
            "keyword": "лежанка для кошек",
            "search_count": 4200,
            "data_sources": ["ozon_seller_cdp"],
            "missing_fields": [],
            "topvisor_only": False,
            "legacy_data_unavailable": False,
        },
        thresholds(),
    )

    assert result["passed"] is True
    assert result["score"] == 100
    assert result["keyword"] == "лежанка для кошек"
    assert result["search_count"] == 4200
    assert result["search_volume_band"] == "strong"
    assert result["data_sources"] == ["ozon_seller_cdp"]
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == []


def test_acceptable_search_volume_passes_with_lower_score():
    result = score_ozon_search_volume(
        {
            "keyword": "поилка для собак",
            "search_count": 800,
            "data_sources": ["ozon_seller_cdp"],
            "missing_fields": [],
        },
        thresholds(),
    )

    assert result["passed"] is True
    assert result["score"] == 80
    assert result["search_volume_band"] == "acceptable"


def test_weak_search_volume_warns_with_explainable_threshold():
    result = score_ozon_search_volume(
        {
            "keyword": "редкий товар",
            "search_count": 120,
            "data_sources": ["ozon_seller_cdp"],
            "missing_fields": [],
        },
        thresholds(minimum_search_count=300),
    )

    assert result["passed"] is True
    assert result["score"] == 40
    assert result["search_volume_band"] == "weak"
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == ["ozon_search_volume_below_configured_minimum"]


def test_missing_search_count_warns():
    result = score_ozon_search_volume(
        {
            "keyword": "лежанка для кошек",
            "search_count": 0,
            "data_sources": ["ozon_seller_cdp"],
            "missing_fields": ["search_count"],
        },
        thresholds(),
    )

    assert result["passed"] is True
    assert result["score"] == 0
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == ["ozon_search_count_missing"]


def test_topvisor_only_or_non_ozon_source_is_warned_and_penalized():
    result = score_ozon_search_volume(
        {
            "keyword": "лежанка для кошек",
            "search_count": 4200,
            "data_sources": ["topvisor"],
            "missing_fields": [],
            "topvisor_only": True,
        },
        thresholds(missing_source_penalty=20),
    )

    assert result["passed"] is True
    assert result["score"] == 80
    assert result["warning_codes"] == ["ozon_search_volume_source_not_ozon"]


def test_search_volume_thresholds_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("OZON_SEARCH_VOLUME_MINIMUM_SEARCH_COUNT", "500")
    monkeypatch.setenv("OZON_SEARCH_VOLUME_STRONG_SEARCH_COUNT", "5000")
    monkeypatch.setenv("OZON_SEARCH_VOLUME_MISSING_SOURCE_PENALTY", "13")

    configured = OzonSearchVolumeThresholds.from_settings(Settings(_env_file=None))

    assert configured.minimum_search_count == 500
    assert configured.strong_search_count == 5000
    assert configured.missing_source_penalty == 13
