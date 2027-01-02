from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    select,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship
from sqlalchemy.sql import func

from db import cleaned_trial_models as cleaned_trial_models
from db import provider_mandate_models, subscription_notification_models
from db.audience_snapshot import AudienceSnapshot as AudienceSnapshot
from db.base import Base
from db.payment_model import Payment as Payment
from db.promo_models import (
    PromoCode as PromoCode,
)
from db.promo_models import (
    PromoCodeActivation as PromoCodeActivation,
)
from db.subscription_model import Subscription as Subscription
from db.user_account_identity_columns import UserAccountIdentityColumns
from db.user_notification_preference_columns import UserNotificationPreferenceColumns
from db.user_telegram_state_columns import UserTelegramStateColumns


class User(
    UserAccountIdentityColumns, UserNotificationPreferenceColumns, UserTelegramStateColumns, Base
):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    username: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String, nullable=True, unique=True, index=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notification_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    password_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    telegram_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True, unique=True, index=True
    )
    telegram_photo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    first_name: Mapped[str | None] = mapped_column(String, nullable=True)
    last_name: Mapped[str | None] = mapped_column(String, nullable=True)
    language_code: Mapped[str | None] = mapped_column(String, default="ru")
    registration_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    is_banned: Mapped[bool | None] = mapped_column(Boolean, default=False)
    inactive_device_cleanup: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    suspended_subscription_id = column_property(
        select(Subscription.subscription_id)
        .where(Subscription.user_id == user_id, Subscription.suspended_at.is_not(None))
        .correlate_except(Subscription)
        .scalar_subquery(),
        expire_on_flush=False,
        deferred=True,
        raiseload=True,
    )
    panel_user_uuid: Mapped[str | None] = mapped_column(
        String, nullable=True, unique=True, index=True
    )
    managed_panel_tariff_tag: Mapped[str | None] = mapped_column(String(255), nullable=True)
    referral_code: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
    referred_by_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=True
    )
    lifetime_used_traffic_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    lifetime_used_traffic_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    trial_eligibility_reset_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    referral_reward_balance: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    referral_welcome_bonus_claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    period_accrual_reserved_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    referrer = relationship("User", remote_side=[user_id], backref="referrals")
    subscriptions = relationship(
        "Subscription", back_populates="user", cascade="all, delete-orphan"
    )
    payments = relationship("Payment", back_populates="user", cascade="all, delete-orphan")
    promo_code_activations = relationship(
        "PromoCodeActivation", back_populates="user", cascade="all, delete-orphan"
    )
    message_logs_authored = relationship(
        "MessageLog",
        foreign_keys="MessageLog.user_id",
        back_populates="author_user",
        cascade="all, delete-orphan",
    )
    message_logs_targeted = relationship(
        "MessageLog",
        foreign_keys="MessageLog.target_user_id",
        back_populates="target_user",
        cascade="all, delete-orphan",
    )
    panel_squad_overrides = relationship(
        "UserPanelSquadOverride",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<User(user_id={self.user_id}, username='{self.username}')>"


Index("ix_users_lower_email", func.lower(User.email))
Index("ix_users_lower_username", func.lower(User.username))
Index(
    "ix_users_referrer",
    User.referred_by_id,
    postgresql_where=User.referred_by_id.is_not(None),
    sqlite_where=User.referred_by_id.is_not(None),
)


class UserTelegramAvatar(Base):
    __tablename__ = "user_telegram_avatars"

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.user_id"),
        primary_key=True,
        index=True,
    )
    file_unique_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False, default="image/jpeg")
    image_bytes: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user = relationship("User")


class UserPanelSquadOverride(Base):
    __tablename__ = "user_panel_squad_overrides"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "panel_user_uuid",
            "kind",
            "override_key",
            name="uq_user_panel_squad_override_key",
        ),
        Index("ix_user_panel_squad_overrides_user_active", "user_id", "is_active"),
        Index(
            "ix_user_panel_squad_overrides_panel_active",
            "panel_user_uuid",
            "is_active",
        ),
        Index("ix_user_panel_squad_overrides_kind_squad", "kind", "squad_uuid"),
    )

    override_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=False, index=True
    )
    panel_user_uuid: Mapped[str] = mapped_column(String, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    override_key: Mapped[str] = mapped_column(String, nullable=False)
    squad_uuid: Mapped[str | None] = mapped_column(String, nullable=True)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="set")
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_admin_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    user = relationship("User", back_populates="panel_squad_overrides")


class AutoRenewCycle(Base):
    """Durable coordinator for one subscription renewal billing cycle."""

    __tablename__ = "auto_renew_cycles"
    __table_args__ = (
        UniqueConstraint(
            "subscription_id",
            "cycle_anchor",
            name="uq_auto_renew_cycles_subscription_anchor",
        ),
        Index("ix_auto_renew_cycles_state_next_attempt", "state", "next_attempt_at"),
        Index("ix_auto_renew_cycles_user_state", "user_id", "state"),
    )

    cycle_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subscriptions.subscription_id"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    cycle_anchor: Mapped[date] = mapped_column(Date, nullable=False)
    renewal_cycle_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="scheduled", index=True)
    base_idempotence_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    consent_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payment_method_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("user_payment_methods.method_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    payment_method_provider_id: Mapped[str] = mapped_column(String, nullable=False)
    financial_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    transport_replays: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    current_payment_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    request_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    last_failure_kind: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    last_http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_provider_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cancellation_party: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    stopped_reason: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    retry_notified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    subscription = relationship("Subscription")
    user = relationship("User")
    payment_method = relationship("UserPaymentMethod")


class EmailVerificationCode(Base):
    __tablename__ = "email_verification_codes"

    code_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String, nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String, nullable=False)
    magic_token_hash: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    purpose: Mapped[str] = mapped_column(String, nullable=False, index=True)
    target_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.user_id"),
        nullable=True,
        index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="active", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    target_user = relationship("User")


class SecurityThrottle(Base):
    __tablename__ = "security_throttles"

    throttle_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    identifier: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    window_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("scope", "identifier", name="uq_security_throttles_scope_identifier"),
    )


class TributeEntitlement(Base):
    """Provider-side subscription binding kept stable across tariff config edits."""

    __tablename__ = "tribute_entitlements"
    __table_args__ = (
        UniqueConstraint(
            "tribute_subscription_id",
            "trb_user_id",
            name="uq_tribute_entitlements_subscription_user",
        ),
        Index(
            "ix_tribute_entitlements_telegram_subscription",
            "telegram_user_id",
            "tribute_subscription_id",
        ),
    )

    entitlement_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tribute_subscription_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    tribute_period_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    trb_user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=True, index=True
    )
    tariff_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    duration_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    period_semantics: Mapped[str | None] = mapped_column(String(32), nullable=True)
    subscription_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    active_until: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    last_event_name: Mapped[str] = mapped_column(String(64), nullable=False)
    last_event_created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    last_event_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user = relationship("User")


class TributeWebhookEvent(Base):
    """Immutable, privacy-minimized receipt used for webhook idempotency."""

    __tablename__ = "tribute_webhook_events"

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    event_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tribute_subscription_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    tribute_period_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    trb_user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    event_created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    event_sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="processing", index=True
    )
    status_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payment_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("payments.payment_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    payment = relationship("Payment")


class TributeProductPurchase(Base):
    """Immutable SKU snapshot and lifecycle for one Tribute Digital Product purchase."""

    __tablename__ = "tribute_product_purchases"

    purchase_row_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tribute_purchase_id: Mapped[int] = mapped_column(
        BigInteger, nullable=False, unique=True, index=True
    )
    tribute_transaction_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tribute_product_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    trb_user_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=True, index=True
    )
    tariff_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    sale_mode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    units: Mapped[float | None] = mapped_column(Float, nullable=True)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="processing", index=True
    )
    status_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payment_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("payments.payment_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    purchase_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refund_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user = relationship("User")
    payment = relationship("Payment")


class TributeShopWebhookEvent(Base):
    """Durable receipt for one semantic Tribute Shop webhook delivery."""

    __tablename__ = "tribute_shop_webhook_events"

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    event_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    order_uuid: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    event_created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    event_sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    transaction_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="processing", index=True
    )
    status_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payment_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("payments.payment_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    payment = relationship("Payment")


class TrafficTopup(Base):
    __tablename__ = "traffic_topups"

    topup_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscriptions.subscription_id"), nullable=False, index=True
    )
    payment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("payments.payment_id"), nullable=True, index=True
    )
    purchased_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False, index=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    subscription = relationship("Subscription")
    payment = relationship("Payment")


class FlexibleTrafficLimit(Base):
    """A resettable tariff quota override valid for an entitlement window.

    Unlike :class:`TrafficTopup`, this value replaces the tariff baseline for
    every accounting reset inside its window and is never a consumable balance.
    Multiple rows may overlap after an upgrade; the highest active limit wins,
    preserving already-paid entitlement while allowing future downgrades.
    """

    __tablename__ = "flexible_traffic_limits"
    __table_args__ = (
        UniqueConstraint(
            "payment_id",
            "kind",
            "valid_from",
            "valid_until",
            name="uq_flexible_traffic_limit_payment_window",
        ),
        Index(
            "ix_flexible_traffic_limits_subscription_window",
            "subscription_id",
            "kind",
            "valid_from",
            "valid_until",
        ),
    )

    limit_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscriptions.subscription_id"), nullable=False, index=True
    )
    payment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("payments.payment_id"), nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    tariff_key: Mapped[str] = mapped_column(String, nullable=False, index=True)
    limit_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    monthly_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    monthly_stars_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    subscription = relationship("Subscription")
    payment = relationship("Payment")


class HwidDevicePurchase(Base):
    __tablename__ = "hwid_device_purchases"
    __table_args__ = (
        Index(
            "ix_hwid_device_purchases_subscription_window",
            "subscription_id",
            "valid_from",
            "valid_until",
        ),
    )

    purchase_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscriptions.subscription_id"), nullable=False, index=True
    )
    payment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("payments.payment_id"), nullable=True, index=True
    )
    purchased_devices: Mapped[int] = mapped_column(Integer, nullable=False)
    traffic_bonus_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    subscription = relationship("Subscription")
    payment = relationship("Payment")


class TrafficWarning(Base):
    __tablename__ = "traffic_warnings"
    __table_args__ = (
        UniqueConstraint(
            "subscription_id", "period_start_at", "level", name="uq_traffic_warning_period_level"
        ),
    )

    warning_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscriptions.subscription_id"), nullable=False, index=True
    )
    period_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    traffic_limit_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    subscription = relationship("Subscription")


class SubscriptionNotification(Base):
    __tablename__ = "subscription_notifications"
    __table_args__ = (
        UniqueConstraint(
            "subscription_id",
            "notification_key",
            name="uq_subscription_notification_key",
        ),
    )

    notification_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscriptions.subscription_id"), nullable=False, index=True
    )
    notification_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    subscription = relationship("Subscription")


class TariffChange(Base):
    promo_code_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("promo_codes.promo_code_id", ondelete="SET NULL"), nullable=True
    )
    __tablename__ = "tariff_changes"

    change_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscriptions.subscription_id"), nullable=False, index=True
    )
    from_tariff_key: Mapped[str | None] = mapped_column(String, nullable=True)
    to_tariff_key: Mapped[str] = mapped_column(String, nullable=False)
    mode: Mapped[str] = mapped_column(String, nullable=False, index=True)
    payment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("payments.payment_id"), nullable=True, index=True
    )
    days_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    days_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    converted_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    converted_hwid_value_rub: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    converted_hwid_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    eff_price_before: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    eff_price_after: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    subscription = relationship("Subscription")
    payment = relationship("Payment")


class UserBilling(Base):
    __tablename__ = "user_billing"

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.user_id"), primary_key=True)
    # Saved payment method for off-session recurring charges (YooKassa)
    yookassa_payment_method_id: Mapped[str | None] = mapped_column(
        String, nullable=True, unique=True
    )
    card_last4: Mapped[str | None] = mapped_column(String, nullable=True)
    card_network: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    user = relationship("User")


class UserPaymentMethod(Base):
    __tablename__ = "user_payment_methods"

    method_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String, nullable=False, default="yookassa", index=True)
    provider_payment_method_id: Mapped[str] = mapped_column(
        String, nullable=False, unique=True, index=True
    )
    card_last4: Mapped[str | None] = mapped_column(String, nullable=True)
    card_network: Mapped[str | None] = mapped_column(String, nullable=True)
    is_default: Mapped[bool | None] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    user = relationship("User")
    __table_args__ = (
        UniqueConstraint("user_id", "provider_payment_method_id", name="uq_user_provider_method"),
    )


class PlategaSubscription(Base):
    """One Platega SBP subscription mandate (provider-managed recurrence).

    Platega owns the schedule: it charges the payer every ``interval_code``
    period and reports each attempt on the shared Platega webhook. This row is
    the local mirror of that mandate — it is what lets a renewal charge be
    attributed to a customer and an entitlement long after the original
    checkout, and what the customer's "turn auto-renew off" action cancels.
    Rows are created by the webhook (never by checkout), so a mandate the payer
    abandoned never appears here.
    """

    __tablename__ = "platega_subscriptions"
    __table_args__ = (Index("ix_platega_subscriptions_user_status", "user_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platega_subscription_id: Mapped[str] = mapped_column(
        String, nullable=False, unique=True, index=True
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=False, index=True
    )
    # Local lifecycle: active | past_due | cancelled | failed.
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String, nullable=False)
    # Platega SubscriptionInterval (1=day, 2=week, 3=month, 4=year).
    interval_code: Mapped[int] = mapped_column(Integer, nullable=False)
    months: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    period_semantics: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sale_mode: Mapped[str | None] = mapped_column(String, nullable=True)
    tariff_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    next_charge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_charge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    charges_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user = relationship("User")


class RollyPaySubscription(Base):
    """Local mirror of a provider-managed RollyPay recurring SBP mandate."""

    __tablename__ = "rollypay_subscriptions"
    __table_args__ = (
        Index(
            "ix_rollypay_subscriptions_user_billing_status",
            "user_id",
            "billing_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rollypay_subscription_id: Mapped[str] = mapped_column(
        String, nullable=False, unique=True, index=True
    )
    anchor_payment_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("payments.payment_id"),
        nullable=False,
        unique=True,
        index=True,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.user_id"), nullable=False, index=True
    )
    provider_state: Mapped[str] = mapped_column(
        String(32), nullable=False, default="new", index=True
    )
    billing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="consent_pending", index=True
    )
    plan_id: Mapped[str] = mapped_column(String, nullable=False)
    plan_code: Mapped[str] = mapped_column(String, nullable=False)
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False)
    interval: Mapped[str] = mapped_column(String(16), nullable=False)
    max_cycles: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="RUB")
    months: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    period_semantics: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sale_mode: Mapped[str | None] = mapped_column(String, nullable=True)
    tariff_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    next_charge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_charge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    charges_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    first_provider_payment_id: Mapped[str | None] = mapped_column(
        String, nullable=True, unique=True, index=True
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user = relationship("User")
    anchor_payment = relationship("Payment")


from . import activity_models as activity_models  # noqa: E402
from . import advertising_models as advertising_models  # noqa: E402
from . import auth_models as auth_models  # noqa: E402
from . import balance_models as balance_models  # noqa: E402
from . import broadcast_models as broadcast_models  # noqa: E402
from . import checkout_layout_models as checkout_layout_models  # noqa: E402
from . import device_models as device_models  # noqa: E402
from . import extension_models as extension_models  # noqa: E402
from . import family_models as family_models  # noqa: E402
from . import gift_models as gift_models  # noqa: E402
from . import home_banner_model as home_banner_model  # noqa: E402
from . import legacy_import_models as legacy_import_models  # noqa: E402
from . import message_image_models as message_image_models  # noqa: E402
from . import partner_models as partner_models  # noqa: E402
from . import referral_accrual_models as referral_accrual_models  # noqa: E402
from . import reward_models as reward_models  # noqa: E402
from . import subscription_access_rotation_models as access_rotation_models  # noqa: E402
from . import survey_models as survey_models  # noqa: E402
from . import wata_models as wata_models  # noqa: E402

AdAttribution = activity_models.AdAttribution
AdCampaign = activity_models.AdCampaign
AppSettingOverride = activity_models.AppSettingOverride
LocaleOverride = activity_models.LocaleOverride
MessageLog = activity_models.MessageLog
PanelSyncStatus = activity_models.PanelSyncStatus
SupportTicket = activity_models.SupportTicket
SupportTicketMessage = activity_models.SupportTicketMessage
UserExternalIdentity = auth_models.UserExternalIdentity
AccountRole = auth_models.AccountRole
AccountRoleEvent = auth_models.AccountRoleEvent
AccountAlias = auth_models.AccountAlias
UserEmailAddress = auth_models.UserEmailAddress
UserPasskeyCredential = auth_models.UserPasskeyCredential
WebAuthnChallenge = auth_models.WebAuthnChallenge
QrLoginRequest = auth_models.QrLoginRequest
AdminBroadcast = broadcast_models.AdminBroadcast
AdminBroadcastDelivery = broadcast_models.AdminBroadcastDelivery
MessageImage = message_image_models.MessageImage
LegacyReferralCode = legacy_import_models.LegacyReferralCode
LegacyImportMapping = legacy_import_models.LegacyImportMapping
SubscriptionAccessRotation = access_rotation_models.SubscriptionAccessRotation
SubscriptionLifecycleNotification = (
    subscription_notification_models.SubscriptionLifecycleNotification
)
UserBalanceLedgerEntry = balance_models.UserBalanceLedgerEntry
WataSubscription = wata_models.WataSubscription
ProviderMandate = provider_mandate_models.ProviderMandate
