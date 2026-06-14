# -*- coding: utf-8 -*-
"""
选品大脑 API 路由
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List
from datetime import datetime
import re
import logging

logger = logging.getLogger("routers.selection")

# selection 模块导入
try:
    from selection.scorer import quick_score, batch_score, ScoringResult
    from selection.timing import TimingWindow, estimate_boom_date
    from selection.daily_report import DailyReportGenerator, run_daily_report
except ImportError:
    # 简化版本
    quick_score = None
    batch_score = None
    ScoringResult = None
    TimingWindow = None
    estimate_boom_date = None
    DailyReportGenerator = None
    run_daily_report = None

router = APIRouter(prefix="/api/selection", tags=["selection"])


class ScoreRequest(BaseModel):
    category_ru: str = Field(..., description="俄语文品类名", min_length=1, max_length=200)
    category_cn: str = Field(..., description="中文品类名", min_length=1, max_length=100)
    ozon_sku_count: int = Field(50, description="Ozon在售SKU数量", ge=0, le=100000)
    avg_price_rub: float = Field(700, description="Ozon平均售价(卢布)", gt=0, le=1000000)
    purchase_price_cny: float = Field(20, description="1688采购价(元)", gt=0, le=10000)
    weight_g: int = Field(500, description="商品重量(克)", ge=0, le=50000)
    vk_score: int = Field(50, description="VK话题热度(0-100)", ge=0, le=100)
    yandex_score: int = Field(50, description="Yandex搜索趋势(0-100)", ge=0, le=100)
    cn_trend_score: int = Field(50, description="国内趋势热度(0-100)", ge=0, le=100)
    commission_rate: float = Field(0.12, description="Ozon佣金率", gt=0, le=0.5)

    @field_validator('category_ru')
    @classmethod
    def validate_category_ru(cls, v):
        if not v.strip():
            raise ValueError('俄语品类名不能为空')
        if len(v) > 200:
            raise ValueError('俄语品类名不能超过200字符')
        return v.strip()

class BatchScoreRequest(BaseModel):
    categories: list[ScoreRequest] = Field(..., description="批量品类列表", max_length=100)


@router.post("/score")
async def score_category(req: ScoreRequest) -> dict:
    """单品类7维蓝海评分"""
    try:
        result = quick_score(
            category_ru=req.category_ru,
            cn_name=req.category_cn,
            ozon_sku_count=req.ozon_sku_count,
            avg_price_rub=req.avg_price_rub,
            purchase_price_cny=req.purchase_price_cny,
            weight_g=req.weight_g,
            vk_score=req.vk_score,
            yandex_score=req.yandex_score,
            cn_trend_score=req.cn_trend_score,
        )
        return {"success": True, "data": _result_to_dict(result)}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/score/batch")
async def score_batch(req: BatchScoreRequest) -> dict:
    """批量评分"""
    try:
        cats = [r.model_dump() for r in req.categories]
        results = batch_score(cats)
        return {
            "success": True,
            "count": len(results),
            "data": [_result_to_dict(r) for r in results],
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/report/today")
async def get_today_report() -> dict:
    """获取今日Top30选品日报"""
    try:
        gen = DailyReportGenerator()
        result = gen.generate()
        return {
            "success": True,
            "data": {
                "date": result["date"],
                "total_candidates": result["total_candidates"],
                "strong_blue_count": len(result["strong_blue"]),
                "top30": [_result_to_dict(r) for r in result["top30"]],
                "saved_files": result["saved_files"],
            },
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/report/refresh")
async def refresh_report() -> dict:
    """强制刷新日报（重新生成）"""
    try:
        result = run_daily_report()
        return {
            "success": True,
            "message": "日报已刷新",
            "data": {
                "date": result["date"],
                "total_candidates": result["total_candidates"],
                "strong_blue_count": len(result["strong_blue"]),
                "top30": [_result_to_dict(r) for r in result["top30"][:30]],
            },
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/timing/{signal_type}")
async def get_timing_window(signal_type: str) -> dict:
    """根据信号类型返回时间窗口"""
    tw = TimingWindow()
    days = estimate_boom_date("", signal_type)
    window, cfg = tw.classify(days)
    return {
        "success": True,
        "data": {
            "signal_type": signal_type,
            "days_until_boom": days,
            "window": window.value,
            "window_name": cfg.name_zh,
            "urgency_score": tw.urgency_score(window),
            "description": cfg.description,
            "action": cfg.action,
        },
    }


@router.get("/windows")
async def get_all_windows() -> dict:
    """获取所有时间窗口配置"""
    tw = TimingWindow()
    return {
        "success": True,
        "data": [
            {
                "window": w.value,
                "name": cfg.name_zh,
                "weeks_min": cfg.weeks_min,
                "weeks_max": cfg.weeks_max,
                "priority": cfg.priority,
                "description": cfg.description,
                "action": cfg.action,
                "color": cfg.color,
            }
            for w, cfg in tw.windows.items()
        ],
    }


def _result_to_dict(r: ScoringResult) -> dict:
    """ScoringResult → dict"""
    return {
        "category_cn": r.category_cn,
        "region": r.category_ru,
        "total_score": r.total_score,
        "verdict": r.verdict,
        "verdict_label": r.verdict_label,
        "entry_window": r.entry_window,
        "estimated_profit_rate": r.estimated_profit_rate,
        "suggested_price_rub": r.suggested_price_rub,
        "recommendation": r.recommendation,
        # 7维分项
        "signal_score": r.signal_score,
        "supply_score": r.supply_score,
        "profit_score": r.profit_score,
        "timing_score": r.timing_score,
        "sustain_score": r.sustain_score,
        "logistics_score": r.logistics_score,
        "risk_penalty": r.risk_penalty,
        "evaluated_at": r.evaluated_at,
    }


# ─── Yandex OAuth 回调 ─────────────────────────────────────────

@router.get("/yandex/auth")
async def yandex_auth_start():
    """
    启动Yandex OAuth授权流程

    返回授权URL，用户需在浏览器中访问
    """
    try:
        from data.connectors.yandex_oauth import yandex_oauth

        auth_url = yandex_oauth.get_authorization_url()
        return {
            "success": True,
            "auth_url": auth_url,
            "message": "请在浏览器中访问此URL进行授权",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/yandex/callback")
async def yandex_auth_callback(code: str = None, state: str = None, error: str = None):
    """
    Yandex OAuth回调端点

    用户授权后，Yandex会重定向到此URL并携带code参数
    """
    if error:
        raise HTTPException(status_code=400, detail=f"授权失败: {error}")

    if not code:
        raise HTTPException(status_code=400, detail="缺少授权码")

    try:
        from data.connectors.yandex_oauth import yandex_oauth

        token_data = yandex_oauth.exchange_code_for_token(code, state)

        if token_data:
            return {
                "success": True,
                "message": "授权成功",
                "access_token": token_data.get("access_token", "")[:20] + "...",
                "expires_at": str(token_data.get("expires_at", "")),
            }
        else:
            raise HTTPException(status_code=400, detail="Token交换失败")

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/yandex/test")
async def test_yandex_api():
    """测试Yandex Wordstat API连通性"""
    try:
        from data.connectors.yandex_oauth import yandex_oauth

        if yandex_oauth.test_wordstat_api():
            return {"success": True, "message": "Yandex Wordstat API连通性测试通过"}
        else:
            return {"success": False, "message": "API测试失败，请检查授权状态"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 真实数据接口 (PhaseA 混合模式) ─────────────────────────────

class RealDataQuery(BaseModel):
    category_ru: str = Field(..., description="俄语文品类名")
    category_cn: str = Field("", description="中文品类名")
    ozon_avg_price_rub: float = Field(800, description="Ozon平均售价(卢布)")


@router.get("/data/category/{category_ru}")
async def get_category_real_data(category_ru: str) -> dict:
    """
    获取品类真实数据 (1688采购价 + Yandex趋势)

    从1688直连API获取真实采购价
    从Yandex直连获取真实搜索热度
    """
    try:
        from data.connectors.composite_fetcher import CompositeDataFetcher

        fetcher = CompositeDataFetcher()
        data = fetcher.get_category_data(category_ru, "")

        return {
            "success": True,
            "data": {
                "category_ru": data["category_ru"],
                "category_cn": data["category_cn"],
                "purchase_price_cny": data["purchase_price_cny"],
                "weight_g": data["weight_g"],
                "ozon_sku_count": data["ozon_sku_count"],
                "avg_price_rub": data["avg_price_rub"],
                "yandex_score": data["yandex_score"],
                "ozon_product_count": data["ozon_product_count"],
                "confidence": data["confidence"],
                "sources": data["sources"],
                "timestamp": data["timestamp"],
            },
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"数据获取失败: {str(e)}")


@router.post("/score/real")
async def score_with_real_data(req: RealDataQuery) -> dict:
    """
    使用真实数据评分 (替代用户手动输入)

    自动从1688获取采购价，从Yandex获取搜索趋势
    从Ozon API获取在售SKU数/平均价格
    然后执行7维蓝海评分
    """
    try:
        from data.connectors.composite_fetcher import CompositeDataFetcher
        from selection.scorer import BlueOceanScorer, ScoringInput

        fetcher = CompositeDataFetcher()
        cat_data = fetcher.get_category_data(req.category_ru, req.category_cn)

        # 构建7维评分输入 (直接使用真实数据)
        score_input = fetcher.get_fusion_score_input(req.category_ru, req.category_cn)

        # 使用原始评分接口 (需要转换字段名)
        from selection.scorer import quick_score as _quick_score

        result = _quick_score(
            category_ru=req.category_ru,
            cn_name=req.category_cn or req.category_ru,
            ozon_sku_count=score_input["ozon_sku_count"],
            avg_price_rub=score_input["ozon_avg_price_rub"],
            purchase_price_cny=score_input["purchase_price_cny"],
            weight_g=int(score_input["weight_g"]),
            vk_score=int(score_input["vk_social_score"]),
            yandex_score=int(score_input["yandex_search_score"]),
            cn_trend_score=int(score_input["cn_trend_score"]),
        )

        return {
            "success": True,
            "data": _result_to_dict(result),
            "real_data": {
                "purchase_price_cny": cat_data["purchase_price_cny"],
                "yandex_score": cat_data["yandex_score"],
                "vk_score": cat_data.get("vk_score", 50),
                "ozon_sku_count": cat_data["ozon_sku_count"],
                "ozon_avg_price_rub": cat_data["avg_price_rub"],
                "confidence": cat_data["confidence"],
                "sources": cat_data["sources"],
            },
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 数据质量监控 ─────────────────────────────────────────────

@router.get("/quality/report")
async def get_data_quality_report():
    """
    获取数据质量报告

    监控数据完整性、准确性、及时性
    """
    try:
        from data.monitoring.quality_monitor import get_quality_monitor
        from data.connectors.composite_fetcher import CompositeDataFetcher

        monitor = get_quality_monitor()
        fetcher = CompositeDataFetcher()

        # 测试一个品类数据
        test_data = fetcher.get_category_data("когтеточка для кошек", "猫抓板")

        # 执行质量检查
        report = monitor.check_category_data(test_data)

        return {
            "success": True,
            "data": report,
            "alerts_count": len(monitor.get_alerts()),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/quality/alerts")
async def get_quality_alerts(level: str = None):
    """
    获取数据质量告警

    Args:
        level: 告警级别 (critical/warning)，可选
    """
    try:
        from data.monitoring.quality_monitor import get_quality_monitor

        monitor = get_quality_monitor()
        alerts = monitor.get_alerts(level=level)

        return {
            "success": True,
            "count": len(alerts),
            "alerts": alerts,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/cache/stats")
async def get_cache_stats():
    """获取缓存统计信息"""
    try:
        from data.cache.cache_layer import get_cache

        cache = get_cache()
        stats = cache.get_stats()

        return {
            "success": True,
            "data": stats,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 多维度选品 API ─────────────────────────────────────────

class MultiDimSelectRequest(BaseModel):
    """多维度选品请求"""
    category: str = Field("pet", description="品类: pet/home/beauty/kids/electronics/clothing/food")
    min_score: float = Field(60.0, description="最低蓝海评分", ge=0, le=100)
    limit: int = Field(20, description="返回数量", ge=1, le=100)


class BatchMultiDimRequest(BaseModel):
    """批量多维度选品请求"""
    categories: List[str] = Field(..., description="品类列表", min_length=1)
    min_score: float = Field(70.0, description="最低蓝海评分")


@router.post("/multi-dim/select")
async def multi_dimension_select(req: MultiDimSelectRequest) -> dict:
    """
    多维度选品主接口

    整合1688货源、抖音爆款、VK社媒、小红书、Ozon评论等多源数据
    输出蓝海选品推荐（带跨境传导预测）

    评分权重：
    - 抖音爆款信号 25%
    - 1688货源热度 20%
    - VK社媒讨论 15%
    - 小红书种草 15%
    - Ozon评论痛点 15%
    - 跨境传导预测 10%
    """
    try:
        from selection.multi_dimension_selector import multi_dimension_selector

        products = await multi_dimension_selector.find_blue_ocean_products(
            category=req.category,
            min_score=req.min_score,
            limit=req.limit,
        )

        results = []
        for p in products:
            results.append({
                "product_name": p.product_name,
                "category_ru": p.category_ru,
                "purchase_price_cny": p.purchase_price_cny,
                "estimated_price_rub": round(p.estimated_price_rub, 0),
                "margin_pct": round(p.margin_pct, 3),
                "blue_ocean_score": round(p.blue_ocean_score, 1),
                "recommendation": p.recommendation,
                "russia_lag_weeks": p.russia_lag_weeks,
            })

        return {
            "success": True,
            "category": req.category,
            "count": len(results),
            "data": results,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/multi-dim/select/batch")
async def batch_multi_dimension_select(req: BatchMultiDimRequest) -> dict:
    """
    批量多维度选品

    一次获取多个品类的蓝海商品推荐
    """
    try:
        from selection.multi_dimension_selector import multi_dimension_selector

        results = await multi_dimension_selector.batch_recommend(
            categories=req.categories,
            min_score=req.min_score,
        )

        return {
            "success": True,
            "categories_count": len(results),
            "data": {
                cat: [
                    {
                        "product_name": p.product_name,
                        "blue_ocean_score": round(p.blue_ocean_score, 1),
                        "purchase_price_cny": p.purchase_price_cny,
                        "margin_pct": round(p.margin_pct, 3),
                    }
                    for p in products
                ]
                for cat, products in results.items()
            },
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/multi-dim/signals")
async def get_signal_sources_status() -> dict:
    """
    获取各信号源状态

    检查各数据源是否可用
    """
    try:
        from selection.multi_dimension_selector import MultiDimensionSelector

        selector = MultiDimensionSelector()

        # 测试各信号源
        status = {
            "douyin": {"status": "unknown", "description": "抖音爆款信号"},
            "1688": {"status": "unknown", "description": "1688货源"},
            "vk": {"status": "unknown", "description": "VK社媒"},
            "xiaohongshu": {"status": "unknown", "description": "小红书"},
            "ozon_reviews": {"status": "unknown", "description": "Ozon评论"},
        }

        # 测试1688
        try:
            from scraper.ali_1688_scraper import ali_1688_scraper
            data = await ali_1688_scraper.search_products("测试", limit=1)
            status["1688"]["status"] = "ok" if data else "empty"
        except Exception as e:
            status["1688"]["status"] = "error"

        # 测试VK
        try:
            from data.connectors.vk_connector import VKConnector
            vk = VKConnector()
            result = vk.get_social_score("test")
            status["vk"]["status"] = "ok"
        except Exception as e:
            status["vk"]["status"] = "error"

        return {
            "success": True,
            "data": status,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 抖音开放平台 OAuth ─────────────────────────────────

@router.get("/douyin/auth/url")
async def get_douyin_auth_url():
    """
    获取抖音OAuth授权URL

    用于开始抖音开放平台授权流程
    """
    try:
        from data.connectors.douyin_open_platform import douyin_open_platform

        if not douyin_open_platform.app_id:
            return {
                "success": False,
                "message": "请先在app/config.py中配置douyin_app_id和douyin_app_secret",
            }

        auth_url = douyin_open_platform.get_authorization_url()
        return {
            "success": True,
            "auth_url": auth_url,
            "instructions": douyin_open_platform.get_auth_instructions(),
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/douyin/auth/callback")
async def douyin_auth_callback(code: str = None, state: str = None, error: str = None):
    """
    抖音OAuth授权回调

    用户授权后，抖音会重定向到此URL并携带code参数
    """
    if error:
        raise HTTPException(status_code=400, detail=f"授权失败: {error}")

    if not code:
        raise HTTPException(status_code=400, detail="缺少授权码")

    try:
        from data.connectors.douyin_open_platform import douyin_open_platform

        token_data = await douyin_open_platform.exchange_code_for_token(code)

        if token_data and token_data.get("access_token"):
            return {
                "success": True,
                "message": "授权成功",
                "open_id": token_data.get("open_id", "")[:20] + "...",
                "expires_in": token_data.get("expires_in", 0),
            }
        else:
            raise HTTPException(status_code=400, detail="Token交换失败")

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/douyin/status")
async def get_douyin_api_status():
    """
    检查抖音开放平台API状态

    返回授权状态和可用权限
    """
    try:
        from data.connectors.douyin_open_platform import douyin_open_platform

        return {
            "success": True,
            "data": {
                "app_id_configured": bool(douyin_open_platform.app_id),
                "token_valid": douyin_open_platform.is_token_valid(),
                "instructions": douyin_open_platform.get_auth_instructions() if not douyin_open_platform.is_token_valid() else None,
            },
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 定价验证 API (半自动选品系统核心) ─────────────────────────────────

class PricingValidateRequest(BaseModel):
    """定价验证请求"""
    purchase_price_cny: float = Field(..., ge=0.01, description="采购价 (元)")
    weight_g: float = Field(..., ge=1, description="重量 (克)")
    selling_price_rub: float = Field(..., ge=1, description="计划售价 (卢布)")
    category: str = Field("default", description="商品类目")
    fulfillment: str = Field("rfbs", description="履约方案 (rfbs/fbp)")
    length_cm: float = Field(0, description="长度 (厘米)")
    width_cm: float = Field(0, description="宽度 (厘米)")
    height_cm: float = Field(0, description="高度 (厘米)")


class SuggestPriceRequest(BaseModel):
    """建议售价请求"""
    purchase_price_cny: float = Field(..., ge=0.01, description="采购价 (元)")
    weight_g: float = Field(..., ge=1, description="重量 (克)")
    category: str = Field("default", description="商品类目")
    target_profit_rate: float = Field(0.25, ge=0.1, le=0.8, description="目标利润率")
    fulfillment: str = Field("rfbs", description="履约方案")
    length_cm: float = Field(0, description="长度 (厘米)")
    width_cm: float = Field(0, description="宽度 (厘米)")
    height_cm: float = Field(0, description="高度 (厘米)")


@router.post("/pricing/validate")
async def validate_pricing(req: PricingValidateRequest) -> dict:
    """
    验证定价是否合理 (上架前亏损防控)

    返回:
    - verdict: approved/warning/rejected
    - margin_rate: 利润率
    - min_profitable_price: 最低盈利售价
    - cost_breakdown: 成本分解
    - rejection_reasons: 拒绝原因列表
    """
    try:
        from app.services.pricing_calculator import PricingCalculator

        calc = PricingCalculator()
        result = calc.calculate(
            purchase_price_cny=req.purchase_price_cny,
            weight_g=req.weight_g,
            selling_price_rub=req.selling_price_rub,
            category=req.category,
            fulfillment=req.fulfillment,
            length_cm=req.length_cm,
            width_cm=req.width_cm,
            height_cm=req.height_cm,
        )

        return {
            "success": True,
            "verdict": result.verdict,
            "verdict_label": result.verdict_label,
            "margin_rate": round(result.margin_rate * 100, 1),
            "profit_rub": result.profit_rub,
            "profit_cny": result.profit_cny,
            "min_profitable_price_rub": result.min_profitable_price_rub,
            "cost_breakdown": {
                "purchase_cny": result.cost.purchase_cny,
                "purchase_rub": result.cost.purchase_rub,
                "domestic_shipping_cny": result.cost.domestic_shipping_cny,
                "logistics_cny": result.cost.logistics_cny,
                "logistics_rub": result.cost.logistics_rub,
                "logistics_channel": result.cost.logistics_channel,
                "logistics_delivery_days": result.cost.logistics_delivery_days,
                "packaging_cny": result.cost.packaging_cny,
                "return_loss_cny": result.cost.return_loss_cny,
                "return_loss_rate": f"{result.cost.return_loss_rate*100:.0f}%",
                "exchange_loss_rub": result.cost.exchange_loss_rub,
                "exchange_loss_rate": f"{result.cost.exchange_loss_rate*100:.0f}%",
                "commission_rate": f"{result.cost.commission_rate*100:.1f}%",
                "commission_rub": result.cost.commission_rub,
                "total_cost_cny": result.cost.total_cost_cny,
                "total_cost_rub": result.cost.total_cost_rub,
                "all_in_cost_rub": result.cost.all_in_cost_rub,
            },
            "rejection_reasons": result.rejection_reasons,
            "category_matched": result.category_matched,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/pricing/suggest")
async def suggest_price(req: SuggestPriceRequest) -> dict:
    """
    获取建议售价

    根据目标利润率计算建议售价和最低盈利价
    """
    try:
        from app.services.pricing_calculator import PricingCalculator

        calc = PricingCalculator()
        result = calc.calculate(
            purchase_price_cny=req.purchase_price_cny,
            weight_g=req.weight_g,
            selling_price_rub=0,  # 自动计算
            category=req.category,
            fulfillment=req.fulfillment,
            length_cm=req.length_cm,
            width_cm=req.width_cm,
            height_cm=req.height_cm,
        )

        return {
            "success": True,
            "suggested_price_rub": result.suggested_price_rub,
            "min_profitable_price_rub": result.min_profitable_price_rub,
            "target_profit_rate": f"{req.target_profit_rate*100:.0f}%",
            "margin_rate": f"{result.margin_rate*100:.1f}%",
            "cost_breakdown": {
                "total_cost_cny": result.cost.total_cost_cny,
                "total_cost_rub": result.cost.total_cost_rub,
                "logistics_cny": result.cost.logistics_cny,
                "logistics_channel": result.cost.logistics_channel,
                "commission_rate": f"{result.cost.commission_rate*100:.1f}%",
            },
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/pricing/commission-rates")
async def get_commission_rates() -> dict:
    """
    获取所有佣金率表

    返回完整的Ozon佣金率数据 (按类目和价格区间)
    """
    try:
        from app.services.ozon_commission import OZON_COMMISSION_RATES, CATEGORY_CN_TO_RU

        rates = []
        for ru_name, rate in OZON_COMMISSION_RATES.items():
            rates.append({
                "category_ru": ru_name,
                "category_cn": rate.category_cn,
                "block": rate.block,
                "rfbs_rates": {
                    "low": f"{rate.rfbs_low*100:.1f}%",  # ≤1500 RUB
                    "mid": f"{rate.rfbs_mid*100:.1f}%",  # 1501-5000 RUB
                    "high": f"{rate.rfbs_high*100:.1f}%",  # >5000 RUB
                },
                "fbp_rates": {
                    "low": f"{rate.fbp_low*100:.1f}%",
                    "mid": f"{rate.fbp_mid*100:.1f}%",
                    "high": f"{rate.fbp_high*100:.1f}%",
                },
            })

        return {
            "success": True,
            "rates": rates,
            "cn_to_ru_mapping": dict(list(CATEGORY_CN_TO_RU.items())[:30]),
            "price_tiers": {
                "low": "≤1500 RUB",
                "mid": "1501-5000 RUB",
                "high": ">5000 RUB",
            },
            "count": len(rates),
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── Ozon竞品采集 API (半自动选品系统 - 环节3) ──��──────────────────────────────

class CompetitorSearchRequest(BaseModel):
    """竞品搜索请求"""
    keyword_ru: str = Field(..., min_length=1, description="俄文���键词")
    keyword_cn: str = Field("", description="中文关键词")
    max_products: int = Field(10, ge=1, le=50, description="最大采集数量")


@router.post("/competitors/search")
async def search_competitors(req: CompetitorSearchRequest) -> dict:
    """
    搜索Ozon竞品

    根据关键词搜索Ozon，采集竞品价格数据
    返回市场均价、竞争度、竞品列表
    """
    try:
        keyword = req.keyword_ru
        max_prods = req.max_products

        # 尝试AI爬虫（连本地Chrome）
        try:
            from app.services.ozon_ai_scraper import search_ozon_competitors
            ai_result = await search_ozon_competitors(
                keyword_ru=keyword,
                max_products=max_prods,
                use_llm=True,
            )
            if ai_result.get("success") and ai_result.get("competitors"):
                return {
                    "success": True,
                    "keyword": keyword,
                    "keyword_cn": req.keyword_cn,
                    "competitor_count": ai_result["competitor_count"],
                    "competition_level": ai_result["competition_level"],
                    "data_source": ai_result["data_source"],
                    "price_analysis": {
                        "min_price_rub": ai_result["stats"]["min_price"],
                        "max_price_rub": ai_result["stats"]["max_price"],
                        "avg_price_rub": round(ai_result["stats"]["avg_price"], 0),
                        "median_price_rub": round(ai_result["stats"]["median_price"], 0),
                    },
                    "competitors": [
                        {
                            "product_id": str(i),
                            "title": c.get("title", "")[:50],
                            "price_rub": c.get("price_rub", 0),
                            "rating": c.get("rating", 0),
                            "reviews_count": c.get("reviews_count", 0),
                            "seller_name": c.get("seller_name", ""),
                            "image_url": c.get("image", ""),
                            "product_url": c.get("product_url", ""),
                        }
                        for i, c in enumerate(ai_result["competitors"][:max_prods])
                    ],
                    "analyzed_at": datetime.now().isoformat(),
                }
        except Exception as e:
            logger.warning(f"AI爬虫搜索失败，回退: {e}")

        # 回退到原始爬虫
        from app.services.ozon_competitor import OzonCompetitorService

        service = OzonCompetitorService()
        result = await service.search_competitors(
            keyword=keyword,
            keyword_cn=req.keyword_cn,
            max_products=max_prods,
        )
        service.close()

        return {
            "success": True,
            "keyword": result.keyword,
            "keyword_cn": result.keyword_cn,
            "competitor_count": result.competitor_count,
            "competition_level": result.competition_level,
            "price_analysis": {
                "min_price_rub": result.min_price_rub,
                "max_price_rub": result.max_price_rub,
                "avg_price_rub": round(result.avg_price_rub, 0),
                "median_price_rub": round(result.median_price_rub, 0),
            },
            "competitors": [
                {
                    "product_id": c.product_id,
                    "title": c.title[:50] + "..." if len(c.title) > 50 else c.title,
                    "price_rub": c.price_rub,
                    "image_url": c.image_url,
                    "product_url": c.product_url,
                }
                for c in result.competitors[:max_prods]
            ],
            "analyzed_at": result.analyzed_at,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/competitors/price-range/{keyword}")
async def get_market_price_range(keyword: str) -> dict:
    """
    获取市场价格区间

    快速获取某品类的市场价格范围和建议定价
    """
    try:
        from app.services.ozon_competitor import OzonCompetitorService

        service = OzonCompetitorService()
        result = await service.get_market_price_range(keyword)
        service.close()

        return {
            "success": True,
            "keyword": keyword,
            **result,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 1688采集 API (半自动选品系统 - 环节1) ────────────────────────────────

class Collect1688Request(BaseModel):
    """1688采集请求"""
    keyword_cn: str = Field(..., min_length=1, description="中文关键词")
    keyword_ru: str = Field("", description="俄文关键词(可选)")
    category: str = Field("", description="品类")
    image_url: str = Field("", description="商品图片URL(图搜用)")
    max_products: int = Field(10, ge=1, le=50, description="最大采集数量")


class CollectByImageRequest(BaseModel):
    """图片采集请求 - 通过图片搜索1688相似商品"""
    image_url: str = Field(..., description="商品图片URL(Ozon CDN可)")
    max_products: int = Field(10, ge=1, le=50)


@router.post("/1688/collect")
async def collect_1688(req: Collect1688Request) -> dict:
    """
    1688货源采集

    多策略获取1688采购价:
    1. 关键词API搜索
    2. Playwright爬虫
    3. 品类基准价格(降级)

    Returns:
    - products: 商品列表(标题/价格/供应商/销量)
    - price_range: 价格区间
    - source: 数据来源 (api/scraper/base)
    - confidence: 可信度
    """
    try:
        from data.connectors.ali_1688_connector import Ali1688Connector

        connector = Ali1688Connector()
        keyword = req.keyword_cn

        # 1. 尝试API搜索
        if connector.app_secret and connector.access_token:
            result = connector.search_by_api(keyword)
            if result and result.get("success") is not False:
                products = _parse_1688_products(result, req.max_products)
                if products:
                    return _build_1688_response(products, "api")

        # 2. 尝试Playwright爬虫
        result = connector.search_by_playwright(keyword, req.max_products)
        if result and result.get("total", 0) > 0:
            products = _parse_1688_playwright_result(result, req.max_products)
            if products:
                return _build_1688_response(products, "scraper")

        # 3. 降级: 品类基准价格
        products = _get_category_base_prices(req.keyword_cn, req.category, req.max_products)
        return _build_1688_response(products, "base")

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/1688/collect/image")
async def collect_by_image(req: CollectByImageRequest) -> dict:
    """
    图搜1688相似商品

    通过商品图片搜索1688相似商品和采购价
    支持Ozon CDN图片URL(会自动代理)
    """
    try:
        from data.connectors.ali_1688_connector import Ali1688Connector, ImageProxyService

        connector = Ali1688Connector()

        # 如果是Ozon图片，先代理
        image_url = req.image_url
        proxy = ImageProxyService()
        if proxy.is_ozon_url(image_url):
            # 下载并上传到可访问的OSS
            try:
                img_data = proxy.download_image(image_url)
                oss_url = proxy.upload_to_aliyun_oss(img_data, image_url)
                image_url = oss_url
            except Exception as e:
                logger.warning(f"[1688] 图片代理失败，使用原URL: {e}")

        # 调用图搜API
        result = connector.search_by_image_api(image_url)
        if result and result.get("success"):
            products = _parse_1688_image_result(result, req.max_products)
            return _build_1688_response(products, "image_api")
        else:
            return {
                "success": False,
                "message": "图搜未返回结果，可能需要配置1688 API凭据",
                "products": [],
                "source": "none",
                "confidence": "low",
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/1688/base-prices")
async def get_category_base_prices(category: str = "") -> dict:
    """
    获取品类基准采购价

    用于1688 API不可用时的降级方案
    """
    from data.connectors.ali_1688_connector import Ali1688Connector

    connector = Ali1688Connector()
    prices = connector.category_price_base

    if category:
        if category in prices:
            return {
                "success": True,
                "category": category,
                "prices": prices[category],
                "source": "base",
            }
        else:
            return {
                "success": False,
                "message": f"未找到品类'{category}'的基准价格",
                "available_categories": list(prices.keys()),
            }

    # 返回所有品类基准
    return {
        "success": True,
        "categories": [
            {"name": k, **v} for k, v in prices.items()
        ],
        "source": "base",
    }


def _parse_1688_products(result: dict, max_count: int) -> list:
    """解析1688 API结果"""
    offers = result.get("offers", []) or result.get("result", {}).get("offers", [])
    products = []
    for item in offers[:max_count]:
        price = item.get("price", item.get("salePrice", 0))
        if price and str(price).replace(".", "").isdigit():
            products.append({
                "name": item.get("subject", item.get("title", "")),
                "price_cny": float(price),
                "min_order": item.get("最小拿货量", item.get("saleInfo", {}).get("minAmount", 1)),
                "supplier": item.get("companyName", "1688供应商"),
                "sales": item.get("销量", 0),
                "url": item.get("url", ""),
            })
    return products


def _parse_1688_playwright_result(result: dict, max_count: int) -> list:
    """解析Playwright爬虫结果"""
    products = []
    items = result.get("products", result.get("items", []))
    for item in items[:max_count]:
        price = item.get("price", item.get("salePrice", 0))
        products.append({
            "name": item.get("title", item.get("subject", "")),
            "price_cny": float(price) if price else 0,
            "min_order": item.get("minOrder", 1),
            "supplier": item.get("supplier", item.get("companyName", "1688供应商")),
            "sales": item.get("sales", item.get("saleCount", 0)),
            "url": item.get("url", item.get("href", "")),
        })
    return [p for p in products if p["name"]]


def _parse_1688_image_result(result: dict, max_count: int) -> list:
    """解析图搜API结果"""
    offers = result.get("offers", [])
    products = []
    for item in offers[:max_count]:
        price = item.get("price", item.get("salePrice", 0))
        products.append({
            "name": item.get("subject", item.get("title", "")),
            "price_cny": float(price) if price else 0,
            "min_order": 1,
            "supplier": item.get("companyName", "1688供应商"),
            "sales": item.get("saleCount", 0),
            "url": item.get("offerUrl", item.get("detailUrl", "")),
        })
    return products


def _get_category_base_prices(keyword: str, category: str, max_count: int) -> list:
    """获取品类基准价格(降级方案)"""
    from data.connectors.ali_1688_connector import Ali1688Connector

    connector = Ali1688Connector()

    # 精确匹配品类
    base_key = category if category and category in connector.category_price_base else keyword

    if base_key in connector.category_price_base:
        base = connector.category_price_base[base_key]
        return [
            {
                "name": f"{base_key}-低价款",
                "price_cny": base["min"],
                "min_order": 1,
                "supplier": "1688基准价",
                "sales": 0,
                "url": "",
            },
            {
                "name": f"{base_key}-中价款",
                "price_cny": base["avg"],
                "min_order": 1,
                "supplier": "1688基准价",
                "sales": 0,
                "url": "",
            },
            {
                "name": f"{base_key}-高品质款",
                "price_cny": base["max"],
                "min_order": 1,
                "supplier": "1688基准价",
                "sales": 0,
                "url": "",
            },
        ]

    # 返回通用估算
    return [
        {
            "name": f"{keyword}-低价款",
            "price_cny": 10.0,
            "min_order": 1,
            "supplier": "1688估算价",
            "sales": 0,
            "url": "",
        },
        {
            "name": f"{keyword}-中价款",
            "price_cny": 25.0,
            "min_order": 1,
            "supplier": "1688估算价",
            "sales": 0,
            "url": "",
        },
    ]


def _build_1688_response(products: list, source: str) -> dict:
    """构建1688采集响应"""
    prices = [p["price_cny"] for p in products if p["price_cny"] > 0]
    confidence_map = {"api": "high", "scraper": "medium", "image_api": "high", "base": "low"}

    return {
        "success": True,
        "source": source,
        "confidence": confidence_map.get(source, "medium"),
        "total": len(products),
        "price_range": {
            "min": min(prices) if prices else 0,
            "max": max(prices) if prices else 0,
            "avg": sum(prices) / len(prices) if prices else 0,
        },
        "products": products[:10],
    }


# ─── 1688手动采集 API (半自动选品系统 - 环节1) ─────────────────────────────

class ManualCollectRequest(BaseModel):
    """手动采集商品数据"""
    id: int = Field(0, description="商品ID (用于关联手动录入数据)")
    name: str = Field(..., min_length=1, description="商品名称 (中文)")
    category: str = Field("", description="商品类目")
    keyword_ru: str = Field("", description="Ozon俄文关键词")
    price_cny: float = Field(..., gt=0, description="1688采购价 (元)")
    price_range: dict = Field(default_factory=dict, description="价格区间 {min, max}")
    weight_g: float = Field(500, ge=1, description="商品重量 (克)")
    weight_text: str = Field("", description="重量文本")
    length_cm: float = Field(0, description="长度 (cm)")
    width_cm: float = Field(0, description="宽度 (cm)")
    height_cm: float = Field(0, description="高度 (cm)")
    sell_price_rub: float = Field(0, ge=0, description="计划售价 (₽)")
    supplier: str = Field("", description="供应商名称")
    url_1688: str = Field("", description="1688商品链接")
    logistics_type: str = Field("express_small", description="物流渠道")
    fulfillment: str = Field("rfbs", description="履约方案")
    # 运费信息（从1688采集）
    shipping_fee: float = Field(-1, description="运费 (元), -1表示到付, 0表示包邮或未知")
    shipping_text: str = Field("", description="运费文本")
    is_free_shipping: bool = Field(False, description="是否包邮")
    # 商品详情
    main_image: str = Field("", description="主图URL")
    images: List[str] = Field(default_factory=list, description="图片列表")
    min_order: int = Field(1, description="最小起订量")
    sku_options: List[str] = Field(default_factory=list, description="SKU选项")
    sku_prices: List[float] = Field(default_factory=list, description="SKU价格列表")
    sku_selected_index: Optional[int] = Field(None, description="用户选中的SKU索引")
    sku_yinliu_flags: List[bool] = Field(default_factory=list, description="引流SKU标记")
    description: str = Field("", description="商品描述")
    sales_count: int = Field(0, description="销量")
    review_count: int = Field(0, description="评价数")


class BatchCollectRequest(BaseModel):
    """批量手动采集"""
    products: List[ManualCollectRequest] = Field(..., min_length=1, max_length=100)


class RunPipelineRequest(BaseModel):
    """运行选品流水线请求"""
    product: ManualCollectRequest
    run_competitor_analysis: bool = Field(True, description="是否运行竞品分析")
    run_scoring: bool = Field(True, description="是否运行评分")
    run_content: bool = Field(True, description="是否生成内容")


class RunPipelineV2Request(BaseModel):
    """运行选品流水线V2请求（新流水线）"""
    product: ManualCollectRequest


def _pipeline_v2_persistence_state(result: dict) -> dict:
    """Map a pipeline-v2 result to persisted product status fields."""
    for step in result.get("steps", []):
        data = step.get("data") or {}
        if data.get("decision") == "needs_market_data":
            return {
                "pipeline_status": "needs_data",
                "verdict": "needs_market_data",
            }

    fail_reason = result.get("fail_reason") or ""
    if "市场验证不足" in fail_reason:
        return {
            "pipeline_status": "needs_data",
            "verdict": "needs_market_data",
        }

    if result.get("passed"):
        final_data = result.get("final_recommendation") or {}
        final_score = final_data.get("final_score", 0)
        if final_score >= 80:
            verdict = "strong_recommend"
        elif final_score >= 65:
            verdict = "recommend"
        elif final_score >= 50:
            verdict = "test"
        else:
            verdict = "not_recommended"
        return {
            "pipeline_status": "completed",
            "verdict": verdict,
        }

    return {
        "pipeline_status": "failed",
        "verdict": "rejected",
    }


async def _persist_pipeline_v2_result(product: ManualCollectRequest, result: dict) -> None:
    """Persist pipeline-v2 result for collected products."""
    if not product.id or product.id <= 0:
        return

    try:
        from app.database import async_session
        from app.models.collected_product import CollectedProduct
        from sqlalchemy import update
        import json as json_module

        state = _pipeline_v2_persistence_state(result)
        final_data = result.get("final_recommendation") or {}
        suggested_price = (
            final_data.get("summary", {}).get("sell_price")
            or final_data.get("sell_price")
            or product.sell_price_rub
        )

        async with async_session() as db:
            await db.execute(
                update(CollectedProduct)
                .where(CollectedProduct.id == product.id)
                .values(
                    pipeline_status=state["pipeline_status"],
                    pipeline_result=json_module.dumps(result, ensure_ascii=False),
                    verdict=state["verdict"],
                    sell_price_rub=suggested_price or product.sell_price_rub,
                )
            )
            await db.commit()
    except Exception as e:
        logger.warning(f"Pipeline V2 result persistence failed: {e}")


@router.post("/manual/pipeline-v2")
async def run_manual_pipeline_v2(req: RunPipelineV2Request) -> dict:
    """
    运行选品流水线 V4（市场优先方案）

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
    3. 只用真实数据 - 任何环节获取真实数据失败，直接报错停止
    4. 利润优先 - 利润率 < 20% 直接拒绝
    5. 跨境合规 - 禁售品、运费过高、超重超体积直接拒绝
    """
    try:
        import json
        from app.services.pipeline_validator import (
            step1_keyword_opportunity,
            step2_cross_border_compliance,
            step3_competitor_analysis,
            step4_pricing_validation,
            step5_supply_validation,
            step6_final_scoring,
        )
        from app.services.exchange_rate_service import exchange_rate_service

        product = req.product
        result = {
            "product_name": product.name,
            "steps": [],
            "current_step": 0,
            "passed": False,
            "fail_reason": None,
            "final_recommendation": None,
        }

        async def finish() -> dict:
            await _persist_pipeline_v2_result(product, result)
            return result

        # 获取实时汇率
        try:
            rate_result = exchange_rate_service.get_rate()
            exchange_rate = rate_result["rate"] if isinstance(rate_result, dict) else rate_result
        except Exception:
            exchange_rate = 12.5

        # ── Step 1: 关键词机会筛选（市场验证 - 第一优先级）──
        # 从商品 ozon_attributes 提取 type_name 用于关键词验证
        type_name = None
        try:
            ozon_attrs_raw = getattr(product, "ozon_attributes", "") or "{}"
            ozon_attrs = json.loads(ozon_attrs_raw) if isinstance(ozon_attrs_raw, str) else ozon_attrs_raw
            category_match = ozon_attrs.get("_category_match", {})
            type_name = category_match.get("type_name")
            if not type_name:
                type_name = ozon_attrs.get("_type_name")
        except Exception:
            pass

        step1 = await step1_keyword_opportunity(
            product_keyword=product.keyword_ru or product.name,
            type_name=type_name,
        )
        result["steps"].append({"step": 1, "name": "关键词机会筛选", **step1})
        if not step1["pass"]:
            result["current_step"] = 1
            result["fail_reason"] = step1["reason"]
            result["needs_chrome"] = step1.get("needs_chrome", False)
            result["ozon_url"] = step1.get("ozon_url", "")
            return await finish()

        # 从 Step 1 获取市场均价
        market_avg_price_from_kw = step1["data"].get("avg_price_rub", 0)

        # ── Step 2: 跨境合规预检 ──
        step2 = step2_cross_border_compliance(
            product_name=product.name,
            purchase_price_cny=product.price_cny,
            weight_g=product.weight_g,
            length_cm=product.length_cm,
            width_cm=product.width_cm,
            height_cm=product.height_cm,
            market_avg_price_rub=market_avg_price_from_kw,
        )
        result["steps"].append({"step": 2, "name": "跨境合规预检", **step2})
        if not step2["pass"]:
            result["current_step"] = 2
            result["fail_reason"] = step2["reason"]
            return await finish()

        # 估算成本（采购价+物流）用于成本倒挂检查
        logistics_rub = step2["data"].get("logistics_rub", 0)
        purchase_rub = product.price_cny * exchange_rate
        estimated_cost_rub = purchase_rub + logistics_rub

        # ── Step 3: 竞品分析 ──
        keyword_ru = step1["data"].get("keyword", product.keyword_ru or product.name)
        logger.info(f"[DEBUG] Calling step3_competitor_analysis with step1_data: {step1['data']}")
        step3 = await step3_competitor_analysis(
            keyword=keyword_ru,
            your_cost_rub=estimated_cost_rub,
            step1_data=step1["data"],  # 传递 Step 1 数据作为备用
        )
        result["steps"].append({"step": 3, "name": "竞品分析", **step3})
        if not step3["pass"]:
            result["current_step"] = 3
            result["fail_reason"] = step3["reason"]
            result["needs_ozon_login"] = step3.get("needs_ozon_login", False)
            return await finish()

        # ── Step 4: 定价验证 ──
        market_avg_price = step3["data"].get("market_avg_price", market_avg_price_from_kw)
        logistics_cny_from_step2 = step2["data"].get("logistics_cny", 0) if step2.get("data") else 0

        step4 = step4_pricing_validation(
            purchase_price_cny=product.price_cny,
            weight_g=product.weight_g,
            market_avg_price=market_avg_price,
            sell_price_rub=product.sell_price_rub,
            category=product.category or "default",
            fulfillment=product.fulfillment or "rfbs",
            length_cm=product.length_cm,
            width_cm=product.width_cm,
            height_cm=product.height_cm,
            logistics_cny=logistics_cny_from_step2 if logistics_cny_from_step2 > 0 else None,
        )
        result["steps"].append({"step": 4, "name": "定价验证", **step4})
        if not step4["pass"]:
            result["current_step"] = 4
            result["fail_reason"] = step4["reason"]
            return await finish()

        # ── Step 5: 货源匹配验证 ──
        step5 = await step5_supply_validation(
            product_id=product.id if hasattr(product, 'id') else 0,
            original_price_cny=product.price_cny,
            sku_options=product.sku_options if hasattr(product, 'sku_options') else None,
        )
        result["steps"].append({"step": 5, "name": "货源匹配验证", **step5})
        if not step5["pass"]:
            result["current_step"] = 5
            result["fail_reason"] = step5["reason"]
            return await finish()

        # ── Step 6: 评分与推荐 ──
        step6 = step6_final_scoring(
            step1["data"],
            step3["data"],
            step4["data"],
            step5["data"],
        )
        result["steps"].append({"step": 6, "name": "评分与推荐", **step6})

        result["current_step"] = 6
        result["passed"] = step6["pass"]
        result["final_recommendation"] = step6["data"]
        if not step6["pass"]:
            result["fail_reason"] = step6["reason"]

        return await finish()

    except Exception as e:
        import traceback
        logger.error(f"Pipeline V2 error: {e}")
        logger.error(traceback.format_exc())
        return {
            "product_name": req.product.name if hasattr(req, 'product') else "unknown",
            "steps": [],
            "current_step": 0,
            "passed": False,
            "fail_reason": f"Pipeline error: {str(e)}",
            "final_recommendation": None,
        }



@router.post("/manual/collect")
async def manual_collect(req: ManualCollectRequest) -> dict:
    """
    手动采集商品数据 (从1688复制粘贴)
    用户在1688平台采集数据后，将数据POST到此处

    返回采集确认和自动定价建议
    """
    try:
        return {
            "success": True,
            "message": "商品采集成功",
            "collected": {
                "name": req.name,
                "category": req.category,
                "keyword_ru": req.keyword_ru,
                "price_cny": req.price_cny,
                "weight_g": req.weight_g,
                "dimensions": f"{req.length_cm}x{req.width_cm}x{req.height_cm}cm",
                "sell_price_rub": req.sell_price_rub,
                "supplier": req.supplier,
                "url_1688": req.url_1688,
                "logistics_type": req.logistics_type,
                "fulfillment": req.fulfillment,
            },
            "next_action": "调用 /manual/pipeline 启动全自动链路",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/manual/pipeline")
async def run_manual_pipeline(req: RunPipelineRequest) -> dict:
    """
    运行选品流水线 (手动采集商品后触发)

    完整链路:
    1. 定价验证 (亏损防控)
    2. 竞品采集 (Ozon市场分析) [可选]
    3. 商品评分 (5维度评估) [可选]
    4. 内容生成 (俄文标题+描述) [可选]
    5. 上架推荐 (价格建议)
    """
    product = req.product
    result = {
        "product_name": product.name,
        "steps_completed": [],
        "pricing": None,
        "competitors": None,
        "score": None,
        "content": None,
        "recommendation": None,
        "verdict": "unknown",
    }

    # ── Step 2: 定价验证 ──
    try:
        from app.services.pricing_calculator import PricingCalculator
        calc = PricingCalculator()

        # ─── 运费处理（优先使用采集到的运费）───
        domestic_shipping = None  # 默认None，让计算器按重量计算

        if product.shipping_fee > 0:
            # 有具体运费，使用采集到的值
            domestic_shipping = product.shipping_fee
            shipping_source = "collected"
            shipping_confidence = "high"
        elif product.is_free_shipping:
            # 包邮，运费为0
            domestic_shipping = 0
            shipping_source = "collected_free"
            shipping_confidence = "high"
        elif product.shipping_fee == -1:
            # 到付，运费未知，使用按重量计算
            domestic_shipping = None  # 让计算器估算
            shipping_source = "weight_based"
            shipping_confidence = "low"
        else:
            # 未采集到运费，使用按重量计算
            domestic_shipping = None
            shipping_source = "weight_based"
            shipping_confidence = "medium"

        pricing = calc.calculate(
            purchase_price_cny=product.price_cny,
            weight_g=product.weight_g,
            selling_price_rub=product.sell_price_rub,
            category=product.category or "default",
            fulfillment=product.fulfillment,
            length_cm=product.length_cm,
            width_cm=product.width_cm,
            height_cm=product.height_cm,
            domestic_shipping_cny=domestic_shipping,  # 传入采集的运费
        )

        result["pricing"] = {
            "verdict": pricing.verdict,
            "verdict_label": pricing.verdict_label,
            "margin_rate": round(pricing.margin_rate * 100, 1),
            "profit_rub": round(pricing.profit_rub, 0),
            "profit_cny": round(pricing.profit_cny, 1),
            "min_profitable_price": round(pricing.min_profitable_price_rub, 0),
            "suggested_price": round(pricing.suggested_price_rub, 0),
            "all_in_cost_rub": round(pricing.cost.all_in_cost_rub, 0),
            "exchange_rate": pricing.exchange_rate,
            "exchange_rate_source": pricing.exchange_rate_source,
            "exchange_rate_confidence": pricing.exchange_rate_confidence,
            "shipping_source": shipping_source,
            "shipping_confidence": shipping_confidence,
            "shipping_fee_collected": product.shipping_fee,
            "cost_breakdown": {
                "purchase_cny": round(pricing.cost.purchase_cny, 1),
                "domestic_shipping": round(pricing.cost.domestic_shipping_cny, 1),
                "logistics_cny": round(pricing.cost.logistics_cny, 1),
                "logistics_channel": pricing.cost.logistics_channel,
                "packaging": round(pricing.cost.packaging_cny, 1),
                "return_loss": round(pricing.cost.return_loss_cny, 1),
                "return_loss_rate": f"{pricing.cost.return_loss_rate*100:.0f}%",
                "exchange_loss_rub": round(pricing.cost.exchange_loss_rub, 0),
                "commission_rub": round(pricing.cost.commission_rub, 0),
                "total_cost_cny": round(pricing.cost.total_cost_cny, 1),
            },
            "rejection_reasons": pricing.rejection_reasons,
        }
        result["verdict"] = pricing.verdict
        result["steps_completed"].append("pricing")

    except Exception as e:
        result["pricing_error"] = str(e)
        result["verdict"] = "error"

    # 定价被拒绝则停止
    if result["verdict"] == "rejected":
        result["recommendation"] = {
            "action": "stop",
            "reason": "定价验证未通过",
            "rejection_reasons": result["pricing"]["rejection_reasons"] if result["pricing"] else [],
        }
        return result

    # 提前启动关键词研究（与竞品采集并行）
    kw_task = None
    try:
        from app.services.keyword_researcher import KeywordResearcher
        _kw_researcher = KeywordResearcher()
        kw_task = asyncio.create_task(
            _kw_researcher.research(product.keyword_ru or product.name, category=product.category or '')
        )
    except Exception:
        pass

    # ── Step 3: 竞品采集 (可选) ──
    if req.run_competitor_analysis:
        try:
            # 先用 Topvisor 找最佳搜索词（减少竞品噪音）
            search_kw = product.keyword_ru or product.name
            search_volume = 0
            try:
                from app.services.keyword_researcher import KeywordResearcher
                researcher = KeywordResearcher()
                kw_data = await researcher.research(search_kw, category=product.category)
                if kw_data and kw_data.keywords:
                    # 取搜索量最高的关键词作为搜索词
                    sorted_kws = sorted(kw_data.keywords, key=lambda x: x.search_volume or 0, reverse=True)
                    best_kw = sorted_kws[0]
                    if best_kw.search_volume and best_kw.search_volume > 10:
                        logger.info(f"优化搜索词: {search_kw} -> {best_kw.keyword} (搜索量: {best_kw.search_volume})")
                        search_kw = best_kw.keyword
                        search_volume = best_kw.search_volume
            except Exception as e:
                logger.warning(f"关键词研究失败: {e}")

            # 使用新的统一竞品采集服务
            try:
                from app.services.competitor_service import CompetitorService
                from app.services.competitor_analytics import get_price_recommendation

                service = CompetitorService(use_cache=True)
                comp_data = await service.search(
                    keyword=search_kw,
                    keyword_cn=product.category,
                    max_products=15,
                    category=product.category or "default",
                )

                logger.info(f"竞品采集完成: {comp_data.competitor_count}个竞品, 来源={comp_data.data_source}")

            except Exception as e:
                logger.warning(f"竞品采集失败: {e}")
                # 创建空数据
                from app.models.competitor import CompetitorAnalysis, DataSource
                comp_data = CompetitorAnalysis(
                    keyword=search_kw,
                    keyword_cn=product.category,
                    data_source=DataSource.UNAVAILABLE,
                    data_quality_warnings=[f"竞品采集失败: {e}"],
                )

            # 如果采集不可用，检查手动录入数据
            if not comp_data.is_data_available:
                try:
                    import sqlite3, json
                    from pathlib import Path
                    from app.models.competitor import CompetitorProduct, DataSource

                    db_path = Path(__file__).parent.parent.parent / "data" / "ozon.db"
                    conn = sqlite3.connect(str(db_path))
                    cur = conn.cursor()
                    prod_id = int(product.id) if hasattr(product, 'id') else 0
                    cur.execute("SELECT manual_competitors FROM collected_products WHERE id=?", (prod_id,))
                    row = cur.fetchone()
                    conn.close()

                    if row and row[0]:
                        manual = json.loads(row[0])
                        if manual:
                            competitors = [
                                CompetitorProduct(
                                    product_id=str(i),
                                    title=c.get("title", ""),
                                    price_rub=c.get("price_rub", 0),
                                )
                                for i, c in enumerate(manual)
                            ]
                            # 重新分析
                            from app.services.competitor_analytics import analyze_competitors
                            comp_data = analyze_competitors(
                                competitors=competitors,
                                keyword=search_kw,
                                keyword_cn=product.category,
                                data_source=DataSource.MANUAL_ENTRY,
                            )
                            logger.info(f"使用手动录入竞品数据: {len(competitors)}个")
                except Exception as e:
                    logger.warning(f"读取手动竞品数据失败: {e}")

            # 构建返回结果
            result["competitors"] = {
                "keyword": comp_data.keyword,
                "keyword_cn": comp_data.keyword_cn or product.category,
                "competitor_count": comp_data.competitor_count,
                "competition_level": comp_data.competition_level.value if hasattr(comp_data.competition_level, 'value') else str(comp_data.competition_level),
                "data_source": comp_data.data_source.value if hasattr(comp_data.data_source, 'value') else str(comp_data.data_source),
                "data_unavailable": not comp_data.is_data_available,
                "min_price": round(comp_data.min_price_rub, 0),
                "avg_price": round(comp_data.avg_price_rub, 0),
                "median_price": round(comp_data.median_price_rub, 0),
                "max_price": round(comp_data.max_price_rub, 0),
                "price_std": round(comp_data.price_std, 0),
                "search_volume": search_volume,  # 关键词搜索量
                "avg_rating": comp_data.avg_rating,
                "avg_reviews": comp_data.avg_reviews,
                "avg_monthly_sales": comp_data.avg_monthly_sales,
                "top3_sales_share": comp_data.top3_sales_share,
                "fbp_share": comp_data.fbp_share,
                "blue_ocean_score": comp_data.blue_ocean_score,
                "competitors": [
                    {"title": c.title[:50], "price_rub": c.price_rub, "rating": c.rating}
                    for c in comp_data.competitors[:10]
                ],
                "top_sellers": comp_data.top_sellers,
                "data_quality_warnings": comp_data.data_quality_warnings,
                "recommendation": comp_data.recommendation,
            }
            # 如果有数据质量警告，打印到日志
            if comp_data.data_quality_warnings:
                for w in comp_data.data_quality_warnings:
                    logger.warning(f"[Pipeline数据质量] {w}")
            result["steps_completed"].append("competitors")
        except Exception as e:
            result["competitors_error"] = str(e)

    # ── Step 4: 商品评分 + 退货率预测 + 风控检查 (可选) ──
    if req.run_scoring:
        try:
            comp_data = result.get("competitors")
            # 竞品采集不可用时，标记评分数据不完整
            data_unavailable = comp_data.get("data_unavailable", False) if comp_data else True
            comp_count = comp_data.get("competitor_count", 0) if comp_data else 0
            market_avg_price = comp_data.get("avg_price", 0) if comp_data else 0
            avg_rating = comp_data.get("avg_rating", 0) if comp_data else 0
            avg_reviews = comp_data.get("avg_reviews", 0) if comp_data else 0

            # 安全获取 pricing 数据
            pricing_data = result.get("pricing") or {}
            margin_rate = (pricing_data.get("margin_rate", 0) / 100) if pricing_data.get("margin_rate") else 0
            your_cost = pricing_data.get("all_in_cost_rub", 0)
            your_price = product.sell_price_rub or 0

            # ─── A. 退货率预测 ───
            try:
                from app.services.return_rate_predictor import predict_return_rate
                return_prediction = predict_return_rate({
                    "name": product.name,
                    "category": product.category or "",
                    "sell_price_rub": your_price,
                    "price_cny": product.price_cny,
                    "weight_g": product.weight_g,
                })
                result["return_prediction"] = {
                    "estimated_rate": return_prediction.estimated_return_rate,
                    "risk_level": return_prediction.risk_level,
                    "risk_factors": return_prediction.risk_factors,
                    "recommendations": return_prediction.recommendations,
                }
                # 退货损失估算（月销100单）
                monthly_loss = return_prediction.estimated_return_rate / 100 * your_price * 100
                result["return_prediction"]["monthly_loss_estimate"] = round(monthly_loss, 0)
            except Exception as e:
                logger.warning(f"退货率预测失败: {e}")

            # ─── B. 风控检查清单 ───
            risk_checks = []

            # 1. 成本检查 (区分真正亏损 vs 高于均价)
            if your_price > 0 and your_cost > 0:
                if your_cost >= your_price:
                    # 真正的成本倒挂：卖一单亏一单
                    risk_checks.append({
                        "level": "CRITICAL",
                        "check": "成本倒挂",
                        "message": f"你的成本({your_cost:.0f}₽) ≥ 售价({your_price:.0f}₽)，卖一单亏一单",
                        "action": "必须提高售价或降低采购成本"
                    })
                elif market_avg_price > 0 and your_cost > market_avg_price:
                    # 成本高于市场均价，但仍有利润（需差异化支撑）
                    risk_checks.append({
                        "level": "HIGH",
                        "check": "成本高于均价",
                        "message": f"你的成本({your_cost:.0f}₽) > 市场均价({market_avg_price:.0f}₽)，需差异化支撑高价",
                        "action": "确保产品有可感知的差异化，否则销量会受影响"
                    })

            # 2. 竞争饱和度检查
            if comp_count > 100:
                risk_checks.append({
                    "level": "HIGH",
                    "check": "市场饱和",
                    "message": f"竞品数量({comp_count})过多，竞争激烈",
                    "action": "需要强差异化策略，否则难以突围"
                })
            elif comp_count > 50:
                risk_checks.append({
                    "level": "MEDIUM",
                    "check": "竞争激烈",
                    "message": f"竞品数量({comp_count})较多",
                    "action": "关注评分和评论积累速度"
                })

            # 3. 评分门槛检查
            if avg_rating > 0 and avg_rating < 4.0:
                risk_checks.append({
                    "level": "HIGH",
                    "check": "评分门槛",
                    "message": f"竞品平均评分({avg_rating})较低，新品评分达标压力大",
                    "action": "准备前3个月低评分期的推广预算"
                })
            elif avg_rating > 4.5:
                risk_checks.append({
                    "level": "INFO",
                    "check": "评分标准",
                    "message": f"头部竞品评分({avg_rating})，需达到4.5+才有竞争力",
                    "action": "确保品质+物流+服务"
                })

            # 4. 评论数壁垒检查
            if avg_reviews > 1000:
                risk_checks.append({
                    "level": "HIGH",
                    "check": "评论壁垒",
                    "message": f"竞品平均评论数({avg_reviews})，新品评论积累周期长",
                    "action": "前3个月需要主动催评策略"
                })

            # 5. 价格区间检查
            if comp_data:
                min_comp_price = comp_data.get("min_price", 0)
                max_comp_price = comp_data.get("max_price", 0)
                if your_price < min_comp_price * 0.8:
                    risk_checks.append({
                        "level": "MEDIUM",
                        "check": "价格过低",
                        "message": f"你的价格({your_price}₽)低于竞品最低价({min_comp_price}₽)，可能引发价格战",
                        "action": "除非有成本优势，否则不建议"
                    })
                if your_price > max_comp_price * 1.5:
                    risk_checks.append({
                        "level": "HIGH",
                        "check": "价格过高",
                        "message": f"你的价格({your_price}₽)远高于竞品最高价({max_comp_price}₽)",
                        "action": "必须有明显差异化才能支撑高价"
                    })

            # 6. 退货率风险检查
            if result.get("return_prediction"):
                if result["return_prediction"]["risk_level"] in ["high", "critical"]:
                    risk_checks.append({
                        "level": "MEDIUM",
                        "check": "退货风险",
                        "message": f"预估退货率({result['return_prediction']['estimated_rate']}%)较高",
                        "action": "加强品控，优化包装"
                    })

            result["risk_checks"] = risk_checks

            # 获取搜索量数据
            search_volume = comp_data.get("search_volume", 0) if comp_data else 0

            # ─── C. 6维度评分 ───
            # 1. 利润率评分 (25分)
            margin_score = 25 if margin_rate >= 0.25 else 20 if margin_rate >= 0.15 else 10 if margin_rate >= 0.10 else 5

            # 2. 竞争度评分 (15分) - 基于真实竞品数量
            comp_score = 15 if comp_count <= 30 else 12 if comp_count <= 60 else 8 if comp_count <= 120 else 5

            # 3. 关键词搜索量评分 (15分) - 新增维度
            # 搜索量越高，市场需求越大，机会越多
            search_volume_score = 15 if search_volume >= 5000 else 12 if search_volume >= 2000 else 8 if search_volume >= 500 else 5 if search_volume >= 100 else 3

            # 4. 市场定价竞争力评分 (15分)
            market_price_score = 0
            if market_avg_price > 0 and your_cost > 0:
                if your_price >= market_avg_price * 0.9 and your_price <= market_avg_price * 2.0:
                    market_price_score = 15
                elif your_price < market_avg_price * 0.9:
                    market_price_score = 12
                elif your_price > market_avg_price * 2.0:
                    market_price_score = 8
                else:
                    market_price_score = 5

                if your_cost > market_avg_price:
                    market_price_score = max(0, market_price_score - 8)

            # 5. 评分/评论竞争力 (15分)
            rating_score = 0
            if avg_rating > 0:
                if avg_rating >= 4.5:
                    rating_score = 8 if avg_reviews > 500 else 5
                elif avg_rating >= 4.0:
                    rating_score = 6 if avg_reviews > 200 else 4
                else:
                    rating_score = 3

            # 6. 退货率评分 (15分)
            return_score = 15
            if result.get("return_prediction"):
                rate = result["return_prediction"]["estimated_rate"]
                if rate > 10:
                    return_score = 5
                elif rate > 6:
                    return_score = 8
                elif rate > 3:
                    return_score = 12

            total_score = margin_score + comp_score + search_volume_score + market_price_score + rating_score + return_score

            if total_score >= 80:
                score_label = "🏆 优秀"
            elif total_score >= 70:
                score_label = "✅ 良好"
            elif total_score >= 60:
                score_label = "⚠️ 合格"
            else:
                score_label = "❌ 不合格"

            # 如果有CRITICAL级别风险（真正的成本倒挂），直接降级
            has_cost_inversion = any(
                r.get("level") == "CRITICAL" and r.get("check") == "成本倒挂"
                for r in risk_checks
            )
            if has_cost_inversion:
                score_label = "❌ 成本倒挂"

            result["score"] = {
                "total_score": total_score,
                "verdict": score_label,
                "data_unavailable": data_unavailable,
                "data_warning": "竞品数据不可用，评分仅供参考" if data_unavailable else "",
                "dimensions": {
                    "profit_score": margin_score,
                    "competition_score": comp_score,
                    "search_volume_score": search_volume_score,
                    "market_price_score": market_price_score,
                    "rating_score": rating_score,
                    "return_score": return_score,
                },
                "margin_rate": result["pricing"]["margin_rate"] if result.get("pricing") else 0,
                "competitor_count": comp_count,
                "search_volume": search_volume,
                "market_avg_price": market_avg_price,
                "avg_rating": avg_rating,
                "avg_reviews": avg_reviews,
            }
            result["steps_completed"].append("scoring")

            # ── D. FBS vs FBP 对比分析 ──
            try:
                from app.services.pricing_calculator import PricingCalculator
                calc = PricingCalculator()

                # FBS vs FBP对比
                fbs_fbp = calc.calculate_fbs_vs_fbp(
                    purchase_price_cny=product.price_cny,
                    weight_g=product.weight_g,
                    selling_price_rub=your_price if your_price > 0 else market_avg_price,
                    category=product.category or "default",
                )
                result["fbs_vs_fbp"] = fbs_fbp

                # 回本周期估算
                # 使用竞品数据估算月销量
                comp_avg_sales = comp_data.get("avg_sales", 0) if comp_data else 0
                comp_count = comp_data.get("competitor_count", 0) if comp_data else 0

                payback = calc.estimate_payback_period(
                    purchase_price_cny=product.price_cny,
                    weight_g=product.weight_g,
                    selling_price_rub=your_price if your_price > 0 else market_avg_price,
                    category=product.category or "default",
                    initial_investment=50000,
                    competitor_count=comp_count,
                    avg_competitor_sales=comp_avg_sales,
                )
                result["payback_analysis"] = payback
            except Exception as e:
                logger.warning(f"FBS vs FBP对比计算失败: {e}")

        except Exception as e:
            result["score_error"] = str(e)

        # ── Step 5: 内容生成 + 关键词研究 (可选) ──
    if req.run_content:
        try:
            from app.services.content_orchestrator import ContentOrchestrator
            from app.services.content_generator import gen_ru_title as _gen_ru_title
            from app.services.content_generator import generate_description as _gen_desc
            # 词典优先内容生成（标题+描述）
            dict_title = _gen_ru_title(product.name, product.category, [])
            dict_desc = _gen_desc(product.category, product.name, [], dict_title) if len(dict_title) > 3 else ""
            orch = ContentOrchestrator()

            comp_titles = [c["title"] for c in result["competitors"]["competitors"]] if result.get("competitors") else []

            # 等待关键词研究结果
            top_keywords = []
            kw_res = None
            if kw_task is not None:
                try:
                    kw_res = await kw_task
                    if kw_res and kw_res.keywords:
                        top_keywords = sorted(kw_res.keywords, key=lambda x: x.search_volume or 0, reverse=True)
                except Exception as e:
                    logger.warning(f"关键词研究失败: {e}")

            # 提取搜索量最高的关键词供标题嵌入
            kw_names = []
            for kw in top_keywords[:10]:
                if hasattr(kw, 'keyword'):
                    kw_names.append(kw.keyword)
                elif isinstance(kw, dict):
                    kw_names.append(kw.get('keyword', ''))
                else:
                    kw_names.append(str(kw))

            # 构建SKU特征（用于内容生成的SKU上下文）
            features = []
            if product.sku_options and len(product.sku_options) > 0:
                # 选中SKU作为主要特征
                if product.sku_selected_index is not None:
                    try:
                        sel_idx = product.sku_selected_index
                        if 0 <= sel_idx < len(product.sku_options):
                            features.append(f"выбранный вариант: {product.sku_options[sel_idx]}")
                    except (IndexError, TypeError):
                        pass
                # 所有可用选项
                all_opts = [o for o in product.sku_options if o]
                if len(all_opts) > 1:
                    features.append(f"все варианты: {', '.join(all_opts[:6])}")
                # 价格范围
                if product.sku_prices and len(product.sku_prices) > 1:
                    valid_prices = [p for p in product.sku_prices if p > 0]
                    if len(valid_prices) >= 2:
                        features.append(f"цена от {min(valid_prices)} до {max(valid_prices)} юаней")

            # 直接使用词典生成的内容（避免 ContentOrchestrator 参数不匹配）
            title_ru = dict_title[:200] if dict_title else ""
            desc_ru = dict_desc[:3000] if dict_desc else ""

            # 关键词研究结果（复用前面的结果）
            try:
                if kw_res is not None:
                    kw_result = kw_res
                else:
                    kw_result = None
            except Exception as kw_e:
                logger.warning(f"关键词研究失败: {kw_e}")
                kw_result = None

            result["content"] = {
                # 向后兼容字段
                "title_ru": title_ru,
                "title_ru_seo": title_ru,
                "description_ru": desc_ru,
                "description_short": desc_ru[:150],
                "keywords": [kw.keyword for kw in kw_result.keywords[:10]] if kw_result else [],
                "theme_tags": [],
                "price_suggestion": {
                    "min": round(result.get("pricing",{}).get("min_profitable_price",0) * 0.9),
                    "suggested": product.sell_price_rub or round(result.get("pricing",{}).get("min_profitable_price",0) * 1.3) or (product.price_cny * 5 * 12),
                    "max": round(result.get("pricing",{}).get("min_profitable_price",0) * 1.5),
                },
            }
            result["steps_completed"].append("content")

        except Exception as e:
            result["content_error"] = str(e)

    # ── 推荐结论 ──
    verdict = result["verdict"]
    if verdict == "approved" or verdict == "warning":
        min_price = result["pricing"]["min_profitable_price"] if result.get("pricing") else 0
        sug_price = result["content"]["price_suggestion"]["suggested"] if result.get("content") else product.sell_price_rub
        result["recommendation"] = {
            "action": "approve",
            "message": verdict == "approved" and "✅ 建议上架" or "⚠️ 可考虑上架(优化定价)",
            "suggested_price_rub": sug_price,
            "min_price_rub": min_price,
            "俄文标题": result["content"]["title_ru_seo"] if result.get("content") else "",
            "description": result["content"]["description_short"][:100] + "..." if result.get("content") else "",
        }
    else:
        result["recommendation"] = {
            "action": "reject",
            "message": "❌ 建议暂不上架",
        }

    # ── 保存结果到数据库 ──
    if product.id and product.id > 0:
        try:
            from app.database import async_session
            from app.models.collected_product import CollectedProduct
            from sqlalchemy import update
            import json as json_module

            async with async_session() as db:
                await db.execute(
                    update(CollectedProduct)
                    .where(CollectedProduct.id == product.id)
                    .values(
                        pipeline_status="completed",
                        pipeline_result=json_module.dumps(result, ensure_ascii=False),
                        verdict=verdict,
                        sell_price_rub=result.get("pricing", {}).get("suggested_price", 0) or product.sell_price_rub,
                    )
                )
                await db.commit()
                logger.info(f"Pipeline 结果已保存到商品 {product.id}")
        except Exception as e:
            logger.warning(f"保存 Pipeline 结果失败: {e}")

    return result


@router.post("/manual/batch-pipeline")
async def run_batch_pipeline(req: BatchCollectRequest) -> dict:
    """
    批量运行选品流水线

    接收多个手动采集的商品，一次性处理全部
    """
    results = []
    for i, product in enumerate(req.products):
        try:
            pipeline_req = RunPipelineRequest(product=product)
            result = await run_manual_pipeline(pipeline_req)
            results.append({
                "index": i + 1,
                "name": product.name,
                **result,
            })
        except Exception as e:
            results.append({
                "index": i + 1,
                "name": product.name,
                "error": str(e),
                "verdict": "error",
            })

    # 汇总统计
    passed = [r for r in results if r.get("verdict") in ["approved", "warning"]]
    rejected = [r for r in results if r.get("verdict") == "rejected"]

    return {
        "success": True,
        "total": len(results),
        "passed_count": len(passed),
        "rejected_count": len(rejected),
        "results": results,
    }

@router.post("/manual/batch-pipeline-by-ids")
async def run_batch_pipeline_by_ids(req: dict) -> dict:
    """
    批量运行选品流水线（按采集商品ID）

    从采集商品库中按ID加载商品，批量运行Pipeline
    """
    import asyncio, json
    from app.database import get_db
    from sqlalchemy import select
    from app.models.collected_product import CollectedProduct

    product_ids = req.get("product_ids", [])
    concurrency = min(req.get("concurrency", 5), 10)

    if not product_ids:
        return {"success": False, "error": "请提供产品ID列表"}

    # 从 DB 加载商品
    from app.database import async_session
    async with async_session() as db:
        result = await db.execute(
            select(CollectedProduct).where(CollectedProduct.id.in_(product_ids))
        )
        db_products = result.scalars().all()

    if not db_products:
        return {"success": False, "error": "未找到对应商品"}

    # 构建 pipeline 请求
    pipeline_tasks = []
    for dbp in db_products:
        sku_data = json.loads(dbp.sku_options) if dbp.sku_options else []
        sku_prices = json.loads(dbp.sku_prices) if dbp.sku_prices else []
        selected_idx = dbp.sku_selected_index
        selected_price = sku_prices[selected_idx] if selected_idx is not None and selected_idx < len(sku_prices) else dbp.price_cny

        product_data = ManualCollectRequest(
            id=dbp.id, name=dbp.name, category=dbp.category or '',
            keyword_ru=dbp.keyword_ru or '',
            price_cny=selected_price or dbp.price_cny,
            price_range={"min": dbp.price_range_min or 0, "max": dbp.price_range_max or 0},
            weight_g=dbp.weight_g or 0, length_cm=dbp.length_cm or 0,
            width_cm=dbp.width_cm or 0, height_cm=dbp.height_cm or 0,
            sell_price_rub=dbp.sell_price_rub or 0, supplier=dbp.supplier or '',
            url_1688=dbp.url_1688 or '', logistics_type=dbp.logistics_type or 'express_small',
            fulfillment=dbp.fulfillment or 'rfbs', shipping_fee=dbp.shipping_fee or -1,
            shipping_text='', is_free_shipping=dbp.is_free_shipping or False,
            main_image=dbp.main_image or '', images=json.loads(dbp.images) if dbp.images else [],
            min_order=dbp.min_order or 0, sku_options=sku_data,
            sku_prices=sku_prices,
            sku_selected_index=selected_idx,
            sku_yinliu_flags=json.loads(dbp.sku_yinliu_flags) if dbp.sku_yinliu_flags else [],
            description=(dbp.description or '')[:5000],
            sales_count=dbp.sales_count or 0, review_count=0,
        )
        pipeline_tasks.append(product_data)

    # 并发运行（有限并发）
    sem = asyncio.Semaphore(concurrency)
    all_results = []

    async def run_one(product_req, index):
        async with sem:
            try:
                pipeline_req = RunPipelineRequest(product=product_req)
                result = await run_manual_pipeline(pipeline_req)
                # 安全获取嵌套字典值
                pricing_data = result.get("pricing") or {}
                competitors_data = result.get("competitors") or {}
                score_data = result.get("score") or {}
                content_data = result.get("content") or {}
                price_suggestion = content_data.get("price_suggestion") or {}

                all_results.append({
                    "index": index, "name": product_req.name,
                    "verdict": pricing_data.get("verdict", "unknown"),
                    "margin_rate": pricing_data.get("margin_rate", 0),
                    "competitor_count": competitors_data.get("competitor_count", 0),
                    "total_score": score_data.get("total_score", 0),
                    "suggested_price": price_suggestion.get("suggested", 0),
                    "title_ru": (content_data.get("title_ru_seo") or "")[:50],
                    "error": None,
                })
            except Exception as e:
                all_results.append({
                    "index": index, "name": product_req.name,
                    "error": str(e), "verdict": "error"
                })

    tasks = [run_one(p, i) for i, p in enumerate(pipeline_tasks)]
    await asyncio.gather(*tasks)

    all_results.sort(key=lambda x: x.get("index", 0))
    passed = [r for r in all_results if r.get("verdict") == "approved"]
    rejected = [r for r in all_results if r.get("verdict") == "rejected"]

    return {
        "success": True,
        "total": len(all_results),
        "passed_count": len(passed),
        "rejected_count": len(rejected),
        "results": all_results,
    }



# ─── 内容生成 API (半自动选品系统 - 环节5) ───────────────────────────────

class ContentGenerateRequest(BaseModel):
    """内容生成请求"""
    title_cn: str = Field(..., min_length=1, description="中文商品标题")
    category: str = Field(..., min_length=1, description="商品类目")
    purchase_price_cny: float = Field(0, ge=0, description="采购价 (元)")
    selling_price_rub: float = Field(0, ge=0, description="计划售价 (卢布)")
    competitor_titles: List[str] = Field(default_factory=list, description="竞品标题列表(俄文)")
    product_features: List[str] = Field(default_factory=list, description="商品特性列表(中文)")
    main_image_url: str = Field("", description="主图URL")
    gallery_urls: List[str] = Field(default_factory=list, description="图集URL列表")


@router.post("/content/generate")
async def generate_content(req: ContentGenerateRequest) -> dict:
    """
    生成商品内容 (俄文标题+描述)

    将中文商品标题翻译为俄文，并生成SEO优化的标题和商品描述
    用于半自动选品系统的环节5
    """
    try:
        from app.services.content_generator import ContentGenerator

        gen = ContentGenerator()
        content = gen.generate(
            title_cn=req.title_cn,
            category=req.category,
            purchase_price_cny=req.purchase_price_cny,
            selling_price_rub=req.selling_price_rub,
            competitor_titles=req.competitor_titles,
            product_features=req.product_features,
            main_image_url=req.main_image_url,
            gallery_urls=req.gallery_urls,
        )

        return {
            "success": True,
            "title_ru": content.title_ru,
            "title_ru_seo": content.title_ru_seo,
            "description_ru": content.description_ru,
            "description_short": content.description_short,
            "keywords": content.keywords,
            "price_suggestion": {
                "suggested_price_rub": content.suggested_price_rub,
                "min_price_rub": content.min_price_rub,
                "max_price_rub": content.max_price_rub,
            },
            "images": {
                "main_image_url": content.main_image_url,
                "gallery_urls": content.gallery_urls,
            },
            "generated_at": content.generated_at,
            "source_title_cn": content.source_title_cn,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/content/translate")
async def translate_text(text: str, target: str = "ru") -> dict:
    """
    快速翻译文本

    将中文翻译为俄文 (或反向)
    """
    try:
        from app.services.content_generator import ContentGenerator

        gen = ContentGenerator()

        if target == "ru":
            translated = gen._translate_title(text, text)
        else:
            translated = text

        return {
            "success": True,
            "original": text,
            "translated": translated,
            "target": target,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 蝉妈妈数据导入 API ─────────────────────────────────

class ChanmamaImportRequest(BaseModel):
    """蝉妈妈数据导入请求"""
    file_path: str = Field(..., description="Excel/CSV文件路径")
    data_type: str = Field("product", description="数据类型: product/author/video")


@router.post("/chanmama/import")
async def import_chanmama_data(req: ChanmamaImportRequest) -> dict:
    """
    导入蝉妈妈数据

    从蝉妈妈平台导出的Excel/CSV文件导入数据

    使用步骤：
    1. 登录蝉妈妈平台 https://www.chanmama.com
    2. 进入商品榜单/达人榜单
    3. 点击右上角"导出"按钮
    4. 下载Excel文件
    5. 将文件路径填入此接口
    """
    try:
        from data.importers.chanmama_importer import chanmama_importer

        # 判断文件类型
        if req.file_path.endswith(".csv"):
            records = chanmama_importer.import_from_csv(req.file_path, req.data_type)
        else:
            records = chanmama_importer.import_from_excel(req.file_path, req.data_type)

        if not records:
            return {
                "success": False,
                "message": "未能读取数据，请检查文件格式",
            }

        # 根据数据类型处理
        if req.data_type == "product":
            processed = chanmama_importer.process_product_ranking(records)
        elif req.data_type == "author":
            processed = chanmama_importer.process_author_ranking(records)
        elif req.data_type == "video":
            processed = chanmama_importer.process_video_ranking(records)
        else:
            processed = records

        # 统计爆款数量
        viral_count = sum(1 for p in processed if p.get("is_viral") or p.get("viral_score", 0) >= 70)

        return {
            "success": True,
            "total": len(processed),
            "viral_count": viral_count,
            "data": processed[:20],  # 返回前20条
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chanmama/files")
async def list_chanmama_files() -> dict:
    """
    列出可导入的蝉妈妈数据文件

    返回 data/chanmama_exports 目录下的Excel/CSV文件列表
    """
    try:
        from data.importers.chanmama_importer import chanmama_importer

        files = chanmama_importer.list_importable_files()

        return {
            "success": True,
            "count": len(files),
            "files": files,
            "data_dir": str(chanmama_importer.DATA_DIR),
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chanmama/analyze")
async def analyze_chanmama_products(req: ChanmamaImportRequest) -> dict:
    """
    分析蝉妈妈商品数据并生成选品建议

    整合蝉妈妈爆款数据与1688货源、VK社媒进行多维度分析
    """
    try:
        from data.importers.chanmama_importer import chanmama_importer

        # 导入数据
        if req.file_path.endswith(".csv"):
            records = chanmama_importer.import_from_csv(req.file_path, req.data_type)
        else:
            records = chanmama_importer.import_from_excel(req.file_path, req.data_type)

        if not records:
            return {"success": False, "message": "无数据"}

        # 处理商品数据
        products = chanmama_importer.process_product_ranking(records)

        # 筛选爆款
        viral_products = [p for p in products if p.get("is_viral")]

        # 生成选品建议
        recommendations = []
        for p in viral_products[:10]:
            recommendations.append({
                "product_name": p.get("product_name", ""),
                "viral_score": p.get("viral_score", 0),
                "sales": p.get("sales", 0),
                "price": p.get("price", 0),
                "recommendation": "强烈推荐" if p.get("viral_score", 0) >= 80 else "推荐",
                "action": "建议立即布局" if p.get("viral_score", 0) >= 80 else "可考虑跟进",
            })

        return {
            "success": True,
            "summary": {
                "total_products": len(products),
                "viral_products": len(viral_products),
                "avg_viral_score": round(sum(p.get("viral_score", 0) for p in products) / len(products), 1) if products else 0,
            },
            "recommendations": recommendations,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 手动录入竞品数据 API ─────────────────────────────────────

class ManualCompetitor(BaseModel):
    """手动录入的单个竞品"""
    title: str = Field(..., description="竞品标题")
    price_rub: float = Field(..., ge=0, description="竞品价格(₽)")
    rating: float = Field(0, ge=0, le=5, description="评分")
    reviews: int = Field(0, ge=0, description="评论数")


@router.post("/product/{product_id}/competitors")
async def save_manual_competitors(
    product_id: int,
    competitors: List[ManualCompetitor],
):
    """
    保存手动录入的竞品数据

    用户从 Ozon 页面查看竞品后，手动填入标题和价格。
    系统使用这些数据替代自动采集，避免 WAF 问题。
    """
    try:
        import sqlite3, json
        from pathlib import Path
        db_path = Path(__file__).parent.parent.parent / "data" / "ozon.db"
        conn = sqlite3.connect(str(db_path))
        cur = conn.cursor()

        data = json.dumps([c.model_dump() for c in competitors], ensure_ascii=False)
        cur.execute("UPDATE collected_products SET manual_competitors=? WHERE id=?", (data, product_id))
        conn.commit()
        conn.close()

        return {
            "success": True,
            "count": len(competitors),
            "message": f"已保存 {len(competitors)} 个竞品数据",
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.get("/product/{product_id}/competitors")
async def get_manual_competitors(product_id: int):
    """获取手动录入的竞品数据"""
    try:
        import sqlite3, json
        from pathlib import Path
        db_path = Path(__file__).parent.parent.parent / "data" / "ozon.db"
        conn = sqlite3.connect(str(db_path))
        cur = conn.cursor()
        cur.execute("SELECT manual_competitors FROM collected_products WHERE id=?", (product_id,))
        row = cur.fetchone()
        conn.close()
        if row and row[0]:
            data = json.loads(row[0])
            return {"success": True, "competitors": data, "count": len(data)}
        return {"success": True, "competitors": [], "count": 0}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ─── 图片桥接 API ─────────────────────────────────────────────

import base64
from fastapi import UploadFile, File, Form

@router.post("/product/{product_id}/upload-image")
async def upload_product_image(
    product_id: int,
    slot: str = Form(...),
    file: UploadFile = File(...),
):
    """
    上传 Gemini 生成的商品图片

    Args:
        product_id: 商品ID
        slot: 图位 (main/gallery1/gallery2/gallery3)
        file: 图片文件 (JPEG/PNG/WEBP, 最大10MB)

    Returns:
        {"success": true, "path": "保存路径", "slot": slot}
    """
    try:
        import shutil
        from pathlib import Path

        # 验证文件类型
        allowed = ["image/jpeg", "image/png", "image/webp", "image/heic"]
        if file.content_type not in allowed:
            return {"success": False, "error": f"不支持的格式: {file.content_type}"}

        # 保存路径
        upload_dir = Path(__file__).parent.parent.parent / "data" / "product_images" / str(product_id)
        upload_dir.mkdir(parents=True, exist_ok=True)

        ext = file.filename.rsplit(".", 1)[-1] if "." in file.filename else "png"
        save_path = upload_dir / f"{slot}.{ext}"

        with open(save_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # 可选: 校验图片 (Pillow)
        try:
            from PIL import Image
            img = Image.open(save_path)
            w, h = img.size
            img.close()
            if w < 200 or h < 200:
                return {"success": True, "warning": f"分辨率偏低 {w}×{h}", "path": str(save_path), "slot": slot}
        except Exception:
            pass

        return {"success": True, "path": str(save_path), "slot": slot, "size": len(content)}

    except Exception as e:
        return {"success": False, "error": str(e)}


@router.get("/product/{product_id}/images")
async def get_product_images(product_id: int):
    """
    获取商品已上传的图片列表
    """
    from pathlib import Path
    upload_dir = Path(__file__).parent.parent.parent / "data" / "product_images" / str(product_id)
    images = []
    if upload_dir.exists():
        for f in sorted(upload_dir.iterdir()):
            if f.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp", ".heic"]:
                images.append({
                    "slot": f.stem,
                    "filename": f.name,
                    "path": str(f),
                    "size_kb": round(f.stat().st_size / 1024, 1),
                })
    return {"success": True, "product_id": product_id, "images": images}


@router.get("/products/image-briefs")
async def get_all_image_briefs():
    """
    导出所有商品的图片摘要（批量生图用）

    返回结构化的商品信息列表，方便复制到 Gemini 模板
    """
    try:
        # 获取所有已采集商品
        import sqlite3
        from pathlib import Path
        db_path = Path(__file__).parent.parent.parent / "data" / "ozon.db"
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        cur.execute("SELECT id, name, category, keyword_ru, price_cny, description, sales_count FROM collected_products ORDER BY id")
        rows = cur.fetchall()
        conn.close()

        briefs = []
        for row in rows:
            briefs.append({
                "id": row["id"],
                "product_name": row["name"],
                "category": row["category"],
                "price_cny": row["price_cny"],
                "desc": (row["description"] or "")[:100],
            })

        return {"success": True, "count": len(briefs), "briefs": briefs}

    except Exception as e:
        return {"success": False, "error": str(e)}


# ─── Wordstat CDP 桥接 API ─────────────────────────────────────

@router.get("/wordstat/check")
async def check_wordstat_bridge():
    """
    检查 Chrome CDP 桥接状态
    """
    try:
        from app.services.wordstat_bridge import WordstatBridgeHandler
        handler = WordstatBridgeHandler()
        result = handler.check_connection()
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "message": str(e)}


@router.post("/wordstat/search")
async def wordstat_search(keyword: str):
    """
    通过 CDP 桥接搜索关键词获取真实搜索量
    """
    try:
        from app.services.wordstat_bridge import WordstatBridgeHandler
        handler = WordstatBridgeHandler()
        result = handler.search(keyword)
        if result:
            return {
                "success": True,
                "data": {
                    "keyword": result.keyword,
                    "search_volume": result.search_volume,
                    "source": result.source,
                    "fetched_at": result.fetched_at,
                },
            }
        return {"success": False, "message": "未能获取搜索量数据，请确认 Yandex 已登录"}
    except Exception as e:
        return {"success": False, "message": str(e)}


@router.get("/debug/pipeline-test")
async def debug_pipeline_test():
    """Debug endpoint to test pipeline imports"""
    import traceback
    import inspect
    results = {"imports": [], "errors": [], "version_check": []}

    # Check which file is being loaded
    try:
        import app.services.pipeline_validator as pv
        results["version_check"].append(f"File: {inspect.getfile(pv)}")
        results["version_check"].append(f"Docstring preview: {pv.__doc__[:100] if pv.__doc__ else 'None'}")
    except Exception as e:
        results["version_check"].append(f"Failed to check: {e}")

    # Test import pipeline_validator
    try:
        from app.services.pipeline_validator import (
            step1_keyword_opportunity,
            step2_cross_border_compliance,
            step3_competitor_analysis,
            step4_pricing_validation,
            step5_supply_validation,
            step6_final_scoring,
        )
        results["imports"].append("pipeline_validator: OK")
    except Exception as e:
        results["imports"].append("pipeline_validator: FAILED")
        results["errors"].append(f"pipeline_validator import error: {str(e)}\n{traceback.format_exc()}")

    # Test step2
    try:
        result = step2_cross_border_compliance(
            product_name="test product",
            purchase_price_cny=28.5,
            weight_g=500,
        )
        results["imports"].append(f"step2: OK - {result}")
    except Exception as e:
        results["imports"].append("step2: FAILED")
        results["errors"].append(f"step2 error: {str(e)}")

    # Test step4
    try:
        result = step4_pricing_validation(
            purchase_price_cny=28.5,
            weight_g=500,
            market_avg_price=850,
        )
        results["imports"].append(f"step4: OK - margin_rate={result.get('data', {}).get('margin_rate', 'N/A')}")
    except Exception as e:
        results["imports"].append("step4: FAILED")
        results["errors"].append(f"step4 error: {str(e)}")

    return results
