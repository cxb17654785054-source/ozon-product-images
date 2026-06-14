import pytest

from app.services.market_data_diagnostics import diagnose_market_data_sources


@pytest.mark.asyncio
async def test_topvisor_volume_does_not_count_as_full_market_evidence():
    async def fake_probe(endpoint):
        if endpoint == "ozon_cdp_session":
            return {
                "ok": False,
                "data": {
                    "has_page": False,
                    "is_logged_in": False,
                    "needs_login": True,
                },
            }
        if endpoint == "node_session":
            return {"ok": False, "error": "connection refused"}
        if endpoint == "chrome_cdp":
            return {"ok": False, "error": "timeout"}
        raise AssertionError(endpoint)

    async def fake_topvisor(keyword):
        return {"configured": True, "search_volume": 1800, "error": ""}

    result = await diagnose_market_data_sources(
        "pet water bottle",
        probe_endpoint=fake_probe,
        topvisor_volume_lookup=fake_topvisor,
        script_exists=lambda path: False,
    )

    assert result["can_produce_market_evidence"] is False
    assert result["overall_status"] == "limited"
    assert "ozon_seller_unavailable" in result["gaps"]
    assert "topvisor_search_volume_only" in result["gaps"]
    assert result["channels"]["topvisor"]["available"] is True
    assert result["channels"]["topvisor"]["provides_full_market_evidence"] is False


@pytest.mark.asyncio
async def test_ozon_cdp_session_can_produce_full_market_evidence_without_node_proxy():
    async def fake_probe(endpoint):
        if endpoint == "ozon_cdp_session":
            return {
                "ok": True,
                "data": {
                    "has_page": True,
                    "is_logged_in": True,
                    "needs_login": False,
                },
            }
        if endpoint == "node_session":
            return {"ok": False, "error": "connection refused"}
        if endpoint == "chrome_cdp":
            return {"ok": True, "data": {"Browser": "Chrome/124"}}
        raise AssertionError(endpoint)

    async def fake_topvisor(keyword):
        return {"configured": True, "search_volume": 0, "error": ""}

    result = await diagnose_market_data_sources(
        "pet water bottle",
        probe_endpoint=fake_probe,
        topvisor_volume_lookup=fake_topvisor,
        script_exists=lambda path: True,
    )

    assert result["can_produce_market_evidence"] is True
    assert result["overall_status"] == "ready"
    assert result["channels"]["ozon_seller"]["available"] is True
    assert result["channels"]["legacy_node_proxy"]["available"] is False
    assert "ozon_seller_unavailable" not in result["gaps"]


@pytest.mark.asyncio
async def test_topvisor_zero_volume_is_reported_as_exact_keyword_miss():
    async def fake_probe(endpoint):
        return {"ok": False, "error": "not running"}

    async def fake_topvisor(keyword):
        return {"configured": True, "search_volume": 0, "error": ""}

    result = await diagnose_market_data_sources(
        "very exact long keyword",
        probe_endpoint=fake_probe,
        topvisor_volume_lookup=fake_topvisor,
        script_exists=lambda path: True,
    )

    assert result["overall_status"] == "blocked"
    assert "topvisor_no_exact_keyword_match" in result["gaps"]
    assert result["channels"]["topvisor"]["available"] is False
