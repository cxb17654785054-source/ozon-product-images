from app.services.ozon_review_risk_scoring import (
    OzonReviewRiskThresholds,
    score_ozon_review_risk,
)


THRESHOLDS = OzonReviewRiskThresholds(
    max_average_review_count=1000,
    high_review_count=500,
    strong_rating_pressure=4.5,
    acceptable_rating_pressure=4.0,
    opportunity_rating_ceiling=3.9,
    low_risk_score=100,
    acceptable_score=80,
    high_risk_score=40,
    missing_source_penalty=20,
    public_min_sample_size=3,
    missing_evidence_mode="warn",
)

BLOCKING_THRESHOLDS = OzonReviewRiskThresholds(
    max_average_review_count=1000,
    high_review_count=500,
    strong_rating_pressure=4.5,
    acceptable_rating_pressure=4.0,
    opportunity_rating_ceiling=3.9,
    low_risk_score=100,
    acceptable_score=80,
    high_risk_score=40,
    missing_source_penalty=20,
    public_min_sample_size=3,
    missing_evidence_mode="block",
)


def market(**overrides):
    data = {
        "keyword": "лежанка для кошек",
        "avg_review_count": 120,
        "avg_rating": 4.2,
        "data_sources": ["ozon_seller_api"],
        "missing_fields": [],
        "topvisor_only": False,
    }
    data.update(overrides)
    return data


def test_review_risk_scores_low_review_moat_as_low_risk():
    result = score_ozon_review_risk(market(), THRESHOLDS)

    assert result["passed"] is True
    assert result["score"] == 80
    assert result["review_risk_band"] == "acceptable"
    assert result["avg_review_count"] == 120
    assert result["avg_rating"] == 4.2
    assert result["blocker_codes"] == []


def test_review_risk_scores_rating_gap_as_opportunity():
    result = score_ozon_review_risk(market(avg_review_count=80, avg_rating=3.8), THRESHOLDS)

    assert result["passed"] is True
    assert result["score"] == 100
    assert result["review_risk_band"] == "opportunity"
    assert result["warning_codes"] == ["ozon_competitor_rating_low_opportunity"]


def test_review_risk_warns_on_missing_review_or_rating_evidence_by_default():
    result = score_ozon_review_risk(
        market(avg_review_count=0, avg_rating=0, missing_fields=["avg_review_count", "avg_rating"]),
        THRESHOLDS,
    )

    assert result["passed"] is True
    assert result["score"] == 60
    assert result["review_risk_band"] == "unknown_moat"
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == [
        "ozon_review_count_missing",
        "ozon_rating_missing",
    ]


def test_review_risk_can_block_missing_review_or_rating_evidence_when_configured():
    result = score_ozon_review_risk(
        market(avg_review_count=0, avg_rating=0, missing_fields=["avg_review_count", "avg_rating"]),
        BLOCKING_THRESHOLDS,
    )

    assert result["passed"] is False
    assert result["score"] == 0
    assert result["review_risk_band"] == "missing"
    assert result["blocker_codes"] == [
        "ozon_review_count_missing",
        "ozon_rating_missing",
    ]


def test_review_risk_blocks_high_review_moat():
    result = score_ozon_review_risk(market(avg_review_count=1400, avg_rating=4.3), THRESHOLDS)

    assert result["passed"] is False
    assert result["score"] == 40
    assert result["review_risk_band"] == "high_review_moat"
    assert result["blocker_codes"] == ["ozon_review_count_above_configured_maximum"]


def test_review_risk_warns_on_strong_rating_pressure():
    result = score_ozon_review_risk(market(avg_review_count=300, avg_rating=4.7), THRESHOLDS)

    assert result["passed"] is True
    assert result["score"] == 80
    assert result["review_risk_band"] == "rating_pressure"
    assert result["warning_codes"] == ["ozon_competitor_rating_pressure_high"]


def test_review_risk_warns_when_source_is_not_ozon():
    result = score_ozon_review_risk(
        market(data_sources=["topvisor"], topvisor_only=True),
        THRESHOLDS,
    )

    assert result["passed"] is True
    assert result["score"] == 60
    assert result["warning_codes"] == ["ozon_review_risk_source_not_ozon"]


def test_public_scrape_review_source_warns_on_quality_metadata_by_default():
    result = score_ozon_review_risk(
        market(
            data_sources=["ozon_seller_cdp"],
            review_rating_source="public_ozon_scrape",
            review_rating_sample_size=2,
            review_rating_scraped_at="",
            review_rating_urls=["https://www.ozon.ru/product/a-1/"],
        ),
        THRESHOLDS,
    )

    assert result["passed"] is True
    assert result["review_rating_source"] == "public_ozon_scrape"
    assert result["blocker_codes"] == []
    assert result["warning_codes"] == [
        "public_review_sample_too_small",
        "public_review_scraped_at_missing",
        "public_review_urls_too_few",
    ]
