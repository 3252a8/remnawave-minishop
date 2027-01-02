"""People who use part of another customer's devices under their own account."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.sql import func

from db.base import Base


class FamilyMember(Base):
    """An invitation while ``member_id`` is empty, then the access it turned into.

    ``paused_at`` marks access that ended together with the owner's subscription. The
    membership stays, so the owner's renewal restores it. ``choose_until`` is set for
    everybody while they do not fit the owner's smaller tariff together: on that day the
    access of those who are too many is closed.
    """

    __tablename__ = "family_members"
    __table_args__ = (
        Index(
            "uq_family_members_active_member",
            "member_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index("ix_family_members_owner_status", "owner_id", "status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_id = Column(
        BigInteger, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_id = Column(
        BigInteger, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=True, index=True
    )
    name = Column(String(40), nullable=False)
    devices = Column(Integer, nullable=False)
    share_premium = Column(Boolean, nullable=False, default=False, server_default="false")
    status = Column(String(12), nullable=False, default="invited", server_default="invited")
    token = Column(String(64), nullable=True, unique=True)
    invite_expires_at = Column(DateTime(timezone=True), nullable=True)
    # The owner's device this person already used, offered for removal after joining.
    device_token = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    joined_at = Column(DateTime(timezone=True), nullable=True)
    # From the first to the last day the person could spend the owner's premium traffic.
    premium_since = Column(DateTime(timezone=True), nullable=True)
    premium_until = Column(DateTime(timezone=True), nullable=True)
    # Premium traffic spent from the owner's allowance in the period that began on
    # ``premium_period``, and what to add to the panel's number of that profile to get it.
    premium_used_bytes = Column(BigInteger, nullable=False, default=0, server_default="0")
    premium_shift_bytes = Column(BigInteger, nullable=False, default=0, server_default="0")
    premium_period = Column(Date, nullable=True)
    premium_profile = Column(String(64), nullable=True)
    # After the access: what the profile had used on its last day when a plan of the person's own
    # was counted first, measured on the servers of that plan.
    premium_left_bytes = Column(BigInteger, nullable=True)
    # Regular traffic spent from the owner's allowance in the owner's current period, and the
    # lifetime counter of the panel profile it was last measured with.
    traffic_used_bytes = Column(BigInteger, nullable=False, default=0, server_default="0")
    traffic_mark_bytes = Column(BigInteger, nullable=True)
    traffic_profile = Column(String(64), nullable=True)
    paused_at = Column(DateTime(timezone=True), nullable=True)
    choose_until = Column(DateTime(timezone=True), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    close_reason = Column(String(24), nullable=True)
