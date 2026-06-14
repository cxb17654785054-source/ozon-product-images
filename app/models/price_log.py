from datetime import datetime
from sqlalchemy import String, Float, Integer, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PriceLog(Base):
    __tablename__ = "price_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(Integer, ForeignKey("products.id"), index=True)
    old_price_rub: Mapped[float] = mapped_column(Float, default=0)
    new_price_rub: Mapped[float] = mapped_column(Float, default=0)
    reason: Mapped[str] = mapped_column(String(200), default="")
    profit_rate_before: Mapped[float] = mapped_column(Float, default=0)
    profit_rate_after: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
