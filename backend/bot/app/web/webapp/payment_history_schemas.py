"""Public account payment summaries without identity or administrator fields."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from bot.app.web.http_contracts import HttpResponseModel
from bot.app.web.payment_purchases import (
    PaymentPurchaseOut,
    payment_purchases,
    traffic_gb_split,
)
from db.models import Payment
from db.payment_history import PaymentHistoryState, active_checkout_url, payment_history_state
from db.payment_identity import payment_transaction_id


class PaymentHistoryItemOut(HttpResponseModel):
    payment_id: int
    transaction_id: str | None = None
    provider: str | None = None
    funding_source: str = "external"
    subscription_days_spent: int | None = None
    amount: float
    currency: str | None = None
    status: str | None = None
    history_state: PaymentHistoryState
    checkout_url: str | None = Field(
        default=None, description="Active checkout link, only for a payment awaiting payment."
    )
    description: str | None = None
    created_at: datetime | None = None
    traffic_regular_gb: float | None = None
    traffic_premium_gb: float | None = None
    checkout_discount_amount: float | None = None
    subscription_duration_months: int | None = None
    subscription_duration_days: int | None = None
    period_semantics: str | None = None
    sale_mode: str | None = None
    purchased_gb: float | None = None
    purchased_hwid_devices: int | None = None
    purchases: list[PaymentPurchaseOut] = Field(default_factory=list)

    @classmethod
    def from_orm_payment(cls, payment: Payment) -> PaymentHistoryItemOut:
        regular_gb, premium_gb = traffic_gb_split(payment)
        state = payment_history_state(payment)
        return cls(
            payment_id=int(payment.payment_id),
            transaction_id=payment_transaction_id(payment),
            provider=payment.provider,
            funding_source=str(payment.funding_source or "external"),
            subscription_days_spent=getattr(payment, "subscription_days_spent", None),
            amount=float(payment.amount),
            currency=payment.currency,
            status=payment.status,
            history_state=state,
            checkout_url=active_checkout_url(payment, state),
            description=payment.description,
            created_at=payment.created_at,
            traffic_regular_gb=regular_gb,
            traffic_premium_gb=premium_gb,
            checkout_discount_amount=payment.checkout_discount_amount,
            subscription_duration_months=payment.subscription_duration_months,
            subscription_duration_days=payment.subscription_duration_days,
            period_semantics=payment.period_semantics,
            sale_mode=payment.sale_mode,
            purchased_gb=payment.purchased_gb,
            purchased_hwid_devices=payment.purchased_hwid_devices,
            purchases=payment_purchases(payment),
        )
