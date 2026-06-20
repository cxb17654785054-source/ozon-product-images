import hashlib

import httpx
import pytest
from fastapi import HTTPException

from app.routers.collection import get_1688_detail_from_api
from app.config import settings
from app.services.ali1688_detail_api import (
    Ali1688DetailApiConfig,
    build_official_detail_params,
    extract_offer_id,
    fetch_1688_detail,
    normalize_1688_detail_payload,
    sign_official_params,
)


def test_extract_offer_id_accepts_detail_url_and_plain_id():
    assert extract_offer_id("https://detail.1688.com/offer/1054312269671.html") == "1054312269671"
    assert extract_offer_id("1054312269671") == "1054312269671"
    assert extract_offer_id("https://example.com/no-offer") == ""


def test_sign_official_params_sorts_params_and_excludes_sign():
    params = {
        "offerId": "1054312269671",
        "appKey": "app",
        "requestTime": "1700000000000",
        "country": "zh",
        "sign": "old",
    }

    expected_base = "appKey=app&country=zh&offerId=1054312269671&requestTime=1700000000000&secret=secret"
    assert sign_official_params(params, "secret") == hashlib.md5(expected_base.encode("utf-8")).hexdigest().upper()


def test_build_official_detail_params_includes_signature():
    params = build_official_detail_params(
        app_key="app",
        app_secret="secret",
        offer_id="1054312269671",
        country="zh",
        request_time="1700000000000",
    )

    assert params["offerId"] == "1054312269671"
    assert params["appKey"] == "app"
    assert params["country"] == "zh"
    assert params["requestTime"] == "1700000000000"
    assert params["sign"] == sign_official_params(params, "secret")


def test_normalize_1688_detail_payload_extracts_useful_page_equivalent_fields():
    payload = {
        "offerId": 1054312269671,
        "subject": "冰岚电动车成人电动自行车",
        "productImage": {"images": ["https://img/main.jpg", "https://img/detail.jpg"]},
        "mainVideo": "https://video/main.mp4",
        "productSaleInfo": {
            "priceRangeList": [
                {"startQuantity": 2, "price": "13.9"},
                {"startQuantity": 20, "price": "13.5"},
            ],
            "amountOnSale": 99,
            "unitInfo": {"unit": "件"},
        },
        "productShippingInfo": {"sendGoodsAddressText": "广东省广州市"},
        "productSkuInfoList": [
            {
                "skuId": "sku-1",
                "specAttrs": "颜色:红色",
                "amountOnSale": 5,
                "price": "13.9",
            }
        ],
        "skuShippingInfoList": [
            {"skuId": "sku-1", "length": 10, "width": 20, "height": 30, "weight": 0.65}
        ],
        "sellerLoginId": "seller",
        "sellerMemberId": "member",
        "companyName": "永康市城关江城五金工具厂",
    }

    normalized = normalize_1688_detail_payload(payload, provider="official")

    assert normalized["offer_id"] == "1054312269671"
    assert normalized["title"] == "冰岚电动车成人电动自行车"
    assert normalized["images"] == ["https://img/main.jpg", "https://img/detail.jpg"]
    assert normalized["videos"] == ["https://video/main.mp4"]
    assert normalized["price_ranges"][0]["start_quantity"] == 2
    assert normalized["unit"] == "件"
    assert normalized["send_goods_address"] == "广东省广州市"
    assert normalized["sku_infos"][0]["sku_id"] == "sku-1"
    assert normalized["sku_shipping_infos"][0]["weight"] == 0.65
    assert normalized["seller"]["company_name"] == "永康市城关江城五金工具厂"
    assert normalized["raw_provider"] == "official"


@pytest.mark.asyncio
async def test_fetch_1688_detail_uses_server_side_third_party_key_without_leaking_secret():
    captured = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"item": {"offerId": "1054312269671", "subject": "测试商品"}})

    config = Ali1688DetailApiConfig(
        provider="idatariver",
        detail_api_key="secret-api-key",
        detail_base_url="https://apiok.us/api/fbd7/item/detail/v1",
    )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        detail = await fetch_1688_detail("1054312269671", config=config, client=client)

    assert detail["title"] == "测试商品"
    assert "apikey=secret-api-key" in captured["url"]
    assert detail["request"]["redacted_params"]["apikey"] == "***"
    assert detail["request"]["redacted_params"]["item_id"] == "1054312269671"


@pytest.mark.asyncio
async def test_collection_detail_route_is_disabled_without_provider(monkeypatch):
    monkeypatch.setattr(settings, "ali_detail_provider", "disabled")

    with pytest.raises(HTTPException) as exc:
        await get_1688_detail_from_api("1054312269671")

    assert exc.value.status_code == 503
    assert exc.value.detail == "1688_detail_api_disabled"
