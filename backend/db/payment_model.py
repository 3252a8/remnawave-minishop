"""Payment ledger model, checkout snapshots, and fulfillment audit state."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from db.base import Base


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_user_id_status", "user_id", "status"),
        Index("uq_payments_transaction_id", "transaction_id", unique=True),
        UniqueConstraint(
            "provider",
            "provider_payment_id",
            name="uq_payments_provider_payment_id",
        ),
        Index(
            "uq_payments_auto_renew_cycle_attempt",
            "auto_renew_cycle_id",
            "renewal_attempt_number",
            unique=True,
            postgresql_where=text(
                "auto_renew_cycle_id IS NOT NULL AND renewal_attempt_number IS NOT NULL"
            ),
            sqlite_where=text(
                "auto_renew_cycle_id IS NOT NULL AND renewal_attempt_number IS NOT NULL"
            ),
        ),
    )

    payment_id = Column(Integer, primary_key=True, autoincrement=True)
    transaction_id = Column(String(64), nullable=True)
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False, index=True)
    yookassa_payment_id = Column(String, unique=True, index=True, nullable=True)
    provider_payment_id = Column(String, nullable=True)
    provider_payment_url = Column(String, nullable=True)
    checkout_expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    provider_checked_at = Column(DateTime(timezone=True), nullable=True, index=True)
    failure_notified_at = Column(DateTime(timezone=True), nullable=True, index=True)
    failure_notify_attempts = Column(Integer, nullable=False, server_default="0", default=0)
    failure_notify_after = Column(DateTime(timezone=True), nullable=True)
    provider = Column(String, nullable=False, default="yookassa", index=True)
    provider_method = Column(String(48), nullable=True)
    provider_fee_amount = Column(Float, nullable=True)
    funding_source = Column(String(48), nullable=False, default="external", index=True)
    subscription_days_spent = Column(Integer, nullable=True)
    subscription_days_snapshot = Column(Text, nullable=True)
    idempotence_key = Column(String, unique=True, nullable=True)
    amount = Column(Float, nullable=False)
    currency = Column(String, nullable=False)
    status = Column(String, nullable=False, index=True)
    description = Column(String, nullable=True)
    subscription_duration_months = Column(Integer, nullable=True)
    subscription_duration_days = Column(Integer, nullable=True)
    subscription_terms_snapshot = Column(Text, nullable=True)
    referral_accrual_processed = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    period_semantics = Column(String(32), nullable=True)
    # Recurring attribution remains nullable for legacy and one-off payments.
    is_auto_renew = Column(Boolean, nullable=False, default=False, index=True)
    balance_auto_renew = Column(Boolean, nullable=False, default=False, server_default="false")
    renewal_subscription_id = Column(Integer, nullable=True, index=True)
    renewal_cycle_end = Column(DateTime(timezone=True), nullable=True)
    auto_renew_cycle_id = Column(
        Integer,
        ForeignKey("auto_renew_cycles.cycle_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    renewal_attempt_number = Column(Integer, nullable=True)
    renewal_consent_version = Column(Integer, nullable=True)
    renewal_payment_method_id = Column(Integer, nullable=True, index=True)
    provider_request_snapshot = Column(Text, nullable=True)
    failure_kind = Column(String(64), nullable=True, index=True)
    failure_http_status = Column(Integer, nullable=True)
    failure_provider_code = Column(String(128), nullable=True)
    provider_cancellation_party = Column(String(64), nullable=True)
    provider_cancellation_reason = Column(String(128), nullable=True, index=True)
    sale_mode = Column(String, nullable=True, index=True)
    tariff_key = Column(String, nullable=True, index=True)
    purchased_gb = Column(Float, nullable=True)
    purchased_hwid_devices = Column(Integer, nullable=True)
    hwid_valid_from = Column(DateTime(timezone=True), nullable=True)
    hwid_valid_until = Column(DateTime(timezone=True), nullable=True)
    hwid_pricing_period_months = Column(Integer, nullable=True)
    hwid_pricing_period_days = Column(Integer, nullable=True)
    hwid_proration_ratio = Column(Float, nullable=True)
    hwid_full_price = Column(Float, nullable=True)
    hwid_traffic_bonus_bytes = Column(BigInteger, nullable=True)
    promo_code_id = Column(Integer, ForeignKey("promo_codes.promo_code_id"), nullable=True)
    promo_effect_summary = Column(String, nullable=True)
    partner_first_purchase_promo = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    promo_new_customers_only = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    promo_bonus_days = Column(Integer, nullable=True)
    promo_regular_traffic_gb = Column(Numeric(12, 3), nullable=True)
    promo_premium_traffic_gb = Column(Numeric(12, 3), nullable=True)
    promo_discount_percent = Column(Numeric(5, 2), nullable=True)
    promo_duration_multiplier = Column(Numeric(6, 3), nullable=True)
    promo_traffic_multiplier = Column(Numeric(6, 3), nullable=True)
    promo_applies_to = Column(String(32), nullable=True)
    promo_min_subscription_months = Column(Integer, nullable=True)
    promo_max_uses_per_user = Column(
        Integer().evaluates_none(), nullable=True, default=1, server_default="1"
    )
    promo_min_subscription_days = Column(Integer, nullable=True)
    promo_subscription_tariff_key = Column(String, nullable=True)
    promo_exact_subscription_days = Column(Integer, nullable=True)
    promo_min_traffic_gb = Column(Numeric(10, 2), nullable=True)
    checkout_base_amount = Column(Float, nullable=True)
    checkout_discount_amount = Column(Float, nullable=True)
    checkout_charged_months = Column(Integer, nullable=True)
    checkout_charged_days = Column(Integer, nullable=True)
    checkout_charged_gb = Column(Float, nullable=True)
    checkout_quoted_at = Column(DateTime(timezone=True), nullable=True)
    checkout_total_amount = Column(Float, nullable=True)
    user_balance_amount_minor = Column(BigInteger, nullable=True)
    user_balance_currency_scale = Column(Integer, nullable=True)
    partner_balance_amount_minor = Column(BigInteger, nullable=True)
    partner_balance_currency_scale = Column(Integer, nullable=True)
    tariff_change_quote_snapshot = Column(Text, nullable=True)
    entitlement_context_snapshot = Column(Text, nullable=True)
    checkout_bundle_snapshot = Column(Text, nullable=True)
    checkout_bundle_hash = Column(String(64), nullable=True, index=True)
    fulfillment_source = Column(String(16), nullable=True, index=True)
    fulfilled_at = Column(DateTime(timezone=True), nullable=True, index=True)
    fulfilled_by_admin_id = Column(BigInteger, nullable=True)
    fulfillment_note = Column(String(500), nullable=True)
    fulfillment_before_snapshot = Column(Text, nullable=True)
    fulfillment_after_snapshot = Column(Text, nullable=True)
    promo_conflict_override = Column(Boolean, nullable=False, default=False)
    reversed_at = Column(DateTime(timezone=True), nullable=True, index=True)
    reversed_by_admin_id = Column(BigInteger, nullable=True)
    reversal_note = Column(String(500), nullable=True)
    promo_usage_restored = Column(Boolean, nullable=False, default=False)
    # Claim "sending" before calling LKNPD to prevent duplicate income registrations.
    lknpd_receipt_item = Column(Text, nullable=True)
    lknpd_receipt_status = Column(String(16), nullable=True)
    lknpd_receipt_uuid = Column(String(64), nullable=True)
    lknpd_receipt_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), nullable=True)
    user = relationship("User", back_populates="payments")
    promo_code_used = relationship("PromoCode", back_populates="payments_where_used")
    auto_renew_cycle = relationship("AutoRenewCycle")


Index("ix_payments_chronological", Payment.created_at, Payment.payment_id)
Index(
    "ix_payments_code_id",
    Payment.promo_code_id,
    postgresql_where=Payment.promo_code_id.is_not(None),
    sqlite_where=Payment.promo_code_id.is_not(None),
)
