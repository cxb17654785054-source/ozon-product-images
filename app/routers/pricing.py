# -*- coding: utf-8 -*-
"""
动态定价系统 API 路由
=====================================
核心功能：
1. 竞品价格分析
2. 定价建议生成
3. 批量SKU分析
4. 自动调价执行（连接Ozon API）
5. 价格历史记录
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import logging

# 定价模块已被移除，这里使用简化版本
try:
    from pricing import (
        DynamicPricingEngine,
        PricingConfig,
        CompetitorSnapshot,
        SKUAnalysis,
        quick_price_decision,
    )
except ImportError:
    # 简化版本，不需要完整定价模块
    DynamicPricingEngine = None
    PricingConfig = None
    CompetitorSnapshot = None
    SKUAnalysis = None
    quick_price_decision = None

logger = logging.getLogger("pricing.api")

router = APIRouter(prefix="/api/pricing", tags=["pricing"])


# ─── 数据模型 ─────────────────────────────────────────────

class PriceUpdateRequest(BaseModel):
    sku: str = Field(..., description="商品SKU")
    new_price_rub: float = Field(..., gt=0, description="新售价(卢布)")
    reason: str = Field("manual", description="调价原因")


class PricingRule(BaseModel):
    name: str
    condition: str
    action: str
    value: float
    is_active: bool = True


class SKUAnalysisRequest(BaseModel):
    """单SKU分析请求"""
    sku: str = Field(..., description="SKU编号")
    title_ru: str = Field("", description="俄语标题")
    current_price: float = Field(..., gt=0, description="当前售价(卢布)")
    purchase_price_cny: float = Field(..., gt=0, description="采购价(元)")
    logistics_cny: float = Field(20, description="物流费(元)")
    commission_rate: float = Field(0.12, description="佣金率")
    promo_active: bool = Field(False, description="是否大促期间")
    overstock_days: int = Field(0, description="库存积压天数")


class BatchAnalysisRequest(BaseModel):
    """批量分析请求"""
    skus: List[SKUAnalysisRequest] = Field(..., description="SKU列表")


class CompetitorInput(BaseModel):
    """竞品数据输入"""
    product_id: str = Field("", description="竞品ID")
    title: str = Field("", description="竞品标题")
    price_rub: float = Field(..., gt=0, description="竞品价格(卢布)")


class FullAnalysisRequest(BaseModel):
    """完整分析请求（含竞品数据）"""
    sku: str
    title_ru: str
    current_price: float
    purchase_price_cny: float
    logistics_cny: float = 20
    commission_rate: float = 0.12
    competitors: List[CompetitorInput] = []
    promo_active: bool = False
    overstock_days: int = 0


# ─── 定价规则存储 ─────────────────────────────────────────

_pricing_rules: list[dict] = [
    {
        "id": "1",
        "name": "汇率保护",
        "description": "汇率波动超过3%时自动调价",
        "condition": "exchange_change_pct > 3",
        "action": "adjust_price",
        "value": 0,
        "is_active": True,
    },
    {
        "id": "2",
        "name": "价格下限熔断",
        "description": "售价低于成本线时阻止降价",
        "condition": "price < cost_price * 1.1",
        "action": "block_lower",
        "value": 0,
        "is_active": True,
    },
    {
        "id": "3",
        "name": "库存清仓",
        "description": "库存积压超60天自动降价10%",
        "condition": "stock_age_days > 60",
        "action": "reduce_price",
        "value": 0.10,
        "is_active": False,
    },
    {
        "id": "4",
        "name": "竞品跟价上限",
        "description": "不超过竞品最低价的1.2倍",
        "condition": "price > competitor_min_price * 1.2",
        "action": "cap_price",
        "value": 0,
        "is_active": False,
    },
]

# 价格历史记录（内存存储）
_price_history: dict[str, List[dict]] = {}


# ─── API接口 ─────────────────────────────────────────────

@router.get("/rules")
async def get_rules():
    """获取定价规则列表"""
    return {"success": True, "data": _pricing_rules}


@router.put("/rules/{rule_id}")
async def toggle_rule(rule_id: str, active: bool):
    """启用/禁用定价规则"""
    for rule in _pricing_rules:
        if rule["id"] == rule_id:
            rule["is_active"] = active
            return {"success": True, "data": rule}
    raise HTTPException(status_code=404, detail="规则不存在")


@router.post("/update")
async def update_price(req: PriceUpdateRequest):
    """手动更新商品价格"""
    # 记录价格历史
    if req.sku not in _price_history:
        _price_history[req.sku] = []

    _price_history[req.sku].append({
        "timestamp": datetime.now().isoformat(),
        "old_price": 0,  # 实际应从数据库获取
        "new_price": req.new_price_rub,
        "reason": req.reason,
        "source": "manual",
    })

    return {
        "success": True,
        "data": {
            "sku": req.sku,
            "old_price": 0,
            "new_price": req.new_price_rub,
            "reason": req.reason,
            "status": "pending",
        },
    }


@router.get("/history/{sku}")
async def get_price_history(sku: str, limit: int = Query(30, ge=1, le=100)):
    """获取SKU价格历史"""
    history = _price_history.get(sku, [])
    return {
        "success": True,
        "sku": sku,
        "count": len(history),
        "data": history[-limit:] if history else [],
    }


# ─── 定价分析接口 ─────────────────────────────────────────

@router.post("/analyze")
async def analyze_sku(req: FullAnalysisRequest):
    """
    单SKU完整分析

    输入：SKU信息 + 竞品列表
    输出：调价建议 + 熔断状态
    """
    try:
        engine = DynamicPricingEngine()

        # 转换竞品数据
        competitors = [
            CompetitorSnapshot(
                product_id=c.product_id,
                title=c.title,
                price_rub=c.price_rub,
            )
            for c in req.competitors
        ]

        analysis = engine.analyze_sku(
            sku=req.sku,
            title_ru=req.title_ru,
            current_price=req.current_price,
            purchase_price_cny=req.purchase_price_cny,
            logistics_cny=req.logistics_cny,
            commission_rate=req.commission_rate,
            competitors=competitors,
            promo_active=req.promo_active,
            overstock_days=req.overstock_days,
        )

        return {
            "success": True,
            "data": _analysis_to_dict(analysis),
        }

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/analyze/quick")
async def quick_analyze(req: SKUAnalysisRequest):
    """
    快速定价分析（无竞品数据）

    仅基于成本计算盈亏线，不提供竞品跟价建议
    """
    try:
        engine = DynamicPricingEngine()

        analysis = engine.analyze_sku(
            sku=req.sku,
            title_ru=req.title_ru,
            current_price=req.current_price,
            purchase_price_cny=req.purchase_price_cny,
            logistics_cny=req.logistics_cny,
            commission_rate=req.commission_rate,
            competitors=[],  # 无竞品数据
            promo_active=req.promo_active,
            overstock_days=req.overstock_days,
        )

        return {
            "success": True,
            "data": {
                "sku": analysis.sku,
                "current_price": analysis.current_price,
                "cost_rub": analysis.cost_rub,
                "min_profitable_price": analysis.min_profitable_price,
                "is_profitable": analysis.is_profitable,
                "circuit_breaker": analysis.circuit_breaker,
                "action": analysis.action,
                "suggested_price": analysis.suggested_price,
                "reason": analysis.reason,
            },
        }

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/analyze/batch")
async def batch_analyze(req: BatchAnalysisRequest):
    """
    批量SKU分析

    输入多个SKU，返回每个的定价建议
    """
    try:
        engine = DynamicPricingEngine()

        sku_list = [
            {
                "sku": s.sku,
                "title_ru": s.title_ru,
                "current_price": s.current_price,
                "purchase_price_cny": s.purchase_price_cny,
                "logistics_cny": s.logistics_cny,
                "commission_rate": s.commission_rate,
                "promo_active": s.promo_active,
                "overstock_days": s.overstock_days,
            }
            for s in req.skus
        ]

        results = engine.analyze_batch(sku_list)

        return {
            "success": True,
            "count": len(results),
            "summary": {
                "raise_count": len([r for r in results if r.action == "raise"]),
                "lower_count": len([r for r in results if r.action == "lower"]),
                "markdown_count": len([r for r in results if r.action == "markdown"]),
                "hold_count": len([r for r in results if r.action == "hold"]),
                "circuit_breaker_count": len([r for r in results if r.circuit_breaker]),
            },
            "data": [_analysis_to_dict(r) for r in results],
        }

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ─── 竞品数据接口 ─────────────────────────────────────────

@router.get("/competitors/{keyword}")
async def get_competitor_analysis(keyword: str):
    """
    获取品类竞品分析

    从本地数据文件加载竞品信息
    """
    try:
        from scraper.competitor_analyzer import CompetitorAnalyzer

        analyzer = CompetitorAnalyzer()
        result = analyzer.analyze_category(keyword)

        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/competitors/market-summary")
async def get_market_summary():
    """获取所有品类市场汇总"""
    try:
        from scraper.competitor_analyzer import CompetitorAnalyzer

        analyzer = CompetitorAnalyzer()
        summary = analyzer.get_market_summary()

        return {
            "success": True,
            "count": len(summary),
            "data": summary,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 自动调价接口 ─────────────────────────────────────────

@router.post("/auto-adjust")
async def auto_adjust_prices(
    skus: List[str] = None,
    dry_run: bool = Query(True, description="试运行模式，不实际调价"),
):
    """
    自动调价执行

    1. 获取Ozon商品列表
    2. 分析每个SKU定价
    3. 执行调价（或仅返回建议）
    """
    try:
        from app.services.ozon_api import OzonAPIClient
        from data.connectors.composite_fetcher import CompositeDataFetcher

        ozon = OzonAPIClient()
        fetcher = CompositeDataFetcher()
        engine = DynamicPricingEngine()

        if not ozon.is_configured():
            raise HTTPException(status_code=400, detail="Ozon API未配置")

        # 获取商品列表
        products_resp = await ozon.get_products(limit=50, visibility="ALL")

        if "error" in products_resp:
            raise HTTPException(status_code=500, detail=products_resp["error"])

        items = products_resp.get("result", {}).get("items", [])

        if not items:
            return {"success": True, "message": "无商品数据", "data": []}

        # 分析每个商品
        adjustments = []

        for item in items[:20]:  # 限制20个避免超时
            product_id = item.get("product_id", 0)
            offer_id = item.get("offer_id", "")

            # 获取商品详情
            info_resp = await ozon.get_product_info(product_id)
            if "error" in info_resp:
                continue

            info = info_resp.get("result", {})
            current_price = info.get("price", "0")
            try:
                current_price = float(current_price)
            except:
                current_price = 0

            title_ru = info.get("name", "")

            # 获取采购价（从1688）
            cat_data = fetcher.get_category_data(title_ru, "")

            # 分析定价
            analysis = engine.analyze_sku(
                sku=offer_id or str(product_id),
                title_ru=title_ru,
                current_price=current_price,
                purchase_price_cny=cat_data.get("purchase_price_cny", 20),
                logistics_cny=20,
                commission_rate=0.12,
                competitors=[],  # 可扩展：从scraper获取竞品
            )

            if analysis.action != "hold" and analysis.suggested_price > 0:
                adjustments.append({
                    "sku": analysis.sku,
                    "product_id": product_id,
                    "title": title_ru[:50],
                    "current_price": analysis.current_price,
                    "suggested_price": analysis.suggested_price,
                    "action": analysis.action,
                    "adjustment_pct": analysis.adjustment_pct,
                    "reason": analysis.reason,
                    "circuit_breaker": analysis.circuit_breaker,
                })

        # 执行调价（如果不是dry_run）
        executed = []
        if not dry_run and adjustments:
            price_updates = [
                {"sku": a["sku"], "price": a["suggested_price"]}
                for a in adjustments
                if not a["circuit_breaker"]
            ]

            if price_updates:
                result = await ozon.update_prices(price_updates)

                for a in adjustments:
                    if not a["circuit_breaker"]:
                        # 记录历史
                        if a["sku"] not in _price_history:
                            _price_history[a["sku"]] = []
                        _price_history[a["sku"]].append({
                            "timestamp": datetime.now().isoformat(),
                            "old_price": a["current_price"],
                            "new_price": a["suggested_price"],
                            "reason": a["reason"],
                            "source": "auto_adjust",
                        })
                        executed.append(a["sku"])

        return {
            "success": True,
            "dry_run": dry_run,
            "total_products": len(items),
            "analyzed_count": min(len(items), 20),
            "adjustment_count": len(adjustments),
            "executed_count": len(executed),
            "adjustments": adjustments,
            "executed_skus": executed if not dry_run else [],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"自动调价失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── 报告生成 ─────────────────────────────────────────

@router.get("/report")
async def generate_pricing_report():
    """
    生成定价建议报告

    返回Markdown格式的报告
    """
    try:
        # 获取最近的分析结果（如果有）
        # 这里简化处理，返回模板报告
        from app.services.ozon_api import OzonAPIClient
        from pricing.dynamic_pricing import DynamicPricingEngine

        ozon = OzonAPIClient()

        if not ozon.is_configured():
            return {
                "success": True,
                "report": "# 定价报告\n\nOzon API未配置，无法生成实时报告",
            }

        # 获取商品列表
        products_resp = await ozon.get_products(limit=10, visibility="ALL")

        items = products_resp.get("result", {}).get("items", [])

        if not items:
            return {
                "success": True,
                "report": "# 定价报告\n\n无商品数据",
            }

        # 简化分析
        engine = DynamicPricingEngine()
        analyses = []

        for item in items[:5]:
            analysis = engine.analyze_sku(
                sku=item.get("offer_id", str(item.get("product_id", ""))),
                title_ru=item.get("name", "未知商品"),
                current_price=800,  # 默认价格
                purchase_price_cny=20,
                logistics_cny=20,
            )
            analyses.append(analysis)

        report = engine.generate_pricing_report(analyses)

        return {
            "success": True,
            "report": report,
            "generated_at": datetime.now().isoformat(),
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 辅助函数 ──────────────────────────────────────���──

def _analysis_to_dict(a: SKUAnalysis) -> dict:
    """SKUAnalysis → dict"""
    return {
        "sku": a.sku,
        "title_ru": a.title_ru,
        "current_price": round(a.current_price, 0),
        "competitor_count": a.competitor_count,
        "min_price": round(a.min_price, 0),
        "max_price": round(a.max_price, 0),
        "median_price": round(a.median_price, 0),
        "avg_price": round(a.avg_price, 0),
        "cost_rub": round(a.cost_rub, 0),
        "min_profitable_price": round(a.min_profitable_price, 0),
        "action": a.action,
        "suggested_price": round(a.suggested_price, 0),
        "adjustment_pct": a.adjustment_pct,
        "reason": a.reason,
        "is_profitable": a.is_profitable,
        "circuit_breaker": a.circuit_breaker,
        "competitive_position": a.competitive_position,
    }