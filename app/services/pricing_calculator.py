# -*- coding: utf-8 -*-
"""
全链路定价计算器 V2
=====================================
整合所有成本项，确保上架前100%亏损防控

成本构成:
1. 采购成本 (1688采购价)
2. 国内头程运费 (1688仓库 → 国内集运仓)
3. 国际物流费 (CEL物流)
4. Ozon平台佣金 (按类目/价格区间)
5. 包装费用
6. 退货损耗 (预估)
7. 汇率损耗

数据来源:
- CEL定价表: CELL_pricing.xlsx
- Ozon佣金: ozon_commission.py (官方文档)
"""

import sys
import os
# 确保可以导入app模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import dataclass, field
from typing import Dict, Optional, List
from datetime import datetime
import random
import logging

from app.services.cel_rates import calculate_cel_logistics
from app.services.ozon_commission import calculate_commission
from app.services.exchange_rate_service import exchange_rate_service

logger = logging.getLogger("services.pricing_calculator")


@dataclass
class CostBreakdown:
    """成本分解"""
    # 采购成本
    purchase_cny: float = 0.0
    purchase_rub: float = 0.0

    # 国内头程
    domestic_shipping_cny: float = 0.0
    domestic_shipping_rub: float = 0.0

    # 国际物流
    logistics_cny: float = 0.0
    logistics_rub: float = 0.0
    logistics_channel: str = ""
    logistics_delivery_days: str = ""

    # 包装
    packaging_cny: float = 0.0
    packaging_rub: float = 0.0

    # 退货损耗
    return_loss_rate: float = 0.0
    return_loss_cny: float = 0.0
    return_loss_rub: float = 0.0

    # 汇率损耗
    exchange_loss_rate: float = 0.0
    exchange_loss_rub: float = 0.0

    # 平台佣金
    commission_rate: float = 0.0
    commission_rub: float = 0.0

    # 总成本
    total_cost_cny: float = 0.0
    total_cost_rub: float = 0.0
    all_in_cost_rub: float = 0.0  # 含佣金的总成本


@dataclass
class PricingResult:
    """定价结果"""
    # 成本分解
    cost: CostBreakdown = field(default_factory=CostBreakdown)

    # 定价信息
    selling_price_rub: float = 0.0
    suggested_price_rub: float = 0.0
    min_profitable_price_rub: float = 0.0

    # 利润分析
    profit_rub: float = 0.0
    profit_cny: float = 0.0
    profit_rate: float = 0.0
    margin_rate: float = 0.0  # 利润率 = 利润/售价

    # 判定
    verdict: str = ""  # approved, warning, rejected
    verdict_label: str = ""
    rejection_reasons: List[str] = field(default_factory=list)

    # 元数据
    category: str = ""
    category_matched: str = ""
    exchange_rate: float = 12.5
    exchange_rate_source: str = "default"  # 数据来源
    exchange_rate_confidence: str = "low"  # 可信度
    calculated_at: str = ""


class PricingCalculator:
    """
    全链路定价计算器 V3

    改进点:
    1. 实时汇率获取 (多数据源+缓存)
    2. 国内头程按重量计算
    3. 包装费按重量计算
    4. 退货率按品类动态计算
    5. 数据置信度标注

    使用方法:
        calc = PricingCalculator()
        result = calc.calculate(
            purchase_price_cny=20,
            weight_g=500,
            selling_price_rub=800,
            category="猫抓板",
        )
        print(f"利润率: {result.margin_rate*100:.1f}%")
        print(f"汇率来源: {result.exchange_rate_source}")
        print(f"数据可信度: {result.exchange_rate_confidence}")
    """

    # 默认参数（仅在实时数据不可用时使用）
    DEFAULT_EXCHANGE_RATE = 12.5  # CNY → RUB
    DEFAULT_RETURN_RATE = 0.05  # 退货率 5%
    DEFAULT_EXCHANGE_LOSS = 0.02  # 汇率损耗 2%
    MIN_PROFIT_RATE = 0.15  # 最低利润率 15%
    TARGET_PROFIT_RATE = 0.25  # 目标利润率 25%

    # 国内头程运费表（按重量，单位：元）
    # 参考：1688 → 集运仓，按重量分段计费
    DOMESTIC_SHIPPING_TABLE = {
        (0, 100): 2.0,      # 0-100g: 2元
        (100, 500): 3.0,    # 100-500g: 3元
        (500, 1000): 4.5,   # 500-1000g: 4.5元
        (1000, 2000): 6.0,  # 1-2kg: 6元
        (2000, 5000): 8.0,  # 2-5kg: 8元
        (5000, 10000): 12.0, # 5-10kg: 12元
        (10000, float('inf')): 15.0,  # >10kg: 15元（大件）
    }

    # 包装费表（按重量，单位：元）
    PACKAGING_TABLE = {
        (0, 100): 0.5,      # 小件：气泡袋
        (100, 500): 1.0,    # 中小件：纸盒+气泡
        (500, 2000): 2.0,   # 中件：纸箱+填充
        (2000, 5000): 3.5,  # 大件：加固纸箱
        (5000, float('inf')): 5.0,  # 超大件：木架/加固
    }

    def __init__(
        self,
        exchange_rate: float = None,
        return_rate: float = None,
        exchange_loss: float = None,
        use_realtime_exchange: bool = True,  # 是否使用实时汇率
    ):
        # 获取实时汇率
        if use_realtime_exchange and exchange_rate is None:
            rate_info = exchange_rate_service.get_rate()
            self.exchange_rate = rate_info["rate"]
            self.exchange_rate_source = rate_info["source"]
            self.exchange_rate_confidence = rate_info["confidence"]
            logger.info(f"[定价] 使用实时汇率: {self.exchange_rate} (来源: {self.exchange_rate_source})")
        else:
            self.exchange_rate = exchange_rate or self.DEFAULT_EXCHANGE_RATE
            self.exchange_rate_source = "manual"
            self.exchange_rate_confidence = "unknown"

        self.return_rate = return_rate or self.DEFAULT_RETURN_RATE
        self.exchange_loss = exchange_loss or self.DEFAULT_EXCHANGE_LOSS

    def _calculate_domestic_shipping(self, weight_g: float) -> float:
        """根据重量计算国内头程运费"""
        for (min_w, max_w), cost in self.DOMESTIC_SHIPPING_TABLE.items():
            if min_w <= weight_g < max_w:
                return cost
        return 15.0  # 默认大件费用

    def _calculate_packaging(self, weight_g: float) -> float:
        """根据重量计算包装费"""
        for (min_w, max_w), cost in self.PACKAGING_TABLE.items():
            if min_w <= weight_g < max_w:
                return cost
        return 5.0  # 默认大件包装

    def _get_category_return_rate(self, category: str) -> float:
        """根据品类获取退货率"""
        # 品类退货率基准（基于行业数据）
        CATEGORY_RETURN_RATES = {
            # 电子产品
            "electronics": 0.03,
            "smartphone": 0.025,
            "headphones": 0.05,
            "smartwatch": 0.04,
            "cables": 0.02,
            "charger": 0.03,

            # 服装鞋帽
            "clothing": 0.08,
            "shoes": 0.10,
            "bags": 0.07,

            # 家居
            "home": 0.05,
            "kitchen": 0.06,
            "furniture": 0.04,

            # 宠物用品
            "pet": 0.04,
            "cat_tree": 0.03,
            "cat_scratcher": 0.03,

            # 儿童
            "kids": 0.07,
            "toys": 0.06,

            # 默认
            "default": 0.05,
        }

        category_lower = category.lower() if category else ""

        # 精确匹配
        if category_lower in CATEGORY_RETURN_RATES:
            return CATEGORY_RETURN_RATES[category_lower]

        # 模糊匹配
        for cat, rate in CATEGORY_RETURN_RATES.items():
            if cat in category_lower or category_lower in cat:
                return rate

        return CATEGORY_RETURN_RATES["default"]

    def calculate(
        self,
        purchase_price_cny: float,
        weight_g: float,
        selling_price_rub: float = 0,
        category: str = "default",
        fulfillment: str = "rfbs",
        domestic_shipping_cny: float = None,
        packaging_cny: float = None,
        length_cm: float = 0,
        width_cm: float = 0,
        height_cm: float = 0,
        return_rate: float = None,
    ) -> PricingResult:
        """
        计算全链路成本和利润

        Args:
            purchase_price_cny: 1688采购价 (元)
            weight_g: 重量 (克)
            selling_price_rub: 售价 (卢布)，0表示自动计算建议售价
            category: 商品类目
            fulfillment: 履约方案 (rfbs/fbp)
            domestic_shipping_cny: 国内头程运费，None自动按重量计算
            packaging_cny: 包装费，None自动按重量计算
            length_cm/width_cm/height_cm: 尺寸 (厘米)
            return_rate: 退货率，None使用品类默认值

        Returns:
            PricingResult: 完整的定价结果
        """
        # ─────────────────────────────────────────────────────
        # 1. 基础参数（动态计算）
        # ─────────────────────────────────────────────────────
        # 国内头程：按重量计算
        if domestic_shipping_cny is not None:
            domestic = domestic_shipping_cny
        else:
            domestic = self._calculate_domestic_shipping(weight_g)

        # 包装费：按重量计算
        if packaging_cny is not None:
            packaging = packaging_cny
        else:
            packaging = self._calculate_packaging(weight_g)

        # 退货率：按品类计算
        if return_rate is not None:
            actual_return_rate = return_rate
        else:
            actual_return_rate = self._get_category_return_rate(category)

        logger.info(f"[定价] 国内头程: ¥{domestic}, 包装: ¥{packaging}, 退货率: {actual_return_rate*100:.0f}%")

        # ─────────────────────────────────────────────────────
        # 2. 计算国际物流费
        # ─────────────────────────────────────────────────────
        # 如果没有售价，先用估算值
        estimated_price = selling_price_rub if selling_price_rub > 0 else purchase_price_cny * self.exchange_rate * 2
        logistics_result = calculate_cel_logistics(
            weight_g=weight_g,
            sell_price_rub=estimated_price,
            speed="economy",
            length_cm=length_cm,
            width_cm=width_cm,
            height_cm=height_cm,
        )
        logistics_cny = logistics_result.get("logistics_cny", 0)

        # ─────────────────────────────────────────────────────
        # 3. 计算佣金
        # ─────────────────────────────────────────────────────
        # 先用估算售价获取佣金率
        commission_info = calculate_commission(category, estimated_price, fulfillment)
        commission_rate = commission_info["commission_rate"]

        # ─────────────────────────────────────────────────────
        # 4. 构建成本分解
        # ─────────────────────────────────────────────────────
        cost = CostBreakdown()

        # 采购成本
        cost.purchase_cny = purchase_price_cny
        cost.purchase_rub = purchase_price_cny * self.exchange_rate

        # 国内头程
        cost.domestic_shipping_cny = domestic
        cost.domestic_shipping_rub = domestic * self.exchange_rate

        # 国际物流
        cost.logistics_cny = logistics_cny
        cost.logistics_rub = logistics_cny * self.exchange_rate
        cost.logistics_channel = logistics_result.get("channel_name", "")
        cost.logistics_delivery_days = logistics_result.get("delivery_days", "")

        # 包装
        cost.packaging_cny = packaging
        cost.packaging_rub = packaging * self.exchange_rate

        # 小计 (不含退货和汇率损耗)
        subtotal_cny = purchase_price_cny + domestic + logistics_cny + packaging

        # 退货损耗（使用品类动态退货率）
        cost.return_loss_rate = actual_return_rate
        cost.return_loss_cny = subtotal_cny * actual_return_rate
        cost.return_loss_rub = cost.return_loss_cny * self.exchange_rate

        # 总成本 (CNY)
        cost.total_cost_cny = subtotal_cny + cost.return_loss_cny

        # 总成本 (RUB)
        cost.total_cost_rub = cost.total_cost_cny * self.exchange_rate

        # 汇率损耗
        cost.exchange_loss_rate = self.exchange_loss
        cost.exchange_loss_rub = cost.total_cost_rub * self.exchange_loss

        # ─────────────────────────────────────────────────────
        # 5. 计算售价和利润
        # ─────────────────────────────────────────────────────
        # 含汇率损耗的总成本
        total_cost_with_exchange = cost.total_cost_rub + cost.exchange_loss_rub

        # 如果没有给定售价，计算建议售价
        if selling_price_rub <= 0:
            # 建议售价 = 成本 / (1 - 佣金率 - 目标利润率)
            target_margin = self.TARGET_PROFIT_RATE
            suggested_price = total_cost_with_exchange / (1 - commission_rate - target_margin)
            selling_price_rub = suggested_price
        else:
            suggested_price = selling_price_rub

        # 重新计算佣金 (基于实际售价)
        commission_info = calculate_commission(category, selling_price_rub, fulfillment)
        commission_rate = commission_info["commission_rate"]
        cost.commission_rate = commission_rate
        cost.commission_rub = selling_price_rub * commission_rate

        # 含佣金的总成本
        cost.all_in_cost_rub = total_cost_with_exchange + cost.commission_rub

        # 利润
        profit_rub = selling_price_rub - cost.all_in_cost_rub
        profit_cny = profit_rub / self.exchange_rate

        # 利润率
        margin_rate = profit_rub / selling_price_rub if selling_price_rub > 0 else 0
        profit_rate = profit_cny / cost.total_cost_cny if cost.total_cost_cny > 0 else 0

        # 最低盈利售价 (满足最低利润率)
        min_profitable_price = total_cost_with_exchange / (1 - commission_rate - self.MIN_PROFIT_RATE)

        # ─────────────────────────────────────────────────────
        # 6. 判定
        # ─────────────────────────────────────────────────────
        rejection_reasons = []

        if margin_rate >= 0.25:
            verdict = "approved"
            verdict_label = "✓ 利润率优秀"
        elif margin_rate >= 0.15:
            verdict = "approved"
            verdict_label = "✓ 利润率达标"
        elif margin_rate >= 0.05:
            verdict = "warning"
            verdict_label = "⚠ 利润率偏低"
            rejection_reasons.append(f"利润率仅{margin_rate*100:.1f}%，建议≥15%")
        else:
            verdict = "rejected"
            verdict_label = "✗ 亏损风险"
            if margin_rate < 0:
                rejection_reasons.append(f"亏损{abs(margin_rate)*100:.1f}%，不可上架")
            else:
                rejection_reasons.append(f"利润率仅{margin_rate*100:.1f}%，低于最低要求")

        # 额外检查
        if selling_price_rub < min_profitable_price:
            rejection_reasons.append(
                f"售价{selling_price_rub:.0f}₽低于最低盈利价{min_profitable_price:.0f}₽"
            )

        # ─────────────────────────────────────────────────────
        # 7. 构建结果
        # ─────────────────────────────────────────────────────
        return PricingResult(
            cost=cost,
            selling_price_rub=round(selling_price_rub, 0),
            suggested_price_rub=round(suggested_price, 0),
            min_profitable_price_rub=round(min_profitable_price, 0),
            profit_rub=round(profit_rub, 2),
            profit_cny=round(profit_cny, 2),
            profit_rate=round(profit_rate, 4),
            margin_rate=round(margin_rate, 4),
            verdict=verdict,
            verdict_label=verdict_label,
            rejection_reasons=rejection_reasons,
            category=category,
            category_matched=commission_info.get("category_matched", category),
            exchange_rate=self.exchange_rate,
            exchange_rate_source=self.exchange_rate_source,
            exchange_rate_confidence=self.exchange_rate_confidence,
            calculated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

    def calculate_batch(self, products: List[Dict]) -> List[PricingResult]:
        """批量计算"""
        results = []
        for p in products:
            result = self.calculate(
                purchase_price_cny=p.get("purchase_price_cny", 0),
                weight_g=p.get("weight_g", 100),
                selling_price_rub=p.get("selling_price_rub", 0),
                category=p.get("category", "default"),
                fulfillment=p.get("fulfillment", "rfbs"),
                domestic_shipping_cny=p.get("domestic_shipping_cny"),
                packaging_cny=p.get("packaging_cny"),
                length_cm=p.get("length_cm", 0),
                width_cm=p.get("width_cm", 0),
                height_cm=p.get("height_cm", 0),
            )
            results.append(result)
        return results

    def get_cost_summary(self, result: PricingResult) -> str:
        """获取成本摘要文本"""
        cost = result.cost
        lines = [
            f"═══════════════════════════════════════════════════════════",
            f"                     成本分解明细                           ",
            f"═══════════════════════════════════════════════════════════",
            f"【采购成本】",
            f"  采购价: ¥{cost.purchase_cny:.2f} = {cost.purchase_rub:.0f}₽",
            f"",
            f"【物流成本】",
            f"  国内头程: ¥{cost.domestic_shipping_cny:.2f} = {cost.domestic_shipping_rub:.0f}₽",
            f"  国际物流: ¥{cost.logistics_cny:.2f} = {cost.logistics_rub:.0f}₽ ({cost.logistics_channel})",
            f"  预计时效: {cost.logistics_delivery_days}",
            f"",
            f"【其他成本】",
            f"  包装费: ¥{cost.packaging_cny:.2f} = {cost.packaging_rub:.0f}₽",
            f"  退货损耗: ¥{cost.return_loss_cny:.2f} = {cost.return_loss_rub:.0f}₽ ({cost.return_loss_rate*100:.0f}%)",
            f"  汇率损耗: {cost.exchange_loss_rub:.0f}₽ ({cost.exchange_loss_rate*100:.0f}%)",
            f"",
            f"【平台佣金】",
            f"  佣金率: {cost.commission_rate*100:.1f}%",
            f"  佣金金额: {cost.commission_rub:.0f}₽",
            f"",
            f"═══════════════════════════════════════════════════════════",
            f"  总成本: ¥{cost.total_cost_cny:.2f} = {cost.total_cost_rub:.0f}₽",
            f"  含佣金成本: {cost.all_in_cost_rub:.0f}₽",
            f"═══════════════════════════════════════════════════════════",
            f"",
            f"【定价分析】",
            f"  售价: {result.selling_price_rub:.0f}₽",
            f"  建议售价: {result.suggested_price_rub:.0f}₽",
            f"  最低盈利价: {result.min_profitable_price_rub:.0f}₽",
            f"",
            f"【利润分析】",
            f"  利润: {result.profit_rub:.0f}₽ (¥{result.profit_cny:.2f})",
            f"  利润率: {result.margin_rate*100:.1f}%",
            f"",
            f"【判定】{result.verdict_label}",
        ]

        if result.rejection_reasons:
            lines.append(f"【问题】")
            for reason in result.rejection_reasons:
                lines.append(f"  - {reason}")

        lines.append(f"═══════════════════════════════════════════════════════════")

        return "\n".join(lines)

    def calculate_fbs_vs_fbp(
        self,
        purchase_price_cny: float,
        weight_g: float,
        selling_price_rub: float,
        category: str = "default",
    ) -> Dict:
        """
        对比FBS和FBP两种履约方式

        Returns:
            FBS vs FBP 对比数据
        """

        # FBS成本（现有计算）
        fbs_result = self.calculate(
            purchase_price_cny=purchase_price_cny,
            weight_g=weight_g,
            selling_price_rub=selling_price_rub,
            category=category,
            fulfillment="rfbs",
        )

        # FBP成本（Ozon负责物流）
        fbp_commission = calculate_commission(category, selling_price_rub, "fbp")
        fbp_commission_rate = fbp_commission["commission_rate"]

        # FBP特点：
        # - 无需CEL物流费，但有额外的FBP仓储和配送费
        # - 佣金率通常更低（因为包含配送费）
        # - 适合小件商品

        # FBP仓储配送费估算（按重量和价格）
        # 参考Ozon FBP费率：大约5-15%的配送费
        fbp_fulfillment_fee_rate = 0.10  # 假设10%的配送费

        # FBP总成本
        fbp_cost = purchase_price_cny * self.exchange_rate  # 采购成本
        fbp_cost += purchase_price_cny * self.exchange_rate * self.exchange_loss  # 汇率损耗
        fbp_cost += selling_price_rub * fbp_commission_rate  # 佣金
        fbp_cost += selling_price_rub * fbp_fulfillment_fee_rate  # 配送费

        fbp_profit = selling_price_rub - fbp_cost
        fbp_margin = fbp_profit / selling_price_rub if selling_price_rub > 0 else 0

        return {
            "fbs": {
                "cost": fbs_result.cost.all_in_cost_rub,
                "profit": fbs_result.profit_rub,
                "margin": fbs_result.margin_rate,
                "logistics_cost": fbs_result.cost.logistics_rub + fbs_result.cost.domestic_shipping_rub,
            },
            "fbp": {
                "cost": fbp_cost,
                "profit": fbp_profit,
                "margin": fbp_margin,
                "fulfillment_fee": selling_price_rub * fbp_fulfillment_fee_rate,
            },
            "recommendation": "fbs" if fbs_result.profit_rub > fbp_profit else "fbp",
            "profit_diff": abs(fbs_result.profit_rub - fbp_profit),
        }

    def estimate_payback_period(
        self,
        purchase_price_cny: float,
        weight_g: float,
        selling_price_rub: float,
        category: str = "default",
        initial_investment: float = 100000,  # 初始投入（库存成本）
        target_months: int = 6,
        estimated_monthly_sales: int = None,  # 用户预估月销量（重要！）
        competitor_count: int = 0,  # 竞品数量（用于估算）
        avg_competitor_sales: int = 0,  # 竞品平均销量
    ) -> Dict:
        """
        估算回本周期

        Args:
            initial_investment: 初始投入金额
            target_months: 目标回本月数
            estimated_monthly_sales: 用户预估月销量（推荐提供）
            competitor_count: 竞品数量（用于市场饱和度评估）
            avg_competitor_sales: 竞品平均月销量

        Returns:
            回本周期分析
        """

        result = self.calculate(
            purchase_price_cny=purchase_price_cny,
            weight_g=weight_g,
            selling_price_rub=selling_price_rub,
            category=category,
        )

        profit_per_unit = result.profit_rub
        cost_per_unit = result.cost.total_cost_cny * self.exchange_rate if result.cost.total_cost_rub == 0 else result.cost.all_in_cost_rub

        # ─────────────────────────────────────────────────────
        # 月销量估算（不再使用随机数！）
        # ─────────────────────────────────────────────────────
        if estimated_monthly_sales is not None and estimated_monthly_sales > 0:
            # 用户提供了预估销量，直接使用
            monthly_sales = estimated_monthly_sales
            sales_source = "user_input"
            sales_confidence = "high"
        elif avg_competitor_sales > 0:
            # 基于竞品平均销量估算（新品取竞品的30-50%）
            market_share_factor = 0.3 if competitor_count > 50 else 0.5 if competitor_count > 20 else 0.7
            monthly_sales = max(5, int(avg_competitor_sales * market_share_factor))
            sales_source = "competitor_based"
            sales_confidence = "medium"
        else:
            # 基于价格区间的保守估算（仅供参考）
            # 注意：这是保守估算，实际销量可能差异很大
            if selling_price_rub < 500:
                monthly_sales = 30  # 低价位保守估计
            elif selling_price_rub < 1500:
                monthly_sales = 20
            elif selling_price_rub < 3000:
                monthly_sales = 10
            else:
                monthly_sales = 5
            sales_source = "price_tier_estimate"
            sales_confidence = "low"

        logger.info(f"[回本周期] 月销量估算: {monthly_sales}单 (来源: {sales_source}, 可信度: {sales_confidence})")

        monthly_revenue = profit_per_unit * monthly_sales
        payback_months = initial_investment / monthly_revenue if monthly_revenue > 0 else 999

        return {
            "profit_per_unit": round(profit_per_unit, 0),
            "cost_per_unit": round(cost_per_unit, 0),
            "estimated_monthly_sales": monthly_sales,
            "monthly_profit": round(monthly_revenue, 0),
            "initial_investment": initial_investment,
            "payback_months": round(payback_months, 1),
            "target_months": target_months,
            "is_feasible": payback_months <= target_months,
            "risk_level": "low" if payback_months <= 3 else "medium" if payback_months <= 6 else "high",
            "suggestion": self._get_payback_suggestion(payback_months, monthly_sales, selling_price_rub),
            "sales_source": sales_source,
            "sales_confidence": sales_confidence,
        }

    def _get_payback_suggestion(self, payback_months: float, monthly_sales: int, price: float) -> str:
        """获取回本周期建议"""
        if payback_months <= 3:
            return "快速回本类目，建议积极推广"
        elif payback_months <= 6:
            return "正常回本周 期，需要稳定的销量"
        elif payback_months <= 12:
            return "回本周期较长，需要长期运营策略"
        else:
            return "回本周期过长，建议重新评估成本或寻找更低成本供应商"


# ============================================================
# 快速计算函数
# ============================================================

def quick_calculate(
    purchase_price_cny: float,
    weight_g: float,
    selling_price_rub: float = 0,
    category: str = "default",
) -> PricingResult:
    """
    快速计算定价

    示例:
        result = quick_calculate(
            purchase_price_cny=20,
            weight_g=500,
            selling_price_rub=800,
            category="猫抓板",
        )
        print(f"利润率: {result.margin_rate*100:.1f}%")
    """
    calc = PricingCalculator()
    return calc.calculate(
        purchase_price_cny=purchase_price_cny,
        weight_g=weight_g,
        selling_price_rub=selling_price_rub,
        category=category,
    )


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

    print("=" * 70)
    print("全链路定价计算器测试")
    print("=" * 70)

    calc = PricingCalculator()

    # 测试用例
    test_cases = [
        # (采购价, 重量, 售价, 类目)
        (20, 500, 800, "猫抓板"),      # 合理利润
        (50, 800, 1500, "狗窝"),       # 中等利润
        (100, 1500, 2000, "猫爬架"),   # 低利润
        (30, 200, 400, "手机壳"),      # 高利润
        (80, 1000, 1000, "玩具"),      # 亏损
    ]

    for purchase, weight, price, category in test_cases:
        result = calc.calculate(
            purchase_price_cny=purchase,
            weight_g=weight,
            selling_price_rub=price,
            category=category,
        )

        print(f"\n{'─' * 60}")
        print(f"类目: {category} | 采购价: ¥{purchase} | 重量: {weight}g | 售价: {price}₽")
        print(f"{'─' * 60}")
        print(calc.get_cost_summary(result))

    print("\n" + "=" * 70)
    print("测试完成!")
    print("=" * 70)


# ============================================================
# 6-Tier Pricing Formula (from Desktop/s _engine.js calcPrice)
# ============================================================

def calc_price_6tier(cost_yuan, weight_g, domestic_freight_yuan=0,
                     profit_margin=0.25, commission_rate=0.20,
                     list_multiplier=2):
    """6阶梯国际运费定价公式

    国际运费 = 挂号费 + 运费单价 × 重量(g)
    成本 = 采购价 + 国际运费 + 贴标换箱(¥2) + 国内运费
    定价 = 成本 / (1 - 佣金率 - 利润率)
    Ozon标价 = 定价 × 上架倍数

    Args:
        cost_yuan: 1688采购价 (CNY)
        weight_g: 重量 (g)
        domestic_freight_yuan: 国内运费 (CNY)
        profit_margin: 目标利润率 (默认0.25)
        commission_rate: Ozon佣金率 (默认0.20)
        list_multiplier: 上架倍数 (默认2, 即5折)

    Returns:
        dict with pricing breakdown
    """
    cost = float(cost_yuan) or 1
    weight = float(weight_g) or 100
    domestic = float(domestic_freight_yuan) or 0

    # 6-tier international shipping
    if cost <= 142 and weight <= 500:
        reg_fee, unit_price = 3, 0.025
    elif cost <= 142 and weight > 500:
        reg_fee, unit_price = 23, 0.017
    elif cost <= 622 and weight <= 2000:
        reg_fee, unit_price = 16, 0.025
    elif cost <= 622 and weight > 2000:
        reg_fee, unit_price = 36, 0.017
    elif cost > 622 and weight <= 5000:
        reg_fee, unit_price = 22, 0.025
    else:
        reg_fee, unit_price = 62, 0.023

    int_shipping = reg_fee + unit_price * weight
    total_cost = cost + int_shipping + 2 + domestic

    denom = 1 - commission_rate - profit_margin
    if denom <= 0:
        return {
            'purchase': cost, 'cost': total_cost, 'sell': 0, 'ozon': 0,
            'commission': 0, 'net_revenue': 0, 'profit': 0,
            'profit_margin': '0%', 'shipping': 0,
            'error': f'佣金率({commission_rate})+利润率({profit_margin})>=1'
        }

    sell_price = total_cost / denom
    ozon_price = sell_price * list_multiplier
    commission = sell_price * commission_rate
    net_revenue = sell_price - commission
    profit = net_revenue - total_cost

    return {
        'purchase': round(cost, 2),
        'weight_g': weight,
        'domestic_freight': round(domestic, 2),
        'int_shipping': round(int_shipping, 2),
        'label_fee': 2,
        'cost': round(total_cost, 2),
        'sell': round(sell_price, 2),
        'ozon': round(ozon_price, 2),
        'commission': round(commission, 2),
        'net_revenue': round(net_revenue, 2),
        'profit': round(profit, 2),
        'profit_margin': f'{profit_margin*100:.0f}%',
        'commission_rate': f'{commission_rate*100:.0f}%',
        'list_multiplier': list_multiplier,
        'discount': f'{100/list_multiplier:.0f}%',
        'shipping': round(int_shipping, 2),
    }
