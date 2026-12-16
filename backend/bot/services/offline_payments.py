"""Payments made outside the shop and recorded by an administrator.

A transfer or cash payment becomes an ordinary settled payment with the ``offline``
provider: it counts as revenue without a provider fee and makes the subscription it
paid for a paid one. It never grants referral bonuses. Recording one either extends
the subscription like a purchase or marks an already granted subscription as paid.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.payment_fulfillment import capture_payment_entitlement_snapshot
from config.subscription_periods import with_period_days
from db.dal import message_log_dal, subscription_dal, user_dal
from db.dal.user_subscription_segments import UNPAID_SUBSCRIPTION_PROVIDERS
from db.models import Payment, Subscription, User

OFFLINE_PROVIDER: Final = "offline"
OFFLINE_METHODS: Final = ("card", "cash", "other")
# The reason keeps the administrator's extension rules: a tariff is required for a new
# subscription and the tariff's main traffic limit applies.
_EXTEND_REASON: Final = "admin_offline_payment"


class OfflinePaymentError(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


@dataclass(frozen=True)
class OfflinePayment:
    payment: Payment
    subscription: Subscription | None
    days: int
    extended: bool
    user: User | None


async def record_offline_payment(
    session: AsyncSession,
    *,
    subscription_service: Any,
    actor_id: int,
    user_id: int,
    amount: float,
    currency: str,
    method: str,
    paid_at: datetime,
    note: str,
    period_days: int | None,
    tariff_key: str | None,
    idempotency_key: str,
) -> OfflinePayment:
    """Record the payment and, with ``period_days``, extend the subscription it bought.

    Without ``period_days`` the active subscription must be one nobody paid for; it keeps
    its term and becomes paid. The caller commits.
    """
    if method not in OFFLINE_METHODS:
        raise OfflinePaymentError(400, "invalid_method")
    user = await user_dal.lock_user_by_id(session, user_id)
    if user is None:
        raise OfflinePaymentError(404, "user_not_found")
    existing = await session.scalar(
        select(Payment).where(Payment.idempotence_key == idempotency_key)
    )
    if existing is not None:
        if int(existing.user_id) != user_id:
            raise OfflinePaymentError(409, "idempotency_key_reused")
        active = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
        return OfflinePayment(
            existing, active, int(existing.subscription_duration_days or 0), False, user
        )

    active = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
    if period_days is None:
        if active is None or active.start_date is None or active.end_date is None:
            raise OfflinePaymentError(404, "no_active_subscription")
        if str(active.provider or "").strip().lower() not in UNPAID_SUBSCRIPTION_PROVIDERS:
            raise OfflinePaymentError(409, "subscription_already_paid")
        days = max(1, (active.end_date - active.start_date).days)
        tariff_key = str(active.tariff_key or "").strip() or None
    else:
        current_tariff = str(getattr(active, "tariff_key", "") or "").strip() or None
        if active is not None and tariff_key and current_tariff and tariff_key != current_tariff:
            raise OfflinePaymentError(409, "tariff_change_not_supported")
        tariff_key = tariff_key or current_tariff
        days = period_days

    payment = Payment(
        user_id=user_id,
        idempotence_key=idempotency_key,
        provider=OFFLINE_PROVIDER,
        provider_method=method,
        funding_source="external",
        amount=amount,
        currency=currency,
        status="succeeded",
        sale_mode=with_period_days(
            f"subscription@{tariff_key}" if tariff_key else "subscription", days
        ),
        tariff_key=tariff_key,
        subscription_duration_days=days,
        period_semantics="fixed_days",
        checkout_total_amount=amount,
        # Referral bonuses are never granted for a payment recorded by hand.
        referral_accrual_processed=True,
        fulfillment_source="admin",
        fulfilled_at=paid_at,
        fulfilled_by_admin_id=actor_id,
        fulfillment_note=note or None,
        created_at=paid_at,
    )
    session.add(payment)
    await session.flush()
    # The snapshots let the payment be reversed like any other one.
    before = await capture_payment_entitlement_snapshot(session, payment, include_referrer=False)
    if period_days is not None:
        new_end = await subscription_service.extend_active_subscription_days(
            session,
            user_id,
            days,
            _EXTEND_REASON,
            **({"tariff_key": tariff_key} if tariff_key else {}),
        )
        if not new_end:
            raise OfflinePaymentError(500, "extend_failed")
        active = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
        if active is None:
            raise OfflinePaymentError(500, "extend_failed")
    assert active is not None
    active.provider = OFFLINE_PROVIDER
    await session.flush()
    after = await capture_payment_entitlement_snapshot(session, payment, include_referrer=False)
    payment.fulfillment_before_snapshot = json.dumps(before, ensure_ascii=False, sort_keys=True)
    payment.fulfillment_after_snapshot = json.dumps(after, ensure_ascii=False, sort_keys=True)
    await message_log_dal.create_message_log_no_commit(
        session,
        {
            "user_id": actor_id,
            "event_type": "admin_offline_payment",
            "content": (
                f"payment_id={payment.payment_id} amount={amount} currency={currency} "
                f"method={method} days={days} "
                f"{'extended' if period_days is not None else 'marked_paid'}"
            ),
            "is_admin_event": True,
            "target_user_id": user_id,
        },
    )
    return OfflinePayment(payment, active, days, period_days is not None, user)


def paid_at_for(day: Any, now: datetime) -> datetime:
    """The moment of a payment made on ``day``: now for today, otherwise midday UTC."""
    if day is None or day == now.astimezone(UTC).date():
        return now
    return datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
