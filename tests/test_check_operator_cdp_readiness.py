# -*- coding: utf-8 -*-
"""Tests for the operator CDP readiness check."""
from __future__ import annotations

import json

import httpx
import pytest

from tools.check_operator_cdp_readiness import check_cdp_readiness


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=1.0)


@pytest.mark.asyncio
async def test_cdp_unreachable_returns_false_without_sensitive_output():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async with _client(handler) as client:
        result = await check_cdp_readiness(
            "http://127.0.0.1:9222",
            "https://seller.ozon.ru/",
            wait_seconds=0,
            client=client,
        )

    rendered = json.dumps(result, ensure_ascii=False)
    assert result["cdp_reachable"] is False
    assert result["browser_version_seen"] is False
    assert "secret" not in rendered
    assert "token=" not in rendered
    assert "cookie=" not in rendered
    assert "profile=" not in rendered


@pytest.mark.asyncio
async def test_json_list_seller_page_sets_seller_page_found_and_logged_in():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/json/version":
            return httpx.Response(200, json={"Browser": "Chrome/126.0"})
        if request.url.path == "/json/list":
            return httpx.Response(
                200,
                json=[
                    {
                        "type": "page",
                        "url": "https://seller.ozon.ru/app/dashboard/main",
                        "title": "Ozon Seller Dashboard",
                    }
                ],
            )
        return httpx.Response(404)

    async with _client(handler) as client:
        result = await check_cdp_readiness(
            "http://127.0.0.1:9222",
            "https://seller.ozon.ru/",
            wait_seconds=0,
            client=client,
        )

    assert result["cdp_reachable"] is True
    assert result["browser_version_seen"] is True
    assert result["seller_page_found"] is True
    assert result["seller_page_url_domain"] == "seller.ozon.ru"
    assert result["seller_page_url_path"] == "/app/dashboard/main"
    assert result["logged_in"] is True


@pytest.mark.asyncio
async def test_seller_url_query_is_not_rendered_in_output():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/json/version":
            return httpx.Response(200, json={"Browser": "Chrome/126.0"})
        if request.url.path == "/json/list":
            return httpx.Response(
                200,
                json=[
                    {
                        "type": "page",
                        "url": "https://seller.ozon.ru/app/dashboard/main?token=secret&cookie=private&profile=default",
                        "title": "Ozon Seller Dashboard",
                    }
                ],
            )
        return httpx.Response(404)

    async with _client(handler) as client:
        result = await check_cdp_readiness(
            "http://127.0.0.1:9222",
            "https://seller.ozon.ru/",
            wait_seconds=0,
            client=client,
        )

    rendered = json.dumps(result, ensure_ascii=False)
    assert result["seller_page_found"] is True
    assert "secret" not in rendered
    assert "token=" not in rendered
    assert "cookie=" not in rendered
    assert "profile=" not in rendered
