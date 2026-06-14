# app/services/content_orchestrator.py
import json, logging
from typing import List, Dict
from app.services.minimax_client import MiniMaxClient
from app.services.playwright_extractor import RawProductData
from app.services.topvisor_client import KeywordReport, KeywordItem

logger = logging.getLogger(__name__)

NO_BRAND_VALUE_RU = "Нет бренда"
OZON_BRAND_ATTRIBUTE_ID = "85"
LEGACY_AI_BRAND_ATTRIBUTE_IDS = {"9000"}


class ContentOrchestrator:
    def __init__(self):
        self.llm = MiniMaxClient()

    async def generate_title(self, raw: RawProductData, keywords: KeywordReport) -> str:
        top_kw = keywords.top_keywords(5)
        kw_str = ", ".join([k.word for k in top_kw])
        prompt = f"""You are an Ozon marketplace SEO expert. Generate a Russian product title.

Rules:
- Length: 150-200 characters
- Core keyword (from the list below) MUST appear in the first 60 characters
- Structure: [Core Product] + [Key Attribute] + [Usage Scenario]
- Natural Russian, NO machine translation style
- NO special symbols (🔥, ✅, etc.)
- NO superlatives ("лучший", "первый")
- Do NOT use supplier, store, factory, or guessed brand names
- Brand policy for the final listing is always: {NO_BRAND_VALUE_RU}

Chinese product name: {raw.title_cn}
Main SKU: {raw.main_sku_name}
Key attributes: {json.dumps(raw.attributes_cn, ensure_ascii=False)}
Category: {raw.category_cn}
Top keywords (use these): {kw_str}

Return ONLY the Russian title, nothing else."""
        result = await self.llm.chat(prompt)
        return result.strip()[:200]

    async def generate_topic_tags(self, raw: RawProductData, keywords: KeywordReport) -> List[str]:
        top_kw = keywords.top_keywords(15)
        kw_str = ", ".join([k.word for k in top_kw])
        prompt = f"""You are an Ozon marketplace SEO expert. Generate a topic tag pyramid for this product.

Pyramid structure (max 30 tags total):
1. Core tags (5-8): main product category words
2. Long-tail tags (8-12): usage scenarios, pain points
3. Auxiliary tags (5-10): trends, audience, season

Product: {raw.title_cn}
Main SKU: {raw.main_sku_name}
Category: {raw.category_cn}
Attributes: {json.dumps(raw.attributes_cn, ensure_ascii=False)}
Keyword data: {kw_str}

Return ONLY a JSON array of strings: ["tag1", "tag2", ...]"""
        result = await self.llm.chat(prompt)
        try:
            import re
            match = re.search(r'\[.*\]', result, re.DOTALL)
            if match:
                tags = json.loads(match.group(0))
                return [t for t in tags if isinstance(t, str)][:30]
        except json.JSONDecodeError:
            pass
        return [line.strip('- *').strip() for line in result.split('\n')
                if line.strip() and len(line.strip()) > 1][:30]

    async def generate_description(self, raw: RawProductData, keywords: KeywordReport) -> str:
        top_kw = keywords.top_keywords(5)
        kw_str = ", ".join([k.word for k in top_kw])
        prompt = f"""You are an Ozon marketplace content expert. Write a Rich product description in Russian.

Structure (500+ characters):
1. Hook: hit the buyer's pain point
2. Solution: product benefits with specifics
3. CTA: urgency or offer

Product: {raw.title_cn}
Main SKU: {raw.main_sku_name}
Price: {raw.price_cny} CNY
Attributes: {json.dumps(raw.attributes_cn, ensure_ascii=False)}
Use these keywords naturally: {kw_str}

Return ONLY the Russian description, nothing else. At least 500 characters."""
        result = await self.llm.chat(prompt)
        desc = result.strip()
        if len(desc) < 500:
            extend_prompt = f"Expand this product description to at least 500 characters. Add more specific benefits and use scenarios:\n\n{desc}"
            desc = await self.llm.chat(extend_prompt)
        return desc.strip()[:3000]

    async def match_ozon_category(self, raw: RawProductData) -> int:
        prompt = f"""You are an Ozon marketplace category expert. Match this product to the closest Ozon category.

Product: {raw.title_cn}
1688 Category: {raw.category_cn}
Attributes: {json.dumps(raw.attributes_cn, ensure_ascii=False)}

Common Ozon categories for pet products:
- 17028910: Pet Grooming & Hygiene (груминг и гигиена)
- 17028911: Pet Toys (игрушки)
- 17028912: Pet Bowls & Feeders (миски и кормушки)
- 17028913: Pet Carriers & Travel (переноски и транспорт)

Return ONLY the category ID number (e.g., 17028910), nothing else."""
        result = await self.llm.chat(prompt)
        try:
            return int(result.strip())
        except ValueError:
            return 17028910

    async def fill_attributes(self, raw: RawProductData, ozon_category_id: int) -> Dict[int, str]:
        prompt = f"""You are an Ozon marketplace listing expert. Fill ALL relevant product attributes for category {ozon_category_id}.

Product: {raw.title_cn}
SKU: {raw.main_sku_name}
1688 Attributes: {json.dumps(raw.attributes_cn, ensure_ascii=False)}
SKU Props: {json.dumps(raw.sku_props, ensure_ascii=False)}
Weight: {raw.weight_g}g
Dimensions: {raw.length_mm}x{raw.width_mm}x{raw.height_mm}mm

Generate a JSON object with attribute_id (integer) to value mapping.
Common attribute IDs for pet products:
- 85: Brand, must always be "{NO_BRAND_VALUE_RU}"
- 8229: Color
- 8519: Size
- 5081: Material
- 10097: Weight
- 4382: Country of manufacture
- 9744: Purpose
- 10078: Package contents
- 5004: Description type

Return ONLY: {{"8229": "value", ...}}"""
        result = await self.llm.chat(prompt)
        try:
            import re
            match = re.search(r'\{.*\}', result, re.DOTALL)
            if match:
                attrs = json.loads(match.group(0))
                if isinstance(attrs, dict):
                    return self._enforce_no_brand_attributes(attrs)
        except json.JSONDecodeError:
            pass
        return {OZON_BRAND_ATTRIBUTE_ID: NO_BRAND_VALUE_RU}

    @staticmethod
    def _enforce_no_brand_attributes(attrs: Dict) -> Dict:
        clean_attrs = {
            str(key): value
            for key, value in attrs.items()
            if str(key) not in LEGACY_AI_BRAND_ATTRIBUTE_IDS
        }
        clean_attrs[OZON_BRAND_ATTRIBUTE_ID] = NO_BRAND_VALUE_RU
        return clean_attrs

    async def generate_all(self, raw: RawProductData, keywords: KeywordReport) -> dict:
        """一次性生成完整内容包"""
        title = await self.generate_title(raw, keywords)
        tags = await self.generate_topic_tags(raw, keywords)
        desc = await self.generate_description(raw, keywords)
        cat_id = await self.match_ozon_category(raw)
        attrs = await self.fill_attributes(raw, cat_id)

        return {
            "title_ru_seo": title,
            "topic_tags": tags,
            "rich_description": desc,
            "ozon_category_id": cat_id,
            "ozon_attributes": attrs,
        }
