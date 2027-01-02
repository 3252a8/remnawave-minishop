"""Payments made outside the shop and recorded by an administrator.

A transfer or cash payment becomes an ordinary settled payment with the ``offline``
provider: it counts as revenue without a provider fee and makes the subscription it
paid for a paid one. It never grants referral bonuses. Recording one either extends
the subscription like a purchase or marks an already granted subscription as paid.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Final

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.payment_fulfillment import capture_payment_entitlement_snapshot
from bot.services.subscription_service_impl.entitlement_helpers import subscription_is_trial
from config.subscription_periods import with_period_days
from db.balance_renewal import subscription_provider
from db.dal import family_dal, message_log_dal, subscription_dal, user_dal
from db.dal.payment_identity_dal import assign_payment_transaction_id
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
    replayed: bool = False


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
    notify_user: bool = True,
) -> OfflinePayment:
    """Record the payment and, with ``period_days``, extend the subscription it bought.

    Without ``period_days`` the active subscription must be one nobody paid for; it keeps
    its term and becomes paid. The caller commits.
    """
    if method not in OFFLINE_METHODS:
        raise OfflinePaymentError(400, "invalid_method")
    if isinstance(amount, bool) or not 0.01 <= amount <= 10_000_000 or round(amount, 2) != amount:
        raise OfflinePaymentError(400, "invalid_amount")
    request_snapshot = json.dumps(
        {
            "actor_id": actor_id,
            "amount": float(amount),
            "currency": currency,
            "method": method,
            "paid_on": paid_at.astimezone(UTC).date().isoformat(),
            "note": note,
            "period_days": period_days,
            "tariff_key": tariff_key,
            "notify_user": notify_user,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    # One request key can be submitted for two different users concurrently.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": idempotency_key}
    )
    user = await user_dal.lock_user_by_id(session, user_id)
    if user is None:
        raise OfflinePaymentError(404, "user_not_found")
    existing = await session.scalar(
        select(Payment).where(Payment.idempotence_key == idempotency_key)
    )
    if existing is not None:
        if (
            existing.user_id != user_id
            or existing.provider != OFFLINE_PROVIDER
            or existing.provider_request_snapshot != request_snapshot
            or existing.status != "succeeded"
        ):
            raise OfflinePaymentError(409, "idempotency_key_reused")
        active = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
        return OfflinePayment(
            existing,
            active,
            int(existing.subscription_duration_days or 0),
            period_days is not None,
            user,
            replayed=True,
        )

    active = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
    if await family_dal.holds_access(session, user_id):
        # The term is another customer's: paying for it would hand it over for good.
        raise OfflinePaymentError(409, "shared_access")
    trial = subscription_is_trial(active)
    unpaid = subscription_provider(active) in UNPAID_SUBSCRIPTION_PROVIDERS
    if period_days is None:
        if active is None or active.start_date is None or active.end_date is None:
            raise OfflinePaymentError(404, "no_active_subscription")
        if trial:
            raise OfflinePaymentError(409, "trial_requires_extension")
        if not unpaid:
            raise OfflinePaymentError(409, "subscription_already_paid")
        days = max(1, (active.end_date - active.start_date).days)
        tariff_key = str(active.tariff_key or "").strip() or None
    else:
        current_tariff = str(getattr(active, "tariff_key", "") or "").strip() or None
        if active is not None and tariff_key and current_tariff and tariff_key != current_tariff:
            raise OfflinePaymentError(409, "tariff_change_not_supported")
        tariff_key = tariff_key or current_tariff
        if trial and not tariff_key:
            raise OfflinePaymentError(400, "tariff_required")
        days = period_days

    payment = Payment(
        user_id=user_id,
        idempotence_key=idempotency_key,
        provider=OFFLINE_PROVIDER,
        provider_method=method,
        provider_request_snapshot=request_snapshot,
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
    await assign_payment_transaction_id(session, payment, user=user)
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
    # A paid subscription keeps its original provider for recurring charges.
    if unpaid or trial:
        active.provider = OFFLINE_PROVIDER
        active.promo_code_id = None
        # Grant markers would discard paid time during account merges.
        if active.status_from_panel in {"ACTIVE_BONUS", "ACTIVE_MERGED_FREE_GRANT"}:
            active.status_from_panel = "ACTIVE"
        active.suppress_early_expiry_notifications = False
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


def paid_at_for(day: date | None, now: datetime) -> datetime:
    """The moment of a payment made on ``day``: now for today, otherwise midday UTC."""
    if day is None or day == now.astimezone(UTC).date():
        return now
    return datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
