# -*- coding: utf-8 -*-
"""
竞品历史数据模型

存储竞品分析历史，支持趋势分析
"""
from datetime import datetime
from sqlalchemy import Column, Integer, Float, String, DateTime, JSON, Text
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class CompetitorHistory(Base):
    """
    竞品分析历史记录

    用于：
    - 价格趋势分析
    - 竞争度变化追踪
    - 蓝海评分历史
    """
    __tablename__ = "competitor_history"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # 搜索关键词
    keyword = Column(String(100), nullable=False, index=True)
    keyword_cn = Column(String(100), default="")

    # 分析时间
    analyzed_at = Column(DateTime, default=datetime.utcnow, index=True)

    # 数据来源
    data_source = Column(String(20), default="unknown")
    competitor_count = Column(Integer, default=0)
    competition_level = Column(String(20), default="unknown")

    # 价格数据
    min_price_rub = Column(Float, default=0)
    max_price_rub = Column(Float, default=0)
    avg_price_rub = Column(Float, default=0)
    median_price_rub = Column(Float, default=0)
    price_std = Column(Float, default=0)

    # 市场数据
    avg_rating = Column(Float, default=0)
    avg_reviews = Column(Integer, default=0)
    avg_monthly_sales = Column(Integer, default=0)
    top3_sales_share = Column(Float, default=0)
    fbp_share = Column(Float, default=0)

    # 蓝海评分
    blue_ocean_score = Column(Float, default=0)
    search_volume = Column(Integer, default=0)

    # 详细数据（JSON）
    top_sellers = Column(JSON, default=list)
    data_quality_warnings = Column(JSON, default=list)

    # 建议
    recommendation = Column(Text, default="")

    def to_dict(self):
        """转换为字典"""
        return {
            "id": self.id,
            "keyword": self.keyword,
            "keyword_cn": self.keyword_cn,
            "analyzed_at": self.analyzed_at.isoformat() if self.analyzed_at else None,
            "data_source": self.data_source,
            "competitor_count": self.competitor_count,
            "competition_level": self.competition_level,
            "min_price_rub": self.min_price_rub,
            "max_price_rub": self.max_price_rub,
            "avg_price_rub": self.avg_price_rub,
            "median_price_rub": self.median_price_rub,
            "price_std": self.price_std,
            "avg_rating": self.avg_rating,
            "avg_reviews": self.avg_reviews,
            "avg_monthly_sales": self.avg_monthly_sales,
            "top3_sales_share": self.top3_sales_share,
            "fbp_share": self.fbp_share,
            "blue_ocean_score": self.blue_ocean_score,
            "search_volume": self.search_volume,
            "recommendation": self.recommendation,
        }


class CompetitorPriceHistory(Base):
    """
    单个竞品价格历史

    用于追踪具体竞品的价格变化
    """
    __tablename__ = "competitor_price_history"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # 竞品信息
    product_id = Column(String(50), nullable=False, index=True)
    title = Column(String(200), default="")
    seller_name = Column(String(100), default="")

    # 价格记录
    price_rub = Column(Float, nullable=False)
    original_price_rub = Column(Float, default=0)
    recorded_at = Column(DateTime, default=datetime.utcnow, index=True)

    # 关联关键词
    keyword = Column(String(100), index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "product_id": self.product_id,
            "title": self.title,
            "seller_name": self.seller_name,
            "price_rub": self.price_rub,
            "original_price_rub": self.original_price_rub,
            "recorded_at": self.recorded_at.isoformat() if self.recorded_at else None,
            "keyword": self.keyword,
        }