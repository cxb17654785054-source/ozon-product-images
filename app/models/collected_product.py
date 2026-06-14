from datetime import UTC, datetime
from typing import Optional
from sqlalchemy import String, Float, Integer, DateTime, Boolean, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class CollectedProduct(Base):
    """从1688采集的商品数据"""
    __tablename__ = "collected_products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 基本信息
    name: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(200), default="")
    keyword_ru: Mapped[str] = mapped_column(String(500), default="")
    # 价格
    price_cny: Mapped[float] = mapped_column(Float, default=0)
    price_range_min: Mapped[float] = mapped_column(Float, default=0)
    price_range_max: Mapped[float] = mapped_column(Float, default=0)
    # 重量尺寸
    weight_g: Mapped[float] = mapped_column(Float, default=0)
    length_cm: Mapped[float] = mapped_column(Float, default=0)
    width_cm: Mapped[float] = mapped_column(Float, default=0)
    height_cm: Mapped[float] = mapped_column(Float, default=0)
    # 售价（用户设置或系统建议）
    sell_price_rub: Mapped[float] = mapped_column(Float, default=0)
    # 供应商
    supplier: Mapped[str] = mapped_column(String(200), default="")
    url_1688: Mapped[str] = mapped_column(String(1000), default="")
    # 物流
    logistics_type: Mapped[str] = mapped_column(String(50), default="express_small")
    fulfillment: Mapped[str] = mapped_column(String(50), default="rfbs")
    shipping_fee: Mapped[float] = mapped_column(Float, default=-1)
    is_free_shipping: Mapped[bool] = mapped_column(Boolean, default=False)
    # 商品详情
    main_image: Mapped[str] = mapped_column(String(1000), default="")
    images: Mapped[str] = mapped_column(Text, default="[]")  # JSON array
    min_order: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[str] = mapped_column(Text, default="")
    sales_count: Mapped[int] = mapped_column(Integer, default=0)
    # SKU 多规格
    sku_options: Mapped[str] = mapped_column(Text, default="[]")  # JSON array, 如 ["白色","黑色","蓝色"]
    sku_prices: Mapped[str] = mapped_column(Text, default="[]")
    sku_weights: Mapped[str] = mapped_column(Text, default="[]")  # JSON array, SKU级重量 [160, 160]
    sku_images: Mapped[str] = mapped_column(Text, default="[]")   # JSON array, 如 [25.0, 30.0, 45.0]
    sku_selected_index: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)  # 用户选中的SKU索引
    main_sku_name: Mapped[str] = mapped_column(String(500), default="")  # 主图匹配的SKU名称
    main_sku_price: Mapped[float] = mapped_column(Float, default=0)  # 主SKU价格
    needs_manual_selection: Mapped[bool] = mapped_column(Boolean, default=False)  # 主图无法精确匹配，需要手动选择
    sku_yinliu_flags: Mapped[str] = mapped_column(Text, default="[]")  # JSON array of booleans, 引流SKU标记
    # v2 新增：AI 内容生成字段
    title_ru_seo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # 俄语SEO标题
    topic_tags: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default="[]")  # JSON ["tag1","tag2"]
    rich_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Rich内容描述
    ozon_category_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # Ozon类目ID
    ozon_attributes: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default="{}")  # JSON {attr_id: value}
    content_rating_predicted: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 预估内容评分 0-100
    review_count: Mapped[int] = mapped_column(Integer, default=0)
    page_html: Mapped[str] = mapped_column(Text, default="")  # 页面HTML片段
    all_images: Mapped[str] = mapped_column(Text, default="[]")  # 所有图片URL
    api_data: Mapped[str] = mapped_column(Text, default="")  # 1688内部API响应
    price_history: Mapped[str] = mapped_column(Text, default="[]")  # 价格变更历史
    # 流水线状态
    pipeline_status: Mapped[str] = mapped_column(String(50), default="pending")  # pending/running/completed/failed
    pipeline_result: Mapped[str] = mapped_column(Text, default="{}")  # JSON
    verdict: Mapped[str] = mapped_column(String(50), default="unknown")
    # 手动录入竞品
    manual_competitors: Mapped[str] = mapped_column(Text, default="[]")  # JSON array of {title, price_rub}
    # 时间戳
    collected_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive, onupdate=_utcnow_naive)

    def __repr__(self):
        return f"<CollectedProduct(id={self.id}, name='{self.name[:30]}...')>"
