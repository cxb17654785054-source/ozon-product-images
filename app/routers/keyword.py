# -*- coding: utf-8 -*-
"""
关键词 API 路由
=====================================
Ozon 搜索查询数据接口

数据源优先级:
Level 1: Ozon 搜索查询 API (推荐，有转化数据)
Level 2: Yandex Wordstat API (补充，有搜索量)
Level 3: Topvisor API (补充，有搜索量)
Level 4: 规则估算 (最终降级)
"""

from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel, Field
from typing import Optional, List, Dict
import logging
import asyncio

from app.services.keyword_researcher import KeywordResearcher, KeywordData
from app.services.ozon_search_query import OzonSearchQueryClient, SearchQueryData

logger = logging.getLogger("keyword.api")

router = APIRouter(prefix="/api/keywords", tags=["keywords"])


# ─── 请求模型 ─────────────────────────────────────────────

class KeywordResearchRequest(BaseModel):
    """关键词研究请求"""
    product_name: str = Field(..., description="商品名称")
    category: str = Field("", description="品类")
    features: List[str] = Field(default_factory=list, description="商品特征")
    competitor_titles: List[str] = Field(default_factory=list, description="竞品标题")


class OzonQuerySearchRequest(BaseModel):
    """Ozon 搜索查询请求"""
    keyword: str = Field("", description="搜索关键词（空=全部）")
    limit: int = Field(50, ge=1, le=500, description="返回数量")
    offset: int = Field(0, ge=0, description="分页偏移")
    sort_by: str = Field("count", description="排序字段")
    sort_dir: str = Field("desc", description="排序方向")
    period: str = Field("days_7", description="时间周期")


class LowCompetitionRequest(BaseModel):
    """低竞争关键词请求"""
    max_sellers: int = Field(30, ge=1, le=100, description="最大竞争者数量")
    min_search_count: int = Field(5000, ge=100, le=100000, description="最小搜索量")
    limit: int = Field(50, ge=1, le=200, description="返回数量")
    period: str = Field("days_7", description="时间周期")


# ─── 响应模型 ─────────────────────────────────────────────

class KeywordDataResponse(BaseModel):
    """关键词数据响应"""
    keyword: str
    search_volume: int = 0
    competition_level: str = "unknown"
    score: float = 0.0
    confidence: str = "low"
    source: str = "rule_based"
    # Ozon 专属数据
    ozon_search_count: int = 0
    ozon_orders: int = 0
    ozon_revenue: int = 0
    ozon_seller_count: int = 0
    ozon_conversion_rate: float = 0.0
    ozon_avg_price: int = 0
    opportunity_score: float = 0.0


class OzonQueryResponse(BaseModel):
    """Ozon 搜索查询响应"""
    query: str
    search_count: int = 0
    orders: int = 0
    revenue_rub: int = 0
    seller_count: int = 0
    conversion_rate: float = 0.0
    avg_price_rub: int = 0
    add_to_cart_rate: float = 0.0
    no_action_rate: float = 0.0
    competition_level: str = "unknown"
    market_size: str = "small"
    opportunity_score: float = 0.0


# ─── 关键词研究 ─────────────────────────────────────────

@router.post("/research")
async def research_keywords(req: KeywordResearchRequest) -> dict:
    """
    关键词研究

    生成关键词候选并验证搜索量、竞争度

    数据源:
    - Ozon 搜索查询 API (优先)
    - Yandex Wordstat (补充)
    - 规则估算 (降级)
    """
    try:
        researcher = KeywordResearcher()
        result = await researcher.research(
            product_name=req.product_name,
            category=req.category,
            features=req.features,
            competitor_titles=req.competitor_titles,
        )

        keywords = [
            KeywordDataResponse(
                keyword=kw.keyword,
                search_volume=kw.search_volume,
                competition_level=kw.competition_level,
                score=kw.score,
                confidence=kw.confidence,
                source=kw.source,
                ozon_search_count=kw.ozon_search_count,
                ozon_orders=kw.ozon_orders,
                ozon_revenue=kw.ozon_revenue,
                ozon_seller_count=kw.ozon_seller_count,
                ozon_conversion_rate=kw.ozon_conversion_rate,
                ozon_avg_price=kw.ozon_avg_price,
                opportunity_score=kw.opportunity_score,
            )
            for kw in result.keywords
        ]

        return {
            "success": True,
            "data_source": result.search_volume_source,
            "candidates_generated": result.candidates_generated,
            "keywords_count": len(keywords),
            "keywords": keywords,
            "generated_at": result.generated_at,
        }

    except Exception as e:
        logger.error(f"关键词研究失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── Ozon 搜索查询 ─────────────────────────────────────────

@router.post("/ozon/fetch")
async def fetch_ozon_keywords(
    limit: int = Body(100, embed=True),
) -> dict:
    """
    获取 Ozon 关键词数据

    通过 Node.js 脚本刷新浏览器并捕获 API 响应。

    需要:
    - Chrome 浏览器已启动调试模式 (--remote-debugging-port=9222)
    - 已登录 Ozon Seller 后台
    """
    try:
        from app.services.ozon_search_query import fetch_keywords_via_nodejs

        queries = await fetch_keywords_via_nodejs(limit=limit)

        if not queries:
            return {
                "success": False,
                "message": "无法获取数据，请确保浏览器已登录 Ozon Seller",
            }

        results = [
            OzonQueryResponse(
                query=q.query,
                search_count=q.search_count,
                orders=q.orders,
                revenue_rub=q.revenue_rub,
                seller_count=q.seller_count,
                conversion_rate=q.conversion_rate,
                avg_price_rub=q.avg_price_rub,
                add_to_cart_rate=q.add_to_cart_rate,
                no_action_rate=q.no_action_rate,
                competition_level=q.competition_level,
                market_size=q.market_size,
                opportunity_score=q.opportunity_score,
            )
            for q in queries
        ]

        return {
            "success": True,
            "count": len(results),
            "keywords": results,
        }

    except Exception as e:
        logger.error(f"获取关键词失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ozon/search")
async def search_ozon_queries(req: OzonQuerySearchRequest) -> dict:
    """
    Ozon 搜索查询数据

    直接从 Ozon 卖家后台获取全平台关键词数据

    数据包含:
    - 搜索热度
    - 加购率、转化率
    - 销售额、客单价
    - 竞争者数量
    - 无操作率

    需要浏览器已登录 Ozon Seller 后台
    """
    try:
        from app.services.ozon_search_query import fetch_keywords_via_nodejs

        # 获取数据
        queries = await fetch_keywords_via_nodejs(limit=req.limit)

        # 如果有搜索词，进行筛选
        if req.keyword:
            queries = [q for q in queries if req.keyword.lower() in q.query.lower()]

        results = [
            OzonQueryResponse(
                query=q.query,
                search_count=q.search_count,
                orders=q.orders,
                revenue_rub=q.revenue_rub,
                seller_count=q.seller_count,
                conversion_rate=q.conversion_rate,
                avg_price_rub=q.avg_price_rub,
                add_to_cart_rate=q.add_to_cart_rate,
                no_action_rate=q.no_action_rate,
                competition_level=q.competition_level,
                market_size=q.market_size,
                opportunity_score=q.opportunity_score,
            )
            for q in queries
        ]

        return {
            "success": True,
            "keyword_filter": req.keyword,
            "period": req.period,
            "count": len(results),
            "queries": results,
        }

    except Exception as e:
        logger.error(f"Ozon 搜索查询失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ozon/top-opportunity")
async def get_top_opportunity_keywords(
    limit: int = Query(50, ge=1, le=200),
    period: str = Query("days_7"),
) -> dict:
    """
    获取高机会评分关键词

    返回机会评分最高的关键词
    """
    try:
        from app.services.ozon_search_query import fetch_keywords_via_nodejs

        queries = await fetch_keywords_via_nodejs(limit=200)

        # 按机会评分排序
        queries.sort(key=lambda x: x.opportunity_score, reverse=True)

        results = [
            OzonQueryResponse(
                query=q.query,
                search_count=q.search_count,
                orders=q.orders,
                revenue_rub=q.revenue_rub,
                seller_count=q.seller_count,
                conversion_rate=q.conversion_rate,
                avg_price_rub=q.avg_price_rub,
                add_to_cart_rate=q.add_to_cart_rate,
                no_action_rate=q.no_action_rate,
                competition_level=q.competition_level,
                market_size=q.market_size,
                opportunity_score=q.opportunity_score,
            )
            for q in queries[:limit]
        ]

        return {
            "success": True,
            "period": period,
            "count": len(results),
            "keywords": results,
        }

    except Exception as e:
        logger.error(f"获取高机会关键词失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ozon/low-competition")
async def get_low_competition_keywords(req: LowCompetitionRequest) -> dict:
    """
    获取低竞争高搜索量关键词

    筛选竞争者少、搜索量高的关键词
    """
    try:
        from app.services.ozon_search_query import fetch_keywords_via_nodejs

        queries = await fetch_keywords_via_nodejs(limit=500)

        # 筛选低竞争 + 高搜索量
        filtered = [
            q for q in queries
            if q.seller_count <= req.max_sellers and q.search_count >= req.min_search_count
        ]

        # 按机会评分排序
        filtered.sort(key=lambda x: x.opportunity_score, reverse=True)

        results = [
            OzonQueryResponse(
                query=q.query,
                search_count=q.search_count,
                orders=q.orders,
                revenue_rub=q.revenue_rub,
                seller_count=q.seller_count,
                conversion_rate=q.conversion_rate,
                avg_price_rub=q.avg_price_rub,
                add_to_cart_rate=q.add_to_cart_rate,
                no_action_rate=q.no_action_rate,
                competition_level=q.competition_level,
                market_size=q.market_size,
                opportunity_score=q.opportunity_score,
            )
            for q in filtered[:req.limit]
        ]

        return {
            "success": True,
            "filters": {
                "max_sellers": req.max_sellers,
                "min_search_count": req.min_search_count,
            },
            "period": req.period,
            "count": len(results),
            "keywords": results,
        }

    except Exception as e:
        logger.error(f"获取低竞争关键词失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ozon/keyword/{keyword}")
async def search_single_keyword(
    keyword: str,
    limit: int = Query(20, ge=1, le=100),
    period: str = Query("days_7"),
) -> dict:
    """
    搜索单个关键词

    返回包含该关键词的所有相关搜索查询
    """
    try:
        from app.services.ozon_search_query import fetch_keywords_via_nodejs

        queries = await fetch_keywords_via_nodejs(limit=200)

        # 筛选包含关键词的结果
        filtered = [q for q in queries if keyword.lower() in q.query.lower()]

        results = [
            OzonQueryResponse(
                query=q.query,
                search_count=q.search_count,
                orders=q.orders,
                revenue_rub=q.revenue_rub,
                seller_count=q.seller_count,
                conversion_rate=q.conversion_rate,
                avg_price_rub=q.avg_price_rub,
                add_to_cart_rate=q.add_to_cart_rate,
                no_action_rate=q.no_action_rate,
                competition_level=q.competition_level,
                market_size=q.market_size,
                opportunity_score=q.opportunity_score,
            )
            for q in filtered[:limit]
        ]

        return {
            "success": True,
            "keyword": keyword,
            "period": period,
            "count": len(results),
            "related_queries": results,
        }

    except Exception as e:
        logger.error(f"关键词搜索失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── Cookies 辅助 ─────────────────────────────────────────

async def get_ozon_cookies() -> Optional[Dict[str, str]]:
    """获取 Ozon cookies（从浏览器 CDP）- 已弃用，保留兼容"""
    try:
        from app.services.ozon_search_query import get_cookies_from_browser_cdp
        cookies = await get_cookies_from_browser_cdp()
        return cookies
    except Exception as e:
        logger.warning(f"获取 Ozon cookies 失败: {e}")
        return None


# ─── 数据导出 ─────────────────────────────────────────

@router.post("/ozon/export")
async def export_ozon_queries(
    limit: int = Body(500, embed=True),
    period: str = Body("days_7", embed=True),
) -> dict:
    """
    导出 Ozon 搜索查询数据

    导出大量关键词数据到 JSON 文件
    """
    try:
        from app.services.ozon_search_query import fetch_keywords_via_nodejs

        queries = await fetch_keywords_via_nodejs(limit=limit)

        # 导出到文件
        from app.services.ozon_search_query import OzonSearchQueryClient
        client = OzonSearchQueryClient()
        filepath = await client.export_to_json(queries)

        return {
            "success": True,
            "exported_count": len(queries),
            "filepath": filepath,
            "period": period,
        }

    except Exception as e:
        logger.error(f"导出数据失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── 关键词驱动选品流水线 ─────────────────────────────────

class KeywordPipelineRequest(BaseModel):
    """关键词流水线请求"""
    min_search_count: int = Field(5000, ge=100, description="最小搜索量")
    max_seller_count: int = Field(30, ge=1, le=100, description="最大竞争者数量")
    min_conversion_rate: float = Field(2.0, ge=0.1, le=50.0, description="最小转化率")
    target_margin_pct: float = Field(0.25, ge=0.1, le=0.5, description="目标利润率")
    top_n: int = Field(10, ge=1, le=50, description="返回推荐数量")


@router.post("/pipeline/scan")
async def pipeline_scan_keywords(req: KeywordPipelineRequest) -> dict:
    """
    Step 1: 关键词机会扫描

    从 Ozon 获取关键词数据并筛选高机会关键词
    """
    try:
        from selection.keyword_pipeline import KeywordPipeline

        pipeline = KeywordPipeline()
        result = await pipeline.step1_scan_keywords(
            min_search_count=req.min_search_count,
            max_seller_count=req.max_seller_count,
            min_conversion_rate=req.min_conversion_rate,
        )

        return {
            "success": True,
            "step": result["step"],
            "step_name": result["step_name"],
            "total_count": result.get("total_count", 0),
            "filtered_count": result.get("filtered_count", 0),
            "keywords": result.get("keywords", []),
            "top_keywords": result.get("top_keywords", []),
            "low_competition": result.get("low_competition", []),
        }

    except Exception as e:
        logger.error(f"关键词扫描失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/pipeline/run")
async def run_keyword_pipeline(req: KeywordPipelineRequest) -> dict:
    """
    运行完整的关键词驱动选品流水线

    Step 1: 关键词机会扫描
    Step 2: 关键词市场分析
    Step 3: 货源匹配
    Step 4: 利润可行性分析
    Step 5: 最终推荐

    返回完整的推荐列表
    """
    try:
        from selection.keyword_pipeline import KeywordPipeline

        pipeline = KeywordPipeline()
        result = await pipeline.run_full_pipeline(
            min_search_count=req.min_search_count,
            max_seller_count=req.max_seller_count,
            min_conversion_rate=req.min_conversion_rate,
            target_margin_pct=req.target_margin_pct,
            top_n=req.top_n,
        )

        return {
            "success": result["status"] == "completed",
            "status": result["status"],
            "started_at": result.get("started_at"),
            "completed_at": result.get("completed_at"),
            "summary": result.get("summary", {}),
            "recommendations": result.get("recommendations", []),
            "steps": [
                {
                    "step": s.get("step"),
                    "step_name": s.get("step_name"),
                }
                for s in result.get("steps", [])
            ],
        }

    except Exception as e:
        logger.error(f"流水线运行失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/pipeline/recommendations")
async def get_pipeline_recommendations(
    limit: int = Query(10, ge=1, le=50),
) -> dict:
    """
    获取最新的流水线推荐结果

    返回上一次运行的推荐结果
    """
    try:
        from selection.keyword_pipeline import keyword_pipeline

        if not keyword_pipeline.recommendations:
            return {
                "success": False,
                "message": "还没有运行过流水线，请先调用 /pipeline/run",
            }

        recommendations = [
            {
                "rank": i + 1,
                "keyword": rec.keyword,
                "opportunity_score": rec.opportunity_score,
                "final_score": round(rec.final_score, 1),
                "action": rec.action,
                "recommendation": rec.recommendation,
                "profit_margin": f"{rec.profit_analysis.profit_margin_pct:.1%}" if rec.profit_analysis else "N/A",
            }
            for i, rec in enumerate(keyword_pipeline.recommendations[:limit])
        ]

        return {
            "success": True,
            "count": len(recommendations),
            "recommendations": recommendations,
        }

    except Exception as e:
        logger.error(f"获取推荐失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))