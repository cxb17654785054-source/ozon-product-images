"""
上架前亏损防控系统
核心：确保所有上架商品利润率 ≥ 20%，拒绝任何亏损风险商品
"""
import asyncio
from dataclasses import dataclass, field
from typing import Optional
from app.config import settings
from app.services.cel_rates import calculate_cel_logistics
from app.services.ozon_api import OzonAPIClient


@dataclass
class CostBreakdown:
    """全链路成本明细"""
    purchase_cny: float
    domestic_shipping_cny: float
    logistics_cny: float
    packaging_cny: float
    return_cost_cny: float
    total_cost_cny: float
    total_cost_rub: float
    commission_rub: float
    exchange_loss_rub: float
    all_in_cost_rub: float  # 含佣金+汇率损耗的完全成本


@dataclass
class ValidationResult:
    """亏损防控验证结果"""
    passed: bool
    verdict: str  # approved | warning | rejected
    total_cost_cny: float
    total_cost_rub: float
    all_in_cost_rub: float
    min_profitable_price_rub: float
    min_margin_rate: float  # 最低要求利润率
    actual_margin_rate: float  # 实际利润率
    margin_rub: float
    competitor_count: int
    market_price_range: dict
    rejection_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cost_breakdown: Optional[CostBreakdown] = None


class PreListingValidator:
    """
    上架前亏损防控验证器

    验证规则：
    1. 全成本计算：采购 + 国内运费 + 物流 + 包装 + 退货损耗 + 佣金 + 汇率损耗
    2. 利润率 < 20% → 拒绝 (rejected)
    3. 利润率 20-30% → 警告 (warning) 但仍可上架
    4. 利润率 > 30% → 通过 (approved)
    5. 价格 < 成本×1.1 → 拒绝 (价格过低)
    6. 价格 > 市场均价×2 → 警告 (价格过高，竞争力弱)
    7. 竞品数量 > 200 → 降分处理
    """

    def __init__(self):
        self.min_margin_rate = 0.20   # 最低20%利润率
        self.warn_margin_rate = 0.30  # 30%以上无警告
        self.max_competitors = 200     # 竞品数量上限
        self.ozon = OzonAPIClient()

    async def validate(
        self,
        product_name: str,
        purchase_price_cny: float,
        weight_g: float,
        proposed_price_rub: float,
        category: str = "default",
        length_cm: float = 0,
        width_cm: float = 0,
        height_cm: float = 0,
    ) -> ValidationResult:
        """
        执行上架前亏损防控验证

        Returns ValidationResult
        """
        rejection_reasons = []
        warnings = []

        # 1. 全链路成本计算
        cost = self._calculate_all_in_cost(
            purchase_price_cny, weight_g, category,
            length_cm, width_cm, height_cm
        )

        # 2. 最低盈利售价
        min_profitable_price = self._calc_min_profitable_price(cost, category)

        # 3. 实际利润率
        actual_margin_rate = (proposed_price_rub - cost.all_in_cost_rub) / proposed_price_rub if proposed_price_rub > 0 else -1
        margin_rub = proposed_price_rub - cost.all_in_cost_rub

        # 4. 市场竞品数据
        competitor_count, market_range = await self._fetch_market_data(product_name, category)

        # 5. 规则判定
        # 规则1：利润率 < 20% 拒绝
        if actual_margin_rate < self.min_margin_rate:
            rejection_reasons.append(
                f"利润率 {actual_margin_rate*100:.1f}% < {self.min_margin_rate*100:.0f}% 最低要求，拒绝上架"
            )

        # 规则2：售价低于成本×1.1 拒绝
        cost_floor = cost.total_cost_rub * 1.1
        if proposed_price_rub < cost_floor:
            rejection_reasons.append(
                f"售价 ₽{proposed_price_rub:,.0f} < 成本×1.1 最低价 ₽{cost_floor:,.0f}，价格过低拒绝"
            )

        # 规则3：利润率 20-30% 警告
        if self.min_margin_rate <= actual_margin_rate < self.warn_margin_rate:
            warnings.append(
                f"利润率 {actual_margin_rate*100:.1f}% 处于临界区，建议提升至30%以上"
            )

        # 规则4：售价高于市场均价×2 警告
        if market_range.get("avg_price"):
            market_avg = market_range["avg_price"]
            if proposed_price_rub > market_avg * 2:
                warnings.append(
                    f"售价 ₽{proposed_price_rub:,.0f} 超过市场均价 ₽{market_avg:,.0f} 的2倍，价格偏高竞争力弱"
                )

        # 规则5：竞品过多警告
        if competitor_count > self.max_competitors:
            warnings.append(
                f"该类目已有 {competitor_count}+ 个竞品，市场已饱和，上架难度大"
            )

        # 规则6：价格远超市场也警告
        if market_range.get("max_price") and proposed_price_rub > market_range["max_price"] * 3:
            warnings.append(
                f"售价远超市场最高价 ₽{market_range['max_price']:,.0f}，几乎无竞争力"
            )

        # 最终判定
        if rejection_reasons:
            verdict = "rejected"
            passed = False
        elif warnings:
            verdict = "warning"
            passed = True
        else:
            verdict = "approved"
            passed = True

        return ValidationResult(
            passed=passed,
            verdict=verdict,
            total_cost_cny=cost.total_cost_cny,
            total_cost_rub=cost.total_cost_rub,
            all_in_cost_rub=cost.all_in_cost_rub,
            min_profitable_price_rub=min_profitable_price,
            min_margin_rate=self.min_margin_rate,
            actual_margin_rate=actual_margin_rate,
            margin_rub=margin_rub,
            competitor_count=competitor_count,
            market_price_range=market_range,
            rejection_reasons=rejection_reasons,
            warnings=warnings,
            cost_breakdown=cost,
        )

    def _calculate_all_in_cost(
        self,
        purchase_price_cny: float,
        weight_g: float,
        category: str,
        length_cm: float = 0,
        width_cm: float = 0,
        height_cm: float = 0,
    ) -> CostBreakdown:
        """全链路成本精算（同步版本）"""
        domestic = settings.default_domestic_shipping_cny
        packaging = settings.default_packaging_cost_cny
        cny_to_rub = settings.default_exchange_rate_cny_rub
        ret_rate = settings.default_return_rate
        exc_loss = settings.default_exchange_loss
        commission_rate = settings.ozon_commission_rates.get(category, settings.ozon_commission_rates["default"])

        # 估算物流（基于采购价+运费估算合理售价）
        estimated_price = (purchase_price_cny + domestic + packaging) * cny_to_rub * 2.0
        cel = calculate_cel_logistics(weight_g, estimated_price, settings.cel_default_channel, length_cm, width_cm, height_cm)
        logistics_cny = cel["logistics_cny"]

        # 基础成本
        total_cost_cny = purchase_price_cny + domestic + logistics_cny + packaging
        cost_with_returns_cny = total_cost_cny * (1 + ret_rate)
        total_cost_rub = cost_with_returns_cny * cny_to_rub

        # 含佣金+汇率损耗
        commission_rub = estimated_price * commission_rate
        exchange_loss_rub = total_cost_rub * exc_loss
        all_in_cost_rub = total_cost_rub + commission_rub + exchange_loss_rub

        return CostBreakdown(
            purchase_cny=purchase_price_cny,
            domestic_shipping_cny=domestic,
            logistics_cny=logistics_cny,
            packaging_cny=packaging,
            return_cost_cny=total_cost_cny * ret_rate,
            total_cost_cny=total_cost_cny,
            total_cost_rub=total_cost_rub,
            commission_rub=commission_rub,
            exchange_loss_rub=exchange_loss_rub,
            all_in_cost_rub=all_in_cost_rub,
        )

    def _calc_min_profitable_price(self, cost: CostBreakdown, category: str) -> float:
        """计算最低盈利售价（满足20%利润率）"""
        commission_rate = settings.ozon_commission_rates.get(category, settings.ozon_commission_rates["default"])
        target_margin = self.min_margin_rate
        # 售价 = 成本 / (1 - 佣金率 - 目标利润率)
        min_price = cost.total_cost_rub / (1 - commission_rate - target_margin)
        return round(min_price, 0)

    async def _fetch_market_data(self, product_name: str, category: str) -> tuple[int, dict]:
        """获取市场竞品数据和价格区间"""
        try:
            keywords = product_name[:40]  # 取前40字符作为关键词
            result = await self.ozon.search_competitors(keywords)
            if result and result.get("products"):
                products = result["products"]
                prices = [p.get("price", 0) for p in products if p.get("price", 0) > 0]
                if prices:
                    return len(products), {
                        "min_price": min(prices),
                        "max_price": max(prices),
                        "avg_price": sum(prices) / len(prices),
                    }
            return 0, {}
        except Exception:
            return 0, {}

    async def validate_batch(self, items: list[dict]) -> list[ValidationResult]:
        """批量验证"""
        results = []
        for item in items:
            result = await self.validate(
                product_name=item.get("product_name", ""),
                purchase_price_cny=item.get("purchase_price_cny", 0),
                weight_g=item.get("weight_g", 100),
                proposed_price_rub=item.get("proposed_price_rub", 0),
                category=item.get("category", "default"),
                length_cm=item.get("length_cm", 0),
                width_cm=item.get("width_cm", 0),
                height_cm=item.get("height_cm", 0),
            )
            results.append(result)
        return results


class RealTimeCostCalculator:
    """实时成本计算器 - 用于上架界面实时展示成本变化"""

    def __init__(self):
        self.validator = PreListingValidator()

    def calculate(
        self,
        purchase_price_cny: float,
        weight_g: float,
        proposed_price_rub: float,
        category: str = "default",
        length_cm: float = 0,
        width_cm: float = 0,
        height_cm: float = 0,
    ) -> dict:
        """同步实时计算成本分解"""
        cost = self.validator._calculate_all_in_cost(
            purchase_price_cny, weight_g, category, length_cm, width_cm, height_cm
        )
        commission_rate = settings.ozon_commission_rates.get(category, settings.ozon_commission_rates["default"])

        commission_rub = proposed_price_rub * commission_rate
        profit_rub = proposed_price_rub - cost.all_in_cost_rub - commission_rub
        margin_rate = profit_rub / proposed_price_rub if proposed_price_rub > 0 else 0

        return {
            "cost_breakdown": {
                "purchase_cny": round(cost.purchase_cny, 2),
                "domestic_shipping_cny": round(cost.domestic_shipping_cny, 2),
                "logistics_cny": round(cost.logistics_cny, 2),
                "packaging_cny": round(cost.packaging_cny, 2),
                "return_cost_cny": round(cost.return_cost_cny, 2),
                "total_cost_cny": round(cost.total_cost_cny, 2),
                "total_cost_rub": round(cost.total_cost_rub, 2),
                "commission_rub": round(commission_rub, 2),
                "exchange_loss_rub": round(cost.exchange_loss_rub, 2),
                "all_in_cost_rub": round(cost.all_in_cost_rub, 2),
            },
            "profit_analysis": {
                "selling_price_rub": proposed_price_rub,
                "profit_rub": round(profit_rub, 2),
                "margin_rate": round(margin_rate, 4),
                "margin_rate_pct": f"{margin_rate*100:.1f}%",
                "verdict": "approved" if margin_rate >= 0.20 else ("warning" if margin_rate >= 0.10 else "rejected"),
            },
            "commission_rate": f"{commission_rate*100:.0f}%",
            "exchange_rate": settings.default_exchange_rate_cny_rub,
        }


# 全局单例
loss_prevention_validator = PreListingValidator()
cost_calculator = RealTimeCostCalculator()