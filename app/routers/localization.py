# -*- coding: utf-8 -*-
"""
俄语本地化 API 路由
提供商品标题优化、描述本地化、搜索词生成等AI功能
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import logging

from app.services.minimax_client import minimax_client

logger = logging.getLogger("localization.api")

router = APIRouter(prefix="/api/localization", tags=["localization"])


# ─── 请求模型 ─────────────────────────────────────────────

class TitleOptimizeRequest(BaseModel):
    """标题优化请求"""
    cn_title: str = Field(..., description="中文标题", min_length=1, max_length=500)
    category_ru: str = Field("", description="俄语品类名称")
    keywords: List[str] = Field(default_factory=list, description="目标关键词")
    max_length: int = Field(120, description="最大字符数", ge=30, le=200)


class DescriptionLocalizeRequest(BaseModel):
    """描述本地化请求"""
    cn_description: str = Field(..., description="中文描述", min_length=1)
    category: str = Field("", description="品类名称")
    style: str = Field("professional", description="风格: professional/casual/premium/simple")


class SearchTermsRequest(BaseModel):
    """搜索词生成请求"""
    seed_keywords: List[str] = Field(..., description="种子关键词", min_length=1)
    category_ru: str = Field("", description="俄语品类名称")
    count: int = Field(20, description="生成数量", ge=5, le=50)


class CategoryMatchRequest(BaseModel):
    """类目属性匹配请求"""
    product_name: str = Field(..., description="商品名称")
    category_name: str = Field(..., description="类目名称")
    available_attributes: Optional[Dict[str, List[str]]] = Field(None, description="可选属性")


class BatchProcessRequest(BaseModel):
    """批量处理请求"""
    items: List[Dict[str, Any]] = Field(..., description="待处理项目", max_length=20)
    process_type: str = Field("title", description="处理类型: title/description/search_terms")


class TranslateRequest(BaseModel):
    """翻译请求"""
    text: str = Field(..., description="待翻译文本")
    context: str = Field("", description="上下文")


# ─── API接口 ─────────────────────────────────────────────

@router.post("/title/optimize")
async def optimize_title(req: TitleOptimizeRequest) -> dict:
    """
    俄语标题SEO优化

    输入中文标题，输出优化后的俄语标题
    """
    try:
        result = await minimax_client.seo_optimize_title(
            cn_title=req.cn_title,
            category_ru=req.category_ru,
            keywords=req.keywords,
            max_length=req.max_length,
        )
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"标题优化失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/description/localize")
async def localize_description(req: DescriptionLocalizeRequest) -> dict:
    """
    商品描述本地化

    将中文描述转换为符合俄罗斯消费者习惯的俄语描述
    """
    try:
        result = await minimax_client.localize_description(
            cn_description=req.cn_description,
            category=req.category,
            style=req.style,
        )
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"描述本地化失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/search-terms/generate")
async def generate_search_terms(req: SearchTermsRequest) -> dict:
    """
    生成搜索词库

    基于种子关键词生成俄语搜索词
    """
    try:
        result = await minimax_client.generate_search_terms(
            seed_keywords=req.seed_keywords,
            category_ru=req.category_ru,
            count=req.count,
        )
        return {"success": True, "count": len(result), "data": result}
    except Exception as e:
        logger.error(f"搜索词生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/category/match")
async def match_category_attributes(req: CategoryMatchRequest) -> dict:
    """
    匹配Ozon类目属性

    根据商品名称自动匹配类目属性值
    """
    try:
        result = await minimax_client.match_category_attributes(
            product_name=req.product_name,
            category_name=req.category_name,
            available_attributes=req.available_attributes,
        )
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"类目匹配失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/translate")
async def translate_text(req: TranslateRequest) -> dict:
    """
    中译俄翻译

    简单的中俄翻译接口
    """
    try:
        result = await minimax_client.translate_to_russian(
            text=req.text,
            context=req.context,
        )
        return {
            "success": True,
            "data": {
                "original": req.text,
                "translated": result,
            }
        }
    except Exception as e:
        logger.error(f"翻译失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/batch/process")
async def batch_process(req: BatchProcessRequest) -> dict:
    """
    批量处理

    批量处理多个商品的本地化任务
    """
    try:
        results = []

        for item in req.items:
            try:
                if req.process_type == "title":
                    result = await minimax_client.seo_optimize_title(
                        cn_title=item.get("cn_title", ""),
                        category_ru=item.get("category_ru", ""),
                        keywords=item.get("keywords", []),
                    )
                elif req.process_type == "description":
                    result = await minimax_client.localize_description(
                        cn_description=item.get("cn_description", ""),
                        category=item.get("category", ""),
                        style=item.get("style", "professional"),
                    )
                elif req.process_type == "search_terms":
                    result = await minimax_client.generate_search_terms(
                        seed_keywords=item.get("seed_keywords", []),
                        category_ru=item.get("category_ru", ""),
                        count=item.get("count", 20),
                    )
                else:
                    result = {"error": f"未知处理类型: {req.process_type}"}

                results.append({"success": True, "data": result})

            except Exception as e:
                results.append({"success": False, "error": str(e)})

        success_count = sum(1 for r in results if r.get("success"))

        return {
            "success": True,
            "total": len(req.items),
            "processed": success_count,
            "failed": len(req.items) - success_count,
            "results": results,
        }

    except Exception as e:
        logger.error(f"批量处理失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def health_check():
    """健康检查"""
    return {
        "success": True,
        "service": "localization",
        "model": minimax_client.model,
        "api_url": minimax_client.api_url,
    }
