"""Persistence model for provider-managed Wata subscriptions."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from db.base import Base


class WataSubscription(Base):
    __tablename__ = "wata_subscriptions"
    __table_args__ = (Index("ix_wata_subscriptions_user_status", "user_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wata_subscription_id: Mapped[str] = mapped_column(
        String, nullable=False, unique=True, index=True
    )
    anchor_payment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payments.payment_id"), nullable=False, unique=True, index=True
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    interval: Mapped[str] = mapped_column(String(16), nullable=False)
    period: Mapped[int] = mapped_column(Integer, nullable=False)
    max_periods: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    months: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    subscription_terms_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    checkout_bundle_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    period_semantics: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sale_mode: Mapped[str | None] = mapped_column(String, nullable=True)
    tariff_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    charges_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    first_provider_payment_id: Mapped[str | None] = mapped_column(
        String, nullable=True, unique=True, index=True
    )
    last_charge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship("User")
    anchor_payment = relationship("Payment")


__all__ = ["WataSubscription"]
