from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx


OFFICIAL_DETAIL_ENDPOINT = "https://openapi.1688.com/alibaba/product/queryProductDetail"


@dataclass(frozen=True)
class Ali1688DetailApiConfig:
    provider: str = "disabled"
    app_key: str = ""
    app_secret: str = ""
    country: str = "zh"
    detail_api_key: str = ""
    detail_base_url: str = "https://apiok.us/api/fbd7/item/detail/v1"
    timeout_seconds: float = 20.0


class Ali1688DetailApiError(RuntimeError):
    pass


def extract_offer_id(value: str) -> str:
    text = str(value or "").strip()
    if re.fullmatch(r"\d{6,}", text):
        return text
    match = re.search(r"/offer/(\d+)\.html", text)
    return match.group(1) if match else ""


def sign_official_params(params: dict[str, Any], app_secret: str) -> str:
    signable = {
        key: value
        for key, value in params.items()
        if key != "sign" and value is not None and value != ""
    }
    base = "&".join(f"{key}={signable[key]}" for key in sorted(signable))
    if base:
        base = f"{base}&secret={app_secret}"
    else:
        base = f"secret={app_secret}"
    return hashlib.md5(base.encode("utf-8")).hexdigest().upper()


def build_official_detail_params(
    *,
    app_key: str,
    app_secret: str,
    offer_id: str,
    country: str = "zh",
    request_time: str | None = None,
) -> dict[str, str]:
    params = {
        "appKey": app_key,
        "offerId": offer_id,
        "country": country or "zh",
        "requestTime": request_time or str(int(time.time() * 1000)),
    }
    params["sign"] = sign_official_params(params, app_secret)
    return params


def _as_list(value: Any) -> list[Any]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    return [value]


def _first_dict(*values: Any) -> dict[str, Any]:
    for value in values:
        if isinstance(value, dict):
            return value
    return {}


def _pick_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    for key in ("result", "data", "item", "product", "productInfo"):
        value = payload.get(key)
        if isinstance(value, dict):
            return value
    return payload


def normalize_1688_detail_payload(payload: dict[str, Any], *, provider: str) -> dict[str, Any]:
    data = _pick_payload(payload)
    sale_info = _first_dict(data.get("productSaleInfo"), data.get("saleInfo"))
    shipping_info = _first_dict(data.get("productShippingInfo"), data.get("shippingInfo"))
    unit_info = _first_dict(sale_info.get("unitInfo"), data.get("unitInfo"))
    image_info = _first_dict(data.get("productImage"), data.get("image"))
    seller = {
        "seller_login_id": data.get("sellerLoginId") or data.get("seller_login_id") or "",
        "seller_member_id": str(data.get("sellerMemberId") or data.get("seller_member_id") or ""),
        "company_name": data.get("companyName") or data.get("company_name") or "",
    }
    price_ranges = []
    for item in _as_list(sale_info.get("priceRangeList") or data.get("priceRangeList")):
        if not isinstance(item, dict):
            continue
        price_ranges.append(
            {
                "start_quantity": item.get("startQuantity") or item.get("beginAmount") or item.get("quantity"),
                "price": item.get("price"),
            }
        )

    sku_infos = []
    for item in _as_list(data.get("productSkuInfoList") or data.get("skuInfos") or data.get("skus")):
        if not isinstance(item, dict):
            continue
        sku_infos.append(
            {
                "sku_id": str(item.get("skuId") or item.get("sku_id") or ""),
                "spec_attrs": item.get("specAttrs") or item.get("spec_attrs") or item.get("attributes") or "",
                "amount_on_sale": item.get("amountOnSale") or item.get("stock"),
                "price": item.get("price"),
            }
        )

    sku_shipping_infos = []
    for item in _as_list(data.get("skuShippingInfoList") or data.get("sku_shipping_infos")):
        if not isinstance(item, dict):
            continue
        sku_shipping_infos.append(
            {
                "sku_id": str(item.get("skuId") or item.get("sku_id") or ""),
                "length": item.get("length"),
                "width": item.get("width"),
                "height": item.get("height"),
                "weight": item.get("weight"),
            }
        )

    videos = []
    for value in (data.get("mainVideo"), data.get("detailVideo"), data.get("main_video"), data.get("detail_video")):
        videos.extend(str(item) for item in _as_list(value) if item)

    return {
        "raw_provider": provider,
        "offer_id": str(data.get("offerId") or data.get("offer_id") or ""),
        "title": data.get("subject") or data.get("title") or "",
        "images": [str(item) for item in _as_list(image_info.get("images") or data.get("images")) if item],
        "videos": videos,
        "attributes": _as_list(data.get("productAttributeList") or data.get("attributes")),
        "sku_infos": sku_infos,
        "price_ranges": price_ranges,
        "amount_on_sale": sale_info.get("amountOnSale") or data.get("amountOnSale"),
        "unit": unit_info.get("unit") or data.get("offerUnit") or data.get("unit") or "",
        "top_category_id": data.get("topCategoryId") or data.get("top_category_id"),
        "send_goods_address": shipping_info.get("sendGoodsAddressText") or shipping_info.get("send_goods_address") or "",
        "sku_shipping_infos": sku_shipping_infos,
        "seller": seller,
        "raw": payload,
    }


def _redact_params(params: dict[str, Any]) -> dict[str, Any]:
    redacted = dict(params)
    for key in ("apikey", "apiKey", "appSecret", "secret", "sign"):
        if key in redacted:
            redacted[key] = "***"
    return redacted


async def fetch_1688_detail(
    offer_or_url: str,
    *,
    config: Ali1688DetailApiConfig,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    offer_id = extract_offer_id(offer_or_url)
    if not offer_id:
        raise Ali1688DetailApiError("missing_offer_id")

    provider = (config.provider or "disabled").lower()
    if provider in {"", "disabled", "none"}:
        raise Ali1688DetailApiError("1688_detail_api_disabled")

    if provider in {"idatariver", "third_party"}:
        if not config.detail_api_key:
            raise Ali1688DetailApiError("missing_1688_detail_api_key")
        url = config.detail_base_url
        params = {"apikey": config.detail_api_key, "item_id": offer_id}
    elif provider == "official":
        if not config.app_key or not config.app_secret:
            raise Ali1688DetailApiError("missing_1688_official_credentials")
        url = OFFICIAL_DETAIL_ENDPOINT
        params = build_official_detail_params(
            app_key=config.app_key,
            app_secret=config.app_secret,
            offer_id=offer_id,
            country=config.country,
        )
    else:
        raise Ali1688DetailApiError(f"unsupported_1688_detail_provider:{config.provider}")

    owns_client = client is None
    active_client = client or httpx.AsyncClient(timeout=config.timeout_seconds, follow_redirects=True)
    try:
        response = await active_client.get(url, params=params)
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPError as exc:
        raise Ali1688DetailApiError(f"1688_detail_api_http_error:{exc}") from exc
    except ValueError as exc:
        raise Ali1688DetailApiError("1688_detail_api_invalid_json") from exc
    finally:
        if owns_client:
            await active_client.aclose()

    normalized = normalize_1688_detail_payload(payload, provider=provider)
    normalized["request"] = {
        "provider": provider,
        "offer_id": offer_id,
        "url": url,
        "redacted_params": _redact_params(params),
    }
    return normalized
