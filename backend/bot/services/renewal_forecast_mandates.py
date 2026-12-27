"""Local provider schedules. Never request or change anything upstream."""

from datetime import timedelta

from sqlalchemy import select

from bot.services.partner_common import amount_to_minor
from bot.utils.traffic_reset import aware_utc
from db.dal import tribute_dal
from db.models import (
    Payment,
    PlategaSubscription,
    RollyPaySubscription,
    TributeEntitlement,
    WataSubscription,
)
from db.provider_mandate_models import ProviderMandate

from .renewal_forecast_schedule import RenewalSchedule, add_months


def _terms(row, provider):
    if provider == "platega":
        return {1: (1, 0), 2: (7, 0), 3: (0, 1), 4: (0, 12)}.get(row.interval_code)
    multiplier = row.period if provider == "wata" else 1
    interval = str(row.interval).lower()
    if interval in {"day", "week"}:
        return (multiplier * (7 if interval == "week" else 1), 0)
    months = {"month": 1, "quarter": 3, "year": 12}.get(interval)
    return (0, months * multiplier) if months else None


_GENERIC = {"cispay_subscription_card", "cispay_subscription_sbp", "cryptomus_subscription"}
_MODELS = {
    "rollypay_subscription": RollyPaySubscription,
    "wata": WataSubscription,
    "platega": PlategaSubscription,
}


async def load_mandates(session, subs, provider, currency):
    """Read each provider once per page, preserving ambiguous matches."""
    from collections import defaultdict

    rows = defaultdict(list)
    ids = {sub.user_id for sub in subs}
    if provider == "tribute":
        for payment, charged_at, status in await session.execute(
            tribute_dal.active_shop_orders(list(ids))
        ):
            rows[payment.user_id].append((payment, charged_at, status))
        for entitlement, payment in await session.execute(
            select(TributeEntitlement, Payment)
            .outerjoin(
                Payment,
                (Payment.provider == "tribute")
                & (Payment.provider_payment_id == TributeEntitlement.last_event_fingerprint)
                & (Payment.user_id == TributeEntitlement.user_id),
            )
            .where(TributeEntitlement.user_id.in_(ids), TributeEntitlement.status == "active")
        ):
            rows[entitlement.user_id].append((entitlement, payment))
        return rows
    if provider in _GENERIC:
        query = (
            select(ProviderMandate, Payment)
            .join(Payment, Payment.payment_id == ProviderMandate.anchor_payment_id)
            .where(
                ProviderMandate.user_id.in_(ids),
                ProviderMandate.provider == provider,
                ProviderMandate.status == "active",
                Payment.currency == currency,
                Payment.provider == provider,
                Payment.user_id == ProviderMandate.user_id,
            )
        )
        for row, payment in await session.execute(query):
            rows[row.user_id].append((row, payment))
    elif model := _MODELS.get(provider):
        active = (
            model.billing_status == "enabled"
            if provider == "rollypay_subscription"
            else model.status == "active"
        )
        query = select(model).where(model.user_id.in_(ids), model.currency == currency, active)
        if model == PlategaSubscription:
            for row in await session.scalars(query):
                rows[row.user_id].append((row, None))
        else:
            query = (
                query.add_columns(Payment)
                .join(Payment, Payment.payment_id == model.anchor_payment_id)
                .where(Payment.user_id == model.user_id, Payment.provider == provider)
            )
            for row, payment in await session.execute(query):
                rows[row.user_id].append((row, payment))
    return rows


def _tribute_schedule(matches, sub, currency, scale):
    if len(matches) != 1:
        return None
    orders = [item for item in matches if len(item) == 3]
    entitlements = [item for item in matches if len(item) == 2]
    calendar_anchor = None
    if orders:
        payment, charged_at, status = orders[0]
        if status != "processed":
            return None
        months = int(payment.subscription_duration_months or 0)
        # The first payment may carry one-time extras; later charges use the base price.
        amount = (
            payment.amount if payment.checkout_base_amount is None else payment.checkout_base_amount
        )
        calendar_anchor = aware_utc(charged_at)
        due = add_months(calendar_anchor, months)
    else:
        entitlement, payment = entitlements[0]
        if payment is None:
            return None
        months = int(entitlement.duration_months or 0)
        amount = payment.amount
        due = aware_utc(entitlement.active_until)
    if (
        payment.status != "succeeded"
        or payment.currency != currency
        or payment.tariff_key != sub.tariff_key
    ):
        return None
    return RenewalSchedule(
        due,
        amount_to_minor(amount, scale=scale),
        True,
        months=months,
        calendar_anchor=calendar_anchor,
    )


async def managed_schedule(session, sub, provider, currency, scale, *, batch=None):
    if batch is None:
        batch = await load_mandates(session, [sub], provider, currency)
    matches = batch.get(sub.user_id, [])
    if provider == "tribute":
        return _tribute_schedule(matches, sub, currency, scale)
    rows = [
        (row, payment)
        for row, payment in matches
        if (payment if provider in _GENERIC else row).tariff_key == sub.tariff_key
        and (payment is None or payment.renewal_subscription_id in (None, sub.subscription_id))
    ]
    if len(rows) != 1:
        return None
    row, payment = rows[0]
    if provider in _GENERIC:
        if not row.last_charge_at or row.period_days <= 0:
            return None
        return RenewalSchedule(
            aware_utc(row.last_charge_at) + timedelta(days=row.period_days),
            amount_to_minor(payment.amount, scale=scale),
            True,
            days=row.period_days,
        )
    terms = _terms(row, provider)
    if not terms or max(terms) <= 0:
        return None
    days, months = terms
    due = aware_utc(getattr(row, "next_charge_at", None))
    last = aware_utc(row.last_charge_at)
    calendar_anchor = None
    if last is not None:
        calculated = add_months(last, months) if months else last + timedelta(days=days)
        due = due or calculated
        if months and due == calculated:
            calendar_anchor = last
    if due is None:
        return None
    maximum = getattr(row, "max_periods", None) or getattr(row, "max_cycles", None)
    remaining = max(0, maximum - row.charges_count) if maximum else None
    return RenewalSchedule(
        due,
        amount_to_minor(row.amount, scale=scale),
        True,
        days,
        months,
        remaining,
        calendar_anchor=calendar_anchor,
    )
