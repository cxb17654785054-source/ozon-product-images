from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.product import Product

router = APIRouter(prefix="/api/products", tags=["products"])


class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=1, max_length=100, description="SKU编码")
    title_ru: str = Field("", description="俄语标题")
    title_cn: str = Field("", description="中文标题")
    category: str = Field("default", description="类目")
    purchase_price_cny: float = Field(0, ge=0, le=100000, description="采购价")
    weight_g: float = Field(100, ge=1, le=50000, description="重量(克)")
    profit_strategy: str = Field("profit", description="利润策略")
    source_url: str = Field("", description="货源链接")


class ProductUpdate(BaseModel):
    title_ru: str = None
    title_cn: str = None
    purchase_price_cny: float = None
    weight_g: float = None
    current_price_rub: float = None
    profit_strategy: str = None
    category: str = None


@router.get("/")
async def list_products(db: AsyncSession = Depends(get_db)):
    """获取产品列表"""
    result = await db.execute(select(Product).order_by(Product.updated_at.desc()).limit(100))
    products = result.scalars().all()
    return {
        "success": True,
        "data": [
            {
                "id": p.id,
                "sku": p.sku,
                "title_ru": p.title_ru,
                "title_cn": p.title_cn,
                "category": p.category,
                "purchase_price_cny": p.purchase_price_cny,
                "weight_g": p.weight_g,
                "current_price_rub": p.current_price_rub,
                "suggested_price_rub": p.suggested_price_rub,
                "profit_strategy": p.profit_strategy,
                "is_listed": p.is_listed,
                "listing_status": p.listing_status,
                "ozon_product_id": p.ozon_product_id,
                "created_at": p.created_at.isoformat() if p.created_at else None,
                "updated_at": p.updated_at.isoformat() if p.updated_at else None,
            }
            for p in products
        ],
        "count": len(products),
    }


@router.get("/{product_id}")
async def get_product(product_id: int, db: AsyncSession = Depends(get_db)):
    """获取单个产品详情"""
    result = await db.execute(select(Product).where(Product.id == product_id))
    p = result.scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=404, detail="产品不存在")
    return {"success": True, "data": p}


@router.post("/")
async def create_product(req: ProductCreate, db: AsyncSession = Depends(get_db)):
    """创建新产品"""
    existing = await db.execute(select(Product).where(Product.sku == req.sku))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail=f"SKU {req.sku} 已存在")

    product = Product(
        sku=req.sku,
        title_ru=req.title_ru,
        title_cn=req.title_cn,
        category=req.category,
        purchase_price_cny=req.purchase_price_cny,
        weight_g=req.weight_g,
        profit_strategy=req.profit_strategy,
        source_url=req.source_url,
    )
    db.add(product)
    await db.commit()
    await db.refresh(product)
    return {"success": True, "data": {"id": product.id, "sku": product.sku}}


@router.put("/{product_id}")
async def update_product(product_id: int, req: ProductUpdate, db: AsyncSession = Depends(get_db)):
    """更新产品信息"""
    result = await db.execute(select(Product).where(Product.id == product_id))
    p = result.scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=404, detail="产品不存在")

    update_data = req.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if value is not None:
            setattr(p, field, value)
    p.updated_at = datetime.now()
    await db.commit()
    return {"success": True, "message": f"已更新 {p.sku}"}


@router.delete("/{product_id}")
async def delete_product(product_id: int, db: AsyncSession = Depends(get_db)):
    """删除产品"""
    result = await db.execute(select(Product).where(Product.id == product_id))
    p = result.scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=404, detail="产品不存在")
    await db.delete(p)
    await db.commit()
    return {"success": True, "message": f"已删除 {p.sku}"}
