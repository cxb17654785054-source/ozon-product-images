from datetime import UTC, datetime
from sqlalchemy import String, Float, Integer, DateTime, Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    title_ru: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    title_cn: Mapped[str] = mapped_column(String(500), default="")
    category: Mapped[str] = mapped_column(String(100), default="default")

    # Costs (CNY)
    purchase_price_cny: Mapped[float] = mapped_column(Float, default=0)
    domestic_shipping_cny: Mapped[float] = mapped_column(Float, default=3.0)
    logistics_cost_cny: Mapped[float] = mapped_column(Float, default=0)
    packaging_cost_cny: Mapped[float] = mapped_column(Float, default=1.5)

    # Product specs
    weight_g: Mapped[float] = mapped_column(Float, default=100)
    length_cm: Mapped[float] = mapped_column(Float, default=0)
    width_cm: Mapped[float] = mapped_column(Float, default=0)
    height_cm: Mapped[float] = mapped_column(Float, default=0)

    # Ozon listing
    ozon_product_id: Mapped[int] = mapped_column(Integer, default=0)
    ozon_offer_id: Mapped[str] = mapped_column(String(100), default="")
    current_price_rub: Mapped[float] = mapped_column(Float, default=0)
    suggested_price_rub: Mapped[float] = mapped_column(Float, default=0)

    # Profit strategy
    profit_strategy: Mapped[str] = mapped_column(String(50), default="profit")
    target_profit_rate: Mapped[float] = mapped_column(Float, default=0.40)

    # Listing status
    is_listed: Mapped[bool] = mapped_column(Boolean, default=False)
    listing_status: Mapped[str] = mapped_column(String(50), default="draft")

    # Source info
    source_url: Mapped[str] = mapped_column(String(1000), default="")
    source_platform: Mapped[str] = mapped_column(String(50), default="")

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive, onupdate=_utcnow_naive)

    def __repr__(self):
        return f"<Product(sku='{self.sku}', title='{self.title_ru[:30]}...')>"
