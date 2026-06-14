# -*- coding: utf-8 -*-
"""
AI 页面分析服务
================
用 GPT-4o 分析 1688 商品页面 HTML，提取结构化数据。
完全绕过 DOM 选择器的脆弱性 — AI 直接理解页面语义。
"""
import json, re, logging
from typing import Optional, Dict, Any, List
from app.services.minimax_client import MiniMaxClient

logger = logging.getLogger("ai_page_analyzer")
MODEL = "gpt-4o"

EXTRACTION_PROMPT = """你是一个1688商品页面数据分析专家。你的任务是从提供的HTML片段中提取商品信息，输出结构化JSON。

## 输入
你将收到一个1688商品页面的HTML片段，包含商品标题、价格、SKU选项、重量等信息。

## 输出规则
从HTML中提取以下信息，输出严格的JSON（不要markdown代码块）：

1. **product_name**: 商品完整标题
2. **price_range**: {"min": 最低价, "max": 最高价} — 从价格区域提取
3. **sku_list**: SKU列表，每个SKU包含：
   - "name": SKU名称（如"黑色大号"、"欧规"、"2L"等 — 只保留有意义的产品规格名）
   - "price": 该SKU对应的价格（数字，不含货币符号）
   - "stock": 库存数量（数字，0表示无货）
   - "filter_out": true/false — 如果该SKU不适用于俄罗斯市场则设为true（如美规插头、英规插头、澳规插头等非俄标）
4. **weight_g**: 商品重量，单位为克（整数）。从页面描述或属性中提取。如果找不到，填null。
5. **category**: 商品类目（如"宠物用品"、"电子产品"等）
6. **notes**: 任何需要说明的问题
7. **price_validation**: 验证规则
   - 每个 SKU 的 price 必须从 HTML 中明确提取，不确定时填 null，不要填 0 或推测值
   - SKU 价格应与 price_range 一致（min 等于最低 SKU 价，max 等于最高 SKU 价）

## SKU名称清洗规则
- 去掉"¥68"、"库存4999个"等价格和库存信息
- 去掉"电源插头"等属性标签名，只保留具体选项名
- 如果名称包含价格，将价格提取到price字段
- 保留有意义的名称如"黑色"、"2L"、"大号"、"欧规"等

## 俄罗斯市场过滤规则
以下SKU应标记 filter_out=true:
- 美规/US/美式插头、英规/UK/英式、澳规/AU/澳式、日规、韩规、印规、巴西规、南非规
- 补差价、运费补、赠品、样品、包装费等非商品条目
以下应保留:
- 欧规/EU（俄罗斯使用欧标）
- 所有颜色、尺寸、容量等通用规格

## 输出示例
{
  "product_name": "跨境猫咪自动饮水机304不锈钢",
  "price_range": {"min": 25.0, "max": 85.0},
  "sku_list": [
    {"name": "黑色大号", "price": 33.0, "stock": 4998, "filter_out": false},
    {"name": "灰色", "price": 23.0, "stock": 5000, "filter_out": false}
  ],
  "weight_g": 845,
  "category": "宠物用品",
  "notes": ""
}
"""


async def analyze_page_html(html_snippet: str, page_url: str = "") -> Dict[str, Any]:
    """
    用 AI 分析 1688 商品页面的 HTML，提取结构化商品数据

    Args:
        html_snippet: 页面关键区域的 HTML（SKU区 + 价格区 + 标题）
        page_url: 页面URL（可选）

    Returns:
        结构化商品数据
    """
    try:
        client = MiniMaxClient(model=MODEL)

        # 截断过长 HTML（GPT-4o 上下文足够但避免浪费）
        max_len = 30000
        if len(html_snippet) > max_len:
            html_snippet = html_snippet[:max_len] + "\n<!-- ... truncated ... -->"

        user_msg = f"请分析以下1688商品页面的HTML，提取结构化数据：\n\nURL: {page_url}\n\nHTML:\n```html\n{html_snippet}\n```"

        messages = [
            {"role": "system", "content": EXTRACTION_PROMPT},
            {"role": "user", "content": user_msg},
        ]

        logger.info(f"AI分析页面: {page_url[:50] if page_url else 'N/A'}, HTML长度={len(html_snippet)}")
        result_text = await client.chat_completion(
            messages=messages,
            temperature=0.1,
            max_tokens=4096,
        )

        parsed = _parse_json_output(result_text)
        if not parsed:
            logger.warning("AI输出解析失败")
            return {"error": "AI输出解析失败", "raw": result_text[:500]}

        logger.info(f"AI分析完成: {parsed.get('product_name','')[:30]}, "
                    f"{len(parsed.get('sku_list',[]))}个SKU, "
                    f"价格范围={parsed.get('price_range',{})}")
        return parsed

    except Exception as e:
        logger.error(f"AI页面分析失败: {e}")
        return {"error": str(e)}


def _parse_json_output(text: str) -> Optional[Dict]:
    """从 AI 输出中解析 JSON"""
    if not text:
        return None

    # 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试从 markdown 代码块提取
    m = re.search(r'```(?:json)?\s*([\s\S]*?)```', text)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass

    # 尝试找第一个 { 和最后一个 }
    m = re.search(r'\{[\s\S]*\}', text)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass

    return None


def merge_ai_result(original_data: Dict, ai_result: Dict) -> Dict:
    """将 AI 分析结果合并到原始商品数据中"""
    result = dict(original_data)

    # SKU 数据（优先使用 AI 提取的）
    sku_list = ai_result.get("sku_list", [])
    if sku_list:
        # 过滤掉不适用于俄罗斯市场的
        valid_skus = [s for s in sku_list if not s.get("filter_out", False)]
        if valid_skus:
            result["sku_options"] = [s["name"] for s in valid_skus]
            result["sku_prices"] = [s.get("price", 0) for s in valid_skus]
            result["sku_stock"] = [s.get("stock", 0) for s in valid_skus]
            logger.info(f"AI: SKU过滤后 {len(valid_skus)}/{len(sku_list)} 个")

    # 重量（AI 提取的比 DOM 更准确）
    ai_weight = ai_result.get("weight_g")
    if ai_weight and isinstance(ai_weight, (int, float)) and 50 < ai_weight < 50000:
        result["weight_g"] = ai_weight
        logger.info(f"AI: 重量={ai_weight}g")

    # 商品名
    ai_name = ai_result.get("product_name")
    if ai_name and len(ai_name) > 5:
        result["name"] = ai_name

    # 类目
    ai_cat = ai_result.get("category")
    if ai_cat:
        result["category"] = ai_cat

    return result
