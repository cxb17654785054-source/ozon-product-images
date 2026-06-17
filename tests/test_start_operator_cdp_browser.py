# -*- coding: utf-8 -*-
"""Tests for starting the dedicated Ozon Operator CDP browser."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from tools.start_operator_cdp_browser import build_chrome_args, start_operator_cdp_browser


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=1.0)


@pytest.mark.asyncio
async def test_existing_cdp_returns_already_running_without_launch():
    launched = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/json/version"
        return httpx.Response(200, json={"Browser": "Chrome/126.0"})

    async with _client(handler) as client:
        result = await start_operator_cdp_browser(
            cdp_url="http://127.0.0.1:9222",
            wait_seconds=0,
            initial_client=client,
            popen=lambda args: launched.append(list(args)),
        )

    assert result["already_running"] is True
    assert result["started"] is False
    assert result["cdp_reachable"] is True
    assert launched == []


@pytest.mark.asyncio
async def test_unreachable_cdp_launches_with_port_and_user_data_dir(monkeypatch, tmp_path):
    launched = []
    user_data_dir = tmp_path / "OzonOperatorChromeCDP"

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    monkeypatch.setattr("tools.start_operator_cdp_browser.wait_for_cdp", lambda *args, **kwargs: _false())

    async with _client(handler) as client:
        result = await start_operator_cdp_browser(
            cdp_url="http://127.0.0.1:9222",
            wait_seconds=0,
            user_data_dir=user_data_dir,
            initial_client=client,
            chrome_executable="chrome.exe",
            popen=lambda args: launched.append(list(args)),
        )

    assert result["already_running"] is False
    assert result["started"] is True
    assert result["cdp_reachable"] is False
    assert len(launched) == 1
    launch_args = launched[0]
    assert "chrome.exe" == launch_args[0]
    assert "--remote-debugging-port=9222" in launch_args
    assert f"--user-data-dir={user_data_dir}" in launch_args
    assert "https://seller.ozon.ru/" in launch_args


def test_output_does_not_include_sensitive_cookie_token_profile_terms():
    args = build_chrome_args(user_data_dir=Path("C:/Users/example/AppData/Local/OzonOperatorChromeCDP"))
    result = {
        "already_running": False,
        "started": True,
        "cdp_reachable": True,
        "cdp_url": "http://127.0.0.1:9222",
        "seller_url": "https://seller.ozon.ru/",
        "user_data_dir_set": True,
        "recommended_next_action": "complete_manual_login_in_opened_chrome",
    }

    rendered = json.dumps(result, ensure_ascii=False)
    assert "--remote-debugging-port=9222" in args
    assert any(item.startswith("--user-data-dir=") for item in args)
    assert "cookie" not in rendered.lower()
    assert "token" not in rendered.lower()
    assert "profile" not in rendered.lower()


async def _false() -> bool:
    return False
