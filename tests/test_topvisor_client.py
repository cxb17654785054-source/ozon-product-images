import pytest

from app.services.topvisor_client import TopvisorClient


@pytest.mark.asyncio
async def test_topvisor_missing_exact_keyword_is_not_reported_as_true_zero_volume():
    client = TopvisorClient(project_id=123)

    async def fake_project_keywords(project_id, limit=100, offset=0):
        return [{"id": 10, "name": "игрушка для кошек"}]

    async def fake_keyword_volume(keyword_id, region_key=225):
        return 8400

    client.get_project_keywords = fake_project_keywords
    client.get_keyword_volume = fake_keyword_volume

    results = await client.get_search_volume(["игрушка для кошек", "точная отсутствующая фраза"])

    assert results[0].word == "игрушка для кошек"
    assert results[0].search_volume == 8400
    assert results[0].exact_match is True
    assert results[0].status == "topvisor_exact"
    assert results[1].word == "точная отсутствующая фраза"
    assert results[1].search_volume is None
    assert results[1].exact_match is False
    assert results[1].status == "topvisor_exact_missing"
