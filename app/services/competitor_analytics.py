# -*- coding: utf-8 -*-
"""
竞品分析服务 - 核心算法

修正后的销量估算、市场集中度、蓝海评分、定价建议算法
"""
import math
import os
import glob
import logging
from typing import List, Optional, Dict, Tuple
from datetime import UTC, datetime, timedelta

from app.models.competitor import (
    CompetitorProduct,
    CompetitorAnalysis,
    CompetitionLevel,
    DataSource,
    PriceRecommendation,
    PriceStrategy,
    REVIEW_RATE,
    CACHE_TTL,
)

logger = logging.getLogger("services.competitor_analytics")


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


# ============================================================
# 销量估算 - 修正版
# ============================================================

def estimate_monthly_sales(
    product: CompetitorProduct,
    review_rate: float = REVIEW_RATE,
) -> int:
    """
    估算商品月销量

    修正后的公式：
    - 优先使用近30天评论数（如果能获取）
    - 否则使用总评论数 / 上架月数 / 评论率

    Args:
        product: 竞品数据
        review_rate: 评论率（默认3%）

    Returns:
        月销量估算值
    """
    # 方法1：近30天评论数（最准确）
    if product.monthly_reviews > 0:
        return int(product.monthly_reviews / review_rate)

    # 方法2：总评论数 / 上架月数（需要上架时间）
    if product.review_count > 0 and product.listing_months > 0:
        avg_monthly_reviews = product.review_count / product.listing_months
        return int(avg_monthly_reviews / review_rate)

    # 方法3：保守估算（假设上架12个月）
    if product.review_count > 0:
        avg_monthly_reviews = product.review_count / 12
        return int(avg_monthly_reviews / review_rate)

    return 0


def estimate_listing_months(product: CompetitorProduct) -> float:
    """
    估算商品上架月数

    基于评论数增长规律估算
    """
    # 如果有明确的上架时间，直接返回
    if product.listing_months > 0:
        return product.listing_months

    # 保守估算：基于评论数
    # 假设月均评论10-50条，估算上架时间
    if product.review_count > 0:
        # 评论越多，可能上架时间越长
        estimated_months = min(24, product.review_count / 30)
        return max(3, estimated_months)

    return 12  # 默认12个月


# ============================================================
# 市场集中度计算 - 修正版
# ============================================================

def calculate_top3_sales_share(competitors: List[CompetitorProduct]) -> float:
    """
    计算TOP3卖家销量占比（市场集中度）

    修正后的公式：
    top3_share = TOP3实际销量 / 市场总销量

    Args:
        competitors: 竞品列表

    Returns:
        TOP3销量占比（0-100）
    """
    if not competitors:
        return 0

    # 计算每个竞品的月销量
    sales_list = [estimate_monthly_sales(c) for c in competitors]

    # 过滤掉无效数据
    valid_sales = [s for s in sales_list if s > 0]

    if not valid_sales:
        return 0

    # 排序取TOP3
    sorted_sales = sorted(valid_sales, reverse=True)
    top3_sales = sum(sorted_sales[:3])
    total_sales = sum(valid_sales)

    if total_sales == 0:
        return 0

    return round(top3_sales / total_sales * 100, 1)


def calculate_fbp_share(competitors: List[CompetitorProduct]) -> float:
    """
    计算FBP卖家占比

    FBP卖家有流量倾斜，占比高说明竞争更激烈
    """
    if not competitors:
        return 0

    fbp_count = sum(1 for c in competitors if c.is_fbp)
    return round(fbp_count / len(competitors) * 100, 1)


# ============================================================
# 蓝海评分 - 修正版
# ============================================================

def calculate_blue_ocean_score(
    search_volume: int,
    competitor_count: int,
    top3_sales_share: float,
    price_range: Tuple[float, float],
    avg_price: float,
    avg_rating: float = 0,
) -> float:
    """
    综合蓝海评分 (0-100)

    评分公式：
    蓝海评分 = 搜索量因子 × 竞争分散度 × 价格空间 × 质量机会

    Args:
        search_volume: 月搜索量
        competitor_count: 竞品数量
        top3_sales_share: TOP3销量占比
        price_range: 价格区间 (min, max)
        avg_price: 市场均价
        avg_rating: 市场平均评分

    Returns:
        蓝海评分 0-100
    """
    if competitor_count == 0 or avg_price == 0:
        return 0

    # 1. 搜索量因子（对数归一化）
    # 搜索量越高，市场越大
    if search_volume > 0:
        volume_score = min(100, math.log10(search_volume + 1) * 25)
    else:
        volume_score = 50  # 无搜索量数据时取中值

    # 2. 竞争分散度 = 1 - 头部集中度
    # 集中度越低，机会越大
    competition_score = max(0, 100 - top3_sales_share)

    # 3. 价格空间 = (最高价 - 最低价) / 均价
    # 价格空间越大，差异化机会越多
    price_spread = (price_range[1] - price_range[0]) / avg_price
    price_score = min(100, price_spread * 80)

    # 4. 质量机会 = 市场评分缺口
    # 平均评分低说明市场质量差，有提升空间
    if avg_rating > 0:
        quality_score = max(0, (5 - avg_rating) * 20)  # 评分缺口越大机会越大
    else:
        quality_score = 50  # 无评分数据时取中值

    # 综合评分（加权平均）
    blue_ocean_score = (
        volume_score * 0.25 +
        competition_score * 0.30 +
        price_score * 0.25 +
        quality_score * 0.20
    )

    return round(blue_ocean_score, 1)


def get_blue_ocean_recommendation(score: float) -> str:
    """根据蓝海评分给出建议"""
    if score >= 70:
        return "蓝海机会：搜索量大、竞争分散、价格空间充足"
    elif score >= 50:
        return "中等机会：有一定市场空间，需差异化定位"
    elif score >= 30:
        return "红海边缘：竞争激烈，建议细分赛道或低价切入"
    else:
        return "红海市场：高度垄断，不建议进入"


# ============================================================
# 智能定价建议 - 修正版
# ============================================================

def get_price_recommendation(
    your_cost_rub: float,
    target_margin: float,
    market_median: float,
    market_avg: float,
    market_min: float,
    blue_ocean_score: float,
    competitor_count: int = 0,
) -> PriceRecommendation:
    """
    智能定价建议

    基于成本保底线 + 市场竞争度策略

    Args:
        your_cost_rub: 你的成本（卢布）
        target_margin: 目标利润率（如0.15表示15%）
        market_median: 市场中位价
        market_avg: 市场均价
        market_min: 市场最低价
        blue_ocean_score: 蓝海评分
        competitor_count: 竞品数量

    Returns:
        PriceRecommendation 定价建议
    """
    # 保本价 = 成本 × (1 + 目标利润率)
    min_profitable = your_cost_rub * (1 + target_margin)

    # 根据蓝海评分选择策略
    if blue_ocean_score >= 60:
        # 蓝海市场：可以溢价
        strategy = PriceStrategy.PREMIUM
        recommended = max(min_profitable, market_median * 1.05)
        premium = max(min_profitable, market_median * 1.15)

    elif blue_ocean_score >= 30:
        # 中等市场：跟随中位价
        strategy = PriceStrategy.COMPETITIVE
        recommended = max(min_profitable, market_median * 0.98)
        premium = max(min_profitable, market_median * 1.10)

    else:
        # 红海市场：略低于中位价抢量
        strategy = PriceStrategy.AGGRESSIVE
        recommended = max(min_profitable, market_median * 0.92)
        premium = max(min_profitable, market_median * 1.05)

    # 确保不低于市场最低价（除非成本更低）
    if recommended < market_min and min_profitable < market_min:
        recommended = min_profitable

    # 计算利润率
    margin_at_recommended = (recommended - your_cost_rub) / recommended * 100 if recommended > 0 else 0

    # 市场对比
    vs_median = (recommended / market_median - 1) * 100 if market_median > 0 else 0
    vs_avg = (recommended / market_avg - 1) * 100 if market_avg > 0 else 0

    return PriceRecommendation(
        min_profitable=round(min_profitable, -1),
        recommended=round(recommended, -1),
        premium=round(premium, -1),
        strategy=strategy,
        margin_at_recommended=round(margin_at_recommended, 1),
        vs_median=round(vs_median, 1),
        vs_avg=round(vs_avg, 1),
    )


# ============================================================
# 价格统计计算
# ============================================================

def calculate_price_stats(competitors: List[CompetitorProduct]) -> Dict:
    """
    计算价格统计指标

    Returns:
        {
            'min': 最低价,
            'max': 最高价,
            'avg': 均价,
            'median': 中位价,
            'std': 标准差,
        }
    """
    prices = [c.price_rub for c in competitors if c.price_rub > 0]

    if not prices:
        return {'min': 0, 'max': 0, 'avg': 0, 'median': 0, 'std': 0}

    sorted_prices = sorted(prices)
    n = len(sorted_prices)

    min_price = sorted_prices[0]
    max_price = sorted_prices[-1]
    avg_price = sum(prices) / n

    # 中位数
    if n % 2 == 0:
        median_price = (sorted_prices[n//2 - 1] + sorted_prices[n//2]) / 2
    else:
        median_price = sorted_prices[n//2]

    # 标准差
    variance = sum((p - avg_price) ** 2 for p in prices) / n
    std_price = math.sqrt(variance)

    return {
        'min': round(min_price, 0),
        'max': round(max_price, 0),
        'avg': round(avg_price, 0),
        'median': round(median_price, 0),
        'std': round(std_price, 0),
    }


def calculate_rating_stats(competitors: List[CompetitorProduct]) -> Dict:
    """
    计算评分统计指标
    """
    ratings = [c.rating for c in competitors if c.rating > 0]
    reviews = [c.review_count for c in competitors if c.review_count > 0]

    avg_rating = sum(ratings) / len(ratings) if ratings else 0
    avg_reviews = sum(reviews) / len(reviews) if reviews else 0

    return {
        'avg_rating': round(avg_rating, 1),
        'avg_reviews': int(avg_reviews),
    }


# ============================================================
# 综合分析函数
# ============================================================

def analyze_competitors(
    competitors: List[CompetitorProduct],
    keyword: str,
    keyword_cn: str = "",
    search_volume: int = 0,
    data_source: DataSource = DataSource.PLAYWRIGHT_CDP,
) -> CompetitorAnalysis:
    """
    综合竞品分析

    Args:
        competitors: 竞品列表
        keyword: 搜索关键词
        keyword_cn: 中文关键词
        search_volume: 搜索量（可选）
        data_source: 数据来源

    Returns:
        CompetitorAnalysis 分析结果
    """
    if not competitors:
        return CompetitorAnalysis(
            keyword=keyword,
            keyword_cn=keyword_cn,
            competitor_count=0,
            competition_level=CompetitionLevel.VERY_LOW,
            data_source=DataSource.UNAVAILABLE,
            data_quality_warnings=["无竞品数据"],
            recommendation="无竞品数据，需手动调研",
        )

    # 价格统计
    price_stats = calculate_price_stats(competitors)

    # 评分统计
    rating_stats = calculate_rating_stats(competitors)

    # 销量估算
    sales_list = [estimate_monthly_sales(c) for c in competitors]
    valid_sales = [s for s in sales_list if s > 0]
    avg_monthly_sales = sum(valid_sales) / len(valid_sales) if valid_sales else 0

    # 市场集中度
    top3_share = calculate_top3_sales_share(competitors)
    fbp_share = calculate_fbp_share(competitors)

    # 蓝海评分
    blue_ocean_score = calculate_blue_ocean_score(
        search_volume=search_volume,
        competitor_count=len(competitors),
        top3_sales_share=top3_share,
        price_range=(price_stats['min'], price_stats['max']),
        avg_price=price_stats['avg'],
        avg_rating=rating_stats['avg_rating'],
    )

    # 竞争度
    competition_level = CompetitionLevel.from_count(len(competitors))

    # 建议
    recommendation = get_blue_ocean_recommendation(blue_ocean_score)

    # 数据质量检查
    warnings = []
    prices_with_price = sum(1 for c in competitors if c.price_rub > 0)
    if prices_with_price < len(competitors) * 0.5:
        warnings.append(f"仅{prices_with_price}/{len(competitors)}个竞品有价格数据")

    ratings_with_rating = sum(1 for c in competitors if c.rating > 0)
    if ratings_with_rating < len(competitors) * 0.3:
        warnings.append(f"仅{ratings_with_rating}/{len(competitors)}个竞品有评分数据")

    return CompetitorAnalysis(
        keyword=keyword,
        keyword_cn=keyword_cn,
        competitor_count=len(competitors),
        competition_level=competition_level,
        data_source=data_source,
        min_price_rub=price_stats['min'],
        max_price_rub=price_stats['max'],
        avg_price_rub=price_stats['avg'],
        median_price_rub=price_stats['median'],
        price_std=price_stats['std'],
        avg_rating=rating_stats['avg_rating'],
        avg_reviews=rating_stats['avg_reviews'],
        avg_monthly_sales=int(avg_monthly_sales),
        top3_sales_share=top3_share,
        fbp_share=fbp_share,
        blue_ocean_score=blue_ocean_score,
        recommendation=recommendation,
        competitors=competitors,
        data_quality_warnings=warnings,
        collected_at=_utcnow_naive(),
    )


# ============================================================
# 缓存管理
# ============================================================

class CompetitorCache:
    """
    竞品数据缓存管理

    使用文件缓存（无Redis依赖）
    """

    def __init__(self, cache_dir: str = None):
        if cache_dir is None:
            import os
            cache_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'competitor_cache')
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)

    def _get_cache_path(self, keyword: str) -> str:
        """获取缓存文件路径"""
        import hashlib
        key_hash = hashlib.md5(keyword.encode()).hexdigest()[:8]
        return os.path.join(self.cache_dir, f"{key_hash}_{keyword[:20]}.json")

    def get(self, keyword: str, category: str = "default") -> Optional[CompetitorAnalysis]:
        """
        获取缓存数据

        Args:
            keyword: 搜索关键词
            category: 品类（用于确定TTL）

        Returns:
            CompetitorAnalysis 或 None（过期/不存在）
        """
        import json
        cache_path = self._get_cache_path(keyword)

        if not os.path.exists(cache_path):
            return None

        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # 检查时效性
            collected_at = datetime.fromisoformat(data.get('collected_at', ''))
            age_seconds = (_utcnow_naive() - collected_at).total_seconds()
            ttl = CACHE_TTL.get(category, CACHE_TTL['default'])

            if age_seconds < ttl:
                logger.info(f"使用缓存数据: {keyword}, 年龄={age_seconds/3600:.1f}h")
                return CompetitorAnalysis(**data)

            logger.info(f"缓存过期: {keyword}, 年龄={age_seconds/3600:.1f}h > TTL={ttl/3600:.1f}h")

        except Exception as e:
            logger.warning(f"读取缓存失败: {e}")

        return None

    def set(self, keyword: str, data: CompetitorAnalysis):
        """设置缓存"""
        import json
        cache_path = self._get_cache_path(keyword)

        try:
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(data.model_dump(), f, ensure_ascii=False, indent=2, default=str)
            logger.info(f"缓存已保存: {keyword}")
        except Exception as e:
            logger.warning(f"保存缓存失败: {e}")

    def clear(self, keyword: str = None):
        """清除缓存"""
        import glob
        if keyword:
            cache_path = self._get_cache_path(keyword)
            if os.path.exists(cache_path):
                os.remove(cache_path)
        else:
            for f in glob.glob(os.path.join(self.cache_dir, "*.json")):
                os.remove(f)


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    # 测试销量估算
    print("=" * 60)
    print("销量估算测试")
    print("=" * 60)

    test_products = [
        CompetitorProduct(product_id="1", title="测试商品A", price_rub=1000, review_count=100, monthly_reviews=10),
        CompetitorProduct(product_id="2", title="测试商品B", price_rub=1500, review_count=500, listing_months=24),
        CompetitorProduct(product_id="3", title="测试商品C", price_rub=800, review_count=50),
    ]

    for p in test_products:
        sales = estimate_monthly_sales(p)
        print(f"  {p.title}: 评论={p.review_count}, 月销量估算={sales}")

    # 测试市场集中度
    print("\n" + "=" * 60)
    print("市场集中度测试")
    print("=" * 60)

    top3_share = calculate_top3_sales_share(test_products)
    print(f"  TOP3销量占比: {top3_share}%")

    # 测试蓝海评分
    print("\n" + "=" * 60)
    print("蓝海评分测试")
    print("=" * 60)

    score = calculate_blue_ocean_score(
        search_volume=5000,
        competitor_count=30,
        top3_sales_share=top3_share,
        price_range=(800, 1500),
        avg_price=1100,
        avg_rating=4.2,
    )
    print(f"  蓝海评分: {score}")
    print(f"  建议: {get_blue_ocean_recommendation(score)}")

    # 测试定价建议
    print("\n" + "=" * 60)
    print("定价建议测试")
    print("=" * 60)

    rec = get_price_recommendation(
        your_cost_rub=600,
        target_margin=0.15,
        market_median=1100,
        market_avg=1100,
        market_min=800,
        blue_ocean_score=score,
    )
    print(f"  保本价: {rec.min_profitable}₽")
    print(f"  建议价: {rec.recommended}₽")
    print(f"  精品价: {rec.premium}₽")
    print(f"  策略: {rec.strategy}")
    print(f"  利润率: {rec.margin_at_recommended}%")
