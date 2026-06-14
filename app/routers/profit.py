from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.services.profit_engine import calc_full_profit, reverse_pricing, calc_batch

router = APIRouter(prefix="/api/profit", tags=["profit"])


class ProfitRequest(BaseModel):
    purchase_price_cny: float = Field(..., gt=0, le=10000, description="1688采购价(元)")
    weight_g: float = Field(100, ge=0, le=50000, description="商品重量(克)")
    category: str = Field("default", min_length=1, max_length=50, description="Ozon类目")
    selling_price_rub: float = Field(0, ge=0, le=1000000, description="目标售价(卢布)，填0则自动计算建议价")
    domestic_shipping_cny: float = Field(None, ge=0, le=100, description="国内运费(元)")
    packaging_cost_cny: float = Field(None, ge=0, le=50, description="包装成本(元)")
    profit_strategy: str = Field("profit", description="利润策略: traffic/profit/premium")
    exchange_rate: float = Field(None, gt=0, le=100, description="汇率(CNY→RUB)")
    return_rate: float = Field(None, ge=0, le=1, description="退货率(小数)")
    length_cm: float = Field(0, ge=0, le=200, description="长(厘米)")
    width_cm: float = Field(0, ge=0, le=200, description="宽(厘米)")
    height_cm: float = Field(0, ge=0, le=200, description="高(厘米)")

    @field_validator('profit_strategy')
    @classmethod
    def validate_strategy(cls, v):
        if v not in ['traffic', 'profit', 'premium']:
            raise ValueError('利润策略必须是 traffic/profit/premium 之一')
        return v


class ReversePricingRequest(BaseModel):
    target_price_rub: float = Field(..., gt=0, le=1000000, description="Ozon目标售价(卢布)")
    purchase_price_cny: float = Field(..., gt=0, le=10000, description="1688采购价(元)")
    weight_g: float = Field(100, ge=0, le=50000, description="商品重量(克)")
    category: str = Field("default", min_length=1, max_length=50, description="Ozon类目")
    domestic_shipping_cny: float = Field(None, ge=0, le=100, description="国内运费(元)")
    packaging_cost_cny: float = Field(None, ge=0, le=50, description="包装成本(元)")
    exchange_rate: float = Field(None, gt=0, le=100, description="汇率")
    return_rate: float = Field(None, ge=0, le=1, description="退货率")


class BatchProfitRequest(BaseModel):
    products: list[dict] = Field(..., max_length=100, description="产品列表")


@router.post("/calculate")
async def calculate_profit(req: ProfitRequest):
    """全链路利润计算"""
    try:
        result = calc_full_profit(
            purchase_price_cny=req.purchase_price_cny,
            weight_g=req.weight_g,
            category=req.category,
            selling_price_rub=req.selling_price_rub,
            domestic_shipping_cny=req.domestic_shipping_cny,
            packaging_cost_cny=req.packaging_cost_cny,
            profit_strategy=req.profit_strategy,
            exchange_rate=req.exchange_rate,
            return_rate=req.return_rate,
            length_cm=req.length_cm,
            width_cm=req.width_cm,
            height_cm=req.height_cm,
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reverse")
async def reverse_price_check(req: ReversePricingRequest):
    """反推定价检查 — 给定售价判断是否盈利"""
    try:
        result = reverse_pricing(
            target_price_rub=req.target_price_rub,
            purchase_price_cny=req.purchase_price_cny,
            weight_g=req.weight_g,
            category=req.category,
            domestic_shipping_cny=req.domestic_shipping_cny,
            packaging_cost_cny=req.packaging_cost_cny,
            exchange_rate=req.exchange_rate,
            return_rate=req.return_rate,
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/batch")
async def batch_calculate(req: BatchProfitRequest):
    """批量利润计算"""
    try:
        results = calc_batch(req.products)
        return {"success": True, "data": results, "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
