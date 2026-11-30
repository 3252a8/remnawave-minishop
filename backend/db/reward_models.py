"""Durable entitlements promised to individual accounts."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class RewardGrant(Base):
    __tablename__ = "reward_grants"
    __table_args__ = (
        UniqueConstraint("user_id", "source", "event_key", name="uq_reward_grants_event"),
        Index("ix_reward_grants_pending", "status", "next_attempt_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id", ondelete="CASCADE")
    )
    source: Mapped[str] = mapped_column(String(32))
    event_key: Mapped[str] = mapped_column(String(180))
    days: Mapped[int] = mapped_column(default=0)
    regular_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    premium_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    permanent: Mapped[bool] = mapped_column(default=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    balance_pending: Mapped[bool] = mapped_column(default=False, server_default=false())
    currency: Mapped[str] = mapped_column(String(16), default="")
    tariff_key: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(String(64))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    target_end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    days_applied: Mapped[bool] = mapped_column(default=False)
    traffic_applied: Mapped[bool] = mapped_column(default=False)
    skip_days: Mapped[bool] = mapped_column(default=False)
    skip_traffic: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginRewardMethod(Base):
    __tablename__ = "login_reward_methods"
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    method: Mapped[str] = mapped_column(String(32), primary_key=True)


class LoginRewardSubject(Base):
    __tablename__ = "login_reward_subjects"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
