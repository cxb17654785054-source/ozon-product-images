# -*- coding: utf-8 -*-
"""
竞品分析数据模型 - 统一定义

消除多文件重复定义，确保数据结构一致性
"""
from enum import Enum
from datetime import datetime
from typing import List, Optional, Tuple
from pydantic import BaseModel, Field


# ============================================================
# 枚举定义
# ============================================================

class CompetitionLevel(str, Enum):
    """
    竞争度等级 - 统一标准

    基于竞品数量划分：
    - VERY_LOW: <10 个竞品，蓝海机会
    - LOW: 10-30 个竞品，低竞争
    - MEDIUM: 30-60 个竞品，中等竞争
    - HIGH: 60-120 个竞品，高竞争
    - VERY_HIGH: >120 个竞品，红海市场
    """
    VERY_LOW = "very_low"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"

    @classmethod
    def from_count(cls, count: int) -> "CompetitionLevel":
        """根据竞品数量判断竞争度"""
        if count < 10:
            return cls.VERY_LOW
        elif count < 30:
            return cls.LOW
        elif count < 60:
            return cls.MEDIUM
        elif count < 120:
            return cls.HIGH
        else:
            return cls.VERY_HIGH


class DataSource(str, Enum):
    """数据来源"""
    OZON_API = "ozon_api"           # Ozon官方API
    PLAYWRIGHT_CDP = "playwright_cdp"  # CDP操作本地Chrome
    PLAYWRIGHT_MCP = "playwright_mcp"  # Playwright MCP
    PLAYWRIGHT_LOCAL = "playwright_local"  # 本地Playwright
    MANUAL_ENTRY = "manual_entry"   # 手动录入
    CACHE = "cache"                 # 缓存数据
    UNAVAILABLE = "unavailable"     # 数据不可用


class PriceStrategy(str, Enum):
    """定价策略"""
    PREMIUM = "premium"         # 溢价策略（蓝海市场）
    COMPETITIVE = "competitive" # 竞争策略（中等市场）
    AGGRESSIVE = "aggressive"   # 激进策略（红海市场）


# ============================================================
# 竞品数据模型
# ============================================================

class CompetitorProduct(BaseModel):
    """
    竞品商品数据

    包含商品基本信息、价格、评分、销量估算
    """
    product_id: str = ""
    title: str = ""
    price_rub: float = Field(default=0, ge=0, description="当前售价（卢布）")
    original_price_rub: float = Field(default=0, ge=0, description="原价/黑标价")
    rating: float = Field(default=0, ge=0, le=5, description="评分 0-5")
    review_count: int = Field(default=0, ge=0, description="总评论数")
    monthly_reviews: int = Field(default=0, ge=0, description="近30天评论数")
    sales_estimate: int = Field(default=0, ge=0, description="月销量估算")
    image_url: str = ""
    product_url: str = ""
    seller_name: str = ""
    is_fbp: bool = Field(default=False, description="是否FBP卖家")
    listing_months: float = Field(default=12, description="上架月数估算")
    collected_at: datetime = Field(default_factory=datetime.utcnow)

    @property
    def price_discount(self) -> float:
        """折扣率"""
        if self.original_price_rub > 0:
            return round(1 - self.price_rub / self.original_price_rub, 2)
        return 0


class CompetitorAnalysis(BaseModel):
    """
    竞品分析结果

    包含市场概况、价格分布、竞争度分析、蓝海评分
    """
    keyword: str
    keyword_cn: str = ""
    competitor_count: int = Field(default=0, ge=0)
    competition_level: CompetitionLevel = CompetitionLevel.VERY_LOW
    data_source: DataSource = DataSource.UNAVAILABLE

    # 价格分析
    min_price_rub: float = Field(default=0, ge=0)
    max_price_rub: float = Field(default=0, ge=0)
    avg_price_rub: float = Field(default=0, ge=0)
    median_price_rub: float = Field(default=0, ge=0)
    price_std: float = Field(default=0, ge=0, description="价格标准差")

    # 质量分析
    avg_rating: float = Field(default=0, ge=0, le=5)
    avg_reviews: int = Field(default=0, ge=0)
    avg_monthly_sales: int = Field(default=0, ge=0, description="平均月销量")

    # 市场结构
    top3_sales_share: float = Field(default=0, ge=0, le=100, description="TOP3销量占比")
    fbp_share: float = Field(default=0, ge=0, le=100, description="FBP卖家占比")

    # 蓝海分析
    blue_ocean_score: float = Field(default=0, ge=0, le=100, description="蓝海评分 0-100")
    recommendation: str = ""

    # 详细数据
    competitors: List[CompetitorProduct] = Field(default_factory=list)
    top_sellers: List[dict] = Field(default_factory=list)
    data_quality_warnings: List[str] = Field(default_factory=list)
    collected_at: datetime = Field(default_factory=datetime.utcnow)

    @property
    def price_range(self) -> Tuple[float, float]:
        """价格区间"""
        return (self.min_price_rub, self.max_price_rub)

    @property
    def is_data_available(self) -> bool:
        """数据是否可用"""
        return self.competitor_count > 0 and self.data_source != DataSource.UNAVAILABLE


# ============================================================
# 定价建议模型
# ============================================================

class PriceRecommendation(BaseModel):
    """
    智能定价建议

    基于成本、目标利润率、市场竞争度给出定价建议
    """
    min_profitable: float = Field(description="保本价（最低盈利价）")
    recommended: float = Field(description="建议售价")
    premium: float = Field(description="精品价（溢价定位）")
    strategy: PriceStrategy = Field(description="推荐策略")
    margin_at_recommended: float = Field(description="建议价的利润率%")

    # 市场对比
    vs_median: float = Field(default=0, description="建议价 vs 市场中位价%")
    vs_avg: float = Field(default=0, description="建议价 vs 市场均价%")


# ============================================================
# 常量配置
# ============================================================

# 评论率：电商平均约 3% 的买家会留下评论
REVIEW_RATE = 0.03

# 缓存TTL配置（秒）
CACHE_TTL = {
    "electronics": 6 * 3600,    # 电子产品：6小时（价格波动大）
    "fashion": 12 * 3600,       # 服装：12小时
    "home": 24 * 3600,          # 家居：24小时
    "pet": 24 * 3600,           # 宠物用品：24小时
    "default": 24 * 3600,       # 默认：24小时
}

# 竞争度阈值（统一标准）
COMPETITION_THRESHOLDS = {
    "very_low": 10,
    "low": 30,
    "medium": 60,
    "high": 120,
}
