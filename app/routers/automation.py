# -*- coding: utf-8 -*-
"""
自动化运营 API 路由
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List

router = APIRouter(prefix="/api/automation", tags=["automation"])


class ReviewAnalysisRequest(BaseModel):
    review_text: str = Field(..., description="俄语评论文本")


class BatchReviewRequest(BaseModel):
    reviews: list[str] = Field(..., description="评论列表", max_length=50)


class AdOptimizeRequest(BaseModel):
    """广告优化请求"""
    campaign_ids: List[str] = Field(default_factory=list, description="广告活动ID列表")
    auto_apply: bool = Field(False, description="是否自动应用优化建议")


# ─── 广告优化 API ─────────────────────────────────────────

@router.get("/ad/performance")
async def get_ad_performance() -> dict:
    """获取广告绩效数据"""
    try:
        from app.services.ad_optimizer import ad_optimizer

        performance = await ad_optimizer.get_performance_report()

        return {
            "success": True,
            "data": performance,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ad/optimize")
async def optimize_ads(req: AdOptimizeRequest = None) -> dict:
    """执行广告优化"""
    try:
        from app.services.ad_optimizer import ad_optimizer

        if req is None:
            req = AdOptimizeRequest()

        result = await ad_optimizer.run_optimization(
            campaign_ids=req.campaign_ids if req.campaign_ids else None,
            auto_apply=req.auto_apply,
        )

        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ad/suggestions")
async def get_ad_suggestions() -> dict:
    """获取广告优化建议"""
    try:
        from app.services.ad_optimizer import ad_optimizer

        suggestions = await ad_optimizer.get_optimization_suggestions()

        return {
            "success": True,
            "count": len(suggestions),
            "data": suggestions,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 评论分析 API ─────────────────────────────────────────


@router.post("/review/analyze")
async def analyze_review(req: ReviewAnalysisRequest) -> dict:
    """分析单条评论"""
    try:
        from selection.extended_scorer import AutoReviewReplier

        replier = AutoReviewReplier()
        result = replier.process_review(req.review_text)

        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/review/analyze/batch")
async def batch_analyze_reviews(req: BatchReviewRequest) -> dict:
    """批量分析评论"""
    try:
        from selection.extended_scorer import AutoReviewReplier

        replier = AutoReviewReplier()
        results = replier.batch_process(req.reviews)

        # 统计
        stats = {
            "total": len(results),
            "positive": sum(1 for r in results if r["analysis"]["sentiment"] == "positive"),
            "negative": sum(1 for r in results if r["analysis"]["sentiment"] == "negative"),
            "neutral": sum(1 for r in results if r["analysis"]["sentiment"] == "neutral"),
            "high_urgency": sum(1 for r in results if r["analysis"]["urgency"] == "high"),
        }

        return {
            "success": True,
            "stats": stats,
            "data": results,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/data-sources")
async def get_data_sources() -> dict:
    """获取可用数据源列表"""
    try:
        from data.connectors.extended_sources import DATA_SOURCES

        return {
            "success": True,
            "data": [
                {
                    "id": source_id,
                    "name": config["name"],
                    "type": config["type"],
                    "priority": config["priority"],
                    "fields": config["fields"],
                }
                for source_id, config in DATA_SOURCES.items()
            ],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/extended-score/weights")
async def get_extended_weights() -> dict:
    """获取扩展评分权重"""
    try:
        from selection.extended_scorer import EXTENDED_SCORING_WEIGHTS

        return {
            "success": True,
            "data": EXTENDED_SCORING_WEIGHTS,
            "dimensions": 10,
            "note": "10维评分：7维基础 + 3维扩展（竞争强度、季节性、品牌潜力）",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/cache/stats")
async def get_cache_stats() -> dict:
    """获取缓存统计"""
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


@router.post("/cache/clear")
async def clear_cache() -> dict:
    """清空缓存"""
    try:
        from data.cache.cache_layer import get_cache

        cache = get_cache()
        cache.clear()

        return {
            "success": True,
            "message": "缓存已清空",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
