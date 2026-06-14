from datetime import datetime
from sqlalchemy import String, Float, Integer, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cny_to_rub: Mapped[float] = mapped_column(Float, nullable=False)
    cny_to_usd: Mapped[float] = mapped_column(Float, default=0)
    rub_to_usd: Mapped[float] = mapped_column(Float, default=0)
    source: Mapped[str] = mapped_column(String(100), default="api")
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
