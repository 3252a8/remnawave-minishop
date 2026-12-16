"""Latest observed subscription audience per UTC calendar day."""

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, DateTime, false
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
    # Users outside the trial segment by tariff key; "" means no tariff.
    tariffs: Mapped[dict[str, int] | None] = mapped_column(JSON(none_as_null=True))
    # Estimated from purchases for days recorded before tariffs were counted.
    tariffs_restored: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # All active users by where they came from: partner, invited, ad or self.
    sources: Mapped[dict[str, int] | None] = mapped_column(JSON(none_as_null=True))
    # Estimated from current attributions for days recorded before sources were counted.
    sources_restored: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
