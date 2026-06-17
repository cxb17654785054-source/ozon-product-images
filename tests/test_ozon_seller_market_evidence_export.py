# -*- coding: utf-8 -*-
"""Tests for Ozon Seller market-evidence export."""
from __future__ import annotations

import json
import sys

import pytest

from app.services.product_search_keyword_planner import (
    extract_core_keywords_cn,
    plan_product_search_keywords,
)
from app.services.market_evidence_persistence import normalize_ozon_market_evidence
from app.services.ozon_search_query import OzonSearchQueryClient
from tests.test_operator_acceptance import make_product
from tools import export_ozon_seller_market_evidence as exporter
from tools.export_ozon_seller_market_evidence import export_market_evidence


@pytest.mark.asyncio
async def test_cli_product_id_exports_only_requested_product_not_default_limit(tmp_path, monkeypatch):
    exported_product_ids = []
    output = tmp_path / "evidence.json"

    def fake_load_acceptance_products(db_path, json_paths, limit, include_json_fallback=False, **kwargs):
        product_ids = kwargs.get("product_ids")
        if product_ids == [38]:
            return [make_product(38)]
        return [make_product(product_id) for product_id in [3, 4, 5, 6, 63, 62, 61, 60, 59, 56, 55, 54]]

    async def fake_export_market_evidence(
        products,
        output_path,
        cdp_url,
        product_timeout_seconds,
        offline_no_network=False,
        local_candidates_only=False,
    ):
        assert offline_no_network is False
        exported_product_ids.extend(product.id for product in products)
        return {
            "session": {"has_page": True, "is_logged_in": True},
            "products": {str(product.id): {} for product in products},
            "failed_product_ids": [],
        }

    monkeypatch.setattr(sys, "argv", [
        "export_ozon_seller_market_evidence.py",
        "--product-id",
        "38",
        "--output",
        str(output),
    ])
    monkeypatch.setattr(exporter, "load_acceptance_products", fake_load_acceptance_products)
    monkeypatch.setattr(exporter, "export_market_evidence", fake_export_market_evidence)

    exit_code = await exporter.async_main()

    assert exit_code == 0
    assert exported_product_ids == [38]


@pytest.mark.asyncio
async def test_cli_offline_no_network_passes_flag_to_export(tmp_path, monkeypatch):
    captured = {}
    output = tmp_path / "offline-evidence.json"

    def fake_load_acceptance_products(db_path, json_paths, limit, include_json_fallback=False, **kwargs):
        return [make_product(38)]

    async def fake_export_market_evidence(
        products,
        output_path,
        cdp_url,
        product_timeout_seconds,
        offline_no_network=False,
        local_candidates_only=False,
    ):
        captured["product_ids"] = [product.id for product in products]
        captured["output_path"] = output_path
        captured["offline_no_network"] = offline_no_network
        captured["local_candidates_only"] = local_candidates_only
        return {
            "session": {"has_page": True, "is_logged_in": True},
            "products": {str(product.id): {} for product in products},
            "failed_product_ids": [],
        }

    monkeypatch.setattr(sys, "argv", [
        "export_ozon_seller_market_evidence.py",
        "--product-id",
        "38",
        "--output",
        str(output),
        "--offline-no-network",
    ])
    monkeypatch.setattr(exporter, "load_acceptance_products", fake_load_acceptance_products)
    monkeypatch.setattr(exporter, "export_market_evidence", fake_export_market_evidence)

    exit_code = await exporter.async_main()

    assert exit_code == 0
    assert captured == {
        "product_ids": [38],
        "output_path": output,
        "offline_no_network": True,
        "local_candidates_only": False,
    }


@pytest.mark.asyncio
async def test_cli_offline_no_network_returns_success_after_writing_gaps(tmp_path, monkeypatch):
    captured = {}
    output = tmp_path / "offline-gaps.json"

    def fake_load_acceptance_products(db_path, json_paths, limit, include_json_fallback=False, **kwargs):
        return [make_product(38)]

    async def fake_export_market_evidence(
        products,
        output_path,
        cdp_url,
        product_timeout_seconds,
        offline_no_network=False,
        local_candidates_only=False,
    ):
        captured["product_ids"] = [product.id for product in products]
        captured["output_path"] = output_path
        captured["offline_no_network"] = offline_no_network
        captured["local_candidates_only"] = local_candidates_only
        return {
            "session": {
                "has_page": False,
                "is_logged_in": False,
                "needs_login": False,
                "message": (
                    "offline_no_network mode; skipped Ozon Seller session checks "
                    "and network evidence lookup."
                ),
            },
            "products": {
                "38": {
                    "error_code": "offline_no_network",
                    "market_evidence_gaps": [
                        "search_count",
                        "seller_count",
                        "conversion_rate",
                        "market_avg_price",
                    ],
                    "review_risk_evidence_gaps": [
                        "avg_review_count",
                        "avg_rating",
                    ],
                    "candidate_queries": [],
                },
            },
            "failed_product_ids": [38],
        }

    monkeypatch.setattr(sys, "argv", [
        "export_ozon_seller_market_evidence.py",
        "--product-id",
        "38",
        "--output",
        str(output),
        "--offline-no-network",
    ])
    monkeypatch.setattr(exporter, "load_acceptance_products", fake_load_acceptance_products)
    monkeypatch.setattr(exporter, "export_market_evidence", fake_export_market_evidence)

    exit_code = await exporter.async_main()

    assert exit_code == 0
    assert captured == {
        "product_ids": [38],
        "output_path": output,
        "offline_no_network": True,
        "local_candidates_only": False,
    }


@pytest.mark.asyncio
async def test_cli_keywords_are_parsed_and_passed_to_export(tmp_path, monkeypatch):
    captured = {}
    output = tmp_path / "forced-keywords.json"

    def fake_load_acceptance_products(db_path, json_paths, limit, include_json_fallback=False, **kwargs):
        return [make_product(38)]

    async def fake_export_market_evidence(
        products,
        output_path,
        cdp_url,
        product_timeout_seconds,
        offline_no_network=False,
        local_candidates_only=False,
        forced_keywords=None,
    ):
        captured["forced_keywords"] = forced_keywords
        return {
            "session": {"has_page": True, "is_logged_in": True},
            "products": {str(product.id): {} for product in products},
            "failed_product_ids": [],
        }

    monkeypatch.setattr(sys, "argv", [
        "export_ozon_seller_market_evidence.py",
        "--product-id",
        "38",
        "--output",
        str(output),
        "--keywords",
        "миска для медленного кормления",
        "интерактивная кормушка для кошек и собак",
        "--keywords",
        "медленная кормушка для собак и кошек",
    ])
    monkeypatch.setattr(exporter, "load_acceptance_products", fake_load_acceptance_products)
    monkeypatch.setattr(exporter, "export_market_evidence", fake_export_market_evidence)

    exit_code = await exporter.async_main()

    assert exit_code == 0
    assert captured["forced_keywords"] == [
        "миска для медленного кормления",
        "интерактивная кормушка для кошек и собак",
        "медленная кормушка для собак и кошек",
    ]


@pytest.mark.asyncio
async def test_cli_keywords_file_reads_utf8_russian_without_mojibake(tmp_path, monkeypatch):
    captured = {}
    output = tmp_path / "forced-keywords-file.json"
    keywords_file = tmp_path / "keywords-ru.txt"
    keywords = [
        "миска для медленного кормления",
        "интерактивная кормушка для кошек и собак",
        "медленная кормушка для собак и кошек",
    ]
    keywords_file.write_text("\n".join(keywords + ["", keywords[0].upper()]), encoding="utf-8")

    def fake_load_acceptance_products(db_path, json_paths, limit, include_json_fallback=False, **kwargs):
        return [make_product(38)]

    async def fake_export_market_evidence(
        products,
        output_path,
        cdp_url,
        product_timeout_seconds,
        offline_no_network=False,
        local_candidates_only=False,
        forced_keywords=None,
    ):
        captured["forced_keywords"] = forced_keywords
        return {
            "session": {"has_page": True, "is_logged_in": True},
            "products": {str(product.id): {} for product in products},
            "failed_product_ids": [],
        }

    monkeypatch.setattr(sys, "argv", [
        "export_ozon_seller_market_evidence.py",
        "--product-id",
        "38",
        "--output",
        str(output),
        "--keywords",
        "  миска для медленного кормления  ",
        "--keywords-file",
        str(keywords_file),
    ])
    monkeypatch.setattr(exporter, "load_acceptance_products", fake_load_acceptance_products)
    monkeypatch.setattr(exporter, "export_market_evidence", fake_export_market_evidence)

    exit_code = await exporter.async_main()

    assert exit_code == 0
    assert captured["forced_keywords"] == keywords


@pytest.mark.asyncio
async def test_product_38_export_builds_offline_market_evidence_payload_shape(tmp_path, monkeypatch):
    product = make_product(38, name="product 38 mocked pet toy", keyword_ru="", title_ru_seo="")
    output = tmp_path / "product-38-market-evidence.json"
    fallback_api_calls = []

    class FakeCandidate:
        query_ru = "cat toy"
        core_keyword_cn = "pet toy"
        source = "test_fixture"
        topvisor_search_volume = 500

        def as_dict(self):
            return {
                "query_ru": self.query_ru,
                "core_keyword_cn": self.core_keyword_cn,
                "source": self.source,
                "topvisor_search_volume": self.topvisor_search_volume,
            }

    class FakeSessionManager:
        cdp_url = ""

        async def check_session(self):
            return {
                "has_page": True,
                "is_logged_in": True,
                "needs_login": False,
                "message": "ok",
            }

    class FakeRow:
        query = "cat toy"
        search_count = 2400
        seller_count = 21
        conversion_rate = 3.4
        avg_price_rub = 890

    class FakeFallbackApi:
        cdp_url = ""

        async def get_search_queries(self, text, limit=5):
            fallback_api_calls.append((text, limit))
            return []

        async def close(self):
            return None

    async def fake_ws_url(cdp_url):
        return "ws://seller"

    async def fake_query(ws_url, keyword):
        return [FakeRow()]

    async def fake_topvisor(words):
        return {"cat toy": 500}

    async def fake_plan_product_search_keywords(product, topvisor_volume_lookup):
        return [FakeCandidate()]

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FakeSessionManager)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSellerInternalAPI", FakeFallbackApi)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._seller_page_ws_url", fake_ws_url)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._query_market_via_cookie_api", fake_query)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._topvisor_volume_lookup", fake_topvisor)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.plan_product_search_keywords", fake_plan_product_search_keywords)

    result = await export_market_evidence([product], output)

    assert result["failed_product_ids"] == []
    assert set(result["products"]) == {"38"}
    market_evidence = result["products"]["38"]["market_evidence"]
    assert market_evidence["market_avg_price"] > 0
    assert normalize_ozon_market_evidence(market_evidence)["market_avg_price"] == 890.0
    assert json.loads(output.read_text(encoding="utf-8"))["products"]["38"]["market_evidence"] == market_evidence
    assert output.parent == tmp_path
    assert fallback_api_calls == []


@pytest.mark.asyncio
async def test_forced_keywords_prioritize_candidate_queries_over_default_planner(tmp_path, monkeypatch):
    product = make_product(38, name="product 38 forced keyword test", keyword_ru="", title_ru_seo="")
    output = tmp_path / "product-38-forced-keywords.json"
    requested_keywords = []
    forced_keywords = [
        "миска для медленного кормления",
        "интерактивная кормушка для кошек и собак",
        "медленная кормушка для собак и кошек",
    ]

    class FakeSessionManager:
        cdp_url = ""

        async def check_session(self):
            return {
                "has_page": True,
                "is_logged_in": True,
                "needs_login": False,
                "message": "ok",
            }

    class FakeRow:
        query = "миска для медленного кормления"
        search_count = 2400
        seller_count = 21
        conversion_rate = 3.4
        avg_price_rub = 890

    class FakeFallbackApi:
        cdp_url = ""

        async def get_search_queries(self, text, limit=5):
            requested_keywords.append(text)
            return [FakeRow()] if text == forced_keywords[0] else []

        async def close(self):
            return None

    async def fake_ws_url(cdp_url):
        return ""

    async def fail_query_market_via_cookie_api(ws_url, keyword):
        pytest.fail("_query_market_via_cookie_api must not be called when ws_url is empty")

    async def fail_plan_product_search_keywords(*args, **kwargs):
        pytest.fail("plan_product_search_keywords must not be called when forced keywords are provided")

    async def fail_topvisor(words):
        pytest.fail("_topvisor_volume_lookup must not be called when forced keywords are provided")

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FakeSessionManager)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSellerInternalAPI", FakeFallbackApi)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._seller_page_ws_url", fake_ws_url)
    monkeypatch.setattr(
        "tools.export_ozon_seller_market_evidence._query_market_via_cookie_api",
        fail_query_market_via_cookie_api,
    )
    monkeypatch.setattr(
        "tools.export_ozon_seller_market_evidence.plan_product_search_keywords",
        fail_plan_product_search_keywords,
    )
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._topvisor_volume_lookup", fail_topvisor)

    result = await export_market_evidence([product], output, forced_keywords=forced_keywords)

    assert requested_keywords == ["миска для медленного кормления"]
    item = result["products"]["38"]
    assert item["requested_keyword"] == "миска для медленного кормления"
    assert item["keyword_source"] == "forced_cli_keyword"
    assert item["candidate_queries"] == [
        {"query_ru": keyword, "core_keyword_cn": "", "source": "forced_cli_keyword", "topvisor_search_volume": 0}
        for keyword in forced_keywords
    ]


@pytest.mark.asyncio
async def test_offline_no_network_mode_skips_cdp_seller_topvisor_and_ai_calls(tmp_path, monkeypatch):
    product = make_product(38, name="product 38 offline boundary", keyword_ru="", title_ru_seo="")
    output = tmp_path / "offline-market-evidence.json"

    def fail_if_called(name):
        pytest.fail(f"{name} must not be called in offline_no_network mode")

    class FailSessionManager:
        cdp_url = ""

        async def check_session(self):
            fail_if_called("OzonSessionManager.check_session")

    class FailSellerInternalAPI:
        cdp_url = ""

        async def get_search_queries(self, text, limit=5):
            fail_if_called("OzonSellerInternalAPI.get_search_queries")

        async def close(self):
            return None

    async def fail_seller_page_ws_url(cdp_url):
        fail_if_called("_seller_page_ws_url")

    async def fail_query_market_via_cookie_api(ws_url, keyword):
        fail_if_called("_query_market_via_cookie_api")

    async def fail_topvisor_volume_lookup(words):
        fail_if_called("_topvisor_volume_lookup")

    async def fake_plan_product_search_keywords(product, *, topvisor_volume_lookup=None, ai_core_keyword_lookup=None):
        assert ai_core_keyword_lookup is None
        return []

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FailSessionManager)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSellerInternalAPI", FailSellerInternalAPI)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._seller_page_ws_url", fail_seller_page_ws_url)
    monkeypatch.setattr(
        "tools.export_ozon_seller_market_evidence._query_market_via_cookie_api",
        fail_query_market_via_cookie_api,
    )
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._topvisor_volume_lookup", fail_topvisor_volume_lookup)
    monkeypatch.setattr(
        "tools.export_ozon_seller_market_evidence.plan_product_search_keywords",
        fake_plan_product_search_keywords,
    )

    result = await export_market_evidence([product], output, offline_no_network=True)

    assert output.parent == tmp_path
    assert output.exists()
    assert set(result["products"]) == {"38"}


@pytest.mark.asyncio
async def test_export_market_evidence_writes_login_blocker_without_session(tmp_path, monkeypatch):
    async def fake_session():
        return {
            "has_page": False,
            "is_logged_in": False,
            "needs_login": True,
            "message": "open seller page",
        }

    class FakeSessionManager:
        cdp_url = ""

        async def check_session(self):
            return await fake_session()

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FakeSessionManager)
    output = tmp_path / "evidence.json"

    result = await export_market_evidence([make_product(1)], output)

    assert result["session"]["needs_login"] is True
    assert result["failed_product_ids"] == [1]
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["products"]["1"]["market_evidence_gaps"] == [
        "search_count",
        "seller_count",
        "conversion_rate",
        "market_avg_price",
    ]


def test_extract_core_keywords_cn_strips_noisy_1688_title():
    title = "跨境自动智能跑跑车猫玩具遥控自嗨解闷猫咪玩具逗猫棒猫宠物玩具"

    keywords = extract_core_keywords_cn(title)

    assert keywords[:2] == ["猫玩具", "逗猫玩具"]
    assert title not in keywords


def test_extract_core_keywords_cn_handles_generic_pet_toy_title():
    title = "狗狗猫咪宠物玩具不倒翁扭扭玩具玩耍陪伴解闷逗狗耐抓耐咬旋转"

    keywords = extract_core_keywords_cn(title)

    assert keywords[0] == "宠物玩具"
    assert title not in keywords


@pytest.mark.asyncio
async def test_keyword_planner_prioritizes_topvisor_positive_short_keyword():
    product = make_product(
        2,
        name="宠物外出水杯狗水壶便携式户外饮水器跨境厂家批发",
        keyword_ru="",
        title_ru_seo="",
    )

    async def fake_topvisor(words):
        return {word: 0 for word in words} | {"поилка для собак": 1200}

    candidates = await plan_product_search_keywords(
        product,
        topvisor_volume_lookup=fake_topvisor,
        ai_core_keyword_lookup=None,
    )

    assert candidates[0].core_keyword_cn == "狗水壶"
    assert candidates[0].query_ru == "поилка для собак"
    assert candidates[0].source == "topvisor_positive"
    assert candidates[0].topvisor_search_volume == 1200


@pytest.mark.asyncio
async def test_export_uses_cleaned_keyword_not_full_product_title(tmp_path, monkeypatch):
    product_title = "跨境自动智能跑跑车猫玩具遥控自嗨解闷猫咪玩具逗猫棒猫宠物玩具"
    product = make_product(3, name=product_title, keyword_ru="", title_ru_seo="")
    requested_keywords = []

    class FakeSessionManager:
        cdp_url = ""

        async def check_session(self):
            return {
                "has_page": True,
                "is_logged_in": True,
                "needs_login": False,
                "message": "ok",
            }

    class FakeRow:
        query = "игрушка для кошек"
        search_count = 2400
        seller_count = 21
        conversion_rate = 3.4
        avg_price_rub = 890

    class FakeFallbackApi:
        cdp_url = ""

        async def get_search_queries(self, text, limit=5):
            return []

        async def close(self):
            return None

    async def fake_ws_url(cdp_url):
        return "ws://seller"

    async def fake_query(ws_url, keyword):
        requested_keywords.append(keyword)
        return [FakeRow()]

    async def fake_topvisor(words):
        return {"игрушка для кошек": 500}

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FakeSessionManager)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSellerInternalAPI", FakeFallbackApi)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._seller_page_ws_url", fake_ws_url)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._query_market_via_cookie_api", fake_query)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._topvisor_volume_lookup", fake_topvisor)

    result = await export_market_evidence([product], tmp_path / "evidence.json")

    assert requested_keywords == ["игрушка для кошек"]
    assert product_title not in requested_keywords
    evidence = result["products"]["3"]
    assert evidence["requested_keyword"] == "игрушка для кошек"
    assert evidence["core_keyword_cn"] == "猫玩具"
    assert evidence["topvisor_search_volume"] == 500


@pytest.mark.asyncio
async def test_export_preserves_verified_review_risk_fields_when_seller_row_has_them(tmp_path, monkeypatch):
    product = make_product(6, name="猫窝", keyword_ru="", title_ru_seo="")

    class FakeSessionManager:
        cdp_url = ""

        async def check_session(self):
            return {
                "has_page": True,
                "is_logged_in": True,
                "needs_login": False,
                "message": "ok",
            }

    class FakeRow:
        query = "лежанка для кошек"
        search_count = 3600
        seller_count = 18
        conversion_rate = 4.8
        avg_price_rub = 1290
        avg_review_count = 84
        avg_rating = 4.3

    class FakeFallbackApi:
        cdp_url = ""

        async def get_search_queries(self, text, limit=5):
            return []

        async def close(self):
            return None

    async def fake_ws_url(cdp_url):
        return "ws://seller"

    async def fake_query(ws_url, keyword):
        return [FakeRow()]

    async def fake_topvisor(words):
        return {"лежанка для кошек": 900}

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FakeSessionManager)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSellerInternalAPI", FakeFallbackApi)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._seller_page_ws_url", fake_ws_url)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._query_market_via_cookie_api", fake_query)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._topvisor_volume_lookup", fake_topvisor)

    result = await export_market_evidence([product], tmp_path / "evidence.json")

    market_evidence = result["products"]["6"]["market_evidence"]
    assert market_evidence["avg_review_count"] == 84
    assert market_evidence["avg_rating"] == 4.3
    assert result["products"]["6"]["review_risk_evidence_gaps"] == []


@pytest.mark.asyncio
async def test_export_marks_review_risk_gaps_when_seller_row_lacks_review_fields(tmp_path, monkeypatch):
    product = make_product(6, name="猫窝", keyword_ru="", title_ru_seo="")

    class FakeSessionManager:
        cdp_url = ""

        async def check_session(self):
            return {
                "has_page": True,
                "is_logged_in": True,
                "needs_login": False,
                "message": "ok",
            }

    class FakeRow:
        query = "лежанка для кошек"
        search_count = 3600
        seller_count = 18
        conversion_rate = 4.8
        avg_price_rub = 1290

    class FakeFallbackApi:
        cdp_url = ""

        async def get_search_queries(self, text, limit=5):
            return []

        async def close(self):
            return None

    async def fake_ws_url(cdp_url):
        return "ws://seller"

    async def fake_query(ws_url, keyword):
        return [FakeRow()]

    async def fake_topvisor(words):
        return {"лежанка для кошек": 900}

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FakeSessionManager)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSellerInternalAPI", FakeFallbackApi)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._seller_page_ws_url", fake_ws_url)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._query_market_via_cookie_api", fake_query)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._topvisor_volume_lookup", fake_topvisor)

    result = await export_market_evidence([product], tmp_path / "evidence.json")

    item = result["products"]["6"]
    assert "avg_review_count" not in item["market_evidence"]
    assert "avg_rating" not in item["market_evidence"]
    assert item["review_risk_evidence_gaps"] == ["avg_review_count", "avg_rating"]


@pytest.mark.asyncio
async def test_export_records_seller_api_403_diagnostics_when_fallback_has_no_rows(tmp_path, monkeypatch):
    product = make_product(38, name="product 38 seller forbidden", keyword_ru="", title_ru_seo="")
    output = tmp_path / "evidence.json"
    forced_keywords = ["миска для медленного кормления"]

    class FakeSessionManager:
        cdp_url = ""

        async def check_session(self):
            return {
                "has_page": True,
                "is_logged_in": True,
                "needs_login": False,
                "message": "ok",
            }

    class FakeFallbackApi:
        cdp_url = ""

        async def get_search_queries(self, text, limit=5):
            return []

        async def close(self):
            return None

    async def fake_ws_url(cdp_url):
        return "ws://seller"

    async def fake_query(ws_url, keyword):
        return {
            "rows": [],
            "diagnostics": {
                "seller_api_forbidden": True,
                "seller_api_status_code": 403,
                "seller_api_endpoint_domain": "seller.ozon.ru",
                "seller_query_transport": "python_http_cookie_api",
            },
        }

    async def fail_topvisor(words):
        pytest.fail("forced keywords must not call Topvisor lookup")

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FakeSessionManager)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSellerInternalAPI", FakeFallbackApi)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._seller_page_ws_url", fake_ws_url)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._query_market_via_cookie_api", fake_query)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._topvisor_volume_lookup", fail_topvisor)

    result = await export_market_evidence([product], output, forced_keywords=forced_keywords)

    assert result["failed_product_ids"] == [38]
    diagnostics = result["products"]["38"]["seller_query_diagnostics"]
    assert diagnostics["seller_api_forbidden"] is True
    assert diagnostics["seller_api_status_code"] == 403
    assert diagnostics["seller_api_endpoint_domain"] == "seller.ozon.ru"
    assert diagnostics["seller_query_transport"] == "python_http_cookie_api"
    assert diagnostics["fallback_attempted"] is True
    assert diagnostics["fallback_transport"] == "cdp_page_table"
    assert diagnostics["fallback_rows_count"] == 0
    assert diagnostics["invalid_for_pricing"] is True
    assert diagnostics["invalid_reason"] == "seller_api_forbidden_and_no_fallback_rows"

    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["products"]["38"]["seller_query_diagnostics"] == diagnostics


@pytest.mark.asyncio
async def test_export_writes_review_gap_when_seller_query_times_out(tmp_path, monkeypatch):
    product = make_product(6, name="猫窝", keyword_ru="", title_ru_seo="")

    class FakeSessionManager:
        cdp_url = ""

        async def check_session(self):
            return {
                "has_page": True,
                "is_logged_in": True,
                "needs_login": False,
                "message": "ok",
            }

    class FakeFallbackApi:
        cdp_url = ""

        async def get_search_queries(self, text, limit=5):
            await pytest.importorskip("asyncio").sleep(10)
            return []

        async def close(self):
            return None

    async def fake_ws_url(cdp_url):
        return "ws://seller"

    async def fake_query(ws_url, keyword):
        await pytest.importorskip("asyncio").sleep(10)
        return []

    async def fake_topvisor(words):
        return {"лежанка для кошек": 900}

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FakeSessionManager)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSellerInternalAPI", FakeFallbackApi)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._seller_page_ws_url", fake_ws_url)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._query_market_via_cookie_api", fake_query)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._topvisor_volume_lookup", fake_topvisor)

    output = tmp_path / "evidence.json"

    result = await export_market_evidence([product], output, product_timeout_seconds=0.01)

    item = result["products"]["6"]
    assert result["failed_product_ids"] == [6]
    assert item["review_risk_evidence_gaps"] == ["avg_review_count", "avg_rating"]
    assert item["error_code"] == "seller_query_timeout"
    assert json.loads(output.read_text(encoding="utf-8"))["products"]["6"]["error_code"] == "seller_query_timeout"


def test_search_query_parser_preserves_review_risk_aliases_from_raw_seller_response():
    client = OzonSearchQueryClient()

    rows = client._parse_response(
        {
            "data": [
                {
                    "query": "лежанка для кошек",
                    "count": 3600,
                    "uniqQueriesWCa": 220,
                    "ca": 6.1,
                    "ord": 120,
                    "searchUsersToOrdUsers": 4.8,
                    "gmv": 154800,
                    "avgCaRub": 1290,
                    "itemsViews": 980,
                    "uniqSellers": 18,
                    "usersWithoutInterectionCount": 30,
                    "usersWithoutInterectionShare": 0.8,
                    "avgReviews": 84,
                    "rating": 4.3,
                }
            ]
        },
        "days_7",
    )

    assert rows[0].avg_review_count == 84
    assert rows[0].avg_rating == 4.3


@pytest.mark.asyncio
async def test_offline_no_network_includes_local_candidate_queries(tmp_path):
    """RED test: offline mode should emit local candidate_queries without network calls."""
    from app.services.product_search_keyword_planner import russian_keyword_candidates_for_title

    product = make_product(
        38,
        name="宠物360°旋转漏食盘 狗狗慢食碗 猫咪益智漏食玩具 宠物用品批发",
        keyword_ru="",
        title_ru_seo="",
    )
    output = tmp_path / "offline-with-candidates.json"

    result = await export_market_evidence([product], output, offline_no_network=True)

    assert result["session"]["has_page"] is False
    assert result["session"]["is_logged_in"] is False
    assert set(result["products"]) == {"38"}

    product_result = result["products"]["38"]
    assert product_result["error_code"] == "offline_no_network"
    assert set(product_result["market_evidence_gaps"]) == {
        "search_count",
        "seller_count",
        "conversion_rate",
        "market_avg_price",
    }
    assert "market_evidence" not in product_result or product_result.get("market_evidence") is None

    expected_candidates = russian_keyword_candidates_for_title(product.name)
    assert product_result["candidate_queries"] == expected_candidates
    assert expected_candidates == [
        "игрушка кормушка для кошек",
        "игрушка с кормом для кошек",
    ]


@pytest.mark.asyncio
async def test_local_candidates_only_skips_plan_product_search_keywords(tmp_path, monkeypatch):
    """RED test: --local-candidates-only should use russian_keyword_candidates_for_title
    and NOT call plan_product_search_keywords (which may trigger Topvisor/AI)."""
    from app.services.product_search_keyword_planner import russian_keyword_candidates_for_title

    product = make_product(
        38,
        name="宠物360°旋转漏食盘 狗狗慢食碗 猫咪益智漏食玩具 宠物用品批发",
        keyword_ru="",
        title_ru_seo="",
    )
    output = tmp_path / "local-candidates-only.json"

    # Mock session as logged in to avoid real CDP calls
    class FakeSessionManager:
        cdp_url = ""

        async def check_session(self):
            return {
                "has_page": True,
                "is_logged_in": True,
                "needs_login": False,
                "message": "ok",
            }

    class FakeFallbackApi:
        cdp_url = ""

        async def get_search_queries(self, text, limit=5):
            return []

        async def close(self):
            return None

    async def fake_ws_url(cdp_url):
        return ""

    async def fake_query(ws_url, keyword):
        # Return empty to trigger fallback API path which also returns empty
        return []

    def fail_if_plan_called(*args, **kwargs):
        pytest.fail("plan_product_search_keywords must not be called in local_candidates_only mode")

    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSessionManager", FakeSessionManager)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence.OzonSellerInternalAPI", FakeFallbackApi)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._seller_page_ws_url", fake_ws_url)
    monkeypatch.setattr("tools.export_ozon_seller_market_evidence._query_market_via_cookie_api", fake_query)
    monkeypatch.setattr(
        "tools.export_ozon_seller_market_evidence.plan_product_search_keywords",
        fail_if_plan_called,
    )

    # local_candidates_only=True should use local candidates without calling plan_product_search_keywords
    result = await export_market_evidence(
        [product],
        output,
        offline_no_network=False,
        local_candidates_only=True,
    )

    # Verify local candidates are used
    expected_candidates = russian_keyword_candidates_for_title(product.name)
    assert expected_candidates == [
        "игрушка кормушка для кошек",
        "игрушка с кормом для кошек",
    ]

    # The test expects no search-query results (empty mock responses), so product should fail
    # but candidate_queries should contain the local candidates
    product_result = result["products"]["38"]
    assert product_result["candidate_queries"] == [
        {"query_ru": q, "core_keyword_cn": "", "source": "local_candidate", "topvisor_search_volume": 0}
        for q in expected_candidates
    ]
