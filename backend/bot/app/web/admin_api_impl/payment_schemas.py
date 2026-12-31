"""Typed admin API contracts for payments."""

from __future__ import annotations

from datetime import datetime
from typing import Any, cast

from pydantic import AwareDatetime, ConfigDict, Field, field_validator, model_validator

from bot.app.web.http_contracts import HttpBodyModel, HttpResponseModel
from bot.app.web.payment_purchases import PaymentPurchaseOut as PaymentPurchaseOut
from bot.app.web.payment_purchases import payment_purchases as _payment_purchases
from db.dal.payment_selection_dal import PaymentStatusGroup
from db.payment_identity import payment_transaction_id

from .schema_helpers import float_or_none as _float_or_none
from .schema_helpers import payment_user_display_label as _payment_user_display_label
from .schema_helpers import traffic_gb_split as _traffic_gb_split
from .user_brief_schema import AdminUserBriefOut


class AdminPaymentFinalizeBody(HttpBodyModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)
    confirm_promo_conflict: bool = False
    confirm_subscription_end_change: bool = False

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 3:
            raise ValueError("reason must contain at least 3 non-whitespace characters")
        return normalized


class AdminPaymentReverseBody(HttpBodyModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(max_length=500)
    without_reason: bool = False
    restore_promo_usage: bool = True
    refund_to_balance: bool = True

    @model_validator(mode="after")
    def normalize_reason(self) -> AdminPaymentReverseBody:
        self.reason = self.reason.strip()
        if not self.without_reason and len(self.reason) < 3:
            raise ValueError("reason must contain at least 3 non-whitespace characters")
        return self


class AdminPaymentsFilterQuery(HttpBodyModel):
    """Filters of the payments list; `end` is exclusive."""

    status: PaymentStatusGroup | None = None
    provider: str = Field("", max_length=64)
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None

    @model_validator(mode="after")
    def _period(self) -> AdminPaymentsFilterQuery:
        if self.start and self.end and self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class PaymentOut(HttpResponseModel):
    payment_id: int
    transaction_id: str | None = None
    user_id: int
    user_minishop_id: str | None = None
    user_label: str
    telegram_id: int | None = None
    traffic_regular_gb: float | None = None
    traffic_premium_gb: float | None = None
    provider: str | None = None
    funding_source: str = "external"
    subscription_days_spent: int | None = None
    provider_payment_id: str | None = None
    provider_payment_url: str | None = None
    amount: float
    currency: str | None = None
    status: str | None = None
    description: str | None = None
    subscription_duration_months: int | None = None
    subscription_duration_days: int | None = None
    period_semantics: str | None = None
    sale_mode: str | None = None
    tariff_key: str | None = None
    purchased_gb: Any = None
    purchased_hwid_devices: int | None = None
    purchases: list[PaymentPurchaseOut] = Field(default_factory=list)
    promo_code_id: int | None = None
    promo_discount_percent: float | None = None
    checkout_discount_amount: float | None = None
    fulfillment_source: str | None = None
    created_at: datetime | None = None
    # The payer with an avatar, where the route loads one.
    user: AdminUserBriefOut | None = None

    @classmethod
    def from_orm_payment(cls, payment: Any, user: AdminUserBriefOut | None = None) -> PaymentOut:
        telegram_id = None
        loaded_user = payment.__dict__.get("user")
        user_label = _payment_user_display_label(loaded_user, int(payment.user_id))
        if loaded_user is not None:
            raw_telegram_id = getattr(loaded_user, "telegram_id", None)
            if raw_telegram_id is not None:
                try:
                    telegram_id = int(raw_telegram_id)
                except (TypeError, ValueError):
                    telegram_id = None
        regular_gb, premium_gb = _traffic_gb_split(payment)
        return cls(
            payment_id=int(payment.payment_id),
            transaction_id=payment_transaction_id(payment, user=loaded_user),
            user_id=int(payment.user_id),
            user_minishop_id=(
                str(loaded_user.minishop_id)
                if loaded_user is not None and getattr(loaded_user, "minishop_id", None)
                else None
            ),
            user_label=user_label,
            telegram_id=telegram_id,
            traffic_regular_gb=regular_gb,
            traffic_premium_gb=premium_gb,
            provider=payment.provider,
            funding_source=str(getattr(payment, "funding_source", "external") or "external"),
            subscription_days_spent=getattr(payment, "subscription_days_spent", None),
            provider_payment_id=payment.provider_payment_id,
            provider_payment_url=getattr(payment, "provider_payment_url", None),
            amount=float(payment.amount),
            currency=payment.currency,
            status=payment.status,
            description=payment.description,
            subscription_duration_days=getattr(payment, "subscription_duration_days", None),
            period_semantics=getattr(payment, "period_semantics", None),
            subscription_duration_months=payment.subscription_duration_months,
            sale_mode=payment.sale_mode,
            tariff_key=payment.tariff_key,
            purchased_gb=payment.purchased_gb,
            purchased_hwid_devices=payment.purchased_hwid_devices,
            purchases=_payment_purchases(payment),
            promo_code_id=(
                int(payment.promo_code_id) if getattr(payment, "promo_code_id", None) else None
            ),
            promo_discount_percent=_float_or_none(getattr(payment, "promo_discount_percent", None)),
            checkout_discount_amount=_float_or_none(
                getattr(payment, "checkout_discount_amount", None)
            ),
            fulfillment_source=(str(getattr(payment, "fulfillment_source", "") or "") or None),
            created_at=payment.created_at,
            user=user,
        )


class PaymentDetailOut(PaymentOut):
    balance_enabled: bool = True
    yookassa_payment_id: str | None = None
    idempotence_key: str | None = None
    promo_code: str | None = None
    checkout_base_amount: float | None = None
    lknpd_receipt_status: str | None = None
    lknpd_receipt_at: datetime | None = None
    lknpd_receipt_uuid: str | None = None
    fulfilled_at: datetime | None = None
    fulfilled_by_admin_id: int | None = None
    fulfillment_note: str | None = None
    provider_method: str | None = Field(
        default=None,
        description="How the customer paid, where the provider records it: card, cash or other "
        "for a payment made outside the shop.",
    )
    promo_conflict_override: bool = False
    reversed_at: datetime | None = None
    reversed_by_admin_id: int | None = None
    reversal_note: str | None = None
    promo_usage_restored: bool = False
    can_manual_finalize: bool = False
    manual_finalize_requires_promo_confirmation: bool = False
    manual_finalize_requires_context_confirmation: bool = False
    manual_finalize_warnings: list[str] = Field(default_factory=list)
    can_reverse: bool = False
    reversal_block_reason: str | None = None
    updated_at: datetime | None = None

    @classmethod
    def from_orm_payment_detail(
        cls, payment: Any, *, balance_enabled: bool = True
    ) -> PaymentDetailOut:
        payload = PaymentOut.from_orm_payment(payment).model_dump(mode="json")
        promo_code_used = payment.promo_code_used
        promo_code = None
        if promo_code_used is not None:
            promo_code = getattr(promo_code_used, "archived_code", None) or getattr(
                promo_code_used, "code", None
            )
        payload.update(
            {
                "yookassa_payment_id": payment.yookassa_payment_id,
                "idempotence_key": payment.idempotence_key,
                "promo_code": promo_code,
                "checkout_base_amount": _float_or_none(
                    getattr(payment, "checkout_base_amount", None)
                ),
                "lknpd_receipt_status": getattr(payment, "lknpd_receipt_status", None),
                "lknpd_receipt_at": getattr(payment, "lknpd_receipt_at", None),
                "lknpd_receipt_uuid": getattr(payment, "lknpd_receipt_uuid", None),
                "fulfilled_at": getattr(payment, "fulfilled_at", None),
                "fulfilled_by_admin_id": getattr(payment, "fulfilled_by_admin_id", None),
                "fulfillment_note": getattr(payment, "fulfillment_note", None),
                "provider_method": getattr(payment, "provider_method", None),
                "promo_conflict_override": bool(getattr(payment, "promo_conflict_override", False)),
                "reversed_at": getattr(payment, "reversed_at", None),
                "reversed_by_admin_id": getattr(payment, "reversed_by_admin_id", None),
                "reversal_note": getattr(payment, "reversal_note", None),
                "promo_usage_restored": bool(getattr(payment, "promo_usage_restored", False)),
                "balance_enabled": balance_enabled,
                "updated_at": payment.updated_at,
            }
        )
        return cast("PaymentDetailOut", cls.model_validate(payload))
