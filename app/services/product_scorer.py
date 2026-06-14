# -*- coding: utf-8 -*-
"""
商品评分服务 V2
=====================================
半自动选品系统 - 环节4

整合:
1. 定价验证结果 (利润分)
2. 竞品分析结果 (竞争分、热度分)
3. 物流可行性 (物流分)
4. 差异化评估 (差异化分)

评分维度 (0-100分):
- 利润分 30%  — 基于全链路成本计算
- 竞争分 25%  — 竞品数量越少分数越高
- 热度分 20%  — 竞品平均评论数
- 差异化分 15% — 商品独特性
- 物流分 10%  — 重量/体积友好度

阈值: ≥60分通过，≥80分优秀
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime
import math

from app.services.pricing_calculator import PricingCalculator, PricingResult


@dataclass
class ProductScoreInput:
    """商品评分输入"""
    # 基础信息
    product_name: str
    category: str

    # 定价数据
    purchase_price_cny: float
    weight_g: float
    selling_price_rub: float
    length_cm: float = 0
    width_cm: float = 0
    height_cm: float = 0

    # 竞品数据
    competitor_count: int = 0
    avg_competitor_price_rub: float = 0
    avg_competitor_reviews: int = 0

    # 差异化
    is_unique_design: bool = False
    has_brand: bool = False
    custom_features: List[str] = field(default_factory=list)


@dataclass
class ProductScoreResult:
    """商品评分结果"""
    total_score: float
    verdict: str  # excellent/good/pass/fail
    verdict_label: str

    # 各维度分
    profit_score: float
    competition_score: float
    popularity_score: float
    differentiation_score: float
    logistics_score: float

    # 关键数据
    margin_rate: float
    min_profitable_price: float
    competitor_count: int
    is_profitable: bool

    # 元数据
    evaluated_at: str

    # 建议
    recommendation: str = ""
    rejection_reasons: List[str] = field(default_factory=list)


class ProductScorer:
    """
    商品评分器

    使用方法:
        scorer = ProductScorer()
        result = scorer.score(
            product_name="猫抓板",
            category="猫抓板",
            purchase_price_cny=20,
            weight_g=500,
            selling_price_rub=800,
            competitor_count=45,
        )
        print(f"评分: {result.total_score}, 判定: {result.verdict_label}")
    """

    WEIGHTS = {
        'profit': 0.30,
        'competition': 0.25,
        'popularity': 0.20,
        'differentiation': 0.15,
        'logistics': 0.10,
    }

    def __init__(self):
        self.pricing_calc = PricingCalculator()

    def score(
        self,
        product_name: str,
        category: str,
        purchase_price_cny: float,
        weight_g: float,
        selling_price_rub: float,
        competitor_count: int = 0,
        avg_competitor_price_rub: float = 0,
        avg_competitor_reviews: int = 0,
        is_unique_design: bool = False,
        has_brand: bool = False,
        length_cm: float = 0,
        width_cm: float = 0,
        height_cm: float = 0,
    ) -> ProductScoreResult:
        """
        对商品进行综合评分
        """
        # ─────────────────────────────────────────────────────
        # 1. 定价验证 (利润分)
        # ─────────────────────────────────────��───────────────
        pricing_result = self.pricing_calc.calculate(
            purchase_price_cny=purchase_price_cny,
            weight_g=weight_g,
            selling_price_rub=selling_price_rub,
            category=category,
            length_cm=length_cm,
            width_cm=width_cm,
            height_cm=height_cm,
        )

        # 利润分 (0-100)
        # 20%利润率=60分, 30%利润率=80分, 40%利润率=100分
        margin_rate = pricing_result.margin_rate
        if margin_rate >= 0.40:
            profit_score = 100
        elif margin_rate >= 0.30:
            profit_score = 80 + (margin_rate - 0.30) / 0.10 * 20
        elif margin_rate >= 0.20:
            profit_score = 60 + (margin_rate - 0.20) / 0.10 * 20
        elif margin_rate >= 0.10:
            profit_score = 40 + (margin_rate - 0.10) / 0.10 * 20
        elif margin_rate >= 0:
            profit_score = margin_rate / 0.10 * 40
        else:
            profit_score = 0

        # ─────────────────────────────────────────────────────
        # 2. 竞争分 (0-100)
        # ────────────────────────────────────────��────────────
        # 竞品数量越少分数越高
        if competitor_count <= 5:
            competition_score = 100
        elif competitor_count <= 10:
            competition_score = 90
        elif competitor_count <= 20:
            competition_score = 80
        elif competitor_count <= 50:
            competition_score = 60
        elif competitor_count <= 100:
            competition_score = 40
        else:
            competition_score = max(0, 100 - competitor_count / 5)

        # ─────────────────────────────────────────────────────
        # 3. 热度分 (0-100)
        # ─────────────────────────────────────────────────────
        # 基于竞品平均评论数
        if avg_competitor_reviews <= 0:
            popularity_score = 50  # 无数据给中等分
        else:
            # log函数: 10评论=30分, 100评论=60分, 1000评论=90分
            popularity_score = min(100, math.log(avg_competitor_reviews + 1) * 15)

        # ─────────────────────────────────────────────────────
        # 4. 差异化分 (0-100)
        # ─────────────────────────────────────────────────────
        diff_score = 0
        if is_unique_design:
            diff_score += 50
        if has_brand:
            diff_score += 30
        # 基础分 (非通货)
        diff_score += 20
        differentiation_score = min(100, diff_score)

        # ─────────────────────────────────────────────────────
        # 5. 物流分 (0-100)
        # ─────────────────────────────────────────────────────
        logistics_score = 100

        # 重量惩罚
        if weight_g > 2000:
            logistics_score -= 40
        elif weight_g > 1000:
            logistics_score -= 20
        elif weight_g > 500:
            logistics_score -= 10

        # 体积惩罚
        volume = length_cm * width_cm * height_cm if all([length_cm, width_cm, height_cm]) else 0
        if volume > 50000:
            logistics_score -= 30
        elif volume > 20000:
            logistics_score -= 15

        # 密度奖励 (密度高不易损)
        if weight_g > 0 and volume > 0:
            density = weight_g / volume
            if density > 0.5:
                logistics_score += 10

        logistics_score = max(0, min(100, logistics_score))

        # ─────────────────────────────────────────────────────
        # 6. 综合评分
        # ─────────────────────────────────────────────────────
        total_score = (
            profit_score * self.WEIGHTS['profit'] +
            competition_score * self.WEIGHTS['competition'] +
            popularity_score * self.WEIGHTS['popularity'] +
            differentiation_score * self.WEIGHTS['differentiation'] +
            logistics_score * self.WEIGHTS['logistics']
        )
        total_score = round(total_score, 1)

        # ─────────────────────────────────────────────────────
        # 7. 判定
        # ─────────────────────────────────────────────────────
        rejection_reasons = []

        if total_score >= 80:
            verdict = "excellent"
            verdict_label = "🏆 优秀 - 强烈推荐上架"
        elif total_score >= 70:
            verdict = "good"
            verdict_label = "✓ 良好 - 推荐上架"
        elif total_score >= 60:
            verdict = "pass"
            verdict_label = "○ 合格 - 可上架，需优化定价"
            if margin_rate < 0.20:
                rejection_reasons.append(f"利润率{margin_rate*100:.1f}%偏低，建议提高售价")
        else:
            verdict = "fail"
            verdict_label = "✗ 不合格 - 不建议上架"
            if margin_rate < 0:
                rejection_reasons.append(f"亏损{abs(margin_rate)*100:.1f}%，不可上架")
            elif margin_rate < 0.15:
                rejection_reasons.append(f"利润率仅{margin_rate*100:.1f}%，低于最低要求15%")
            if competitor_count > 100:
                rejection_reasons.append(f"竞品过多({competitor_count}个)，竞争激烈")

        # ─────────────────────────────────────────────────────
        # 8. 建议
        # ─────────────────────────────────────────────────────
        recommendation = self._generate_recommendation(
            verdict, profit_score, competition_score, pricing_result
        )

        return ProductScoreResult(
            total_score=total_score,
            verdict=verdict,
            verdict_label=verdict_label,
            profit_score=round(profit_score, 1),
            competition_score=round(competition_score, 1),
            popularity_score=round(popularity_score, 1),
            differentiation_score=round(differentiation_score, 1),
            logistics_score=round(logistics_score, 1),
            margin_rate=round(margin_rate * 100, 1),
            min_profitable_price=pricing_result.min_profitable_price_rub,
            competitor_count=competitor_count,
            is_profitable=margin_rate > 0,
            recommendation=recommendation,
            rejection_reasons=rejection_reasons,
            evaluated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

    def _generate_recommendation(
        self,
        verdict: str,
        profit_score: float,
        competition_score: float,
        pricing_result: PricingResult,
    ) -> str:
        """生成行动建议"""
        if verdict == "excellent":
            return "🎯 立即上架！高利润+低竞争，黄金组合"
        elif verdict == "good":
            if profit_score < 70:
                return f"💡 建议售价提高到{pricing_result.min_profitable_price_rub:.0f}₽以提升利润"
            return "✅ 可上架，建议监控竞品价格变化"
        elif verdict == "pass":
            if profit_score < 50:
                return f"⚠️ 利润偏低，建议售价至少{pricing_result.min_profitable_price_rub:.0f}₽"
            return "📊 合格边缘，建议优化成本或差异化"
        else:
            return "🚫 不建议上架，请重新选品或调整定价"


# ============================================================
# 快速评分函数
# ============================================================

def quick_product_score(
    product_name: str,
    category: str,
    purchase_price_cny: float,
    weight_g: float,
    selling_price_rub: float,
    competitor_count: int = 0,
) -> ProductScoreResult:
    """
    快速商品评分

    示例:
        result = quick_product_score(
            product_name="猫抓板",
            category="猫抓板",
            purchase_price_cny=20,
            weight_g=500,
            selling_price_rub=800,
            competitor_count=45,
        )
        print(f"评分: {result.total_score}")
    """
    scorer = ProductScorer()
    return scorer.score(
        product_name=product_name,
        category=category,
        purchase_price_cny=purchase_price_cny,
        weight_g=weight_g,
        selling_price_rub=selling_price_rub,
        competitor_count=competitor_count,
    )


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

    print("=" * 60)
    print("商品评分系统测试")
    print("=" * 60)

    scorer = ProductScorer()

    # 测试用例
    test_cases = [
        # (商品名, 类目, 采购价, 重量, 售价, 竞品数, 独特设计)
        ("猫抓板-基础款", "猫抓板", 20, 500, 800, 45, False),
        ("猫抓板-定制款", "猫抓板", 25, 500, 1000, 45, True),
        ("狗窝-大号", "狗窝", 50, 1200, 1500, 80, False),
        ("手机壳-苹果", "手机壳", 5, 50, 300, 200, False),
        ("智能手表", "智能手表", 80, 100, 2000, 30, True),
    ]

    for name, cat, price, weight, sell, comp, unique in test_cases:
        result = scorer.score(
            product_name=name,
            category=cat,
            purchase_price_cny=price,
            weight_g=weight,
            selling_price_rub=sell,
            competitor_count=comp,
            is_unique_design=unique,
        )

        print(f"\n{'─' * 50}")
        print(f"商品: {name}")
        print(f"类目: {cat} | 采购价: ¥{price} | 售价: {sell}₽")
        print(f"{'─' * 50}")
        print(f"  总评分: {result.total_score} / 100")
        print(f"  判定: {result.verdict_label}")
        print(f"  利润率: {result.margin_rate}%")
        print(f"  利润分: {result.profit_score} | 竞争分: {result.competition_score}")
        print(f"  热��分: {result.popularity_score} | 差异化分: {result.differentiation_score}")
        print(f"  物流分: {result.logistics_score}")
        print(f"  建议: {result.recommendation}")

        if result.rejection_reasons:
            print(f"  问题:")
            for reason in result.rejection_reasons:
                print(f"    - {reason}")

    print("\n" + "=" * 60)
    print("测试完成!")
    print("=" * 60)