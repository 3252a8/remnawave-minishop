"""Most recent admin renewal scenario per currency, shared by frontend replicas."""

from datetime import datetime

from sqlalchemy import JSON, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class RenewalForecast(Base):
    __tablename__ = "admin_renewal_forecasts"

    currency: Mapped[str] = mapped_column(primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    summary: Mapped[dict] = mapped_column(JSON)
