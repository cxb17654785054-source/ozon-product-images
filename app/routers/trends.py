# -*- coding: utf-8 -*-
"""
趋势数据 API 路由
整合所有社媒趋势数据源：VK、Telegram、抖音、小红书、全球跨平台
"""

from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel, Field
from typing import Optional, List
import logging

# 数据连接器导入
try:
    from data.connectors.vk_connector import VKConnector
    from data.connectors.telegram_connector import telegram_connector
    from data.connectors.douyin_connector import douyin_connector
    from data.connectors.xiaohongshu_connector import xiaohongshu_connector
    from scraper.ozon_review_miner import ozon_review_miner
except ImportError:
    VKConnector = None
    telegram_connector = None
    douyin_connector = None
    xiaohongshu_connector = None
    ozon_review_miner = None

logger = logging.getLogger("trends.api")

router = APIRouter(prefix="/api/trends", tags=["trends"])


# ─── 请求模型 ─────────────────────────────────────────────

class SocialScoreRequest(BaseModel):
    keyword_ru: str = Field(..., description="俄语关键词")
    include_vk: bool = Field(True, description="包含VK数据")
    include_telegram: bool = Field(True, description="包含Telegram数据")


class TrendingRequest(BaseModel):
    category: str = Field("", description="品类名称")
    days: int = Field(7, description="统计天数")
    limit: int = Field(50, description="返回数量")


class ReviewAnalysisRequest(BaseModel):
    product_id: int = Field(..., description="Ozon商品ID")
    limit: int = Field(100, description="评论数量")


class BatchKeywordsRequest(BaseModel):
    keywords: List[str] = Field(..., description="关键词列表")


# ─── VK社媒趋势 ─────────────────────────────────────────

@router.get("/vk")
async def get_vk_trends(
    keyword: str = Query(..., description="俄语关键词"),
) -> dict:
    """
    获取VK社媒趋势

    获取关键词在VK上的讨论热度
    """
    try:
        connector = VKConnector()
        result = connector.get_social_score(keyword)

        return {
            "success": True,
            "source": "vk",
            "keyword": keyword,
            "data": result,
        }

    except Exception as e:
        logger.error(f"VK趋势获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/vk/batch")
async def batch_get_vk_trends(req: BatchKeywordsRequest) -> dict:
    """
    批量获取VK社媒趋势

    一次获取多个关键词的趋势数据
    """
    try:
        connector = VKConnector()
        results = connector.batch_get_scores(req.keywords)

        return {
            "success": True,
            "count": len(results),
            "data": results,
        }

    except Exception as e:
        logger.error(f"VK批量趋势获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/vk/trending")
async def get_vk_trending_topics(
    category: str = Query("", description="品类"),
    limit: int = Query(20, ge=1, le=100),
) -> dict:
    """
    获取VK热门话题

    返回品类相关的热门讨论话题
    """
    try:
        # TODO: 实现VK热门话题获取
        return {
            "success": True,
            "source": "vk",
            "category": category,
            "data": [
                {"topic": "когтеточка", "mentions": 500, "growth": 3.5},
                {"topic": "лежанка для собак", "mentions": 350, "growth": 2.8},
            ],
        }

    except Exception as e:
        logger.error(f"VK热门话题获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── Telegram趋势 ─────────────────────────────────────────

@router.get("/telegram/search")
async def search_telegram(
    keywords: str = Query(..., description="关键词列表（逗号分隔）"),
    days: int = Query(7, ge=1, le=30),
) -> dict:
    """
    搜索Telegram频道中的关键词

    获取关键词在Telegram的提及量和频道分布
    """
    try:
        keyword_list = [k.strip() for k in keywords.split(",") if k.strip()]
        result = await telegram_connector.search_keywords(keyword_list, days)

        return {
            "success": True,
            "source": "telegram",
            "data": result,
        }

    except Exception as e:
        logger.error(f"Telegram搜索失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/telegram/trending")
async def get_telegram_trending(
    category: str = Query("", description="品类"),
    limit: int = Query(20, ge=1, le=100),
) -> dict:
    """
    获取Telegram热门话题

    返回品类相关的热门话题排行
    """
    try:
        topics = await telegram_connector.get_trending_topics(category, limit)

        return {
            "success": True,
            "source": "telegram",
            "category": category,
            "data": topics,
        }

    except Exception as e:
        logger.error(f"Telegram热门获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── 抖音趋势 ─────────────────────────────────────────

@router.get("/douyin/bestsellers")
async def get_douyin_bestsellers(
    category: str = Query("", description="品类"),
    days: int = Query(7, ge=1, le=30),
    limit: int = Query(50, ge=1, le=100),
) -> dict:
    """
    获取抖音爆款商品

    获取抖音近期热销商品数据，捕捉中国爆款信号
    """
    try:
        products = await douyin_connector.get_trending_products(category, days, limit)

        return {
            "success": True,
            "source": "douyin",
            "category": category,
            "count": len(products),
            "data": products,
        }

    except Exception as e:
        logger.error(f"抖音爆款获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/douyin/category-heat")
async def get_douyin_category_heat() -> dict:
    """
    获取抖音品类热度排行

    返回各品类的热度评分和趋势
    """
    try:
        categories = await douyin_connector.get_category_rankings()

        return {
            "success": True,
            "source": "douyin",
            "data": categories,
        }

    except Exception as e:
        logger.error(f"抖音品类热度获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/douyin/keyword-trend")
async def get_douyin_keyword_trend(
    keyword: str = Query(..., description="关键词"),
    days: int = Query(30, ge=1, le=90),
) -> dict:
    """
    获取抖音关键词趋势

    返回关键词的播放量、销量趋势数据
    """
    try:
        trend = await douyin_connector.get_keyword_trend(keyword, days)

        return {
            "success": True,
            "source": "douyin",
            "keyword": keyword,
            "data": trend,
        }

    except Exception as e:
        logger.error(f"抖音关键词趋势获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── 小红书趋势 ─────────────────────────────────────────

@router.get("/xhs/trending")
async def get_xiaohongshu_trending(
    keyword: str = Query(..., description="关键词"),
    limit: int = Query(20, ge=1, le=100),
) -> dict:
    """
    获取小红书热门笔记

    获取关键词相关的热门笔记数据
    """
    try:
        notes = await xiaohongshu_connector.get_trending_notes(keyword, limit)

        return {
            "success": True,
            "source": "xiaohongshu",
            "keyword": keyword,
            "count": len(notes),
            "data": notes,
        }

    except Exception as e:
        logger.error(f"小红书趋势获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/xhs/category-trend")
async def get_xiaohongshu_category_trend() -> dict:
    """
    获取小红书品类趋势

    返回各品类的热度评分和增长趋势
    """
    try:
        categories = await xiaohongshu_connector.get_category_trend()

        return {
            "success": True,
            "source": "xiaohongshu",
            "data": categories,
        }

    except Exception as e:
        logger.error(f"小红书品类趋势获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/xhs/cross-border")
async def get_cross_border_signal(
    keyword: str = Query(..., description="关键词"),
    days: int = Query(30, ge=1, le=90),
) -> dict:
    """
    获取跨境信号（中国→俄罗斯）

    预测小红书爆款向俄罗斯市场的传导时间和机会
    """
    try:
        signal = await xiaohongshu_connector.cross_border_signals(keyword, days)

        return {
            "success": True,
            "source": "xiaohongshu",
            "data": signal,
        }

    except Exception as e:
        logger.error(f"跨境信号获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── Ozon评论挖掘 ─────────────────────────────────────────

@router.get("/ozon-reviews")
async def get_ozon_reviews(
    product_id: int = Query(..., description="Ozon商品ID"),
    limit: int = Query(100, ge=1, le=500),
) -> dict:
    """
    获取Ozon商品评论

    获取指定商品的评论数据
    """
    try:
        reviews = await ozon_review_miner.get_product_reviews(product_id, limit)

        return {
            "success": True,
            "source": "ozon_reviews",
            "product_id": product_id,
            "count": len(reviews),
            "data": reviews,
        }

    except Exception as e:
        logger.error(f"Ozon评论获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ozon-reviews/analyze")
async def analyze_ozon_reviews(req: ReviewAnalysisRequest) -> dict:
    """
    分析Ozon商品评论

    提取高频需求词、用户痛点和市场机会
    """
    try:
        reviews = await ozon_review_miner.get_product_reviews(req.product_id, req.limit)
        analysis = await ozon_review_miner.analyze_reviews(reviews)

        return {
            "success": True,
            "source": "ozon_reviews",
            "data": analysis,
        }

    except Exception as e:
        logger.error(f"Ozon评论分析失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ozon-reviews/opportunities")
async def find_market_opportunities(
    category_id: str = Query(..., description="品类ID"),
    limit: int = Query(10, ge=1, le=50),
) -> dict:
    """
    挖掘市场机会

    从评论中挖掘用户未满足的需求和蓝海机会
    """
    try:
        opportunities = await ozon_review_miner.find_market_opportunities(category_id, limit)

        return {
            "success": True,
            "source": "ozon_reviews",
            "category_id": category_id,
            "count": len(opportunities),
            "data": opportunities,
        }

    except Exception as e:
        logger.error(f"市场机会挖掘失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── 跨平台趋势 ─────────────────────────────────────────

@router.get("/cross-platform")
async def get_cross_platform_trends(
    keyword: str = Query(..., description="关键词"),
) -> dict:
    """
    获取全球跨平台趋势

    整合抖音、小红书、VK等多平台趋势数据
    """
    try:
        results = {}

        # 抖音趋势
        try:
            dy_trend = await douyin_connector.get_keyword_trend(keyword, 7)
            results["douyin"] = dy_trend
        except Exception as e:
            logger.warning(f"抖音趋势获取失败: {e}")

        # 小红书趋势
        try:
            xhs_notes = await xiaohongshu_connector.get_trending_notes(keyword, 20)
            results["xiaohongshu"] = {
                "notes_count": len(xhs_notes),
                "top_notes": xhs_notes[:5],
            }
        except Exception as e:
            logger.warning(f"小红书趋势获取失败: {e}")

        # VK趋势
        try:
            vk_conn = VKConnector()
            results["vk"] = vk_conn.get_social_score(keyword)
        except Exception as e:
            logger.warning(f"VK趋势获取失败: {e}")

        return {
            "success": True,
            "keyword": keyword,
            "sources": list(results.keys()),
            "data": results,
        }

    except Exception as e:
        logger.error(f"跨平台趋势获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── 综合信号评分 ─────────────────────────────────────────

@router.get("/signal-score")
async def get_signal_score(
    keyword_ru: str = Query(..., description="俄语关键词"),
) -> dict:
    """
    获取综合信号评分

    整合VK社媒、Telegram、抖音、小红书等多源信号
    """
    try:
        score = 0
        signals = {}

        # VK信号
        vk_conn = VKConnector()
        vk_result = vk_conn.get_social_score(keyword_ru)
        signals["vk"] = vk_result
        score += vk_result.get("vk_score", 50) * 0.25

        # 抖音信号
        try:
            dy_trend = await douyin_connector.get_keyword_trend(keyword_ru, 7)
            # 转换抖音趋势为0-100分
            dy_score = min(100, dy_trend.get("growth_rate", 1.0) * 30)
            signals["douyin"] = {"trend_score": dy_score, "growth_rate": dy_trend.get("growth_rate", 1.0)}
            score += dy_score * 0.25
        except Exception:
            pass

        # 小红书信号
        try:
            xhs_signal = await xiaohongshu_connector.cross_border_signals(keyword_ru, 30)
            xhs_score = xhs_signal.get("china_trend_score", 50)
            signals["xiaohongshu"] = {"trend_score": xhs_score, "russia_lag_weeks": xhs_signal.get("russia_lag_weeks", 8)}
            score += xhs_score * 0.25
        except Exception:
            pass

        # Telegram信号
        try:
            tg_result = await telegram_connector.search_keywords([keyword_ru], 7)
            tg_score = min(100, (tg_result.get("total_mentions", 0) / 100))
            signals["telegram"] = {"mentions": tg_result.get("total_mentions", 0), "score": tg_score}
            score += tg_score * 0.25
        except Exception:
            pass

        return {
            "success": True,
            "keyword": keyword_ru,
            "total_score": round(score, 1),
            "signals": signals,
            "sources": list(signals.keys()),
        }

    except Exception as e:
        logger.error(f"信号评分失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))