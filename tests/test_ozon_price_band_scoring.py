from app.services.ozon_price_band_scoring import (
    OzonPriceBandThresholds,
    score_ozon_price_band,
)


THRESHOLDS = OzonPriceBandThresholds(
    min_market_ratio=0.70,
    max_market_ratio=1.30,
    strong_min_ratio=0.90,
    strong_max_ratio=1.10,
    strong_score=100,
    acceptable_score=80,
    outlier_score=30,
    missing_source_penalty=20,
)


def market(**overrides):
    data = {
        "keyword": "лежанка для кошек",
        "market_avg_price": 1500,
        "data_sources": ["ozon_seller_api"],
        "missing_fields": [],
        "topvisor_only": False,
    }
    data.update(overrides)
    return data


def profit(**overrides):
    data = {
        "sell_price_rub": 1490,
        "profit_rub": 410,
    }
    data.update(overrides)
    return data


def test_price_band_scores_strong_price_near_market_average():
    result = score_ozon_price_band(market(), profit(), THRESHOLDS)

    assert result["passed"] is True
    assert result["score"] == 100
    assert result["price_band"] == "strong"
    assert result["market_avg_price"] == 1500
    assert result["sell_price_rub"] == 1490
    assert result["price_to_market_ratio"] == 0.99
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == []


def test_price_band_accepts_configured_outer_band_with_lower_score():
    result = score_ozon_price_band(market(), profit(sell_price_rub=1200), THRESHOLDS)

    assert result["passed"] is True
    assert result["score"] == 80
    assert result["price_band"] == "acceptable"
    assert result["price_to_market_ratio"] == 0.8


def test_price_band_blocks_price_too_low_for_market():
    result = score_ozon_price_band(market(), profit(sell_price_rub=900), THRESHOLDS)

    assert result["passed"] is False
    assert result["score"] == 30
    assert result["price_band"] == "too_low"
    assert result["blocker_codes"] == ["ozon_price_below_configured_market_band"]


def test_price_band_blocks_price_too_high_for_market():
    result = score_ozon_price_band(market(), profit(sell_price_rub=2100), THRESHOLDS)

    assert result["passed"] is False
    assert result["score"] == 30
    assert result["price_band"] == "too_high"
    assert result["blocker_codes"] == ["ozon_price_above_configured_market_band"]


def test_price_band_blocks_missing_market_or_sell_price():
    result = score_ozon_price_band(
        market(market_avg_price=0, missing_fields=["market_avg_price"]),
        profit(sell_price_rub=0),
        THRESHOLDS,
    )

    assert result["passed"] is False
    assert result["score"] == 0
    assert result["price_band"] == "missing"
    assert result["blocker_codes"] == [
        "ozon_market_avg_price_missing",
        "ozon_sell_price_missing",
    ]


def test_price_band_warns_when_source_is_not_ozon():
    result = score_ozon_price_band(
        market(data_sources=["topvisor"], topvisor_only=True),
        profit(),
        THRESHOLDS,
    )

    assert result["passed"] is True
    assert result["score"] == 80
    assert result["warning_codes"] == ["ozon_price_band_source_not_ozon"]
