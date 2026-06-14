# -*- coding: utf-8 -*-
"""Loss Prevention API - 上架前亏损防控验证"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.services.loss_prevention import PreListingValidator, RealTimeCostCalculator

router = APIRouter(prefix="/api/loss-prevention", tags=["loss_prevention"])
validator = PreListingValidator()
calculator = RealTimeCostCalculator()


class ValidateRequest(BaseModel):
    product_name: str
    purchase_price_cny: float
    weight_g: float
    proposed_price_rub: float
    category: str = "default"
    length_cm: float = 0
    width_cm: float = 0
    height_cm: float = 0


class CostCalcRequest(BaseModel):
    purchase_price_cny: float
    weight_g: float
    proposed_price_rub: float
    category: str = "default"
    length_cm: float = 0
    width_cm: float = 0
    height_cm: float = 0


class BatchValidateRequest(BaseModel):
    items: list[dict]


@router.post("/validate")
async def validate_listing(req: ValidateRequest):
    """上架前亏损防控验证 - 返回详细分析结果"""
    result = await validator.validate(
        product_name=req.product_name,
        purchase_price_cny=req.purchase_price_cny,
        weight_g=req.weight_g,
        proposed_price_rub=req.proposed_price_rub,
        category=req.category,
        length_cm=req.length_cm,
        width_cm=req.width_cm,
        height_cm=req.height_cm,
    )
    return {
        "passed": result.passed,
        "verdict": result.verdict,
        "total_cost_cny": round(result.total_cost_cny, 2),
        "total_cost_rub": round(result.total_cost_rub, 2),
        "all_in_cost_rub": round(result.all_in_cost_rub, 2),
        "min_profitable_price_rub": round(result.min_profitable_price_rub, 0),
        "min_margin_rate": f"{result.min_margin_rate*100:.0f}%",
        "actual_margin_rate": f"{result.actual_margin_rate*100:.1f}%",
        "margin_rub": round(result.margin_rub, 2),
        "competitor_count": result.competitor_count,
        "market_price_range": result.market_price_range,
        "rejection_reasons": result.rejection_reasons,
        "warnings": result.warnings,
        "cost_breakdown": {
            "purchase_cny": round(result.cost_breakdown.purchase_cny, 2),
            "domestic_shipping_cny": round(result.cost_breakdown.domestic_shipping_cny, 2),
            "logistics_cny": round(result.cost_breakdown.logistics_cny, 2),
            "packaging_cny": round(result.cost_breakdown.packaging_cny, 2),
            "return_cost_cny": round(result.cost_breakdown.return_cost_cny, 2),
            "total_cost_cny": round(result.cost_breakdown.total_cost_cny, 2),
            "total_cost_rub": round(result.cost_breakdown.total_cost_rub, 2),
            "commission_rub": round(result.cost_breakdown.commission_rub, 2),
            "exchange_loss_rub": round(result.cost_breakdown.exchange_loss_rub, 2),
            "all_in_cost_rub": round(result.cost_breakdown.all_in_cost_rub, 2),
        } if result.cost_breakdown else None,
    }


@router.post("/cost-calculate")
async def calculate_cost(req: CostCalcRequest):
    """实时成本计算 - 上架界面实时展示用"""
    result = calculator.calculate(
        purchase_price_cny=req.purchase_price_cny,
        weight_g=req.weight_g,
        proposed_price_rub=req.proposed_price_rub,
        category=req.category,
        length_cm=req.length_cm,
        width_cm=req.width_cm,
        height_cm=req.height_cm,
    )
    return result


@router.post("/validate-batch")
async def batch_validate(req: BatchValidateRequest):
    """批量亏损防控验证"""
    results = await validator.validate_batch(req.items)
    return {
        "total": len(results),
        "passed": sum(1 for r in results if r.passed),
        "rejected": sum(1 for r in results if r.verdict == "rejected"),
        "warnings": sum(1 for r in results if r.verdict == "warning"),
        "results": [
            {
                "passed": r.passed,
                "verdict": r.verdict,
                "actual_margin_rate": f"{r.actual_margin_rate*100:.1f}%",
                "rejection_reasons": r.rejection_reasons,
                "warnings": r.warnings,
            }
            for r in results
        ],
    }