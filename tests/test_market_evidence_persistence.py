import json

import pytest

from app.models.audit_log import AuditLog
from app.models.collected_product import CollectedProduct


class FakeSession:
    def __init__(self):
        self.added = []
        self.commit_count = 0
        self.rollback_count = 0

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.commit_count += 1

    async def rollback(self):
        self.rollback_count += 1


class FakeGetSession(FakeSession):
    def __init__(self, product):
        super().__init__()
        self.product = product

    async def get(self, model, product_id):
        if self.product and self.product.id == product_id:
            return self.product
        return None


def make_product(**overrides):
    data = {
        "id": 42,
        "name": "Лежанка для кошек",
        "pipeline_result": json.dumps({"steps": []}, ensure_ascii=False),
    }
    data.update(overrides)
    return CollectedProduct(**data)


def make_market_evidence(**overrides):
    data = {
        "keyword": "лежанка для кошек",
        "search_count": 1200,
        "seller_count": 18,
        "conversion_rate": 3.4,
        "market_avg_price": 1490,
        "avg_review_count": 120,
        "avg_rating": 4.2,
        "data_source": "ozon_seller_cdp",
    }
    data.update(overrides)
    return data


@pytest.mark.asyncio
async def test_persist_market_evidence_updates_step_3_and_adds_audit_log():
    from app.services.market_evidence_persistence import persist_ozon_market_evidence

    product = make_product()
    session = FakeSession()

    result = await persist_ozon_market_evidence(
        db=session,
        product=product,
        market_evidence=make_market_evidence(),
        source_ref="data/operator_acceptance/evidence.json",
    )

    pipeline = json.loads(product.pipeline_result)
    step3 = pipeline["steps"][0]
    assert step3["step"] == 3
    assert step3["name"] == "Ozon market evidence"
    assert step3["data"]["keyword"] == "лежанка для кошек"
    assert step3["data"]["avg_price_rub"] == 1490.0
    assert step3["data"]["avg_review_count"] == 120.0
    assert step3["data"]["avg_rating"] == 4.2
    assert result["updated"] is True
    assert result["idempotent_replay"] is False
    assert session.commit_count == 1
    assert len(session.added) == 1
    assert isinstance(session.added[0], AuditLog)
    audit = session.added[0].to_dict()
    assert audit["action"] == "persist_ozon_market_evidence"
    assert audit["details"]["source_ref"] == "data/operator_acceptance/evidence.json"
    assert audit["after_state"]["market_evidence"]["keyword"] == "лежанка для кошек"


@pytest.mark.asyncio
async def test_persist_market_evidence_accepts_public_review_supplement_with_quality_policy():
    from app.services.market_evidence_persistence import persist_ozon_market_evidence

    product = make_product()
    session = FakeSession()

    result = await persist_ozon_market_evidence(
        db=session,
        product=product,
        market_evidence=make_market_evidence(
            data_source="ozon_seller_cdp",
            review_rating_source="public_ozon_scrape",
            review_rating_sample_size=6,
            review_rating_scraped_at="2026-06-01T05:00:00Z",
            review_rating_urls=[
                "https://www.ozon.ru/product/a-1/",
                "https://www.ozon.ru/product/a-2/",
                "https://www.ozon.ru/product/a-3/",
            ],
        ),
        source_ref="data/operator_acceptance/public-review-evidence.json",
    )

    step3 = json.loads(product.pipeline_result)["steps"][0]["data"]
    assert result["updated"] is True
    assert step3["data_source"] == "ozon_seller_cdp"
    assert step3["review_rating_source"] == "public_ozon_scrape"
    assert step3["review_rating_sample_size"] == 6
    assert len(step3["review_rating_urls"]) == 3


@pytest.mark.asyncio
async def test_identical_market_evidence_replay_has_zero_db_writes():
    from app.services.market_evidence_persistence import persist_ozon_market_evidence

    product = make_product()
    first_session = FakeSession()
    await persist_ozon_market_evidence(
        db=first_session,
        product=product,
        market_evidence=make_market_evidence(),
        source_ref="data/operator_acceptance/evidence.json",
    )

    replay_session = FakeSession()
    result = await persist_ozon_market_evidence(
        db=replay_session,
        product=product,
        market_evidence=make_market_evidence(),
        source_ref="data/operator_acceptance/evidence.json",
    )

    assert result["updated"] is False
    assert result["idempotent_replay"] is True
    assert replay_session.commit_count == 0
    assert replay_session.added == []


@pytest.mark.asyncio
async def test_changed_market_price_overwrites_legacy_alias_and_adds_new_audit_log():
    from app.services.market_evidence_persistence import persist_ozon_market_evidence

    product = make_product()
    initial_session = FakeSession()
    await persist_ozon_market_evidence(
        db=initial_session,
        product=product,
        market_evidence=make_market_evidence(),
        source_ref="data/operator_acceptance/evidence.json",
    )

    changed_session = FakeSession()
    result = await persist_ozon_market_evidence(
        db=changed_session,
        product=product,
        market_evidence=make_market_evidence(market_avg_price=1590),
        source_ref="data/operator_acceptance/evidence-v2.json",
    )

    step3 = json.loads(product.pipeline_result)["steps"][0]["data"]
    assert result["updated"] is True
    assert step3["market_avg_price"] == 1590.0
    assert step3["avg_price_rub"] == 1590.0
    assert changed_session.commit_count == 1
    assert len(changed_session.added) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("overrides", "expected_code"),
    [
        ({"data_source": "topvisor"}, "NON_OZON_MARKET_SOURCE"),
        ({"search_count": 0}, "INVALID_MARKET_EVIDENCE"),
        ({"seller_count": -1}, "INVALID_MARKET_EVIDENCE"),
        ({"conversion_rate": 0}, "INVALID_MARKET_EVIDENCE"),
        ({"market_avg_price": 0}, "INVALID_MARKET_EVIDENCE"),
        ({"keyword": ""}, "INVALID_MARKET_EVIDENCE"),
        ({"data_source": "public_ozon_scrape"}, "NON_SELLER_MARKET_SOURCE"),
        (
            {
                "review_rating_source": "public_ozon_scrape",
                "review_rating_sample_size": 2,
                "review_rating_scraped_at": "2026-06-01T05:00:00Z",
                "review_rating_urls": [
                    "https://www.ozon.ru/product/a-1/",
                    "https://www.ozon.ru/product/a-2/",
                ],
            },
            "PUBLIC_REVIEW_SAMPLE_TOO_SMALL",
        ),
        (
            {
                "review_rating_source": "public_ozon_scrape",
                "review_rating_sample_size": 6,
                "review_rating_scraped_at": "",
                "review_rating_urls": [
                    "https://www.ozon.ru/product/a-1/",
                    "https://www.ozon.ru/product/a-2/",
                    "https://www.ozon.ru/product/a-3/",
                ],
            },
            "PUBLIC_REVIEW_SCRAPED_AT_REQUIRED",
        ),
    ],
)
async def test_invalid_market_evidence_is_rejected_without_db_writes(overrides, expected_code):
    from app.services.market_evidence_persistence import (
        MarketEvidencePersistenceError,
        persist_ozon_market_evidence,
    )

    session = FakeSession()

    with pytest.raises(MarketEvidencePersistenceError) as exc_info:
        await persist_ozon_market_evidence(
            db=session,
            product=make_product(),
            market_evidence=make_market_evidence(**overrides),
            source_ref="data/operator_acceptance/evidence.json",
        )

    assert exc_info.value.code == expected_code
    assert session.commit_count == 0
    assert session.added == []


@pytest.mark.asyncio
async def test_source_ref_is_required_for_audited_persistence():
    from app.services.market_evidence_persistence import (
        MarketEvidencePersistenceError,
        persist_ozon_market_evidence,
    )

    session = FakeSession()

    with pytest.raises(MarketEvidencePersistenceError) as exc_info:
        await persist_ozon_market_evidence(
            db=session,
            product=make_product(),
            market_evidence=make_market_evidence(),
            source_ref="",
        )

    assert exc_info.value.code == "SOURCE_REF_REQUIRED"
    assert session.commit_count == 0
    assert session.added == []


@pytest.mark.asyncio
async def test_listing_preflight_route_persists_market_evidence():
    from app.routers.listing_preflight import PersistMarketEvidenceRequest, persist_market_evidence

    session = FakeGetSession(make_product())
    response = await persist_market_evidence(
        product_id=42,
        req=PersistMarketEvidenceRequest(
            market_evidence=make_market_evidence(),
            source_ref="data/operator_acceptance/evidence.json",
        ),
        db=session,
    )

    assert response["success"] is True
    assert response["updated"] is True
    assert session.commit_count == 1


@pytest.mark.asyncio
async def test_listing_preflight_route_returns_404_for_missing_product():
    from fastapi import HTTPException

    from app.routers.listing_preflight import PersistMarketEvidenceRequest, persist_market_evidence

    with pytest.raises(HTTPException) as exc_info:
        await persist_market_evidence(
            product_id=404,
            req=PersistMarketEvidenceRequest(
                market_evidence=make_market_evidence(),
                source_ref="data/operator_acceptance/evidence.json",
            ),
            db=FakeGetSession(None),
        )

    assert exc_info.value.status_code == 404
