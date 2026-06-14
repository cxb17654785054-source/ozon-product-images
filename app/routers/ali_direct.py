# -*- coding: utf-8 -*-
"""
1688 直接数据采集 API
后端直接请求1688页面，通过GPT-4o提取结构化数据
不依赖浏览器扩展的DOM解析
"""
import re, json, logging
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.services.minimax_client import MiniMaxClient

router = APIRouter(prefix="/api/ali", tags=["ali-direct"])
logger = logging.getLogger("ali_direct")

PRODUCT_PROMPT = """你是一个1688商品数据专家。分析提供的页面HTML，提取完整结构化数据。

输出JSON格式（不要markdown代码块）：
{
  "product_name": "商品标题",
  "price_range": {"min": 最低价, "max": 最高价},
  "price_cny": "基准采购价",
  "sku_list": [
    {"name": "SKU名称（去除¥价格、库存等噪声）", "price_cny": 对应价格, "stock": 库存数, "sold_out": true/false}
  ],
  "weight_g": 重量克数,
  "category": "类目",
  "supplier": "供应商名称",
  "images": ["主图URL", "详情图URL"],
  "description": "商品描述",
  "specs": {"属性名": "属性值"},
  "market_notes": "俄罗斯市场适配说明"
}

注意：
- SKU名称必须独立（如"带灯款黄色"不能和"带灯款蓝色"合并）
- 每个SKU必须有对应的price_cny
- sold_out=true 如果该SKU已售罄或无库存"""


@router.post("/fetch-product")
async def fetch_product(url: str):
    """通过1688页面URL直接获取完整商品数据"""
    try:
        # 提取 offerId
        offer_match = re.search(r'/offer/(\d+)', url)
        if not offer_match:
            raise HTTPException(status_code=400, detail="无效的1688商品链接")
        offer_id = offer_match.group(1)

        # 直接请求1688页面（服务器端，不会被WAF拦截）
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cookie": "cna=test;",
        }

        logger.info(f"请求1688商品: {offer_id}")
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            resp = await client.get(f"https://detail.1688.com/offer/{offer_id}.html", headers=headers)

        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail=f"1688返回状态码: {resp.status_code}")

        html = resp.text
        logger.info(f"1688返回HTML: {len(html)}字符")

        # 发送给GPT-4o分析
        client_ai = MiniMaxClient(model="gpt-4o")
        truncated = html[:50000]

        messages = [
            {"role": "system", "content": PRODUCT_PROMPT},
            {"role": "user", "content": f"分析这个1688商品页面HTML：\n{truncated}"}
        ]

        result = await client_ai.chat_completion(messages=messages, temperature=0.1, max_tokens=8192)

        # 解析JSON
        parsed = None
        for fn in [
            lambda: json.loads(result),
            lambda: json.loads(re.search(r'```(?:json)?\s*([\s\S]*?)```', result).group(1)),
            lambda: json.loads(re.search(r'\{[\s\S]*\}', result).group(0)),
        ]:
            try:
                parsed = fn()
                break
            except:
                continue

        if not parsed:
            logger.error(f"GPT-4o输出解析失败: {result[:200]}")
            raise HTTPException(status_code=500, detail="AI解析失败")

        # 补充商品链接
        parsed["url_1688"] = url
        parsed["offer_id"] = offer_id

        logger.info(f"采集成功: {parsed.get('product_name','')[:30]}, {len(parsed.get('sku_list',[]))}个SKU")
        return {"success": True, "data": parsed}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"采集失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
