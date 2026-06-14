# -*- coding: utf-8 -*-
"""Tests for local market evidence draft generation."""
from __future__ import annotations

from tests.test_operator_acceptance import make_product
from tools.build_local_market_evidence_draft import build_draft


def test_local_market_evidence_draft_marks_missing_required_fields():
    product = make_product(1, keyword_ru="лежанка для кошек")
    rows = [
        {
            "keyword": "лежанка для кошек",
            "data_source": "playwright_cdp",
            "competitor_count": 16,
            "avg_price_rub": 0,
            "search_volume": 0,
            "analyzed_at": "2026-05-30T00:00:00",
        }
    ]

    draft = build_draft([product], rows)

    item = draft["products"]["1"]
    assert item["market_evidence"]["seller_count"] == 16
    assert item["market_evidence"]["conversion_rate"] == 0
    assert item["market_evidence_gaps"] == ["search_count", "conversion_rate", "market_avg_price"]


def test_local_market_evidence_draft_does_not_promote_local_review_fields():
    product = make_product(6, keyword_ru="игрушка для кошек")
    rows = [
        {
            "keyword": "игрушка для кошек",
            "data_source": "playwright_cdp",
            "competitor_count": 13,
            "avg_price_rub": 291,
            "search_volume": 8829,
            "avg_rating": 4.8,
            "avg_reviews": 1200,
            "analyzed_at": "2026-05-30T00:00:00",
        }
    ]

    draft = build_draft([product], rows)

    item = draft["products"]["6"]
    assert "avg_rating" not in item["market_evidence"]
    assert "avg_reviews" not in item["market_evidence"]
    assert item["review_risk_evidence_gaps"] == ["avg_review_count", "avg_rating"]
    assert "confirmed Seller export fields" in item["review_risk_note"]
