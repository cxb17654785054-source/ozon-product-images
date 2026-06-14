import pytest

from app.services.content_orchestrator import ContentOrchestrator
from app.services.playwright_extractor import RawProductData
from app.services.topvisor_client import KeywordItem, KeywordReport


class CapturingLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.prompts = []

    async def chat(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.responses.pop(0)


@pytest.mark.asyncio
async def test_title_prompt_forbids_supplier_brand_in_final_listing():
    orchestrator = ContentOrchestrator()
    orchestrator.llm = CapturingLLM(["игрушка для собак прочная для дома"])
    raw = RawProductData(
        title_cn="宠物玩具",
        supplier="FakeSupplierBrand",
        main_sku_name="S",
        category_cn="宠物玩具",
    )
    keywords = KeywordReport(high_volume=[KeywordItem("игрушка для собак", 100)])

    title = await orchestrator.generate_title(raw, keywords)

    prompt = orchestrator.llm.prompts[0]
    assert "FakeSupplierBrand" not in prompt
    assert "supplier name" not in prompt
    assert "[Brand]" not in prompt
    assert "Нет бренда" in prompt
    assert title == "игрушка для собак прочная для дома"


@pytest.mark.asyncio
async def test_attribute_prompt_forces_no_brand_attribute_85():
    orchestrator = ContentOrchestrator()
    orchestrator.llm = CapturingLLM(['{"85": "Нет бренда", "5081": "резина"}'])
    raw = RawProductData(
        title_cn="宠物玩具",
        supplier="FakeSupplierBrand",
        main_sku_name="S",
        category_cn="宠物玩具",
    )

    attrs = await orchestrator.fill_attributes(raw, 17028911)

    prompt = orchestrator.llm.prompts[0]
    assert "9000: Brand" not in prompt
    assert "85: Brand" in prompt
    assert "FakeSupplierBrand" not in prompt
    assert attrs["85"] == "Нет бренда"
