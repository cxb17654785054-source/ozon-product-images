# -*- coding: utf-8 -*-
"""
退货率预测模型
基于品类特征预测退货风险
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class ReturnRatePrediction:
    """退货率预测结果"""
    estimated_return_rate: float          # 预估退货率 (%)
    return_rate_range: tuple             # 退货率区间 (min%, max%)
    risk_level: str                     # low/medium/high/critical
    risk_factors: list                   # 主要风险因素
    recommendations: list               # 降低退货率建议
    category_avg_return_rate: float     # 品类平均退货率


class ReturnRatePredictor:
    """
    退货率预测器

    基于以下因素预测退货率：
    1. 商品品类特性
    2. 价格区间
    3. 商品特征（复杂度、重量、易损性）
    4. 客单价关系
    """

    # 品类退货率基准数据 (基于行业统计)
    CATEGORY_BASE_RATES = {
        # 电子产品
        "electronics": 3.0,
        "smartphone": 2.5,
        "smartwatch": 4.5,
        "headphones": 5.0,
        "bluetooth_earphones": 6.0,
        "cables": 2.0,
        "charger": 3.5,
        "powerbank": 4.0,

        # 服装
        "clothing": 8.0,
        "shoes": 10.0,
        "bags": 7.0,

        # 家居
        "home": 5.0,
        "kitchen": 6.0,
        "bathroom": 4.5,

        # 儿童用品
        "kids": 7.0,
        "toys": 6.5,

        # 其他
        "default": 5.0,
    }

    # 价格区间退货率调整系数
    PRICE_TIER_ADJUSTMENTS = {
        (0, 500): 1.3,      # 低价位，退货率高
        (500, 1500): 1.0,   # 中等价位，基准
        (1500, 3000): 0.8,  # 中高价，退货率低
        (3000, 10000): 0.6, # 高价，退货率低
        (10000, float('inf')): 0.4,  # 奢侈品，退货率最低
    }

    # 商品复杂度退货率调整
    COMPLEXITY_ADJUSTMENTS = {
        "simple": 0.8,       # 简单商品（如数据线）
        "standard": 1.0,     # 标准商品
        "complex": 1.5,     # 复杂商品（如智能手表）
        "very_complex": 2.0, # 高复杂度商品
    }

    # 易损性调整
    FRAGILITY_ADJUSTMENTS = {
        "none": 0.9,         # 不易碎
        "low": 1.0,         # 一般
        "medium": 1.3,      # 易碎
        "high": 1.6,       # 很易碎
    }

    # 重量调整（过重或过轻都可能增加退货）
    WEIGHT_ADJUSTMENTS = {
        (0, 100): 1.1,      # 轻小件，易丢失
        (100, 500): 0.9,   # 适中
        (500, 2000): 1.0,  # 一般
        (2000, 5000): 1.2, # 较重，物流风险
        (5000, float('inf')): 1.4,  # 超重，损坏风险高
    }

    def __init__(self):
        self.base_rates = self.CATEGORY_BASE_RATES
        self.price_tiers = self.PRICE_TIER_ADJUSTMENTS
        self.complexity = self.COMPLEXITY_ADJUSTMENTS
        self.fragility = self.FRAGILITY_ADJUSTMENTS
        self.weight_zones = self.WEIGHT_ADJUSTMENTS

    def predict(
        self,
        category: str = "",
        selling_price: float = 0,
        purchase_price: float = 0,
        weight_g: float = 0,
        product_name: str = "",
        is_fragile: bool = False,
        is_complex: bool = False,
        has_battery: bool = False,
        has_color_variants: bool = False,
    ) -> ReturnRatePrediction:
        """
        预测退货率

        Args:
            category: 商品品类
            selling_price: 售价
            purchase_price: 采购价
            weight_g: 重量(克)
            product_name: 商品名称
            is_fragile: 是否易碎
            is_complex: 是否复杂商品
            has_battery: 是否带电池
            has_color_variants: 是否有颜色变体

        Returns:
            ReturnRatePrediction: 预测结果
        """

        risk_factors = []
        recommendations = []

        # 1. 获取品类基准退货率
        category_lower = category.lower() if category else ""

        # 尝试精确匹配
        base_rate = self.base_rates.get(category_lower, None)

        # 尝试模糊匹配
        if base_rate is None:
            for cat, rate in self.base_rates.items():
                if cat in category_lower or category_lower in cat:
                    base_rate = rate
                    break

        # 默认值
        if base_rate is None:
            # 根据品名推断
            if any(k in product_name.lower() for k in ["耳机", "earphone", "headphone"]):
                base_rate = 6.0
            elif any(k in product_name.lower() for k in ["手表", "watch"]):
                base_rate = 4.5
            elif any(k in product_name.lower() for k in ["线", "cable", "数据线"]):
                base_rate = 2.0
            else:
                base_rate = 5.0

        base_return_rate = base_rate
        category_avg = base_rate

        # 2. 价格区间调整
        price_multiplier = 1.0
        for (min_p, max_p), mult in self.price_tiers.items():
            if min_p <= selling_price < max_p:
                price_multiplier = mult
                break

        if price_multiplier > 1.0:
            risk_factors.append(f"低价位商品({selling_price}₽)，退货率偏高")
        elif price_multiplier < 1.0:
            recommendations.append("高价位商品，退货率较低，注意保持品质")

        # 3. 复杂度调整
        complexity_mult = self.complexity["standard"]
        if is_complex or any(k in product_name.lower() for k in ["智能", "smart", "pro", "plus"]):
            complexity_mult = self.complexity["complex"]
            risk_factors.append("复杂商品退货风险较高")

        # 4. 易碎性调整
        fragile_mult = self.fragility["low"]
        if is_fragile or any(k in product_name.lower() for k in ["玻璃", "glass", "陶瓷"]):
            fragile_mult = self.fragility["high"]
            risk_factors.append("易碎商品，物流损坏风险高")
            recommendations.append("使用加固包装，增加5-10%包装成本")

        # 5. 重量调整
        weight_mult = 1.0
        for (min_w, max_w), mult in self.weight_zones.items():
            if min_w <= weight_g < max_w:
                weight_mult = mult
                break

        if weight_mult > 1.0:
            risk_factors.append(f"重量{weight_g}g，物流损坏风险较高")

        # 6. 特殊因素
        if has_battery:
            risk_factors.append("带电池商品，航空限制+安全检查")
            base_rate *= 1.2

        if has_color_variants:
            risk_factors.append("多颜色变体，颜色误差退货风险")
            base_rate *= 1.3

        # 7. 计算最终退货率
        final_rate = base_rate * price_multiplier * complexity_mult * fragile_mult * weight_mult

        # 限制范围
        final_rate = max(0.5, min(25.0, final_rate))

        # 退货率区间
        rate_min = max(0.5, final_rate * 0.7)
        rate_max = min(25.0, final_rate * 1.3)

        # 风险等级
        if final_rate < 3.0:
            risk_level = "low"
            recommendations.append("退货率低，可正常运营")
        elif final_rate < 6.0:
            risk_level = "medium"
            recommendations.append("退货率中等，注意品控和包装")
        elif final_rate < 10.0:
            risk_level = "high"
            recommendations.append("退货率较高，需要优化商品描述+加强品控")
        else:
            risk_level = "critical"
            recommendations.append("退货率过高，建议重新选品或改进产品")

        return ReturnRatePrediction(
            estimated_return_rate=round(final_rate, 1),
            return_rate_range=(round(rate_min, 1), round(rate_max, 1)),
            risk_level=risk_level,
            risk_factors=risk_factors,
            recommendations=recommendations,
            category_avg_return_rate=category_avg,
        )

    def estimate_return_loss(
        self,
        selling_price: float,
        return_rate: float,
        monthly_sales: int = 100,
    ) -> Dict:
        """
        估算退货损失

        Returns:
            退货损失估算数据
        """

        monthly_returns = int(monthly_sales * return_rate / 100)
        return_product_value = monthly_returns * selling_price

        # 退货处理成本估算
        return_processing_cost = monthly_returns * 50  # 每次退货处理约50₽
        logistics_return_cost = monthly_returns * 100  # 往返运费约100₽

        total_loss = return_product_value + return_processing_cost + logistics_return_cost

        return {
            "monthly_sales": monthly_sales,
            "estimated_returns": monthly_returns,
            "return_product_value": round(return_product_value, 0),
            "processing_cost": return_processing_cost,
            "logistics_cost": logistics_return_cost,
            "total_monthly_loss": round(total_loss, 0),
            "loss_per_sale": round(total_loss / monthly_sales, 2),
        }


def predict_return_rate(product_data: dict) -> ReturnRatePrediction:
    """快速预测接口"""
    predictor = ReturnRatePredictor()

    return predictor.predict(
        category=product_data.get("category", ""),
        selling_price=product_data.get("sell_price_rub", 0),
        purchase_price=product_data.get("price_cny", 0),
        weight_g=product_data.get("weight_g", 0),
        product_name=product_data.get("name", ""),
        is_fragile=False,
        is_complex=False,
        has_battery="电池" in product_data.get("name", "") or "battery" in product_data.get("name", "").lower(),
        has_color_variants=False,
    )


if __name__ == "__main__":
    # 测试
    predictor = ReturnRatePredictor()

    result = predictor.predict(
        category="electronics",
        selling_price=1500,
        purchase_price=35,
        weight_g=150,
        product_name="蓝牙无线耳机",
        has_battery=True,
        has_color_variants=True,
    )

    print("=" * 50)
    print("退货率预测结果")
    print("=" * 50)
    print(f"预估退货率: {result.estimated_return_rate}%")
    print(f"退货率区间: {result.return_rate_range[0]}% - {result.return_rate_range[1]}%")
    print(f"风险等级: {result.risk_level}")
    print(f"品类平均: {result.category_avg_return_rate}%")
    print(f"\n风险因素:")
    for f in result.risk_factors:
        print(f"  - {f}")
    print(f"\n建议:")
    for r in result.recommendations:
        print(f"  - {r}")

    # 损失估算
    loss = predictor.estimate_return_loss(1500, result.estimated_return_rate)
    print(f"\n月度损失估算 (月销100单):")
    print(f"  退货数量: {loss['estimated_returns']}单")
    print(f"  退货商品价值: {loss['return_product_value']}₽")
    print(f"  处理成本: {loss['processing_cost']}₽")
    print(f"  物流成本: {loss['logistics_cost']}₽")
    print(f"  总损失: {loss['total_monthly_loss']}₽")
    print(f"  单均损失: {loss['loss_per_sale']}₽")