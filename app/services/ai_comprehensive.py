# -*- coding: utf-8 -*-
"""
AI 全息商品分析服务
=====================
用 MiniMax 分析 1688 商品，
提取完整结构化数据，为 Ozon 质量卡满分提供数据支持。
"""
import json, re, logging, base64, httpx
from typing import Optional, Dict, Any, List
from app.config import settings
from app.services.minimax_client import MiniMaxClient

logger = logging.getLogger("ai_comprehensive")
MODEL = "MiniMax-M3"

PROMPT = """你是一个1688商品数据分析专家。从提供的HTML中提取结构化数据，输出JSON。

## 输出格式
{
  "product_name": "商品标题",
  "price_info": {"min_price_cny": 最低价, "max_price_cny": 最高价},
  "sku_list": [
    {"name": "SKU名(去掉价格库存噪声)", "price_cny": 价格, "sold_out": true/false, "filter_out": true/false}
  ],
  "physical_specs": {"weight_g": 重量(克), "material": "材质"},
  "category": "类目",
  "market_filter": {"russia_compatible": true/false, "filtered_skus": ["被过滤的SKU原因"]},
  "search_terms": ["推荐关键词"]
}

## 规则
1. SKU名去掉¥价格和库存信息(如"¥68库存4999个美规"→"美规")
2. filter_out=true 如果该SKU不适用于俄罗斯
3. 重量从页面属性中提取
4. 所有价格单位人民币元
5. 价格必须是明确从HTML中提取的，禁止推测。
6. 每个SKU必须有自己的price_cny，即使所有SKU价格相同。
7. 搜索文本中所有¥符号后面的数字作为价格。"""


async def comprehensive_analysis(
    html_snippet: str,
    image_urls: List[str] = None,
    page_url: str = "",
) -> Dict[str, Any]:
    """
    用 GPT-4o（文本）+ MiniMax VLM（图片）全面分析商品

    Args:
        html_snippet: 页面HTML片段
        image_urls: 商品图片URL列表
        page_url: 页面URL

    Returns:
        结构化商品数据
    """
    result = {}

    # 第1步: GPT-4o 分析 HTML
    try:
        client = MiniMaxClient(model=MODEL)
        html = (html_snippet or "")[:30000]
        if len(html_snippet or "") > 30000:
            html += "\n<!-- truncated -->"

        messages = [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"Analyze this 1688 product:\nURL: {page_url}\nHTML:\n```html\n{html}\n```"}
        ]

        logger.info(f"AI text analysis: {page_url[:50]}")
        text_result = await client.chat_completion(messages=messages, temperature=0.1, max_tokens=8192)
        parsed = _parse_json(text_result)
        if parsed:
            result.update(parsed)
            logger.info(f"AI text done: {parsed.get('product_name','')[:30]}, {len(parsed.get('sku_list',[]))} SKUs")
    except Exception as e:
        logger.warning(f"AI text analysis failed: {e}")

    # 第2步: VLM 分析图片（提取图片内嵌的参数信息）
    image_specs = []
    if image_urls:
        for img_url in image_urls[:4]:  # 最多分析4张
            if not img_url.startswith("http"):
                continue
            try:
                spec = await _analyze_image_vlm(img_url)
                if spec:
                    image_specs.append(spec)
            except Exception as e:
                logger.warning(f"VLM image analysis failed for {img_url[:50]}: {e}")

    if image_specs:
        result["image_analysis"] = image_specs
        # 尝试从图片中提取规格信息合并到结果
        for spec in image_specs:
            _merge_image_specs(result, spec)

    return result


async def _analyze_image_vlm(image_url: str) -> Optional[Dict]:
    """Analyze one product image with the configured MiniMax vision model."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(image_url)
            if resp.status_code != 200:
                return None
            img_b64 = base64.b64encode(resp.content).decode()

        api_url = settings.minimax_api_url.rstrip("/") + "/chat/completions"
        api_key = settings.minimax_api_key
        model = settings.minimax_model or MODEL
        if not api_key:
            return None

        async with httpx.AsyncClient(timeout=30) as client:
            vlm_resp = await client.post(
                api_url,
                json={
                    "model": model,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "text",
                                    "text": (
                                        "Analyze this product image and extract visible product "
                                        "specifications, dimensions, material, color, and text. "
                                        "Return JSON only."
                                    ),
                                },
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"},
                                },
                            ],
                        }
                    ],
                    "temperature": 0.1,
                    "max_tokens": 2048,
                },
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            )

        if vlm_resp.status_code != 200:
            return None

        data = vlm_resp.json()
        choices = data.get("choices", [])
        content = choices[0].get("message", {}).get("content", "") if choices else data.get("content", "")
        if not content:
            return None

        parsed = _parse_json(content)
        if parsed:
            return parsed
        return {"raw_description": content[:500]}

    except Exception as e:
        logger.warning(f"VLM error for {image_url[:50]}: {e}")
        return None

def _merge_image_specs(result: Dict, image_spec: Dict):
    """将图片分析结果合并到主结果中"""
    if not image_spec:
        return

    # 重量
    weight = image_spec.get("weight_g") or image_spec.get("weight")
    if weight and isinstance(weight, (int, float)) and 50 < weight < 50000:
        if "physical_specs" not in result:
            result["physical_specs"] = {}
        result["physical_specs"]["weight_g"] = weight

    # 材质
    material = image_spec.get("material") or image_spec.get("材质")
    if material:
        if "physical_specs" not in result:
            result["physical_specs"] = {}
        result["physical_specs"]["material"] = material

    # 尺寸
    for dim in ["length_cm", "width_cm", "height_cm", "尺寸"]:
        val = image_spec.get(dim)
        if val:
            if "physical_specs" not in result:
                result["physical_specs"] = {}
            result["physical_specs"][dim] = val

    # SKU 补充
    skus_from_image = image_spec.get("sku_list") or image_spec.get("specifications")
    if skus_from_image and isinstance(skus_from_image, list):
        existing = result.get("sku_list", [])
        existing_names = {s.get("name") for s in existing if s.get("name")}
        for s in skus_from_image:
            if s.get("name") and s["name"] not in existing_names:
                existing.append(s)
        result["sku_list"] = existing


def _parse_json(text: str) -> Optional[Dict]:
    if not text:
        return None
    for fn in [
        lambda: json.loads(text),
        lambda: json.loads(re.search(r'```(?:json)?\s*([\s\S]*?)```', text).group(1)),
        lambda: json.loads(re.search(r'\{[\s\S]*\}', text).group(0)),
    ]:
        try:
            return fn()
        except (json.JSONDecodeError, AttributeError, IndexError):
            continue
    return None


def merge_comprehensive_result(db_product: Dict, ai_result: Dict) -> Dict:
    """合并 AI 分析结果到商品数据"""
    result = dict(db_product)
    if "error" in ai_result:
        return result

    sku_list = ai_result.get("sku_list", [])
    if sku_list:
        valid = [s for s in sku_list if not s.get("sold_out") and not s.get("filter_out")]
        if valid:
            result["sku_options"] = [s["name"] for s in valid]
            result["sku_prices"] = [s.get("price_cny", 0) for s in valid]

    specs = ai_result.get("physical_specs", {})
    if specs.get("weight_g") and 50 < specs["weight_g"] < 50000:
        result["weight_g"] = specs["weight_g"]
    if ai_result.get("product_name"):
        result["name"] = ai_result["product_name"]
    if ai_result.get("category"):
        result["category"] = ai_result["category"]
    if ai_result.get("image_analysis"):
        result["image_analysis"] = ai_result["image_analysis"]
    return result
