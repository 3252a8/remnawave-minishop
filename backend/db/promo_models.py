"""Activation code and redemption history ORM models."""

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
    and_,
    text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from db.base import Base


class PromoCode(Base):
    __tablename__ = "promo_codes"
    __table_args__ = (
        Index(
            "uq_promo_active_partner",
            "partner_id",
            unique=True,
            postgresql_where=text("partner_enabled AND is_active AND archived_at IS NULL"),
            sqlite_where=text("partner_enabled AND is_active AND archived_at IS NULL"),
        ),
    )
    partner_id = Column(
        BigInteger, ForeignKey("partner_profiles.partner_id", ondelete="RESTRICT"), nullable=True
    )
    partner_enabled = Column(Boolean, nullable=False, default=False, server_default="false")
    promo_code_id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String, unique=True, nullable=False, index=True)
    bonus_days = Column(Integer, nullable=False)
    regular_traffic_gb = Column(Numeric(12, 3), nullable=True)
    premium_traffic_gb = Column(Numeric(12, 3), nullable=True)
    balance_amount_minor = Column(BigInteger, nullable=True)
    balance_currency = Column(String(16), nullable=True)
    discount_percent = Column(Numeric(5, 2), nullable=True)
    duration_multiplier = Column(Numeric(6, 3), nullable=True)
    traffic_multiplier = Column(Numeric(6, 3), nullable=True)
    bonus_requires_payment = Column(Boolean, nullable=False, default=False)
    new_customers_only = Column(Boolean, nullable=False, default=False, server_default="false")
    applies_to = Column(String(32), nullable=False, default="all")
    min_subscription_months = Column(Integer, nullable=True)
    min_subscription_days = Column(Integer, nullable=True)
    subscription_tariff_key = Column(String, nullable=True)
    target_tariff_key = Column(String(128), nullable=True)
    exact_subscription_days = Column(Integer, nullable=True)
    min_traffic_gb = Column(Numeric(10, 2), nullable=True)
    origin = Column(String(32), nullable=False, default="admin")
    owner_plugin_id = Column(String(64), nullable=True)
    # Issuance attribution does not grant the issuer control over redemption.
    issuer_plugin_id = Column(String(64), nullable=True)
    issuance_reason = Column(String(128), nullable=True)
    # Set only for a code minted for one customer; NULL means a shared code.
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=True, index=True)
    max_uses_per_user = Column(
        Integer().evaluates_none(), nullable=True, default=1, server_default="1"
    )
    max_activations = Column(Integer, nullable=False)
    current_activations = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    created_by_admin_id = Column(BigInteger, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    valid_until = Column(DateTime(timezone=True), nullable=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    archived_code = Column(String, nullable=True)

    activations = relationship(
        "PromoCodeActivation", back_populates="promo_code", cascade="all, delete-orphan"
    )
    payments_where_used = relationship("Payment", back_populates="promo_code_used")


class PromoCodeActivation(Base):
    from_tariff_key = Column(String(128), nullable=True)
    to_tariff_key = Column(String(128), nullable=True)
    __tablename__ = "promo_code_activations"

    activation_id = Column(Integer, primary_key=True, autoincrement=True)
    promo_code_id = Column(Integer, ForeignKey("promo_codes.promo_code_id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    activated_at = Column(DateTime(timezone=True), server_default=func.now())
    payment_id = Column(Integer, ForeignKey("payments.payment_id"), nullable=True)
    effect_summary = Column(String, nullable=True)
    bonus_days = Column(Integer, nullable=True)
    regular_traffic_gb = Column(Numeric(12, 3), nullable=True)
    premium_traffic_gb = Column(Numeric(12, 3), nullable=True)
    balance_amount_minor = Column(BigInteger, nullable=True)
    balance_currency = Column(String(16), nullable=True)
    discount_percent = Column(Numeric(5, 2), nullable=True)
    duration_multiplier = Column(Numeric(6, 3), nullable=True)
    traffic_multiplier = Column(Numeric(6, 3), nullable=True)
    applies_to = Column(String(32), nullable=True)
    base_amount = Column(Float, nullable=True)
    discount_amount = Column(Float, nullable=True)
    charged_months = Column(Integer, nullable=True)
    charged_days = Column(Integer, nullable=True)
    charged_gb = Column(Float, nullable=True)
    granted_days = Column(Integer, nullable=True)
    granted_gb = Column(Float, nullable=True)
    granted_regular_traffic_gb = Column(Numeric(12, 3), nullable=True)
    granted_premium_traffic_gb = Column(Numeric(12, 3), nullable=True)
    is_repeat_use = Column(Boolean, nullable=False, default=False, server_default="false")
    is_manual_override = Column(Boolean, nullable=False, default=False)
    # Original redemption at account merge, retained for provenance only.
    # The deleted account deliberately has no foreign key.
    merged_from_user_id = Column(BigInteger, nullable=True)

    promo_code = relationship("PromoCode", back_populates="activations")
    user = relationship("User", back_populates="promo_code_activations")
    payment = relationship("Payment")

    __table_args__ = (
        Index("ix_activations_code_user", "promo_code_id", "user_id"),
        Index(
            "uq_promo_user_activation_standard",
            "promo_code_id",
            "user_id",
            unique=True,
            postgresql_where=and_(
                is_manual_override.is_(False),
                merged_from_user_id.is_(None),
                is_repeat_use.is_(False),
            ),
            sqlite_where=and_(
                is_manual_override.is_(False),
                merged_from_user_id.is_(None),
                is_repeat_use.is_(False),
            ),
        ),
    )
