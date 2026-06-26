# -*- coding: utf-8 -*-
"""
Ozon Seller API 路由 (基于官方文档 v3/v4)

P3.1: 所有真实写入口现已接入统一写入授权闸门：
- /api/ozon/stocks/update 需要明确授权
- /api/ozon/prices/update 需要明确授权
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
import logging

from app.services.ozon_api import OzonAPIClient, ozon_api_test
from app.services.ozon_category_metadata import OzonCategoryMetadataCache, DEFAULT_CACHE_DIR
from app.services.ozon_write_authorization_guard import (
    OzonWriteAuthorizationError,
    assert_ozon_write_authorized,
)

logger = logging.getLogger("ozon.api")

router = APIRouter(prefix="/api/ozon", tags=["ozon"])


def get_metadata_cache() -> OzonCategoryMetadataCache:
    """Get the metadata cache instance (singleton-like for tests to monkeypatch)."""
    return OzonCategoryMetadataCache(cache_dir=DEFAULT_CACHE_DIR)

# ─── 健康检查 ─────────────────────────────────

@router.get("/test")
async def test_ozon_api():
    """测试 Ozon API 连接"""
    return await ozon_api_test()


@router.get("/status")
async def ozon_status():
    """检查 API 配置状态"""
    client = OzonAPIClient()
    return {
        "configured": client.is_configured(),
        "client_id": (client.client_id[:6] + "****") if client.is_configured() else "未配置",
        "base_url": client.base_url,
    }


# ─── 订单列表 ─────────────────────────────────

class OrdersQuery(BaseModel):
    limit: int = Field(100, description="每页数量")
    offset: int = Field(0, description="偏移量")
    since_days: int = Field(7, description="查询天数")


@router.post("/orders")
async def get_orders(req: OrdersQuery):
    """
    获取 FBS 配送列表 (v4/posting/fbs/list)
    返回订单列表，包含 posting_number、status 等
    """
    client = OzonAPIClient()
    if not client.is_configured():
        raise HTTPException(status_code=400, detail="Ozon API未配置")

    result = await client.get_fbs_postings(
        limit=req.limit,
        offset=req.offset,
        since=client._days_ago(req.since_days),
    )
    if "error" in result:
        raise HTTPException(status_code=502, detail=result["error"])

    postings = result.get("result", {}).get("postings", [])
    return {"success": True, "total": len(postings), "postings": postings}


# ─── 物流详情 ─────────────────────────────────

class ShipmentQuery(BaseModel):
    posting_number: str = Field(..., description="配送单号")


@router.post("/shipments")
async def get_shipment(req: ShipmentQuery):
    """
    获取配送物流详情 (v3/posting/fbs/get)
    包含真实物流轨迹！

    posting_number 从 /api/ozon/orders 获取
    """
    client = OzonAPIClient()
    if not client.is_configured():
        raise HTTPException(status_code=400, detail="Ozon API未配置")

    result = await client.get_fbs_posting(req.posting_number)
    if "error" in result:
        raise HTTPException(status_code=502, detail=result["error"])

    posting = result.get("result", {})
    return {
        "success": True,
        "posting_number": req.posting_number,
        "status": posting.get("status", ""),
        "shipment_date": posting.get("shipment_date", ""),
        "data": posting,
    }


# ─── 商品列表 ─────────────────────────────────

@router.get("/products")
async def get_products(limit: int = 100, visibility: str = "ALL"):
    """获取商品列表 (v3/product/list)"""
    client = OzonAPIClient()
    if not client.is_configured():
        raise HTTPException(status_code=400, detail="Ozon API未配置")

    result = await client.get_products(limit=limit, visibility=visibility)
    if "error" in result:
        raise HTTPException(status_code=502, detail=result["error"])
    return {"success": True, "data": result}


# ─── 卖家信息 ─────────────────────────────────

@router.get("/seller")
async def get_seller_info():
    """获取卖家信息 (v1/seller/info)"""
    client = OzonAPIClient()
    if not client.is_configured():
        raise HTTPException(status_code=400, detail="Ozon API未配置")

    result = await client.get_seller_info()
    if "error" in result:
        raise HTTPException(status_code=502, detail=result["error"])
    return {"success": True, "data": result}


# ─── 价格/库存更新 ─────────────────────────────

class PriceUpdate(BaseModel):
    sku: str = Field(..., min_length=1, max_length=100, description="商品SKU")
    price: float = Field(..., gt=0, description="价格")


class StockUpdate(BaseModel):
    sku: str = Field(..., min_length=1, max_length=100, description="商品SKU")
    stock: int = Field(..., ge=0, description="库存数量")


@router.post("/prices/update")
async def update_prices(items: list[PriceUpdate]) -> dict:
    """批量更新价格 (v1/product/import/prices)

    P3.1: 此接口现已接入统一写入授权闸门。
    所有价格写入必须获得明确授权，否则会被拒绝。
    """
    # P3.1: Check authorization before any real Ozon price write
    try:
        assert_ozon_write_authorized(
            action="price_update",
            operator_authorization=False,  # Default deny - no explicit authorization
            price_write_authorization=False,  # Default deny
            context={"sku_count": len(items)},
        )
    except OzonWriteAuthorizationError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "code": exc.code,
                "message": exc.message,
                "blockers": exc.blockers,
                "ozon_api_called": False,
                "price_write_performed": False,
                "items_rejected": len(items),
            },
        ) from exc

    # Authorization passed - proceed with Ozon API call
    client = OzonAPIClient()
    if not client.is_configured():
        raise HTTPException(status_code=400, detail="Ozon API未配置")

    prices = [{"sku": i.sku, "price": i.price} for i in items]
    result = await client.update_prices(prices)
    return {"success": True, "result": result}


@router.post("/stocks/update")
async def update_stocks(items: list[StockUpdate]) -> dict:
    """批量更新库存 (v1/product/import/stocks)

    P3.1: 此接口现已接入统一写入授权闸门。
    所有库存写入必须获得明确授权，否则会被拒绝。
    """
    # P3.1: Check authorization before any real Ozon stock write
    try:
        assert_ozon_write_authorized(
            action="stock_update",
            operator_authorization=False,  # Default deny - no explicit authorization
            stock_write_authorization=False,  # Default deny
            context={"sku_count": len(items)},
        )
    except OzonWriteAuthorizationError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "code": exc.code,
                "message": exc.message,
                "blockers": exc.blockers,
                "ozon_api_called": False,
                "stock_write_performed": False,
                "items_rejected": len(items),
            },
        ) from exc

    # Authorization passed - proceed with Ozon API call
    client = OzonAPIClient()
    if not client.is_configured():
        raise HTTPException(status_code=400, detail="Ozon API未配置")

    stocks = [{"sku": i.sku, "stock": i.stock} for i in items]
    result = await client.update_stocks(stocks)
    return {"success": True, "result": result}


# ─── 交易流水 ─────────────────────────────────

@router.get("/transactions")
async def get_transactions(days: int = 7, limit: int = 100):
    """获取配送交易流水 (v1/delivery/transactions)"""
    client = OzonAPIClient()
    if not client.is_configured():
        raise HTTPException(status_code=400, detail="Ozon API未配置")

    result = await client.get_delivery_transactions(limit=limit)
    return {"success": True, "data": result}


# ─── 仓库库存 ─────────────────────────────────

@router.get("/warehouse/stocks")
async def get_warehouse_stocks(warehouse_id: int = 0, limit: int = 1000):
    """获取仓库库存 (v4/product/info/stocks)"""
    client = OzonAPIClient()
    if not client.is_configured():
        raise HTTPException(status_code=400, detail="Ozon API未配置")

    result = await client.get_warehouse_stocks(warehouse_id=warehouse_id, limit=limit)
    return {"success": True, "data": result}


# ─── 搜索查询 API (通过 CDP) ───────────────────────────


class SearchQueriesRequest(BaseModel):
    text: str = Field("", description="搜索词筛选")
    limit: int = Field(100, ge=1, le=500)
    offset: int = Field(0, ge=0)
    sort_by: str = Field("count", description="排序字段: count, ord, gmv, ca")
    period: str = Field("days_7", description="时间周期: days_7, days_30, days_90")


@router.post("/search-queries")
async def get_search_queries(req: SearchQueriesRequest):
    """
    获取 Ozon 搜索查询数据 (通过 CDP)

    需要 Chrome 已登录 Ozon Seller。
    返回关键词的搜索量、转化率、竞争者数量等。
    """
    from app.services.ozon_api import OzonSellerInternalAPI

    api = OzonSellerInternalAPI()
    try:
        keywords = await api.get_search_queries(
            text=req.text,
            limit=req.limit,
            offset=req.offset,
            sort_by=req.sort_by,
            period=req.period,
        )
        return {
            "success": True,
            "count": len(keywords),
            "keywords": [
                {
                    "query": kw.query,
                    "search_count": kw.search_count,
                    "orders": kw.orders,
                    "revenue_rub": kw.revenue_rub,
                    "avg_price_rub": kw.avg_price_rub,
                    "seller_count": kw.seller_count,
                    "conversion_rate": kw.conversion_rate,
                    "add_to_cart_rate": kw.add_to_cart_rate,
                    "no_action_rate": kw.no_action_rate,
                    "opportunity_score": kw.opportunity_score,
                }
                for kw in keywords
            ]
        }
    except Exception as e:
        logger.error(f"搜索查询失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await api.close()


@router.get("/category-groups")
async def get_category_groups():
    """
    获取 Ozon 品类分组列表 (通过 CDP)

    需要 Chrome 已登录 Ozon Seller。
    """
    from app.services.ozon_api import OzonSellerInternalAPI

    api = OzonSellerInternalAPI()
    try:
        groups = await api.get_category_groups()
        return {"success": True, "groups": groups}
    except Exception as e:
        logger.error(f"品类分组获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await api.close()


# ─── 竞品搜索 API ───────────────────────────

class CompetitorSearchRequest(BaseModel):
    keyword: str = Field(..., description="搜索关键词（俄语）")
    max_products: int = Field(30, ge=1, le=100)


@router.post("/search-competitors")
async def search_ozon_competitors_api(req: CompetitorSearchRequest):
    """
    搜索 Ozon 竞品 (通过 CDP)

    在 Ozon.ru 上搜索关键词，返回竞品列表。
    需要 Chrome 已启动。
    """
    from app.services.ozon_ai_scraper import search_ozon_competitors

    try:
        result = await search_ozon_competitors(
            keyword_ru=req.keyword,
            max_products=req.max_products,
        )

        if result.get("success"):
            return {
                "success": True,
                "keyword_ru_used": result.get("keyword_ru_used", req.keyword),
                "translation_applied": result.get("translation_applied", False),
                "competitor_count": result.get("competitor_count", 0),
                "competitors": result.get("competitors", []),
                "stats": result.get("stats", {}),
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "搜索失败"),
                "needs_ozon_login": result.get("needs_ozon_login", False),
            }
    except Exception as e:
        logger.error(f"竞品搜索失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── Category Metadata Cache ───────────────────────────────────────


class CategoryMetadataRefreshRequest(BaseModel):
    description_category_id: int = Field(..., description="Ozon description category ID")
    type_id: int = Field(..., description="Ozon product type ID")
    language: str = Field("RU", description="Language: RU, EN, CN")


@router.get("/category-tree/cache")
async def get_category_tree_cache():
    """
    Get cached Ozon category tree.

    Returns 404 if cache not found.
    """
    cache = get_metadata_cache()
    tree = cache.load_category_tree()
    if tree is None:
        raise HTTPException(
            status_code=404,
            detail="Category tree cache not found. Call POST /category-tree/cache/refresh first.",
        )
    return tree


@router.post("/category-tree/cache/refresh")
async def refresh_category_tree_cache():
    """
    Refresh and cache Ozon category tree from API.

    Returns the cached tree metadata.
    """
    cache = get_metadata_cache()
    try:
        tree = await cache.refresh_category_tree()
        return tree
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to refresh category tree: {e}")
        raise HTTPException(status_code=502, detail=f"Failed to refresh category tree: {e}")


@router.get("/category-metadata/cache")
async def get_category_metadata_cache(
    description_category_id: int,
    type_id: int,
):
    """
    Get cached category metadata.

    Returns 404 if cache not found.
    """
    cache = get_metadata_cache()
    metadata = cache.load(description_category_id, type_id)
    if metadata is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Category metadata cache not found for category_id={description_category_id}, "
                f"type_id={type_id}. Call POST /category-metadata/cache/refresh first."
            ),
        )
    return metadata


@router.post("/category-metadata/cache/refresh")
async def refresh_category_metadata_cache(req: CategoryMetadataRefreshRequest):
    """
    Refresh and cache category metadata from API.

    Returns the cached metadata.
    """
    cache = get_metadata_cache()
    try:
        metadata = await cache.refresh(
            description_category_id=req.description_category_id,
            type_id=req.type_id,
            language=req.language,
        )
        return metadata
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to refresh category metadata: {e}")
        raise HTTPException(status_code=502, detail=f"Failed to refresh category metadata: {e}")
