import json
import pytest

from app.routers.selection import _pipeline_v2_persistence_state
from app.services.ozon_api import OzonKeywordData
from app.services.topvisor_client import KeywordItem
from app.services.pipeline_validator import (
    _build_step3_result_from_step1,
    _build_step3_result_from_topvisor,
    _generate_keyword_candidates,
    step5_supply_validation,
    step6_final_scoring,
    step1_keyword_opportunity,
)


def test_topvisor_only_market_data_cannot_pass_competitor_analysis():
    result = _build_step3_result_from_topvisor(
        keyword="pet water bottle",
        your_cost_rub=350,
        step1_data={
            "keyword": "pet water bottle",
            "search_count": 5000,
            "opportunity_score": 75,
            "seller_count": 0,
            "conversion_rate": 0,
            "avg_price_rub": 0,
            "data_source": "topvisor",
        },
    )

    assert result["pass"] is False
    assert "市场验证不足" in result["reason"]
    assert result["data"]["decision"] == "needs_market_data"


def test_step1_reuse_requires_price_seller_and_conversion_evidence():
    result = _build_step3_result_from_step1(
        keyword="pet water bottle",
        your_cost_rub=350,
        step1_data={
            "keyword": "pet water bottle",
            "search_count": 3000,
            "opportunity_score": 65,
            "seller_count": 18,
            "conversion_rate": 0,
            "avg_price_rub": 850,
            "data_source": "ozon_seller",
        },
    )

    assert result["pass"] is False
    assert "转化率" in result["reason"]
    assert result["data"]["decision"] == "needs_market_data"


def test_final_scoring_requires_real_market_evidence_before_recommendation():
    result = step6_final_scoring(
        step1_data={
            "keyword": "pet water bottle",
            "search_count": 8000,
            "seller_count": 0,
            "conversion_rate": 0,
            "data_source": "topvisor",
        },
        step3_data={
            "seller_count": 0,
            "market_avg_price": 0,
            "conversion_rate": 0,
            "search_count": 8000,
            "data_source": "step1_reused",
        },
        step4_data={
            "margin_rate": 35,
            "profit_rub": 220,
            "sell_price": 900,
        },
        step5_data={
            "sku_count": 3,
        },
    )

    assert result["pass"] is False
    assert result["data"]["decision"] == "needs_market_data"
    assert result["data"]["grade"] == "补数据"


def test_pipeline_v2_persistence_marks_market_gap_as_needs_data():
    state = _pipeline_v2_persistence_state({
        "passed": False,
        "fail_reason": "市场验证不足：缺少转化率，不能推荐",
        "steps": [
            {
                "step": 3,
                "pass": False,
                "data": {
                    "decision": "needs_market_data",
                },
            }
        ],
    })

    assert state["pipeline_status"] == "needs_data"
    assert state["verdict"] == "needs_market_data"


@pytest.mark.asyncio
async def test_step1_uses_cdp_ozon_api_before_legacy_local_proxy(monkeypatch):
    class FakeOzonSellerInternalAPI:
        async def get_search_queries(self, text, limit=100, **kwargs):
            return [
                OzonKeywordData(
                    query=text,
                    search_count=1200,
                    orders=80,
                    revenue_rub=0,
                    avg_price_rub=900,
                    seller_count=18,
                    conversion_rate=3.2,
                    add_to_cart_rate=0,
                    no_action_rate=0,
                    product_views=0,
                )
            ]

        async def close(self):
            return None

    class FakeTopvisorClient:
        def __init__(self, *args, **kwargs):
            pass

        async def get_search_volume(self, keywords):
            raise AssertionError("Topvisor should not be used when Ozon CDP data is available")

    def fail_legacy_proxy(*args, **kwargs):
        raise AssertionError("Step1 should not call localhost:8001 before OzonSellerInternalAPI")

    monkeypatch.setattr("app.services.ozon_api.OzonSellerInternalAPI", FakeOzonSellerInternalAPI)
    monkeypatch.setattr("app.services.topvisor_client.TopvisorClient", FakeTopvisorClient)
    monkeypatch.setattr("requests.get", fail_legacy_proxy)

    result = await step1_keyword_opportunity("бутылка для воды")

    assert result["pass"] is True
    assert result["data"]["data_source"] == "ozon_seller_cdp"
    assert result["data"]["seller_count"] == 18
    assert result["data"]["conversion_rate"] == 3.2
    assert result["data"]["avg_price_rub"] == 900


def test_generate_keyword_candidates_expands_broad_pet_term_to_cat_toy_terms():
    candidates = _generate_keyword_candidates("不倒翁猫玩具羽毛铃铛", "для животных")

    assert candidates[0] == "для животных"
    assert "игрушка для кошек" in candidates
    assert "интерактивная игрушка для кошек" in candidates
    assert len(candidates) > 1


@pytest.mark.asyncio
async def test_step1_uses_topvisor_ranked_candidates_before_failing_ozon(monkeypatch):
    ozon_queries = []

    class FakeOzonSellerInternalAPI:
        async def get_search_queries(self, text, limit=100, **kwargs):
            ozon_queries.append(text)
            if text == "игрушка для кошек":
                return [
                    OzonKeywordData(
                        query=text,
                        search_count=2400,
                        orders=120,
                        revenue_rub=0,
                        avg_price_rub=650,
                        seller_count=22,
                        conversion_rate=3.4,
                        add_to_cart_rate=0,
                        no_action_rate=0,
                        product_views=0,
                    )
                ]
            return []

        async def close(self):
            return None

    class FakeTopvisorClient:
        def __init__(self, *args, **kwargs):
            pass

        async def get_search_volume(self, keywords):
            return [
                KeywordItem(word=kw, search_volume=5000 if kw == "игрушка для кошек" else 0)
                for kw in keywords
            ]

        async def get_related_keywords(self, keyword):
            if keyword == "для животных":
                return [KeywordItem(word="игрушка для кошек", search_volume=5000)]
            return []

    def fail_legacy_proxy(*args, **kwargs):
        raise AssertionError("Step1 should not call localhost:8001 after a ranked Ozon candidate succeeds")

    monkeypatch.setattr("app.services.translate_sync.translate_sku_to_ru", lambda text: "для животных")
    monkeypatch.setattr("app.services.translate_sync.translate_cn_to_ru", lambda text: "для животных")
    monkeypatch.setattr("app.services.ozon_api.OzonSellerInternalAPI", FakeOzonSellerInternalAPI)
    monkeypatch.setattr("app.services.topvisor_client.TopvisorClient", FakeTopvisorClient)
    monkeypatch.setattr("requests.get", fail_legacy_proxy)

    result = await step1_keyword_opportunity("不倒翁猫玩具羽毛铃铛")

    assert result["pass"] is True
    assert result["data"]["keyword"] == "игрушка для кошек"
    assert result["data"]["data_source"] == "ozon_seller_cdp"
    assert result["data"]["selected_keyword"] == "игрушка для кошек"
    assert result["data"]["keyword_attempts"][0]["keyword"] == "для животных"
    assert result["data"]["keyword_attempts"][0]["status"] == "empty"
    assert len(result["data"]["keyword_candidates"]) <= 4
    assert any(item["keyword"] == "игрушка для кошек" for item in result["data"]["keyword_candidates"])
    assert ozon_queries[:2] == ["для животных", "игрушка для кошек"]
 

class _FakeScalarResult:
    def __init__(self, product):
        self._product = product

    def scalar_one_or_none(self):
        return self._product


class _FakeSession:
    def __init__(self, product):
        self._product = product

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def execute(self, query):
        return _FakeScalarResult(self._product)


class _FakeSessionFactory:
    def __init__(self, product):
        self._product = product

    def __call__(self):
        return _FakeSession(self._product)


class _FakeProductModel:
    id = object()


class _FakeProduct:
    name = "local test product"
    price_cny = 100
    sku_options = [{"name": "default"}]
    url_1688 = "https://example.test/item"
    supplier = "local supplier"


class _FakeSelect:
    def where(self, *args, **kwargs):
        return self


def _install_step5_db_fakes(monkeypatch, product):
    import sys
    import types

    monkeypatch.setitem(
        sys.modules,
        "app.database",
        types.SimpleNamespace(async_session=_FakeSessionFactory(product)),
    )
    monkeypatch.setitem(
        sys.modules,
        "app.models.collected_product",
        types.SimpleNamespace(CollectedProduct=_FakeProductModel),
    )
    monkeypatch.setitem(
        sys.modules,
        "sqlalchemy",
        types.SimpleNamespace(select=lambda model: _FakeSelect()),
    )


@pytest.mark.asyncio
async def test_step5_recognizes_valid_local_vision_report(monkeypatch, tmp_path):
    import app.services.pipeline_validator as validator

    collection_root = tmp_path / "collection_images"
    report_dir = collection_root / "123"
    report_dir.mkdir(parents=True)
    (report_dir / "vision_report.json").write_text(
        json.dumps({
            "status": "vision_analysis_completed",
            "analysis_performed": True,
            "finding_count": 3,
            "blocker": None,
            "provider": "local",
            "model": "fixture",
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(validator, "COLLECTION_IMAGES_ROOT", collection_root)
    _install_step5_db_fakes(monkeypatch, _FakeProduct())

    result = await step5_supply_validation(123, 100, sku_options=[{"name": "blue"}])

    assert result["pass"] is True
    assert result["data"]["vision_evidence_recognized"] is True
    assert result["data"]["vision_evidence"]["finding_count"] == 3
    assert "vision_report.json" in result["data"]["vision_evidence"]["artifact_path"]


@pytest.mark.asyncio
async def test_step5_missing_vision_report_does_not_crash(monkeypatch, tmp_path):
    import app.services.pipeline_validator as validator

    monkeypatch.setattr(validator, "COLLECTION_IMAGES_ROOT", tmp_path / "collection_images")
    _install_step5_db_fakes(monkeypatch, _FakeProduct())

    result = await step5_supply_validation(123, 100, sku_options=[{"name": "blue"}])

    assert result["pass"] is True
    assert result["data"]["vision_evidence_recognized"] is False
    assert result["data"]["vision_evidence"] is None
