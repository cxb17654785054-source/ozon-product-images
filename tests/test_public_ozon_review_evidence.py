import pytest


def make_samples():
    return [
        {
            "url": "https://www.ozon.ru/product/toy-a-111/",
            "rating": 4.7,
            "review_count": 120,
        },
        {
            "url": "https://www.ozon.ru/product/toy-b-222/",
            "rating": "4,3",
            "reviews": "80",
        },
        {
            "url": "https://www.ozon.ru/product/toy-c-333/",
            "rating": 3.9,
            "review_count": 40,
        },
    ]


def test_build_public_review_supplement_averages_positive_ozon_samples():
    from app.services.public_ozon_review_evidence import build_public_review_supplement

    evidence = build_public_review_supplement(
        make_samples(),
        scraped_at="2026-06-01T08:00:00Z",
        min_sample_size=3,
    )

    assert evidence["avg_review_count"] == 80
    assert evidence["avg_rating"] == 4.3
    assert evidence["review_rating_source"] == "public_ozon_scrape"
    assert evidence["review_rating_sample_size"] == 3
    assert evidence["review_rating_scraped_at"] == "2026-06-01T08:00:00Z"
    assert evidence["review_rating_urls"] == [
        "https://www.ozon.ru/product/toy-a-111/",
        "https://www.ozon.ru/product/toy-b-222/",
        "https://www.ozon.ru/product/toy-c-333/",
    ]


@pytest.mark.parametrize(
    ("samples", "expected_code"),
    [
        (make_samples()[:2], "PUBLIC_REVIEW_SAMPLE_TOO_SMALL"),
        (
            [
                *make_samples()[:2],
                {"url": "https://example.com/product/toy-c-333/", "rating": 4.1, "review_count": 50},
            ],
            "PUBLIC_REVIEW_URL_NOT_OZON",
        ),
        (
            [
                *make_samples()[:2],
                {"url": "https://www.ozon.ru/product/toy-c-333/", "rating": 0, "review_count": 50},
            ],
            "PUBLIC_REVIEW_RATING_INVALID",
        ),
        (
            [
                *make_samples()[:2],
                {"url": "https://www.ozon.ru/product/toy-c-333/", "rating": 4.1, "review_count": 0},
            ],
            "PUBLIC_REVIEW_COUNT_INVALID",
        ),
    ],
)
def test_build_public_review_supplement_rejects_unusable_samples(samples, expected_code):
    from app.services.public_ozon_review_evidence import PublicReviewEvidenceError, build_public_review_supplement

    with pytest.raises(PublicReviewEvidenceError) as exc_info:
        build_public_review_supplement(
            samples,
            scraped_at="2026-06-01T08:00:00Z",
            min_sample_size=3,
        )

    assert exc_info.value.code == expected_code


def test_merge_public_review_supplement_keeps_seller_market_source():
    from app.services.public_ozon_review_evidence import build_public_review_supplement, merge_public_review_supplement

    seller_evidence = {
        "keyword": "игрушка для кошек",
        "search_count": 8829,
        "seller_count": 36,
        "conversion_rate": 20.59,
        "market_avg_price": 291,
        "data_source": "ozon_seller_cdp",
    }

    merged = merge_public_review_supplement(
        seller_evidence,
        build_public_review_supplement(
            make_samples(),
            scraped_at="2026-06-01T08:00:00Z",
            min_sample_size=3,
        ),
    )

    assert merged["data_source"] == "ozon_seller_cdp"
    assert merged["review_rating_source"] == "public_ozon_scrape"
    assert merged["avg_review_count"] == 80
    assert merged["avg_rating"] == 4.3
