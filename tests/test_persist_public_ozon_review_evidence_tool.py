import json

from app.models.collected_product import CollectedProduct


def make_product():
    return CollectedProduct(
        id=6,
        name="sample",
        pipeline_result=json.dumps(
            {
                "steps": [
                    {
                        "step": 3,
                        "name": "Ozon market evidence",
                        "data": {
                            "keyword": "игрушка для кошек",
                            "search_count": 8829,
                            "seller_count": 36,
                            "conversion_rate": 20.59,
                            "market_avg_price": 291,
                            "data_source": "ozon_seller_cdp",
                            "avg_reviews": 0,
                            "rating": 0,
                            "missing_fields": ["avg_review_count", "avg_rating"],
                        },
                    }
                ]
            },
            ensure_ascii=False,
        ),
    )


def test_build_market_evidence_from_payload_merges_with_existing_seller_evidence():
    from tools.persist_public_ozon_review_evidence import build_market_evidence_from_payload

    payload = {
        "scraped_at": "2026-06-01T08:00:00Z",
        "samples": [
            {"url": "https://www.ozon.ru/product/a-1/", "rating": 4.7, "review_count": 120},
            {"url": "https://www.ozon.ru/product/b-2/", "rating": 4.3, "review_count": 80},
            {"url": "https://www.ozon.ru/product/c-3/", "rating": 3.9, "review_count": 40},
        ],
    }

    evidence = build_market_evidence_from_payload(make_product(), payload, min_sample_size=3)

    assert evidence["data_source"] == "ozon_seller_cdp"
    assert evidence["keyword"] == "игрушка для кошек"
    assert evidence["avg_review_count"] == 80
    assert evidence["avg_rating"] == 4.3
    assert "avg_reviews" not in evidence
    assert "rating" not in evidence
    assert evidence["review_rating_source"] == "public_ozon_scrape"
    assert evidence["missing_fields"] == []
