# -*- coding: utf-8 -*-
"""Diagnostics for product-selection market data sources."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Awaitable, Callable, Dict

import httpx


PROJECT_ROOT = Path(__file__).resolve().parents[2]
LEGACY_KEYWORD_SCRIPT = PROJECT_ROOT / "fetch_ozon_keywords.js"

ProbeEndpoint = Callable[[str], Awaitable[Dict[str, Any]]]
TopvisorLookup = Callable[[str], Awaitable[Dict[str, Any]]]
ScriptExists = Callable[[Path], bool]


async def _default_probe_endpoint(endpoint: str) -> Dict[str, Any]:
    if endpoint == "ozon_cdp_session":
        try:
            from app.services.ozon_session_manager import check_ozon_session

            data = await check_ozon_session()
            return {
                "ok": bool(data.get("has_page")) and bool(data.get("is_logged_in")),
                "data": data,
                "error": "" if data.get("is_logged_in") else data.get("message", ""),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    urls = {
        "node_session": "http://localhost:8001/api/ozon-session",
        "chrome_cdp": "http://localhost:9222/json/version",
    }
    url = urls.get(endpoint)
    if not url:
        return {"ok": False, "error": f"unknown endpoint: {endpoint}"}

    try:
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.get(url)
            return {
                "ok": 200 <= resp.status_code < 300,
                "status_code": resp.status_code,
                "data": resp.json() if resp.content else {},
                "error": "" if 200 <= resp.status_code < 300 else resp.text[:300],
            }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def _default_topvisor_volume_lookup(keyword: str) -> Dict[str, Any]:
    from app.config import settings
    from app.services.topvisor_client import TopvisorClient

    if not (settings.topvisor_user_id and settings.topvisor_api_key and settings.topvisor_project_id):
        return {"configured": False, "search_volume": 0, "error": "Topvisor is not configured"}

    try:
        client = TopvisorClient(
            user_id=settings.topvisor_user_id,
            api_key=settings.topvisor_api_key,
            project_id=settings.topvisor_project_id,
        )
        results = await client.get_search_volume([keyword])
        volume = results[0].search_volume if results else 0
        return {"configured": True, "search_volume": int(volume or 0), "error": ""}
    except Exception as exc:
        return {"configured": True, "search_volume": 0, "error": str(exc)}


def _script_exists(path: Path) -> bool:
    return path.exists()


async def diagnose_market_data_sources(
    keyword: str,
    probe_endpoint: ProbeEndpoint = _default_probe_endpoint,
    topvisor_volume_lookup: TopvisorLookup = _default_topvisor_volume_lookup,
    script_exists: ScriptExists = _script_exists,
) -> Dict[str, Any]:
    """Explain whether the current environment can produce real market evidence.

    Full selection evidence requires Ozon Seller data: search volume, seller count,
    conversion rate, and market price. Topvisor only contributes search volume.
    """

    cdp_session_probe = await probe_endpoint("ozon_cdp_session")
    node_probe = await probe_endpoint("node_session")
    chrome_probe = await probe_endpoint("chrome_cdp")
    topvisor_probe = await topvisor_volume_lookup(keyword)

    session = cdp_session_probe.get("data") or {}
    node_service_running = bool(node_probe.get("ok"))
    ozon_logged_in = bool(session.get("is_logged_in")) and not bool(session.get("needs_login"))
    ozon_has_page = bool(session.get("has_page", ozon_logged_in))
    chrome_running = bool(chrome_probe.get("ok"))
    ozon_available = chrome_running and ozon_logged_in and ozon_has_page

    topvisor_configured = bool(topvisor_probe.get("configured"))
    topvisor_volume = int(topvisor_probe.get("search_volume") or 0)
    topvisor_available = topvisor_configured and topvisor_volume > 0
    legacy_script_available = bool(script_exists(LEGACY_KEYWORD_SCRIPT))

    gaps = []
    if not ozon_available:
        gaps.append("ozon_seller_unavailable")
        if not chrome_running:
            gaps.append("chrome_cdp_not_running")
        elif not ozon_logged_in:
            gaps.append("ozon_seller_login_required")
        elif not ozon_has_page:
            gaps.append("ozon_seller_page_missing")
    if not node_service_running:
        gaps.append("legacy_node_proxy_not_running")
    if topvisor_available:
        gaps.append("topvisor_search_volume_only")
    elif topvisor_configured:
        gaps.append("topvisor_no_exact_keyword_match")
    else:
        gaps.append("topvisor_not_configured")
    if not legacy_script_available:
        gaps.append("node_keyword_script_missing")

    if ozon_available:
        overall_status = "ready"
    elif topvisor_available:
        overall_status = "limited"
    else:
        overall_status = "blocked"

    next_actions = []
    if not chrome_running:
        next_actions.append("Start Chrome with remote debugging on port 9222.")
    if chrome_running and not ozon_logged_in:
        next_actions.append("Open Ozon Seller in the CDP browser and log in.")
    if topvisor_configured and not topvisor_available:
        next_actions.append("Add or normalize this exact Russian keyword in the Topvisor project.")
    if topvisor_available and not ozon_available:
        next_actions.append("Use Topvisor only as demand evidence; fetch Ozon data before recommending.")

    return {
        "keyword": keyword,
        "overall_status": overall_status,
        "can_produce_market_evidence": ozon_available,
        "required_market_fields": [
            "search_count",
            "seller_count",
            "conversion_rate",
            "avg_price_rub",
        ],
        "channels": {
            "ozon_seller": {
                "available": ozon_available,
                "transport": "chrome_cdp",
                "service_running": chrome_running,
                "logged_in": ozon_logged_in,
                "has_page": ozon_has_page,
                "provides_full_market_evidence": True,
                "provides": [
                    "search_count",
                    "seller_count",
                    "conversion_rate",
                    "avg_price_rub",
                ],
                "error": cdp_session_probe.get("error", ""),
            },
            "chrome_cdp": {
                "available": chrome_running,
                "provides_full_market_evidence": False,
                "role": "browser dependency for Ozon Seller session",
                "error": chrome_probe.get("error", ""),
            },
            "legacy_node_proxy": {
                "available": node_service_running,
                "provides_full_market_evidence": True,
                "role": "legacy compatibility path for older localhost:8001 callers",
                "error": node_probe.get("error", ""),
            },
            "topvisor": {
                "available": topvisor_available,
                "configured": topvisor_configured,
                "search_volume": topvisor_volume,
                "provides_full_market_evidence": False,
                "provides": ["search_count"],
                "error": topvisor_probe.get("error", ""),
            },
            "legacy_keyword_script": {
                "available": legacy_script_available,
                "path": str(LEGACY_KEYWORD_SCRIPT),
                "provides_full_market_evidence": False,
            },
        },
        "gaps": gaps,
        "next_actions": next_actions,
    }
