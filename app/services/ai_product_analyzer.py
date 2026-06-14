# -*- coding: utf-8 -*-
"""
AI 商品分析服务
===================
采集后自动用 AI 清洗/补全商品数据：
- 修正重量/尺寸
- 清洗 SKU 名称（去掉价格/库存噪声）
- 按目标市场过滤不需要的 SKU
- 图片与 SKU 匹配建议
- 类目修正
"""
import json, logging, re
from typing import Optional, List, Dict, Any
from app.services.minimax_client import MiniMaxClient

logger = logging.getLogger("ai_product_analyzer")

# 用于数据清洗的 AI 模型（支持 JSON 结构化输出）
ANALYZER_MODEL = "gpt-4o"

ANALYSIS_PROMPT = """你是一个1688跨境电商商品数据分析专家，专门为俄罗斯Ozon平台的卖家清洗和优化商品数据。

## 任务
分析以下从1688采集的原始商品数据，输出结构化JSON。

## 规则
### SKU名称清洗
- 去掉价格符号：¥、￥、USD等
- 去掉库存信息：如"库存5000个"、"库存4999个"等
- 去掉"电源插头"这类属性标签名（只保留具体选项名）
- 去掉起订量信息：如"≥1个"、"起批"等
- 去掉括号内的不相关内容
- 保留有意义的SKU名称：白色、2L、欧规、大号等
- 如果原始文本中有内嵌的价格（如"¥68"），将其抽离出来放入对应的价格字段

### 俄罗斯市场过滤
以下类型的SKU应当标记为 filter_out=true：
- 非俄罗斯标准的电源插头：美规(US)、英规(UK)、澳规(AU)、日规、韩规、印规、巴西规、南非规
- 明显是中国地区专用的规格（如"220V中国标准"）
- 补差价、运费补、赠品、样品、包装费等非商品本身的条目
以下类型的SKU应当保留：
- 欧规(EU plug) — 俄罗斯使用欧标插头
- 所有通用的颜色、尺寸、容量规格
- 不同材质/款式但功能相同的选项

### 重量修正
- 从商品描述中查找真实重量
- 如果原始值明显不对（如重量=500但描述中说"3.2L"），优先使用描述中的数值
- 输出单位为克(g)

### 价格
- 如果SKU文本中包含价格（如"¥68"），将该价格提取到对应 sku_prices 位置
- 如果原始 sku_prices 中有明显错误的价格（如0、异常大或小），尝试修正

## 输出格式（严格JSON，不要markdown代码块）
{
  "sku_options": ["清洗后的SKU名1", "清洗后的SKU名2"],
  "sku_prices": [价格1, 价格2],
  "sku_filter_out": [false, true],  // true = 建议过滤（不适用于俄罗斯市场）
  "weight_g": 重量数值(整数),
  "category_ru": "俄语类目名",
  "product_name_cleaned": "清洗后的商品名",
  "notes": "备注信息"
}
"""


async def analyze_product(product_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    用 AI 分析并清洗商品数据

    Args:
        product_data: 原始商品数据，包含：
            - name: 商品名
            - category: 类目
            - sku_options: SKU名称列表
            - sku_prices: SKU价格列表
            - weight_g: 原始重量
            - description: 描述文本
            - url_1688: 商品链接
            - sku_images: SKU图片列表

    Returns:
        清洗后的数据（与输入结构一致，只修改需要改变的字段）
    """
    try:
        client = MiniMaxClient(model=ANALYZER_MODEL)

        # 构造分析输入
        raw_data = {
            "name": product_data.get("name", ""),
            "category": product_data.get("category", ""),
            "sku_options": product_data.get("sku_options", []),
            "sku_prices": product_data.get("sku_prices", []),
            "weight_g": product_data.get("weight_g", 500),
            "description_preview": (product_data.get("description", "") or "")[:500],
            "url": product_data.get("url_1688", ""),
        }

        user_msg = f"请分析以下1688商品原始数据：\n\n```json\n{json.dumps(raw_data, ensure_ascii=False, indent=2)}\n```"

        messages = [
            {"role": "system", "content": ANALYSIS_PROMPT},
            {"role": "user", "content": user_msg},
        ]

        logger.info(f"AI分析商品: {product_data.get('name', '')[:30]}...")
        result_text = await client.chat_completion(
            messages=messages,
            temperature=0.1,
            max_tokens=2048,
        )

        # 解析 JSON
        ai_result = _parse_ai_output(result_text)
        if not ai_result:
            logger.warning("AI输出解析失败，使用原始数据")
            return product_data

        # 合并 AI 结果到原始数据
        refined = _merge_with_original(product_data, ai_result)
        logger.info(f"AI分析完成: {len(refined.get('sku_options',[]))}个SKU, 重量={refined.get('weight_g')}g")
        return refined

    except Exception as e:
        logger.error(f"AI商品分析失败: {e}")
        return product_data


def _parse_ai_output(text: str) -> Optional[Dict]:
    """从 AI 返回文本中解析 JSON"""
    if not text:
        return None

    # 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试从 markdown 代码块中提取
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


def _merge_with_original(original: Dict, ai_result: Dict) -> Dict:
    """将 AI 结果合并到原始数据中，保留原始数据中 AI 没处理的字段"""
    result = dict(original)

    # SKU清洗
    ai_skus = ai_result.get("sku_options")
    if ai_skus and isinstance(ai_skus, list) and len(ai_skus) > 0:
        # 按市场过滤
        filter_flags = ai_result.get("sku_filter_out", [])
        if filter_flags and len(filter_flags) == len(ai_skus):
            # 同时过滤 SKU 名称和价格
            filtered_skus = []
            filtered_prices = []
            for i, (sku, flag) in enumerate(zip(ai_skus, filter_flags)):
                if not flag:
                    filtered_skus.append(sku)
                    # 取对应的价格
                    if ai_result.get("sku_prices") and i < len(ai_result["sku_prices"]):
                        filtered_prices.append(ai_result["sku_prices"][i])
                    elif original.get("sku_prices") and i < len(original["sku_prices"]):
                        filtered_prices.append(original["sku_prices"][i])

            if filtered_skus:
                result["sku_options"] = filtered_skus
                if filtered_prices:
                    result["sku_prices"] = filtered_prices
        else:
            # 没有过滤标记，直接使用清洗后的SKU名
            result["sku_options"] = ai_skus
            if ai_result.get("sku_prices") and len(ai_result["sku_prices"]) == len(ai_skus):
                result["sku_prices"] = ai_result["sku_prices"]

    # --- 价格合理性检查 ---
    if result.get("sku_prices"):
        prices = result["sku_prices"]
        valid = [p for p in prices if isinstance(p, (int, float)) and p > 0]
        if valid and len(valid) >= 2:
            median = sorted(valid)[len(valid) // 2]
            min_p, max_p = min(valid), max(valid)
            if max_p > min_p * 5:
                logger.warning(f"SKU价格极差过大: min={min_p}, max={max_p}")
            # Replace zeros with median
            result["sku_prices"] = [
                p if (isinstance(p, (int, float)) and p > 0) else median
                for p in prices
            ]

    # 重量修正
    ai_weight = ai_result.get("weight_g")
    if ai_weight and isinstance(ai_weight, (int, float)) and 50 < ai_weight < 50000:
        result["weight_g"] = ai_weight

    # 商品名清洗
    ai_name = ai_result.get("product_name_cleaned")
    if ai_name and len(ai_name) > 5:
        result["name"] = ai_name

    return result
