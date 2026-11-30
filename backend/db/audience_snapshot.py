"""Latest observed subscription audience per UTC calendar day."""

from datetime import date, datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class AudienceSnapshot(Base):
    __tablename__ = "admin_audience_snapshots"

    day: Mapped[date] = mapped_column(primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    total: Mapped[int]
    paid: Mapped[int]
    trial: Mapped[int]
    free: Mapped[int]
