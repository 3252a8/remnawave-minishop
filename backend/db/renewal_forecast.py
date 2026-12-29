"""Most recent admin renewal scenario per currency, shared by frontend replicas."""

from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class RenewalForecast(Base):
    __tablename__ = "admin_renewal_forecasts"

    currency: Mapped[str] = mapped_column(primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    summary: Mapped[dict] = mapped_column(JSON)


class RenewalForecastMonth(Base):
    """The last forecast of a month made before it began, kept to compare with the result."""

    __tablename__ = "admin_renewal_forecast_months"

    currency: Mapped[str] = mapped_column(primary_key=True)
    month: Mapped[date] = mapped_column(Date, primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expected: Mapped[str] = mapped_column(comment="Net of provider fees, a decimal string")
