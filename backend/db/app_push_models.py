"""Encrypted native App Push device registrations and durable delivery queue.

Rows are owned by the built-in ``app_push`` plugin. Device push tokens (FCM,
and future APNs / inbox transports) are stored only as AES-GCM ciphertext; the
plaintext token is represented by its SHA-256 hash for device identity and
deduplication.
"""

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from db.base import Base


class AppPushDevice(Base):
    __tablename__ = "ext_app_push_devices"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_ext_app_push_device_token_hash"),
        Index("ix_ext_app_push_devices_user_active", "user_id", "revoked_at"),
        Index("ix_ext_app_push_devices_platform_active", "platform", "revoked_at"),
    )

    id = Column(String(32), primary_key=True)
    user_id = Column(BigInteger, nullable=False, index=True)
    platform = Column(String(16), nullable=False, default="android")
    transport = Column(String(16), nullable=False, default="fcm")
    token_hash = Column(String(64), nullable=False, unique=True)
    token_ciphertext = Column(LargeBinary, nullable=False)
    hwid_token = Column(String(64), nullable=True, index=True)
    device_label = Column(String(120), nullable=False, default="")
    app_version = Column(String(32), nullable=False, default="")
    app_flavor = Column(String(16), nullable=False, default="")
    locale = Column(String(16), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    last_seen_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    revoked_at = Column(DateTime(timezone=True), nullable=True)


class AppPushDelivery(Base):
    __tablename__ = "ext_app_push_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "occurrence_id",
            "device_id",
            name="uq_ext_app_push_delivery_occurrence_device",
        ),
        UniqueConstraint(
            "broadcast_delivery_id",
            name="uq_ext_app_push_delivery_broadcast_delivery",
        ),
        Index("ix_ext_app_push_deliveries_state_next", "state", "next_attempt_at"),
        Index("ix_ext_app_push_deliveries_device_state", "device_id", "state"),
        Index("ix_ext_app_push_deliveries_broadcast_state", "broadcast_id", "state"),
    )

    id = Column(String(32), primary_key=True)
    kind = Column(String(16), nullable=False, default="notification")
    user_id = Column(BigInteger, nullable=False, index=True)
    device_id = Column(String(32), nullable=False, index=True)
    occurrence_id = Column(String(128), nullable=True, index=True)
    broadcast_id = Column(BigInteger, nullable=True, index=True)
    broadcast_delivery_id = Column(BigInteger, nullable=True, index=True)
    category = Column(String(32), nullable=False, default="subscriptions")
    event_type = Column(String(64), nullable=False, default="")
    title = Column(String(160), nullable=False, default="")
    body = Column(String(300), nullable=False, default="")
    route = Column(String(512), nullable=False, default="/")
    tag = Column(String(64), nullable=True)
    priority = Column(String(16), nullable=False, default="normal")
    state = Column(String(16), nullable=False, default="queued", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=6)
    next_attempt_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    lease_until = Column(DateTime(timezone=True), nullable=True)
    lease_token = Column(String(64), nullable=True)
    error_code = Column(String(64), nullable=True)
    callback_reported_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    sent_at = Column(DateTime(timezone=True), nullable=True)
