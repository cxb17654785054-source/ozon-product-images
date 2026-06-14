# -*- coding: utf-8 -*-
"""
商品评分模块
四维度评分模型:
1. 需求热度 (30%)
2. 竞争强度 (25%)
3. 利润空间 (30%)
4. 风险可控 (15%)
"""
import logging
from dataclasses import dataclass
from typing import List, Dict, Optional

logger = logging.getLogger("ozon_selector")


@dataclass
class ProductScore:
    """商品评分"""
    product_id: str
    product_name: str

    # 四维度评分 (0-100)
    demand_score: float          # 需求热度
    competition_score: float     # 竞争强度 (越高越容易进入)
    profit_score: float          # 利润空间
    risk_score: float            # 风险可控性 (越高越安全)

    # 综合评分
    total_score: float

    # 权重
    weights: dict

    # 评级
    grade: str  # A/B/C/D


class ProductScorer:
    """
    商品评分器

    评分维度:
    1. 需求热度 (30%): 搜索量、销量趋势、季节性
    2. 竞争强度 (25%): 卖家数、头部集中度、价格战程度
    3. 利润空间 (30%): 毛利、ROI、回款周期
    4. 风险可控 (15%): 退货率、合规风险、物流难度
    """

    DEFAULT_WEIGHTS = {
        "demand": 0.30,
        "competition": 0.25,
        "profit": 0.30,
        "risk": 0.15,
    }

    GRADE_THRESHOLDS = {"A": 80, "B": 65, "C": 50, "D": 0}

    def __init__(self, weights: dict = None):
        self.weights = weights or self.DEFAULT_WEIGHTS.copy()

    def score_product(
        self,
        product: dict,
        market_data: dict = None,
        profit_data: dict = None,
    ) -> ProductScore:
        """对单个商品评分"""
        product_id = product.get("product_id", "unknown")
        product_name = product.get("name", "")

        demand_score = self._score_demand(product, market_data)
        competition_score = self._score_competition(product, market_data)
        profit_score = self._score_profit(product, profit_data)
        risk_score = self._score_risk(product)

        total = (
            demand_score * self.weights["demand"]
            + competition_score * self.weights["competition"]
            + profit_score * self.weights["profit"]
            + risk_score * self.weights["risk"]
        )

        grade = self._get_grade(total)

        return ProductScore(
            product_id=product_id,
            product_name=product_name,
            demand_score=round(demand_score, 1),
            competition_score=round(competition_score, 1),
            profit_score=round(profit_score, 1),
            risk_score=round(risk_score, 1),
            total_score=round(total, 1),
            weights=self.weights,
            grade=grade,
        )

    def score_products(
        self,
        products: List[dict],
        market_data: dict = None,
        profit_data: dict = None,
    ) -> List[ProductScore]:
        """批量评分"""
        return [self.score_product(p, market_data, profit_data) for p in products]

    # ── 需求热度评分 ──

    def _score_demand(self, product: dict, market_data: dict = None) -> float:
        score = 50.0

        sales = product.get("sales_month", 0)
        if sales >= 500:
            score += 30
        elif sales >= 200:
            score += 20
        elif sales >= 100:
            score += 10
        elif sales >= 50:
            score += 5
        else:
            score -= 5

        reviews = product.get("reviews", 0)
        if reviews >= 100:
            score += 10
        elif reviews >= 50:
            score += 5

        if market_data and market_data.get("competition_level") == "低竞争":
            score += 10

        return min(max(score, 0), 100)

    # ── 竞争强度评分 ──

    def _score_competition(self, product: dict, market_data: dict = None) -> float:
        score = 50.0

        reviews = product.get("reviews", 0)
        if reviews < 10:
            score += 15  # 新品机会
        elif reviews < 50:
            score += 10
        elif reviews > 500:
            score -= 10  # 头部已稳固

        if market_data:
            top10_share_str = market_data.get("top10_sales_share", "0%")
            try:
                top10_share = float(top10_share_str.replace("%", "")) / 100
            except (ValueError, AttributeError):
                top10_share = 0.5

            if top10_share < 0.5:
                score += 15
            elif top10_share > 0.8:
                score -= 15

        return min(max(score, 0), 100)

    # ── 利润空间评分 ──

    def _score_profit(self, product: dict, profit_data: dict = None) -> float:
        score = 50.0

        if profit_data:
            margin = profit_data.get("margin_percent", 0)
            if margin >= 30:
                score += 25
            elif margin >= 20:
                score += 15
            elif margin >= 10:
                score += 5
            else:
                score -= 10
        else:
            price = product.get("price", 0)
            if price >= 1000:
                score += 10
            elif price < 200:
                score -= 10

        return min(max(score, 0), 100)

    # ── 风险可控评分 ──

    def _score_risk(self, product: dict) -> float:
        score = 70.0

        rating = product.get("rating", 0)
        if rating >= 4.5:
            score += 15
        elif rating >= 4.0:
            score += 10
        elif rating < 3.5:
            score -= 20

        name = product.get("name", "").lower()

        high_risk = ["электроника", "electronics", "косметика", "cosmetics", "детские", "children"]
        for kw in high_risk:
            if kw in name:
                score -= 15
                break

        low_risk = ["чехол", "case", "сумка", "bag", "аксессуар", "accessory"]
        for kw in low_risk:
            if kw in name:
                score += 10
                break

        return min(max(score, 0), 100)

    # ── 辅助 ──

    def _get_grade(self, score: float) -> str:
        for grade, threshold in self.GRADE_THRESHOLDS.items():
            if score >= threshold:
                return grade
        return "D"

    def set_weights(self, weights: dict):
        self.weights.update(weights)
        total = sum(self.weights.values())
        if total != 1.0:
            for k in self.weights:
                self.weights[k] /= total
