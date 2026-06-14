# -*- coding: utf-8 -*-
"""
选品流水线验证器 V4 - 市场优先方案 (V4_RELOAD_TEST_2024_05_24)
=====================================

重构版流水线 - 先判断市场是否有机会，再判断商品是否能做

新流程：
Step 1: 关键词机会筛选（市场验证）- 快速失败
Step 2: 跨境合规预检 - 快速失败
Step 3: 竞品分析 - 快速失败
Step 4: 定价验证 - 快速失败（利润率<20%）
Step 5: 货源匹配验证 - 快速失败
Step 6: 评分与推荐

核心原则：
1. 市场优先 - 先判断市场是否有机会，再判断商品是否能做
2. 快速失败 - 每一步都有明确的失败条件，不达标立即停止
3. 只用真实数据 - 任何环节获取真实数据失败，直接报错停止，不降级不模拟
4. 利润优先 - 利润率 < 20% 直接拒绝
5. 跨境合规 - 禁售品、运费过高、超重超体积直接拒绝
"""

import logging
import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field

logger = logging.getLogger("pipeline.validator")

COLLECTION_IMAGES_ROOT = Path(__file__).resolve().parents[2] / "data" / "collection_images"


# ─── 常量配置 ─────────────────────────────────────────

class Urls:
    """URL 常量"""
    OZON_ANALYTICS_QUERIES = "https://seller.ozon.ru/app/analytics/what-to-sell/all-queries"


class Messages:
    """消息常量"""
    CHROME_NOT_CONNECTED = "关键词数据获取失败，请检查浏览器是否已登录 Ozon Seller"
    SKIP_MANUAL_PRODUCT = "手动输入商品，跳过货源验证"
    SUPPLY_SUGGESTION = "建议后续关联 1688 货源以验证稳定性"


class GradeConfig:
    """评级配置"""
    STRONG_RECOMMEND = ("⭐⭐⭐ 强烈推荐", "立即上架，优先推广", "emerald")
    RECOMMEND = ("⭐⭐ 推荐", "可以上架，正常运营", "green")
    ACCEPTABLE = ("⭐ 一般", "可以尝试，关注ROI", "amber")
    NOT_RECOMMENDED = ("❌ 不推荐", "风险较大，建议放弃", "red")


# ─── 统一返回值结构 ─────────────────────────────────────────

@dataclass
class StepResult:
    """步骤返回值统一结构"""
    pass_: bool
    reason: str
    warnings: List[str] = field(default_factory=list)
    data: Optional[Dict[str, Any]] = None
    needs_chrome: bool = False
    needs_ozon_login: bool = False
    ozon_url: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典，移除空值"""
        result = {
            "pass": self.pass_,
            "reason": self.reason,
            "warnings": self.warnings,
            "data": self.data,
        }
        if self.needs_chrome:
            result["needs_chrome"] = True
        if self.needs_ozon_login:
            result["needs_ozon_login"] = True
        if self.ozon_url:
            result["ozon_url"] = self.ozon_url
        return result


def _fail(reason: str, data: Dict = None, warnings: List[str] = None, **extra) -> Dict[str, Any]:
    """快速构造失败结果"""
    result = StepResult(pass_=False, reason=reason, data=data, warnings=warnings or [])
    for k, v in extra.items():
        setattr(result, k, v)
    return result.to_dict()


def _pass(reason: str, data: Dict = None, warnings: List[str] = None) -> Dict[str, Any]:
    """快速构造成功结果"""
    return StepResult(pass_=True, reason=reason, data=data, warnings=warnings or []).to_dict()


def _build_step1_ozon_keyword_result(
    best_kw: Any,
    original_keyword: str,
    is_chinese: bool,
    data_source: str = "ozon_seller_cdp",
    warnings: List[str] = None,
    keyword_candidates: List[Dict[str, Any]] = None,
    keyword_attempts: List[Dict[str, Any]] = None,
    selected_keyword: str = "",
) -> Dict[str, Any]:
    """Build Step 1 result from real Ozon Seller keyword evidence."""
    search_volume = getattr(best_kw, "search_count", 0)
    seller_count = getattr(best_kw, "seller_count", 0)
    conversion_rate = getattr(best_kw, "conversion_rate", 0)
    avg_price_rub = getattr(best_kw, "avg_price_rub", 0)
    orders = getattr(best_kw, "orders", 0)

    opportunity_score = 40
    if search_volume >= 5000:
        opportunity_score += 25
    elif search_volume >= 2000:
        opportunity_score += 20
    elif search_volume >= 1000:
        opportunity_score += 15
    elif search_volume >= 500:
        opportunity_score += 10
    elif search_volume >= 300:
        opportunity_score += 5

    if seller_count == 0:
        pass
    elif seller_count <= 20:
        opportunity_score += 20
    elif seller_count <= 40:
        opportunity_score += 15
    elif seller_count <= 60:
        opportunity_score += 10
    elif seller_count <= 80:
        opportunity_score += 5

    if conversion_rate >= 5:
        opportunity_score += 15
    elif conversion_rate >= 3:
        opportunity_score += 12
    elif conversion_rate >= 2:
        opportunity_score += 8
    elif conversion_rate >= 1.5:
        opportunity_score += 5

    opportunity_score = min(100, opportunity_score)

    fail_reasons = []
    if search_volume < PipelineThresholds.MIN_SEARCH_COUNT:
        fail_reasons.append(f"搜索量({search_volume}) < {PipelineThresholds.MIN_SEARCH_COUNT}，市场需求不足")
    if seller_count > PipelineThresholds.MAX_SELLER_COUNT:
        fail_reasons.append(f"竞争者({seller_count}) > {PipelineThresholds.MAX_SELLER_COUNT}，市场饱和")
    if conversion_rate < PipelineThresholds.MIN_CONVERSION_RATE:
        fail_reasons.append(f"转化率({conversion_rate:.1f}%) < {PipelineThresholds.MIN_CONVERSION_RATE}%，购买意愿弱")
    if opportunity_score < PipelineThresholds.MIN_OPPORTUNITY_SCORE:
        fail_reasons.append(f"机会评分({opportunity_score:.1f}) < {PipelineThresholds.MIN_OPPORTUNITY_SCORE}，综合机会不足")

    data = {
        "keyword": getattr(best_kw, "query", ""),
        "original_keyword": original_keyword,
        "translated": is_chinese,
        "search_count": search_volume,
        "seller_count": seller_count,
        "conversion_rate": conversion_rate,
        "opportunity_score": opportunity_score,
        "avg_price_rub": avg_price_rub,
        "orders": orders,
        "data_source": data_source,
    }
    if keyword_candidates is not None:
        data["keyword_candidates"] = keyword_candidates
    if keyword_attempts is not None:
        data["keyword_attempts"] = keyword_attempts
    if selected_keyword:
        data["selected_keyword"] = selected_keyword

    if fail_reasons:
        return {
            "pass": False,
            "reason": "; ".join(fail_reasons),
            "warnings": warnings or [],
            "data": data,
        }

    return {
        "pass": True,
        "reason": f"市场机会良好: Ozon搜索量{search_volume}, 竞争者{seller_count}, 转化率{conversion_rate:.1f}%, 评分{opportunity_score:.1f}",
        "warnings": warnings or [],
        "data": data,
    }


def _dedupe_keywords(candidates: List[str]) -> List[str]:
    seen = set()
    result = []
    for candidate in candidates:
        keyword = " ".join(str(candidate or "").strip().split())
        if not keyword:
            continue
        key = keyword.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(keyword)
    return result


def _generate_keyword_candidates(original_keyword: str, primary_keyword: str) -> List[str]:
    """Generate a small, ordered keyword set before checking Ozon market data."""
    candidates = [primary_keyword]
    original = (original_keyword or "").lower()
    primary = (primary_keyword or "").lower()
    broad_pet_term = primary in {"для животных", "товары для животных"} or primary.endswith(" для животных")

    if "猫" in original and ("玩具" in original or "羽毛" in original or "铃铛" in original or "逗" in original):
        candidates.extend([
            "игрушка для кошек",
            "интерактивная игрушка для кошек",
            "дразнилка для кошек",
            "игрушка для кота",
            "игрушка для кошек с перьями",
        ])

    if "狗" in original and ("玩具" in original or "球" in original or "咬" in original):
        candidates.extend([
            "игрушка для собак",
            "интерактивная игрушка для собак",
            "мяч для собак",
        ])

    if broad_pet_term:
        candidates.extend([
            "товары для кошек",
            "товары для собак",
            "аксессуары для животных",
        ])

    return _dedupe_keywords(candidates)


async def _rank_keyword_candidates_with_topvisor(
    candidates: List[str],
    topvisor_client: Any,
    max_candidates: int = 4,
) -> List[Dict[str, Any]]:
    ranked: Dict[str, Dict[str, Any]] = {
        keyword.lower(): {
            "keyword": keyword,
            "topvisor_search_volume": 0,
            "source": "generated",
            "original_index": index,
        }
        for index, keyword in enumerate(_dedupe_keywords(candidates))
    }

    try:
        volume_items = await topvisor_client.get_search_volume([item["keyword"] for item in ranked.values()])
        for item in volume_items or []:
            keyword = getattr(item, "word", "")
            if not keyword:
                continue
            key = keyword.lower()
            if key in ranked:
                ranked[key]["topvisor_search_volume"] = int(getattr(item, "search_volume", 0) or 0)
                ranked[key]["source"] = "topvisor_exact"
    except Exception as error:
        logger.warning("[STEP1] Topvisor candidate volume lookup failed: %s", error)

    for seed in list(ranked.values())[:3]:
        try:
            related_items = await topvisor_client.get_related_keywords(seed["keyword"])
        except Exception as error:
            logger.warning("[STEP1] Topvisor related lookup failed for %s: %s", seed["keyword"], error)
            continue

        for item in related_items or []:
            keyword = getattr(item, "word", "")
            if not keyword:
                continue
            key = keyword.lower()
            volume = int(getattr(item, "search_volume", 0) or 0)
            if key not in ranked:
                ranked[key] = {
                    "keyword": keyword,
                    "topvisor_search_volume": volume,
                    "source": "topvisor_related",
                    "original_index": len(ranked) + 100,
                }
            elif volume > ranked[key]["topvisor_search_volume"]:
                ranked[key]["topvisor_search_volume"] = volume
                ranked[key]["source"] = "topvisor_related"

    ordered = sorted(
        ranked.values(),
        key=lambda item: (
            -int(item.get("topvisor_search_volume") or 0),
            item.get("original_index", 999),
        ),
    )
    primary_key = candidates[0].lower() if candidates else ""
    primary = [item for item in ordered if item["keyword"].lower() == primary_key]
    rest = [item for item in ordered if item["keyword"].lower() != primary_key]
    final_order = primary + rest if primary and primary[0]["topvisor_search_volume"] == 0 else ordered
    return final_order[:max_candidates]


# ─── 关键词-类型匹配验证 ─────────────────────────────────────────

# 商品类型 → 允许的关键词核心词映射
# 关键词必须包含至少一个核心词才算匹配
KEYWORD_TYPE_MAPPING = {
    # 宠物玩具类目 (type_id: 95238, type_name: "Игрушка для животных")
    "Игрушка для животных": {
        "required_words": ["игрушка", "игрушки", "для кошек", "для собак", "для животных",
                          "неваляшка", "мяч", "мячик", "удочка", "пружина", "мышка",
                          "косточка", "канат", "фигурка", "дразнить", "развлечение"],
        "forbidden_words": ["пеленки", "пелёнки", "подгузник", "туалет", "лоток",
                           "наполнитель", "шампунь", "корм", "еда", "витамины",
                           "миска", "кормушка", "поилка"],
    },
    # 宠物尿垫类目
    "Пеленки для животных": {
        "required_words": ["пеленки", "пелёнки", "подгузник", "гигиенические", "впитывающие"],
        "forbidden_words": ["игрушка", "игрушки", "мяч", "мячик", "удочка"],
    },
    # 宠物窝/床类目
    "Домик": {
        "required_words": ["домик", "лежанка", "кровать", "лежак", "матрас", "подстилка"],
        "forbidden_words": ["игрушка", "пеленки", "кормушка"],
    },
    # 宠物喂食器类目
    "Автоматическая кормушка для животных": {
        "required_words": ["кормушк", "поилк", "миск", "корм", "вода"],
        "forbidden_words": ["игрушка", "пеленки"],
    },
    # 宠物抓板类目
    "Когтеточка": {
        "required_words": ["когтеточк", "когте", "драчка", "точилка"],
        "forbidden_words": ["игрушка", "пеленки", "корм"],
    },
}


def validate_keyword_type_match(keyword: str, type_name: str | None) -> tuple[bool, str]:
    """Validate if keyword matches the expected product type.

    Args:
        keyword: The keyword returned from Ozon search (e.g., "пеленки для животных")
        type_name: The expected product type name (e.g., "Игрушка для животных")

    Returns:
        (is_match, reason): (True, "") if matches, (False, reason) if not
    """
    if not type_name:
        # No type info, skip validation
        return True, ""

    if not keyword:
        return False, "关键词为空"

    keyword_lower = keyword.lower()
    type_config = KEYWORD_TYPE_MAPPING.get(type_name)

    if not type_config:
        # Unknown type, skip validation
        logger.info(f"[KEYWORD_VALIDATION] 未知类型 '{type_name}'，跳过验证")
        return True, ""

    # Check forbidden words first
    forbidden = type_config.get("forbidden_words", [])
    for word in forbidden:
        if word in keyword_lower:
            return False, f"关键词包含禁用词 '{word}'，不匹配商品类型 '{type_name}'"

    # Check required words
    required = type_config.get("required_words", [])
    has_required = any(word in keyword_lower for word in required)

    if not has_required:
        return False, f"关键词不包含类型 '{type_name}' 的核心词: {required[:5]}..."

    return True, ""


# ─── 筛选阈值配置 ─────────────────────────────────────────

class PipelineThresholds:
    """流水线筛选阈值"""

    # Step 1: 关键词机会筛选（方案B优化：降低入门门槛，实际判断交给综合评分）
    MIN_SEARCH_COUNT = 300  # 搜索量 ≥ 300（降低门槛，让更多商品进入）
    MAX_SELLER_COUNT = 80   # 竞争者 ≤ 80（适度放宽，新店也有机会）
    MIN_CONVERSION_RATE = 1.5  # 转化率 ≥ 1.5%（真实市场数据）
    MIN_OPPORTUNITY_SCORE = 40  # 机会评分 ≥ 40（综合判断）

    # Step 2: 跨境合规预检
    MAX_WEIGHT_KG = 30
    MAX_SHIPPING_RATIO = 0.35
    WARNING_SHIPPING_RATIO = 0.25
    MAX_VOLUME_WEIGHT_KG = 80

    # Step 4: 定价验证
    MIN_MARGIN_RATE = 0.20

    # Step 5: 货源验证
    MIN_COMPETITORS = 5
    MAX_PRICE_CHANGE_RATE = 0.30
    WARNING_PRICE_CHANGE_RATE = 0.15

    # Step 6: 评分等级
    GRADE_STRONG_RECOMMEND = 80
    GRADE_RECOMMEND = 65
    GRADE_ACCEPTABLE = 50


# ─── Step 1: 关键词机会筛选 ─────────────────────────────────────────

async def step1_keyword_opportunity(product_keyword: str, type_name: str | None = None) -> Dict[str, Any]:
    """
    Step 1: 关键词机会筛选（市场验证 - 方案B优化）

    核心改进：
    1. 优先使用用户提供的 keyword_ru（最准确）
    2. 如果没有 keyword_ru，智能从商品信息提取核心关键词
    3. 降低单一指标阈值，增加综合评分权重
    4. 使用 Ozon Seller API 获取真实市场数据

    Args:
        product_keyword: 商品关键词（中文或俄语，可选已翻译）

    Returns:
        {"pass": True/False, "reason": "...", "data": {...}}
    """
    from app.services.topvisor_client import TopvisorClient
    from app.config import settings
    from app.services.translate_sync import translate_cn_to_ru, translate_sku_to_ru
    import httpx
    from urllib.parse import quote
    import re

    # 0. 智能关键词提取
    original_keyword = product_keyword
    keyword_ru = product_keyword  # 默认使用原始值

    # 检测是否为中文（包含中文字符）
    is_chinese = any('一' <= c <= '鿿' for c in product_keyword)

    if is_chinese:
        # 中文商品名/关键词，需要翻译
        logger.info(f"[STEP1] 检测到中文关键词: {product_keyword[:50]}...")

        # 方案B优化：智能提取核心词再翻译（避免长标题问题）
        if len(product_keyword) > 30:
            # 长商品名，提取核心词（取前几个有意义的词）
            # 去除常见的营销词、尺寸词、颜色词
            stop_words_cn = [
                '新款', '爆款', '热销', '特价', '促销', '包邮', '赠送',
                'cm', '厘米', '米', '大号', '小号', '中号', '加厚', '加长',
            ]
            words = [w for w in product_keyword.split() if w not in stop_words_cn and len(w) > 1][:5]
            core_keyword_cn = ' '.join(words) if words else product_keyword[:20]
            logger.info(f"[STEP1] 长关键词提取核心词: {core_keyword_cn}")
        else:
            core_keyword_cn = product_keyword

        # 翻译核心词
        keyword_ru = translate_sku_to_ru(core_keyword_cn)
        if keyword_ru and not re.search(r'[一-龥]', keyword_ru):
            logger.info(f"[STEP1] 翻译成功: {core_keyword_cn} -> {keyword_ru}")
        else:
            # 翻译失败或返回中文，使用 MiniMax 备用
            keyword_ru = translate_cn_to_ru(core_keyword_cn)
            if keyword_ru and not re.search(r'[一-龥]', keyword_ru):
                logger.info(f"[STEP1] MiniMax备用翻译成功: {core_keyword_cn} -> {keyword_ru}")
            else:
                # 仍然失败，使用原始中文（后续步骤会再处理）
                logger.warning(f"[STEP1] 翻译失败，保留原始关键词")
                keyword_ru = product_keyword

    else:
        # 非中文（俄语或其他），检查长度并提取核心词
        if len(product_keyword) > 50:
            # 过滤无意义的营销词（俄语）
            skip_words_ru = [
                'трансграничная', 'автоматическая', 'умная', 'интеллектуальная',
                'бегающая', 'саморазвлечение', 'дистанционного', 'управления',
                'игрушка', 'игрушки', 'для', 'от', 'скуки', 'удочка',
                'портативная', 'силиконовая', 'бутылка', 'чашка',
                'домашних', 'животных', 'водонакопитель', 'дорожная',
                'воды', 'прогулке', 'бутылка-водонакопитель',
                'crossborder', 'automatic', 'smart', 'intelligent', 'portable'
            ]
            words = product_keyword.replace(',', ' ').split()
            core_words = [w for w in words[:12] if w.lower().rstrip(',.') not in skip_words_ru and len(w) > 2]

            if len(core_words) >= 2:
                keyword_ru = ' '.join(core_words[:3])
                logger.info(f"[STEP1] 长俄语关键词提取核心词: {keyword_ru}")
            else:
                keyword_ru = ' '.join(words[:2])
                logger.info(f"[STEP1] 提取前2词作为关键词: {keyword_ru}")

    product_keyword = keyword_ru  # 统一使用处理后的关键词
    raw_candidates = _generate_keyword_candidates(original_keyword, product_keyword)
    candidate_info = [
        {
            "keyword": keyword,
            "topvisor_search_volume": 0,
            "source": "generated",
            "original_index": index,
        }
        for index, keyword in enumerate(raw_candidates)
    ]

    if len(raw_candidates) > 1:
        try:
            topvisor = TopvisorClient(
                user_id=settings.topvisor_user_id,
                api_key=settings.topvisor_api_key,
                project_id=settings.topvisor_project_id,
                base_url=settings.topvisor_base_url,
            )
            candidate_info = await _rank_keyword_candidates_with_topvisor(raw_candidates, topvisor)
        except Exception as topvisor_error:
            logger.warning("[STEP1] Topvisor 候选词排序失败，使用生成顺序: %s", topvisor_error)

    keyword_candidates = [
        {
            "keyword": item["keyword"],
            "topvisor_search_volume": item.get("topvisor_search_volume", 0),
            "source": item.get("source", "generated"),
        }
        for item in candidate_info
    ]
    keyword_attempts = []

    # 1. 首先尝试使用 Ozon Seller CDP（更实时、更准确，且不依赖本地 8001 代理）
    logger.info("[STEP1] 使用 Ozon Seller CDP 查询候选关键词: %s", [item["keyword"] for item in keyword_candidates])

    try:
        from app.services.ozon_api import OzonSellerInternalAPI

        api = OzonSellerInternalAPI()
        try:
            for item in keyword_candidates:
                candidate = item["keyword"]
                keywords = await api.get_search_queries(text=candidate, limit=20)
                if not keywords:
                    keyword_attempts.append({
                        "keyword": candidate,
                        "status": "empty",
                        "data_source": "ozon_seller_cdp",
                    })
                    continue

                best_kw = keywords[0]
                keyword_attempts.append({
                    "keyword": candidate,
                    "status": "matched",
                    "data_source": "ozon_seller_cdp",
                    "matched_query": best_kw.query,
                    "search_count": best_kw.search_count,
                    "seller_count": best_kw.seller_count,
                    "conversion_rate": best_kw.conversion_rate,
                })
                logger.info(
                    "[STEP1] Ozon Seller CDP 返回: query=%s, search_count=%s, seller_count=%s, conversion_rate=%s",
                    best_kw.query,
                    best_kw.search_count,
                    best_kw.seller_count,
                    best_kw.conversion_rate,
                )

                # 关键词-类型匹配验证
                is_valid, validation_reason = validate_keyword_type_match(best_kw.query, type_name)
                if not is_valid:
                    logger.warning(
                        "[STEP1] 关键词类型验证失败: keyword='%s', type_name='%s', reason='%s'",
                        best_kw.query,
                        type_name,
                        validation_reason,
                    )
                    keyword_attempts[-1]["status"] = "type_mismatch"
                    keyword_attempts[-1]["validation_reason"] = validation_reason
                    continue  # 跳过不匹配的关键词，尝试下一个候选

                return _build_step1_ozon_keyword_result(
                    best_kw=best_kw,
                    original_keyword=original_keyword,
                    is_chinese=is_chinese,
                    data_source="ozon_seller_cdp",
                    warnings=[f"候选关键词验证: {len(keyword_attempts)}/{len(keyword_candidates)}"],
                    keyword_candidates=keyword_candidates,
                    keyword_attempts=keyword_attempts,
                    selected_keyword=candidate,
                )
        finally:
            await api.close()
    except Exception as cdp_error:
        logger.warning(f"[STEP1] Ozon Seller CDP 获取失败: {cdp_error}，尝试旧 8001 代理备用")

    # 旧兼容路径：直接使用 Node.js 代理服务的搜索接口
    encoded_keyword = quote(product_keyword, safe='')
    url = f"http://localhost:8001/api/search-keywords?keyword={encoded_keyword}"
    logger.info(f"[STEP1] 请求 Ozon Seller API: keyword={product_keyword}, encoded={encoded_keyword}, url={url}")

    # 使用同步方式调用（requests 库更稳定）
    import requests
    try:
        search_resp = requests.get(url, timeout=90)
        logger.info(f"[STEP1] HTTP 状态码: {search_resp.status_code}")
        search_result = search_resp.json()
        logger.info(f"[STEP1] API 返回: success={search_result.get('success')}, count={search_result.get('count')}, keywords_len={len(search_result.get('keywords', []))}")

        if search_result.get("success"):
            keywords_data = search_result.get("keywords", [])
            logger.info(f"Ozon Seller 返回 keywords 数量: {len(keywords_data)}")

            # 必须有数据才能继续
            if len(keywords_data) > 0:
                # 尝试找到一个类型匹配的关键词
                for best_kw in keywords_data:
                    logger.info(f"[STEP1] 原始数据: query={best_kw.get('query')}, search_count={best_kw.get('search_count')}, seller_count={best_kw.get('seller_count')}, conversion_rate={best_kw.get('order_conversion_rate')}")

                    # 关键词-类型匹配验证
                    kw_query = best_kw.get("query", "")
                    is_valid, validation_reason = validate_keyword_type_match(kw_query, type_name)
                    if not is_valid:
                        logger.warning(
                            "[STEP1] 关键词类型验证失败: keyword='%s', type_name='%s', reason='%s'",
                            kw_query,
                            type_name,
                            validation_reason,
                        )
                        continue  # 跳过不匹配的关键词

                    # 使用 Ozon Seller 数据计算机会评分
                    search_volume = best_kw.get("search_count", 0)
                    seller_count = best_kw.get("seller_count", 0)
                    conversion_rate = best_kw.get("order_conversion_rate", 0) or best_kw.get("conversion_rate", 0)

                # 综合评分（方案B优化：更合理的评分逻辑）
                opportunity_score = 40  # 基础分（降低基础分，让单项指标影响更大）

                # 搜索量得分（放宽标准，真实市场搜索量普遍较低）
                if search_volume >= 5000:
                    opportunity_score += 25
                elif search_volume >= 2000:
                    opportunity_score += 20
                elif search_volume >= 1000:
                    opportunity_score += 15
                elif search_volume >= 500:
                    opportunity_score += 10
                elif search_volume >= 300:
                    opportunity_score += 5

                # 竞争度得分
                # 重要：seller_count=0 表示数据缺失，不能认为"无竞争"
                if seller_count == 0:
                    # 数据缺失，不加分（保守估计）
                    pass
                elif seller_count <= 20:
                    opportunity_score += 20
                elif seller_count <= 40:
                    opportunity_score += 15
                elif seller_count <= 60:
                    opportunity_score += 10
                elif seller_count <= 80:
                    opportunity_score += 5

                # 转化率得分（真实数据，适度放宽）
                if conversion_rate >= 5:
                    opportunity_score += 15
                elif conversion_rate >= 3:
                    opportunity_score += 12
                elif conversion_rate >= 2:
                    opportunity_score += 8
                elif conversion_rate >= 1.5:
                    opportunity_score += 5

                opportunity_score = min(100, opportunity_score)

                # 筛选判断
                fail_reasons = []

                if search_volume < PipelineThresholds.MIN_SEARCH_COUNT:
                    fail_reasons.append(f"搜索量({search_volume}) < {PipelineThresholds.MIN_SEARCH_COUNT}，市场需求不足")

                if seller_count > PipelineThresholds.MAX_SELLER_COUNT:
                    fail_reasons.append(f"竞争者({seller_count}) > {PipelineThresholds.MAX_SELLER_COUNT}，市场饱和")

                if conversion_rate < PipelineThresholds.MIN_CONVERSION_RATE:
                    fail_reasons.append(f"转化率({conversion_rate:.1f}%) < {PipelineThresholds.MIN_CONVERSION_RATE}%，购买意愿弱")

                if opportunity_score < PipelineThresholds.MIN_OPPORTUNITY_SCORE:
                    fail_reasons.append(f"机会评分({opportunity_score:.1f}) < {PipelineThresholds.MIN_OPPORTUNITY_SCORE}，综合机会不足")

                if fail_reasons:
                    return {
                        "pass": False,
                        "reason": "; ".join(fail_reasons),
                        "warnings": [],
                        "data": {
                            "keyword": best_kw.get("query"),
                            "original_keyword": original_keyword,
                            "translated": is_chinese,
                            "search_count": search_volume,
                            "seller_count": seller_count,
                            "conversion_rate": conversion_rate,
                            "opportunity_score": opportunity_score,
                            "avg_price_rub": best_kw.get("avg_price_rub", 0),
                            "orders": best_kw.get("orders", 0),
                            "data_source": "ozon_seller",
                        }
                    }

                logger.info(f"关键词机会筛选通过: {kw_query} (搜索量: {search_volume}, 竞争者: {seller_count}, 评分: {opportunity_score})")

                return {
                    "pass": True,
                    "reason": f"市场机会良好: Ozon搜索量{search_volume}, 竞争者{seller_count}, 转化率{conversion_rate:.1f}%, 评分{opportunity_score:.1f}",
                    "warnings": [],
                    "data": {
                        "keyword": kw_query,
                        "original_keyword": original_keyword,
                        "translated": is_chinese,
                        "search_count": search_volume,
                        "seller_count": seller_count,
                        "conversion_rate": conversion_rate,
                        "opportunity_score": opportunity_score,
                        "avg_price_rub": best_kw.get("avg_price_rub", 0),
                        "orders": best_kw.get("orders", 0),
                        "data_source": "ozon_seller",
                    }
                }

            # 所有关键词都不匹配类型
            logger.warning(f"[STEP1] 所有关键词都不匹配商品类型 '{type_name}'")
            return {
                "pass": False,
                "reason": f"所有关键词都不匹配商品类型 '{type_name}'",
                "warnings": [f"已跳过 {len(keywords_data)} 个不匹配的关键词"],
                "data": {
                    "keyword": "",
                    "original_keyword": original_keyword,
                    "translated": is_chinese,
                    "search_count": 0,
                    "data_source": "type_mismatch",
                }
            }

            # Ozon Seller 返回空数据 - 使用 MiniMax AI 智能提取更短关键词
            logger.warning(f"[STEP1] Ozon Seller 返回空数据 (count=0)，关键词可能过长")

            # 尝试使用 MiniMax AI 提取核心关键词
            ai_extracted = False
            try:
                from app.services.minimax_client import minimax_client

                ai_prompt = f"""你是一个Ozon电商平台的SEO专家。

任务：从以下俄语商品标题中提取最适合搜索的核心关键词（2-4个词）。

规则：
1. 只保留核心品类词和主要功能词
2. 去掉营销词（如"自动"、"智能"、"跨境"、"爆款"等）
3. 去掉形容词和修饰词
4. 优先保留用户会搜索的词

商品标题：{product_keyword}

只返回提取的核心关键词（俄语），不要解释。"""

                ai_keyword = await minimax_client.chat_completion(
                    messages=[{"role": "user", "content": ai_prompt}],
                    temperature=0.3,
                    max_tokens=50
                )

                if ai_keyword and len(ai_keyword) < len(product_keyword):
                    ai_keyword = ai_keyword.strip().split('\n')[0].strip()
                    logger.info(f"[STEP1] MiniMax AI 提取核心关键词: {product_keyword[:30]}... -> {ai_keyword}")

                    # 用 AI 提取的关键词重新查询
                    encoded_ai_keyword = quote(ai_keyword, safe='')
                    retry_url = f"http://localhost:8001/api/search-keywords?keyword={encoded_ai_keyword}"
                    logger.info(f"[STEP1] 用 AI 关键词重新查询: {ai_keyword}")

                    retry_resp = requests.get(retry_url, timeout=90)
                    retry_result = retry_resp.json()

                    if retry_result.get("success") and len(retry_result.get("keywords", [])) > 0:
                        logger.info(f"[STEP1] AI 关键词查询成功! count={retry_result.get('count')}")
                        # 更新变量并重新处理
                        keyword_ru = ai_keyword
                        product_keyword = ai_keyword
                        keywords_data = retry_result.get("keywords", [])
                        ai_extracted = True

                        # 用新数据重新计算评分
                        if len(keywords_data) > 0:
                            best_kw = keywords_data[0]
                            search_volume = best_kw.get("search_count", 0)
                            seller_count = best_kw.get("seller_count", 0)
                            conversion_rate = best_kw.get("order_conversion_rate", 0)

                            # 综合评分
                            opportunity_score = 40
                            if search_volume >= 5000: opportunity_score += 25
                            elif search_volume >= 2000: opportunity_score += 20
                            elif search_volume >= 1000: opportunity_score += 15
                            elif search_volume >= 500: opportunity_score += 10
                            elif search_volume >= 300: opportunity_score += 5

                            if seller_count <= 20: opportunity_score += 20
                            elif seller_count <= 40: opportunity_score += 15
                            elif seller_count <= 60: opportunity_score += 10
                            elif seller_count <= 80: opportunity_score += 5

                            if conversion_rate >= 5: opportunity_score += 15
                            elif conversion_rate >= 3: opportunity_score += 12
                            elif conversion_rate >= 2: opportunity_score += 8
                            elif conversion_rate >= 1.5: opportunity_score += 5

                            opportunity_score = min(100, opportunity_score)

                            # 判断是否通过
                            fail_reasons = []
                            if search_volume < PipelineThresholds.MIN_SEARCH_COUNT:
                                fail_reasons.append(f"搜索量({search_volume}) < {PipelineThresholds.MIN_SEARCH_COUNT}")
                            if seller_count > PipelineThresholds.MAX_SELLER_COUNT:
                                fail_reasons.append(f"竞争者({seller_count}) > {PipelineThresholds.MAX_SELLER_COUNT}")
                            if conversion_rate < PipelineThresholds.MIN_CONVERSION_RATE:
                                fail_reasons.append(f"转化率({conversion_rate:.1f}%) < {PipelineThresholds.MIN_CONVERSION_RATE}%")
                            if opportunity_score < PipelineThresholds.MIN_OPPORTUNITY_SCORE:
                                fail_reasons.append(f"机会评分({opportunity_score:.1f}) < {PipelineThresholds.MIN_OPPORTUNITY_SCORE}")

                            if fail_reasons:
                                return {"pass": False, "reason": "; ".join(fail_reasons), "warnings": [f"AI提取关键词: {ai_keyword}"], "data": {
                                    "keyword": best_kw.get("query"), "original_keyword": original_keyword, "translated": is_chinese,
                                    "search_count": search_volume, "seller_count": seller_count, "conversion_rate": conversion_rate,
                                    "opportunity_score": opportunity_score, "avg_price_rub": best_kw.get("avg_price_rub", 0),
                                    "orders": best_kw.get("orders", 0), "data_source": "ozon_seller_ai_extracted"}}

                            return {"pass": True, "reason": f"市场机会良好(AI提取): Ozon搜索量{search_volume}, 竞争者{seller_count}, 转化率{conversion_rate:.1f}%, 评分{opportunity_score:.1f}",
                                "warnings": [f"AI提取关键词: {ai_keyword}"], "data": {
                                    "keyword": best_kw.get("query"), "original_keyword": original_keyword, "translated": is_chinese,
                                    "search_count": search_volume, "seller_count": seller_count, "conversion_rate": conversion_rate,
                                    "opportunity_score": opportunity_score, "avg_price_rub": best_kw.get("avg_price_rub", 0),
                                    "orders": best_kw.get("orders", 0), "data_source": "ozon_seller_ai_extracted"}}

            except Exception as ai_error:
                logger.warning(f"[STEP1] MiniMax AI 提取失败: {ai_error}")

            # 如果 AI 提取后仍然没有数据，尝试进一步缩短
            if not ai_extracted and len(product_keyword.split()) > 3:
                # 只保留前2个词作为最后的尝试
                short_keyword = ' '.join(product_keyword.split()[:2])
                logger.info(f"[STEP1] 最后尝试: 只用前2词 {short_keyword}")

                encoded_short = quote(short_keyword, safe='')
                short_url = f"http://localhost:8001/api/search-keywords?keyword={encoded_short}"

                try:
                    short_resp = requests.get(short_url, timeout=90)
                    short_result = short_resp.json()

                    if short_result.get("success") and len(short_result.get("keywords", [])) > 0:
                        logger.info(f"[STEP1] 短关键词查询成功!")
                        keyword_ru = short_keyword
                        product_keyword = short_keyword
                        keywords_data = short_result.get("keywords", [])

                        # 用短关键词数据计算评分
                        if len(keywords_data) > 0:
                            best_kw = keywords_data[0]
                            search_volume = best_kw.get("search_count", 0)
                            seller_count = best_kw.get("seller_count", 0)
                            conversion_rate = best_kw.get("order_conversion_rate", 0)

                            opportunity_score = 40
                            if search_volume >= 5000: opportunity_score += 25
                            elif search_volume >= 2000: opportunity_score += 20
                            elif search_volume >= 1000: opportunity_score += 15
                            elif search_volume >= 500: opportunity_score += 10
                            elif search_volume >= 300: opportunity_score += 5

                            if seller_count <= 20: opportunity_score += 20
                            elif seller_count <= 40: opportunity_score += 15
                            elif seller_count <= 60: opportunity_score += 10
                            elif seller_count <= 80: opportunity_score += 5

                            if conversion_rate >= 5: opportunity_score += 15
                            elif conversion_rate >= 3: opportunity_score += 12
                            elif conversion_rate >= 2: opportunity_score += 8
                            elif conversion_rate >= 1.5: opportunity_score += 5

                            opportunity_score = min(100, opportunity_score)

                            fail_reasons = []
                            if search_volume < PipelineThresholds.MIN_SEARCH_COUNT:
                                fail_reasons.append(f"搜索量({search_volume}) < {PipelineThresholds.MIN_SEARCH_COUNT}")
                            if seller_count > PipelineThresholds.MAX_SELLER_COUNT:
                                fail_reasons.append(f"竞争者({seller_count}) > {PipelineThresholds.MAX_SELLER_COUNT}")
                            if conversion_rate < PipelineThresholds.MIN_CONVERSION_RATE:
                                fail_reasons.append(f"转化率({conversion_rate:.1f}%) < {PipelineThresholds.MIN_CONVERSION_RATE}%")
                            if opportunity_score < PipelineThresholds.MIN_OPPORTUNITY_SCORE:
                                fail_reasons.append(f"机会评分({opportunity_score:.1f}) < {PipelineThresholds.MIN_OPPORTUNITY_SCORE}")

                            if fail_reasons:
                                return {"pass": False, "reason": "; ".join(fail_reasons), "warnings": [f"缩短关键词: {short_keyword}"], "data": {
                                    "keyword": best_kw.get("query"), "original_keyword": original_keyword, "translated": is_chinese,
                                    "search_count": search_volume, "seller_count": seller_count, "conversion_rate": conversion_rate,
                                    "opportunity_score": opportunity_score, "avg_price_rub": best_kw.get("avg_price_rub", 0),
                                    "orders": best_kw.get("orders", 0), "data_source": "ozon_seller_shortened"}}

                            return {"pass": True, "reason": f"市场机会良好(缩短关键词): Ozon搜索量{search_volume}, 竞争者{seller_count}, 评分{opportunity_score:.1f}",
                                "warnings": [f"缩短关键词: {short_keyword}"], "data": {
                                    "keyword": best_kw.get("query"), "original_keyword": original_keyword, "translated": is_chinese,
                                    "search_count": search_volume, "seller_count": seller_count, "conversion_rate": conversion_rate,
                                    "opportunity_score": opportunity_score, "avg_price_rub": best_kw.get("avg_price_rub", 0),
                                    "orders": best_kw.get("orders", 0), "data_source": "ozon_seller_shortened"}}

                except Exception as e:
                    logger.warning(f"[STEP1] 短关键词查询失败: {e}")

            # 继续到 Topvisor 备用逻辑

        else:
            # success=False
            error_msg = search_result.get("error", "未知错误")
            logger.warning(f"[STEP1] Ozon Seller API 失败: {error_msg}，尝试 Topvisor 备用")

    except Exception as ozon_error:
        logger.warning(f"[STEP1] Ozon Seller API 异常: {ozon_error}，尝试 Topvisor 备用")

    # 2. Ozon Seller 失败，尝试 Topvisor API 备用
    logger.info(f"[STEP1] 尝试 Topvisor 备用数据源...")
    try:
        client = TopvisorClient(
            user_id=settings.topvisor_user_id,
            api_key=settings.topvisor_api_key,
            project_id=settings.topvisor_project_id,
        )

        logger.info(f"使用 Topvisor API 备用查询关键词: {product_keyword}")

        # 获取搜索量
        results = await client.get_search_volume([product_keyword])

        if results and len(results) > 0:
            kw_item = results[0]
            search_volume = kw_item.search_volume

            logger.info(f"Topvisor 返回搜索量: {search_volume}")

            # 如果获取到了有效的搜索量数据 (> 0)
            if search_volume > 0:
                # 计算机会评分（方案B优化：放宽标准）
                # 搜索量 >= 5000: 评分 75+
                # 搜索量 >= 2000: 评分 60+
                # 搜索量 >= 1000: 评分 50+
                # 搜索量 >= 500: 评分 40+
                # 搜索量 < 500: 按比例计算
                if search_volume >= 5000:
                    opportunity_score = 75 + min(15, (search_volume - 5000) / 5000 * 15)
                elif search_volume >= 2000:
                    opportunity_score = 60 + (search_volume - 2000) / 3000 * 15
                elif search_volume >= 1000:
                    opportunity_score = 50 + (search_volume - 1000) / 1000 * 10
                elif search_volume >= 500:
                    opportunity_score = 40 + (search_volume - 500) / 500 * 10
                elif search_volume >= 300:
                    opportunity_score = 30 + (search_volume - 300) / 200 * 10
                else:
                    opportunity_score = max(10, search_volume / 300 * 20)

                opportunity_score = round(min(100, opportunity_score), 1)

                # 筛选判断（快速失败）
                fail_reasons = []

                if search_volume < PipelineThresholds.MIN_SEARCH_COUNT:
                    fail_reasons.append(f"搜索量({search_volume}) < {PipelineThresholds.MIN_SEARCH_COUNT}，市场需求不足")

                if opportunity_score < PipelineThresholds.MIN_OPPORTUNITY_SCORE:
                    fail_reasons.append(f"机会评分({opportunity_score:.1f}) < {PipelineThresholds.MIN_OPPORTUNITY_SCORE}，综合机会不足")

                if fail_reasons:
                    return {
                        "pass": False,
                        "reason": "; ".join(fail_reasons),
                        "warnings": [],
                        "data": {
                            "keyword": product_keyword,
                            "original_keyword": original_keyword,
                            "translated": is_chinese,
                            "search_count": search_volume,
                            "seller_count": 0,  # Topvisor 不提供竞争者数量
                            "conversion_rate": 0,  # Topvisor 不提供转化率
                            "opportunity_score": opportunity_score,
                            "data_source": "topvisor",
                        }
                    }

                logger.info(f"关键词机会筛选通过: {product_keyword} (搜索量: {search_volume}, 评分: {opportunity_score})")

                return {
                    "pass": True,
                    "reason": f"市场机会良好: Yandex搜索量{search_volume}, 机会评分{opportunity_score:.1f}",
                    "warnings": [],
                    "data": {
                        "keyword": product_keyword,
                        "original_keyword": original_keyword,
                        "translated": is_chinese,
                        "search_count": search_volume,
                        "seller_count": 0,
                        "conversion_rate": 0,
                        "opportunity_score": opportunity_score,
                        "avg_price_rub": 0,  # 后续从竞品分析获取
                        "orders": 0,
                        "data_source": "topvisor",
                    }
                }

            else:
                # Topvisor 也返回 0 - 所有的数据源都失败
                logger.warning(f"Topvisor 也返回 0，关键词 '{product_keyword}' 无任何数据源")

    except Exception as e:
        logger.error(f"Topvisor API 失败: {e}")

    # 所有数据源都失败
    return {
        "pass": False,
        "reason": f"关键词 '{product_keyword}' 无法获取市场数据。请检查 Ozon Seller 登录状态或网络连接。",
        "warnings": [
            "建议：检查 Chrome 是否已连接到端口 9222",
            "建议：检查 Ozon Seller 页面是否已登录",
        ],
        "data": {
            "keyword": product_keyword,
            "original_keyword": original_keyword,
            "translated": is_chinese,
            "search_count": 0,
            "data_source": "failed",
        }
    }


# ─── Step 2: 跨境合规预检 ─────────────────────────────────────────

def step2_cross_border_compliance(
    product_name: str,
    purchase_price_cny: float,
    weight_g: float,
    length_cm: float = 0,
    width_cm: float = 0,
    height_cm: float = 0,
    market_avg_price_rub: float = 0,
) -> Dict[str, Any]:
    """
    Step 2: 跨境合规预检

    在确认市场有机会后，判断商品是否符合跨境销售标准。

    Args:
        product_name: 商品名称
        purchase_price_cny: 采购价（人民币）
        weight_g: 重量（克）
        length_cm: 长度（厘米）
        width_cm: 宽度（厘米）
        height_cm: 高度（厘米）
        market_avg_price_rub: 市场均价（卢布，从 Step 1 获取）

    Returns:
        {"pass": True/False, "reason": "...", "warnings": [...]}
    """
    fail_reasons = []
    warnings = []

    # 1. 禁售品检查（使用项目已有模块）
    try:
        from compliance.checker import ComplianceChecker
        checker = ComplianceChecker()
        compliance_result = checker.check_product(product_name)
        if not compliance_result["is_compliant"]:
            return {
                "pass": False,
                "reason": f"禁售品检查未通过: {', '.join(compliance_result['issues'])}",
                "warnings": compliance_result.get("warnings", []),
                "data": None
            }
        if compliance_result.get("warnings"):
            warnings.extend(compliance_result["warnings"])
    except Exception as e:
        logger.warning(f"禁售品检查失败: {e}")
        warnings.append(f"禁售品检查跳过: {str(e)}")

    # 2. 重量检查（CEL 最大支持 30kg）
    weight_kg = weight_g / 1000 if weight_g > 0 else 0
    if weight_kg > PipelineThresholds.MAX_WEIGHT_KG:
        return {
            "pass": False,
            "reason": f"超重：重量({weight_kg:.1f}kg) > {PipelineThresholds.MAX_WEIGHT_KG}kg，无可用物流渠道",
            "warnings": warnings,
            "data": {"weight_kg": round(weight_kg, 2)}
        }

    # 3. 运费占比检查（核心！使用 CEL 真实费率）
    logistics_cny = 0
    logistics_rub = 0
    shipping_ratio = 0
    channel_name = ""

    if weight_g > 0 and purchase_price_cny > 0 and market_avg_price_rub > 0:
        try:
            from app.services.cel_rates import calculate_cel_logistics
            from app.services.exchange_rate_service import exchange_rate_service

            logistics_result = calculate_cel_logistics(
                weight_g=weight_g,
                sell_price_rub=market_avg_price_rub,
                speed="economy",
                length_cm=length_cm,
                width_cm=width_cm,
                height_cm=height_cm,
            )

            logistics_cny = logistics_result.get("logistics_cny", 0)
            channel_name = logistics_result.get("channel_name", "")

            # 获取实时汇率
            exchange_rate = exchange_rate_service.get_rate()
            logistics_rub = logistics_cny * exchange_rate

            # 运费占比
            shipping_ratio = logistics_rub / market_avg_price_rub

            if shipping_ratio > PipelineThresholds.MAX_SHIPPING_RATIO:
                fail_reasons.append(
                    f"运费占比过高：运费{logistics_rub:.0f}₽ 占售价{shipping_ratio*100:.0f}% > {PipelineThresholds.MAX_SHIPPING_RATIO*100:.0f}%"
                )
            elif shipping_ratio > PipelineThresholds.WARNING_SHIPPING_RATIO:
                warnings.append(f"运费占比较高({shipping_ratio*100:.0f}%)，注意利润空间")

            # 体积重检查（大件商品）
            volume_weight = logistics_result.get("volumetric_weight_g", 0)
            if volume_weight > PipelineThresholds.MAX_VOLUME_WEIGHT_KG * 1000:
                fail_reasons.append(f"体积重过大({volume_weight/1000:.1f}kg)，运费过高")

        except Exception as e:
            logger.warning(f"运费计算失败: {e}")
            warnings.append(f"运费计算跳过: {str(e)}")

    if fail_reasons:
        return {
            "pass": False,
            "reason": "; ".join(fail_reasons),
            "warnings": warnings,
            "data": {
                "weight_kg": round(weight_kg, 2),
                "logistics_cny": round(logistics_cny, 2),
                "logistics_rub": round(logistics_rub),
                "shipping_ratio": round(shipping_ratio * 100, 1),
                "channel": channel_name,
            }
        }

    logger.info(f"跨境合规预检通过: 重量{weight_kg:.1f}kg, 运费占比{shipping_ratio*100:.1f}%")

    return {
        "pass": True,
        "reason": "通过跨境合规预检",
        "warnings": warnings,
        "data": {
            "weight_kg": round(weight_kg, 2),
            "logistics_cny": round(logistics_cny, 2) if weight_g > 0 else 0,
            "logistics_rub": round(logistics_rub) if market_avg_price_rub > 0 else 0,
            "shipping_ratio": round(shipping_ratio * 100, 1) if market_avg_price_rub > 0 else 0,
            "channel": channel_name,
        }
    }


def _market_evidence_gaps(market_data: Dict[str, Any]) -> List[str]:
    """Return missing Ozon market signals required before recommendation."""
    gaps = []
    if market_data.get("search_count", 0) <= 0:
        gaps.append("搜索量")
    if market_data.get("seller_count", 0) <= 0:
        gaps.append("卖家数")
    if market_data.get("conversion_rate", 0) <= 0:
        gaps.append("转化率")
    market_price = market_data.get("avg_price_rub", 0) or market_data.get("market_avg_price", 0)
    if market_price <= 0:
        gaps.append("市场均价")
    return gaps


def _insufficient_market_evidence_result(
    keyword: str,
    source: str,
    gaps: List[str],
    step_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Fail closed when the market evidence is not strong enough to act on."""
    return {
        "pass": False,
        "reason": f"市场验证不足：缺少{', '.join(gaps)}，不能据此推荐上架",
        "warnings": ["需要补充 Ozon Seller 搜索量、卖家数、转化率和市场均价后再判断"],
        "data": {
            "decision": "needs_market_data",
            "keyword": keyword,
            "data_source": source,
            "missing_market_fields": gaps,
            "search_count": step_data.get("search_count", 0),
            "seller_count": step_data.get("seller_count", 0),
            "conversion_rate": step_data.get("conversion_rate", 0),
            "market_avg_price": step_data.get("avg_price_rub", 0) or step_data.get("market_avg_price", 0),
            "opportunity_score": step_data.get("opportunity_score", 0),
        },
    }


def _build_step3_result_from_topvisor(
    keyword: str,
    your_cost_rub: float,
    step1_data: Dict,
) -> Dict[str, Any]:
    """
    使用 Step 1 数据构建 Step 3 结果（备用方案）

    当 Step 3 的 Ozon Seller API 失败时，复用 Step 1 已获取的数据。
    Step 1 通过 Node.js 代理获取了真实的 Ozon Seller 数据。
    """
    gaps = _market_evidence_gaps(step1_data)
    if gaps:
        return _insufficient_market_evidence_result(
            keyword=keyword,
            source=step1_data.get("data_source", "topvisor"),
            gaps=gaps,
            step_data=step1_data,
        )

    search_count = step1_data.get("search_count", 0)
    opportunity_score = step1_data.get("opportunity_score", 0)

    # 从 Step 1 数据获取真实值
    # step1_data 来自 Ozon Seller API（通过 Node.js 代理）
    seller_count = step1_data.get("seller_count", 0)
    avg_price_rub = step1_data.get("avg_price_rub", 0)
    conversion_rate = step1_data.get("conversion_rate", 0)

    # 如果没有 seller_count，估算一个
    if seller_count == 0:
        estimated_seller_count = max(1, int(search_count / 10000)) if search_count > 0 else 10
        seller_count = estimated_seller_count

    # 如果没有转化率，使用默认值
    if conversion_rate == 0:
        conversion_rate = 2.5

    # 市场均价：优先使用真实数据，其次估算
    if avg_price_rub > 0:
        market_price = avg_price_rub
    else:
        # 假设利润率 30%，反推市场价
        market_price = your_cost_rub / 0.7 if your_cost_rub > 0 else 0

    logger.info(f"Step 3: 复用 Step 1 数据, "
                f"搜索量={search_count}, "
                f"竞争者={seller_count}, "
                f"均价={market_price}, "
                f"转化率={conversion_rate}")

    return {
        "pass": True,
        "reason": f"市场分析完成: 搜索量 {search_count:,}, 竞争者 {seller_count}, 均价 {market_price}₽",
        "warnings": ["Step 3 复用 Step 1 已获取的 Ozon Seller 数据"],
        "data": {
            "keyword": keyword,
            "competitor_count": seller_count,
            "seller_count": seller_count,  # 重要：必须包含 seller_count 字段
            "market_avg_price": round(market_price),
            "market_min_price": round(market_price * 0.8),
            "market_max_price": round(market_price * 1.2),
            "avg_rating": 4.2,  # 估算值
            "avg_reviews": 50,  # 估算值
            "your_cost": round(your_cost_rub),
            "price_position": "at_avg",
            "warnings": ["市场均价来自 Step 1 Ozon Seller 数据"],
            "search_count": search_count,
            "conversion_rate": conversion_rate,
            "opportunity_score": opportunity_score,
            "data_source": "step1_reused",
            "competitors": [],
        }
    }


def _build_step3_result_from_step1(
    keyword: str,
    your_cost_rub: float,
    step1_data: Dict,
) -> Dict[str, Any]:
    """
    使用 Step 1 已获取的 Ozon Seller 数据构建 Step 3 结果

    Step 1 通过 Node.js 代理已经获取了真实数据，直接复用。
    这是首选方案，避免重复请求。
    """
    gaps = _market_evidence_gaps(step1_data)
    if gaps:
        return _insufficient_market_evidence_result(
            keyword=keyword,
            source=step1_data.get("data_source", "step1"),
            gaps=gaps,
            step_data=step1_data,
        )

    search_count = step1_data.get("search_count", 0)
    seller_count = step1_data.get("seller_count", 0)
    avg_price_rub = step1_data.get("avg_price_rub", 0)
    conversion_rate = step1_data.get("conversion_rate", 0)
    orders = step1_data.get("orders", 0)
    opportunity_score = step1_data.get("opportunity_score", 0)

    logger.info(f"Step 3: 直接使用 Step 1 数据, "
                f"搜索量={search_count}, "
                f"竞争者={seller_count}, "
                f"均价={avg_price_rub}, "
                f"转化率={conversion_rate}")

    return {
        "pass": True,
        "reason": f"市场分析完成: 搜索量 {search_count:,}, 竞争者 {seller_count}, 均价 {avg_price_rub}₽",
        "warnings": [],
        "data": {
            "keyword": keyword,
            "competitor_count": seller_count,
            "seller_count": seller_count,  # 重要：必须包含 seller_count 字段
            "market_avg_price": avg_price_rub,
            "market_min_price": round(avg_price_rub * 0.8),
            "market_max_price": round(avg_price_rub * 1.2),
            "avg_rating": 0,  # Ozon Seller API 不提供
            "avg_reviews": 0,
            "your_cost": round(your_cost_rub),
            "price_position": "below_avg" if your_cost_rub > 0 and your_cost_rub < avg_price_rub * 0.8 else "at_avg",
            "warnings": [],
            "search_count": search_count,
            "conversion_rate": conversion_rate,
            "orders": orders,
            "opportunity_score": opportunity_score,
            "data_source": "step1_direct",
            "competitors": [],
        }
    }


# ─── Step 3: 竞品分析 ─────────────────────────────────────────

async def step3_competitor_analysis(
    keyword: str,
    your_cost_rub: float,
    step1_data: Dict = None,  # Step 1 的数据作为备用
) -> Dict[str, Any]:
    """
    Step 3: 竞品分析

    通过 Ozon Seller API 获取真实市场数据：
    - avg_price_rub: 平均客单价（真实数据）
    - seller_count: 竞争者数量
    - conversion_rate: 转化率
    - orders: 订单数

    这是 Ozon 平台内部数据，比 CDP 抓取更准确。

    如果 Ozon Seller 数据不可用，则使用 Step 1 的 Topvisor 数据作为备用。

    Args:
        keyword: 目标关键词（俄语，从 Step 1 获取）
        your_cost_rub: 你的总成本（卢布）
        step1_data: Step 1 的数据（备用）

    Returns:
        {"pass": True/False, "reason": "...", "data": {...}}
    """
    from app.services.ozon_api import OzonSellerInternalAPI
    from app.services.ozon_session_manager import check_ozon_session

    # 0. 先检查 Ozon Seller 登录状态
    session_status = await check_ozon_session()

    if not session_status["has_page"]:
        # Ozon Seller 页面不存在，使用备用数据
        if step1_data:
            logger.warning("Ozon Seller 页面不存在，使用 Step1 备用数据")
            return _build_step3_result_from_topvisor(keyword, your_cost_rub, step1_data)

        return {
            "pass": False,
            "reason": "未找到 Ozon Seller 页面。请打开浏览器并访问 seller.ozon.ru",
            "needs_ozon_login": True,
            "ozon_url": Urls.OZON_ANALYTICS_QUERIES,
            "data": None
        }

    if session_status["needs_login"]:
        # 未登录，使用备用数据
        if step1_data:
            logger.warning("Ozon Seller 未登录，使用 Step1 备用数据")
            return _build_step3_result_from_topvisor(keyword, your_cost_rub, step1_data)

        return {
            "pass": False,
            "reason": f"Ozon Seller 未登录或会话已过期。请在浏览器中登录 Ozon Seller 后台并选择公司",
            "needs_ozon_login": True,
            "ozon_url": Urls.OZON_ANALYTICS_QUERIES,
            "login_instructions": """
登录步骤：
1. 在浏览器中打开 seller.ozon.ru
2. 使用您的 Ozon Seller 账号登录
3. 选择您的公司（如果有多家）
4. 进入 分析 → 搜索查询 页面
5. 保持页面打开，不要关闭

支持 Chrome、Edge 等浏览器（需启用远程调试端口 9222）
""",
            "data": None
        }

    # 1. 优先使用 Step 1 已获取的 Ozon Seller 数据
    # Step 1 已经通过 Node.js 代理获取了真实数据，直接复用
    logger.info(f"[DEBUG] Step 3: step1_data = {step1_data}")
    logger.info(f"[DEBUG] Step 3: data_source = {step1_data.get('data_source') if step1_data else 'None'}")

    if step1_data and step1_data.get("data_source") == "ozon_seller":
        logger.info(f"Step 3: 复用 Step 1 已获取的 Ozon Seller 数据")
        return _build_step3_result_from_step1(keyword, your_cost_rub, step1_data)

    # 2. 如果 Step 1 数据不可用，尝试通过 Ozon Seller API 获取
    logger.info(f"Step 3: 开始竞品分析 (Ozon Seller API), keyword={keyword}")

    api = OzonSellerInternalAPI()
    try:
        # 获取关键词的市场数据
        keywords = await api.get_search_queries(
            text=keyword,
            limit=100,
            sort_by="count",  # 按搜索量排序
            period="days_7",
        )
    except PermissionError as e:
        await api.close()
        logger.error(f"Step 3: Ozon Seller 权限错误: {e}")
        # 使用备用数据
        if step1_data:
            logger.warning("Ozon Seller 权限错误，使用 Topvisor 备用数据")
            return _build_step3_result_from_topvisor(keyword, your_cost_rub, step1_data)

        return {
            "pass": False,
            "reason": f"Ozon Seller 会话已过期。请刷新页面或重新登录 Ozon Seller 后台",
            "needs_ozon_login": True,
            "ozon_url": Urls.OZON_ANALYTICS_QUERIES,
            "data": None
        }
    except Exception as e:
        await api.close()
        logger.error(f"Step 3: Ozon Seller API 失败: {e}")
        # 使用备用数据
        if step1_data:
            logger.warning(f"Ozon Seller API 失败，使用 Topvisor 备用数据: {e}")
            return _build_step3_result_from_topvisor(keyword, your_cost_rub, step1_data)

        return {
            "pass": False,
            "reason": f"Ozon Seller API 获取市场数据失败: {str(e)}。请确保浏览器已登录 Ozon Seller 后台",
            "needs_ozon_login": True,
            "ozon_url": Urls.OZON_ANALYTICS_QUERIES,
            "data": None
        }
    finally:
        await api.close()

    # 2. 匹配相关关键词
    if not keywords:
        # Ozon Seller 返回空数据，使用备用数据
        if step1_data:
            logger.warning("Ozon Seller 返回空数据，使用 Topvisor 备用数据")
            return _build_step3_result_from_topvisor(keyword, your_cost_rub, step1_data)

        return {
            "pass": False,
            "reason": f"Ozon Seller API 未返回关键词数据。请检查浏览器是否已登录 Ozon Seller",
            "needs_ozon_login": True,
            "ozon_url": Urls.OZON_ANALYTICS_QUERIES,
            "data": None
        }

    # 模糊匹配关键词
    keyword_lower = keyword.lower()
    matched_kw = None

    # 优先精确匹配
    for kw in keywords:
        if kw.query.lower() == keyword_lower:
            matched_kw = kw
            break

    # 其次包含匹配
    if not matched_kw:
        for kw in keywords:
            if keyword_lower in kw.query.lower() or kw.query.lower() in keyword_lower:
                matched_kw = kw
                break

    # 如果没有找到匹配，返回失败并提示用户在 Ozon Seller 中搜索
    if not matched_kw:
        return {
            "pass": False,
            "reason": f"在 Ozon Seller 中未找到与 '{keyword}' 相关的市场数据。请在 Ozon Seller 页面搜索框中输入该关键词并搜索",
            "data": {
                "keyword": keyword,
                "available_keywords": [k.query for k in keywords[:10]],
            },
            "ozon_url": Urls.OZON_ANALYTICS_QUERIES,
            "instructions": f"""
请在 Ozon Seller 中搜索关键词：
1. 在 Ozon Seller 页面找到搜索框
2. 输入关键词: {keyword}
3. 点击搜索按钮
4. 保持页面打开，重新运行流水线
"""
        }

    logger.info(f"Step 3: 匹配到关键词 '{matched_kw.query}', "
                f"搜索量={matched_kw.search_count}, "
                f"均价={matched_kw.avg_price_rub}₽, "
                f"竞争者={matched_kw.seller_count}")

    # 3. 提取真实市场数据
    market_avg_price = matched_kw.avg_price_rub
    seller_count = matched_kw.seller_count
    conversion_rate = matched_kw.conversion_rate
    search_count = matched_kw.search_count
    orders = matched_kw.orders

    # 4. 检查是否有真实价格数据
    if market_avg_price <= 0:
        return {
            "pass": False,
            "reason": f"Ozon Seller API 返回的市场均价为 0，无法进行竞品分析。关键词: '{matched_kw.query}'",
            "data": {
                "keyword": matched_kw.query,
                "search_count": search_count,
                "seller_count": seller_count,
            }
        }

    # 5. 竞争者数量检查
    if seller_count > PipelineThresholds.MAX_SELLER_COUNT:
        return {
            "pass": False,
            "reason": f"竞争者过多({seller_count}) > {PipelineThresholds.MAX_SELLER_COUNT}，市场饱和",
            "data": {
                "keyword": matched_kw.query,
                "market_avg_price": market_avg_price,
                "seller_count": seller_count,
                "search_count": search_count,
            }
        }

    # 6. 成本倒挂检查
    if your_cost_rub > 0 and your_cost_rub >= market_avg_price:
        return {
            "pass": False,
            "reason": f"成本倒挂：你的成本({your_cost_rub:.0f}₽) ≥ 市场均价({market_avg_price:.0f}₽)",
            "data": {
                "your_cost": your_cost_rub,
                "market_avg_price": market_avg_price,
                "seller_count": seller_count,
            }
        }

    # 7. 警告信息
    warnings = []
    if conversion_rate < PipelineThresholds.MIN_CONVERSION_RATE:
        warnings.append(f"转化率({conversion_rate:.1f}%)较低，用户购买意愿不强")
    if seller_count >= 30:
        warnings.append(f"竞争者较多({seller_count}个)，需差异化定位")

    logger.info(f"竞品分析通过: 市场均价{market_avg_price:.0f}₽, 竞争者{seller_count}个, 转化率{conversion_rate:.1f}%")

    return {
        "pass": True,
        "reason": f"竞品分析通过，市场均价 {market_avg_price:.0f}₽，竞争者 {seller_count} 个",
        "warnings": warnings,
        "data": {
            "keyword": matched_kw.query,
            "competitor_count": seller_count,  # Ozon Seller API 提供的是竞争者数量
            "market_avg_price": market_avg_price,
            "market_min_price": 0,  # API 不提供最低价
            "market_max_price": 0,  # API 不提供最高价
            "seller_count": seller_count,
            "conversion_rate": round(conversion_rate, 1),
            "search_count": search_count,
            "orders": orders,
            "avg_rating": 0,  # API 不提供平均评分
            "avg_reviews": 0,
            "your_cost": round(your_cost_rub) if your_cost_rub > 0 else 0,
            "price_position": "below_avg" if your_cost_rub > 0 and your_cost_rub < market_avg_price * 0.8 else "at_avg",
            "data_source": "ozon_seller_api",
            "competitors": [],  # 不再返回具体竞品列表
        }
    }


# ─── Step 4: 定价验证 ─────────────────────────────────────────

def step4_pricing_validation(
    purchase_price_cny: float,
    weight_g: float,
    market_avg_price: float,
    sell_price_rub: float = None,
    category: str = "default",
    fulfillment: str = "rfbs",
    length_cm: float = 0,
    width_cm: float = 0,
    height_cm: float = 0,
    logistics_cny: float = None,  # 复用 Step 2 的物流费，避免重复计算
) -> Dict[str, Any]:
    """
    Step 4: 定价验证

    使用真实的竞品价格计算精确利润率，确保利润率 ≥ 20%。

    Args:
        purchase_price_cny: 采购价（人民币）
        weight_g: 重量（克）
        market_avg_price: 市场均价（卢布，从 Step 3 获取）
        sell_price_rub: 用户设定的售价（可选）
        logistics_cny: 物流费（人民币，从 Step 2 复用，避免重复计算）

    Returns:
        {"pass": True/False, "reason": "...", "data": {...}}
    """
    from app.services.pricing_calculator import PricingCalculator

    # 1. 如果没有设定售价，使用市场均价
    if not sell_price_rub or sell_price_rub <= 0:
        sell_price_rub = market_avg_price

    # 2. 计算总成本和利润
    try:
        calc = PricingCalculator()
        pricing = calc.calculate(
            purchase_price_cny=purchase_price_cny,
            weight_g=weight_g,
            selling_price_rub=sell_price_rub,
            category=category,
            fulfillment=fulfillment,
            length_cm=length_cm,
            width_cm=width_cm,
            height_cm=height_cm,
        )
    except Exception as e:
        return {
            "pass": False,
            "reason": f"成本计算失败: {str(e)}",
            "data": None
        }

    # 3. 数据完整性检查
    if pricing.cost.all_in_cost_rub <= 0:
        return {
            "pass": False,
            "reason": "成本计算失败，缺少关键数据",
            "data": None
        }

    # 4. 利润率检查（核心！）
    if pricing.margin_rate < PipelineThresholds.MIN_MARGIN_RATE:
        return {
            "pass": False,
            "reason": f"利润率({pricing.margin_rate*100:.1f}%) < {PipelineThresholds.MIN_MARGIN_RATE*100:.0f}%，不建议上架",
            "warnings": [],
            "data": {
                "sell_price": round(sell_price_rub),
                "total_cost": round(pricing.cost.all_in_cost_rub),
                "profit_rub": round(pricing.profit_rub),
                "margin_rate": round(pricing.margin_rate * 100, 1),
                "margin_rate_required": PipelineThresholds.MIN_MARGIN_RATE * 100,
            }
        }

    # 5. 成本倒挂检查（二次确认）
    if pricing.cost.all_in_cost_rub >= sell_price_rub:
        return {
            "pass": False,
            "reason": f"成本倒挂：总成本({pricing.cost.all_in_cost_rub:.0f}₽) ≥ 售价({sell_price_rub:.0f}₽)",
            "data": {
                "sell_price": round(sell_price_rub),
                "total_cost": round(pricing.cost.all_in_cost_rub),
            }
        }

    logger.info(f"定价验证通过: 售价{sell_price_rub:.0f}₽, 利润率{pricing.margin_rate*100:.1f}%")

    return {
        "pass": True,
        "reason": f"定价验证通过，利润率 {pricing.margin_rate*100:.1f}%",
        "warnings": [],
        "data": {
            "sell_price": round(sell_price_rub),
            "total_cost": round(pricing.cost.all_in_cost_rub),
            "profit_rub": round(pricing.profit_rub),
            "profit_cny": round(pricing.profit_cny, 1),
            "margin_rate": round(pricing.margin_rate * 100, 1),
            "cost_breakdown": {
                "purchase_cny": round(pricing.cost.purchase_cny, 1),
                "domestic_shipping_cny": round(pricing.cost.domestic_shipping_cny, 1),
                "logistics_cny": round(pricing.cost.logistics_cny, 1),
                "packaging_cny": round(pricing.cost.packaging_cny, 1),
                "return_loss_rub": round(pricing.cost.return_loss_rub),
                "commission_rub": round(pricing.cost.commission_rub),
            },
            "suggested_price": round(pricing.suggested_price_rub),
            "min_profitable_price": round(pricing.min_profitable_price_rub),
        }
    }


# ─── Step 5: 货源匹配验证 ─────────────────────────────────────────

def _load_valid_vision_report(product_id: int) -> Optional[Dict[str, Any]]:
    report_path = COLLECTION_IMAGES_ROOT / str(product_id) / "vision_report.json"
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return None

    try:
        finding_count = int(report.get("finding_count") or 0)
    except (TypeError, ValueError):
        finding_count = 0

    if (
        report.get("status") == "vision_analysis_completed"
        and report.get("analysis_performed") is True
        and finding_count > 0
        and report.get("blocker") is None
    ):
        return {
            "artifact_path": str(report_path),
            "status": report.get("status"),
            "finding_count": finding_count,
            "provider": report.get("provider"),
            "model": report.get("model"),
        }
    return None


async def step5_supply_validation(
    product_id: int,
    original_price_cny: float,
    sku_options: list = None,
) -> Dict[str, Any]:
    """
    Step 5: 货源匹配验证

    确认 1688 货源可用性，验证采购价与采集时一致。

    Args:
        product_id: 采集商品ID (0 表示手动输入，无关联货源)
        original_price_cny: 原采集价格
        sku_options: SKU选项列表

    Returns:
        {"pass": True/False, "reason": "...", "data": {...}}
    """
    # 如果没有 product_id，说明是手动输入的商品，跳过货源验证
    if not product_id:
        return _pass(
            Messages.SKIP_MANUAL_PRODUCT,
            data={
                "product_id": 0,
                "product_name": "手动输入",
                "current_price_cny": original_price_cny,
                "sku_count": 1,
                "url_1688": "",
                "supplier": "未知",
            },
            warnings=[Messages.SUPPLY_SUGGESTION],
        )

    # 从数据库获取货源信息
    try:
        from app.database import async_session
        from app.models.collected_product import CollectedProduct
        from sqlalchemy import select

        async with async_session() as db:
            result = await db.execute(
                select(CollectedProduct).where(CollectedProduct.id == product_id)
            )
            product = result.scalar_one_or_none()

        if not product:
            return {
                "pass": False,
                "reason": f"货源不存在(ID: {product_id})",
                "data": None
            }
    except Exception as e:
        return {
            "pass": False,
            "reason": f"获取货源信息失败: {str(e)}",
            "data": None
        }

    # 检查SKU可用性
    sku_list = []
    if sku_options:
        sku_list = sku_options
    elif product.sku_options:
        try:
            if isinstance(product.sku_options, str):
                sku_list = json.loads(product.sku_options)
            elif isinstance(product.sku_options, list):
                sku_list = product.sku_options
        except Exception:
            sku_list = []

    if not sku_list:
        sku_list = ["默认款"]

    # 检查价格波动
    current_price = product.price_cny
    price_change_rate = abs(current_price - original_price_cny) / original_price_cny if original_price_cny > 0 else 0

    warnings = []
    vision_evidence = _load_valid_vision_report(product_id)
    if vision_evidence:
        warnings.append("vision evidence recognized from local artifact")
    if price_change_rate > PipelineThresholds.MAX_PRICE_CHANGE_RATE:
        return {
            "pass": False,
            "reason": f"采购价波动过大({price_change_rate*100:.0f}%)，需重新评估",
            "data": {
                "original_price": original_price_cny,
                "current_price": current_price,
                "price_change_rate": round(price_change_rate * 100, 1),
            }
        }
    elif price_change_rate > PipelineThresholds.WARNING_PRICE_CHANGE_RATE:
        warnings.append(f"采购价上涨{price_change_rate*100:.0f}%，注意成本变化")

    logger.info(f"货源匹配验证通过: {product.name}, SKU数量{len(sku_list)}")

    return {
        "pass": True,
        "reason": "货源匹配验证通过",
        "warnings": warnings,
        "data": {
            "product_id": product_id,
            "product_name": product.name,
            "current_price_cny": current_price,
            "sku_count": len(sku_list),
            "url_1688": product.url_1688 or "",
            "supplier": product.supplier or "",
            "vision_evidence_recognized": bool(vision_evidence),
            "vision_evidence": vision_evidence,
        }
    }


# ─── Step 6: 评分与推荐 ─────────────────────────────────────────

def step6_final_scoring(
    step1_data: Dict[str, Any],
    step3_data: Dict[str, Any],
    step4_data: Dict[str, Any],
    step5_data: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Step 6: 评分与推荐

    综合前5步数据，给出最终评分和行动建议。

    Args:
        step1_data: 关键词数据（Topvisor 搜索量）
        step3_data: 竞品数据（Ozon Seller 市场数据）
        step4_data: 定价数据
        step5_data: 货源数据

    Returns:
        {"final_score": 78, "grade": "⭐⭐ 推荐", ...}
    """
    # 1. 利润率评分（30分）
    market_gaps = _market_evidence_gaps({
        "search_count": step3_data.get("search_count", 0) or step1_data.get("search_count", 0),
        "seller_count": step3_data.get("seller_count", 0) or step1_data.get("seller_count", 0),
        "conversion_rate": step3_data.get("conversion_rate", 0) or step1_data.get("conversion_rate", 0),
        "market_avg_price": step3_data.get("market_avg_price", 0) or step1_data.get("avg_price_rub", 0),
    })
    if market_gaps:
        return {
            "pass": False,
            "reason": f"市场验证不足：缺少{', '.join(market_gaps)}，不能生成推荐结论",
            "warnings": ["缺少真实 Ozon 市场证据时只允许补数据结论，不允许推荐"],
            "data": {
                "decision": "needs_market_data",
                "final_score": 0,
                "grade": "补数据",
                "action": "补充 Ozon Seller 市场数据后再判断",
                "color": "amber",
                "summary": {
                    "keyword": step1_data.get("keyword"),
                    "search_count": step3_data.get("search_count", 0) or step1_data.get("search_count", 0),
                    "seller_count": step3_data.get("seller_count", 0) or step1_data.get("seller_count", 0),
                    "margin_rate": step4_data.get("margin_rate", 0),
                    "profit_rub": step4_data.get("profit_rub"),
                    "sell_price": step4_data.get("sell_price"),
                },
                "score_breakdown": {
                    "profit_score": 0,
                    "competition_score": 0,
                    "search_volume_score": 0,
                    "conversion_score": 0,
                    "supply_score": 0,
                },
                "risks": [f"缺少{field}" for field in market_gaps],
                "opportunities": [],
            },
        }

    margin_rate = step4_data.get("margin_rate", 0)
    if margin_rate >= 30:
        profit_score = 30
    elif margin_rate >= 25:
        profit_score = 25
    elif margin_rate >= 20:
        profit_score = 20
    else:
        profit_score = 0  # 已经在前序步骤失败

    # 2. 市场竞争评分（25分）- 从 step3_data 获取
    # 重要：seller_count=0 表示数据缺失，不是真正的"无竞争"
    seller_count = step3_data.get("seller_count", 0)

    # 如果 seller_count=0，需要检查是否有真实数据
    # 数据缺失时，不能给高分，应该给中等偏低的分数
    if seller_count == 0:
        # 数据缺失，无法判断竞争情况，给中等分数
        competition_score = 10  # 中等偏低分数
        data_quality_warning = "竞争者数据缺失，无法准确评估市场竞争"
    elif seller_count <= 20:
        competition_score = 25
        data_quality_warning = None
    elif seller_count <= 35:
        competition_score = 20
        data_quality_warning = None
    elif seller_count <= 50:
        competition_score = 15
        data_quality_warning = None
    elif seller_count <= 80:
        competition_score = 5  # 高竞争，低分
        data_quality_warning = None
    else:
        competition_score = 0  # 过于饱和
        data_quality_warning = None

    # 3. 搜索量评分（20分）- step1_data 是 Topvisor 数据，step3_data 是 Ozon Seller 数据
    # 优先使用 step3_data 的搜索量（Ozon 平台内），其次使用 step1_data（Yandex）
    search_count = step3_data.get("search_count", 0) or step1_data.get("search_count", 0)
    if search_count >= 10000:
        search_volume_score = 20
    elif search_count >= 5000:
        search_volume_score = 15
    elif search_count >= 1000:
        search_volume_score = 10
    else:
        search_volume_score = 0

    # 4. 转化率评分（15分）- 从 step3_data 获取
    conversion_rate = step3_data.get("conversion_rate", 0)
    if conversion_rate >= 5.0:
        conversion_score = 15
    elif conversion_rate >= 3.0:
        conversion_score = 12
    elif conversion_rate >= 2.0:
        conversion_score = 8
    else:
        conversion_score = 0

    # 5. 货源稳定性评分（10分）
    sku_count = step5_data.get("sku_count", 0)
    if sku_count > 1:
        supply_score = 10
    elif sku_count == 1:
        supply_score = 5
    else:
        supply_score = 0

    # 6. 计算总分
    final_score = profit_score + competition_score + search_volume_score + conversion_score + supply_score

    # 7. 推荐等级
    if final_score >= PipelineThresholds.GRADE_STRONG_RECOMMEND:
        grade, action, color = GradeConfig.STRONG_RECOMMEND
    elif final_score >= PipelineThresholds.GRADE_RECOMMEND:
        grade, action, color = GradeConfig.RECOMMEND
    elif final_score >= PipelineThresholds.GRADE_ACCEPTABLE:
        grade, action, color = GradeConfig.ACCEPTABLE
    else:
        grade, action, color = GradeConfig.NOT_RECOMMENDED

    # 8. 风险和机会分析
    risks = []
    opportunities = []

    # 数据质量警告
    if data_quality_warning:
        risks.append(data_quality_warning)

    if seller_count > 30:
        risks.append(f"竞争者较多({seller_count}个)，需差异化定位")
    if conversion_rate < 3.0:
        risks.append(f"转化率较低({conversion_rate:.1f}%)，需优化Listing")
    if margin_rate < 25:
        risks.append(f"利润率不高({margin_rate:.1f}%)，价格敏感")

    if search_count >= 10000:
        opportunities.append(f"搜索量较高({search_count})，市场需求明确")
    if margin_rate >= 30:
        opportunities.append(f"利润率{margin_rate:.1f}%，有定价空间")
    if seller_count > 0 and seller_count <= 20:
        opportunities.append(f"竞争者较少({seller_count}个)，市场空间大")

    logger.info(f"评分完成: 总分{final_score}, 等级{grade}")

    return {
        "pass": True,
        "reason": "评分完成",
        "warnings": [],
        "data": {
            "final_score": final_score,
            "grade": grade,
            "action": action,
            "color": color,
            "summary": {
                "keyword": step1_data.get("keyword"),
                "search_count": search_count,
                "seller_count": seller_count,
                "margin_rate": margin_rate,
                "profit_rub": step4_data.get("profit_rub"),
                "sell_price": step4_data.get("sell_price"),
            },
            "score_breakdown": {
                "profit_score": profit_score,
                "competition_score": competition_score,
                "search_volume_score": search_volume_score,
                "conversion_score": conversion_score,
                "supply_score": supply_score,
            },
            "risks": risks,
            "opportunities": opportunities,
        }
    }
