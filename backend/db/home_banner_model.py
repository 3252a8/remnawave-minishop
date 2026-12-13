"""Scheduled localized announcements on the cabinet home screen."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class HomeBanner(Base):
    __tablename__ = "home_banners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    tone: Mapped[str] = mapped_column(String(12))
    color: Mapped[str | None] = mapped_column(String(7))
    icon: Mapped[str | None] = mapped_column(String(64))
    icon_custom_emoji_id: Mapped[str | None] = mapped_column(String(20))
    texts: Mapped[dict[str, dict[str, str]]] = mapped_column(JSON)
    audience_targets: Mapped[list[str]] = mapped_column(JSON, server_default="[]")
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Optional button: {"kind": "checkout_promo", "promo_code": ..., "hide_unavailable": ...}.
    action: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class HomeBannerDismissal(Base):
    __tablename__ = "home_banner_dismissals"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    banner_key: Mapped[str] = mapped_column(String(120), primary_key=True)
