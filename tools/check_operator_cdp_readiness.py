# -*- coding: utf-8 -*-
"""Read-only CDP readiness check for operator-driven Ozon Seller sessions."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any
from urllib.parse import urlparse

import httpx


LOGIN_PATH_MARKERS = (
    "/login",
    "/signin",
    "/sign-in",
    "/auth",
    "/registration",
    "/register",
)


def _join_cdp_url(cdp_url: str, path: str) -> str:
    return cdp_url.rstrip("/") + "/" + path.lstrip("/")


def _domain(url: str) -> str:
    parsed = urlparse(url)
    return (parsed.netloc or "").lower()


def _path(url: str) -> str:
    parsed = urlparse(url)
    return parsed.path or "/"


def _is_seller_page(page: dict[str, Any], seller_domain: str) -> bool:
    url = str(page.get("url") or "")
    return _domain(url) == seller_domain


def _infer_logged_in(page: dict[str, Any]) -> bool:
    url = str(page.get("url") or "")
    title = str(page.get("title") or "").lower()
    path = _path(url).lower()
    if any(marker in path for marker in LOGIN_PATH_MARKERS):
        return False
    if "login" in title or "sign in" in title or "вход" in title:
        return False
    return path.startswith("/app/")


def _recommended_next_action(result: dict[str, Any]) -> str:
    if not result["cdp_reachable"]:
        return "start Chrome with --remote-debugging-port=9222 and open seller.ozon.ru"
    if not result["seller_page_found"]:
        return "open seller.ozon.ru in the CDP-enabled Chrome window"
    if not result["logged_in"]:
        return "complete manual Ozon Seller login in the existing Chrome window"
    return "ready_for_read_only_market_evidence_refresh"


async def _get_json(client: httpx.AsyncClient, url: str) -> tuple[str, Any | None]:
    try:
        response = await client.get(url)
        response.raise_for_status()
    except httpx.ConnectError:
        return "connection_failed", None
    except httpx.TimeoutException:
        return "timeout", None
    except httpx.HTTPStatusError as exc:
        return f"http_error_{exc.response.status_code}", None
    except httpx.HTTPError:
        return "http_error", None
    try:
        return "ok", response.json()
    except ValueError:
        return "invalid_json", None


async def check_cdp_readiness(
    cdp_url: str,
    seller_url: str,
    *,
    timeout_seconds: float = 2.0,
    wait_seconds: float = 0.0,
    poll_interval_seconds: float = 0.5,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    seller_domain = _domain(seller_url)
    result: dict[str, Any] = {
        "cdp_url": cdp_url.rstrip("/"),
        "seller_url": seller_url,
        "cdp_reachable": False,
        "browser_version_seen": False,
        "browser": "",
        "json_version_status": "not_checked",
        "json_list_status": "skipped",
        "page_count": 0,
        "seller_page_found": False,
        "seller_page_url_domain": "",
        "seller_page_url_path": "",
        "logged_in": False,
        "login_state_source": "cdp_http_url_and_title_only",
        "recommended_next_action": "",
    }

    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(timeout=timeout_seconds)

    try:
        deadline = asyncio.get_running_loop().time() + max(wait_seconds, 0.0)
        version_payload: Any | None = None
        while True:
            version_status, version_payload = await _get_json(
                client,
                _join_cdp_url(cdp_url, "/json/version"),
            )
            result["json_version_status"] = version_status
            if version_status == "ok" or asyncio.get_running_loop().time() >= deadline:
                break
            await asyncio.sleep(max(poll_interval_seconds, 0.1))

        if version_status != "ok" or not isinstance(version_payload, dict):
            result["recommended_next_action"] = _recommended_next_action(result)
            return result

        browser = str(version_payload.get("Browser") or "")
        result["cdp_reachable"] = True
        result["browser_version_seen"] = bool(browser)
        result["browser"] = browser

        list_status, list_payload = await _get_json(client, _join_cdp_url(cdp_url, "/json/list"))
        result["json_list_status"] = list_status
        if list_status != "ok" or not isinstance(list_payload, list):
            result["recommended_next_action"] = _recommended_next_action(result)
            return result

        pages = [page for page in list_payload if isinstance(page, dict)]
        result["page_count"] = len(pages)
        seller_page = next((page for page in pages if _is_seller_page(page, seller_domain)), None)
        if seller_page:
            page_url = str(seller_page.get("url") or "")
            result["seller_page_found"] = True
            result["seller_page_url_domain"] = _domain(page_url)
            result["seller_page_url_path"] = _path(page_url)
            result["logged_in"] = _infer_logged_in(seller_page)

        result["recommended_next_action"] = _recommended_next_action(result)
        return result
    finally:
        if owns_client:
            await client.aclose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Check Ozon Seller CDP readiness via HTTP only.")
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9222")
    parser.add_argument("--seller-url", default="https://seller.ozon.ru/")
    parser.add_argument("--timeout-seconds", type=float, default=2.0)
    parser.add_argument("--wait-seconds", type=float, default=3.0)
    parser.add_argument("--poll-interval-seconds", type=float, default=0.5)
    return parser


async def async_main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = await check_cdp_readiness(
        args.cdp_url,
        args.seller_url,
        timeout_seconds=args.timeout_seconds,
        wait_seconds=args.wait_seconds,
        poll_interval_seconds=args.poll_interval_seconds,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["cdp_reachable"] and result["seller_page_found"] and result["logged_in"] else 1


def main() -> int:
    return asyncio.run(async_main())


if __name__ == "__main__":
    sys.exit(main())
