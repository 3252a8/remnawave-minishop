"""Local provider schedules. Never request or change anything upstream."""

from datetime import timedelta

from sqlalchemy import select

from bot.services.partner_common import amount_to_minor
from bot.utils.traffic_reset import aware_utc
from db.models import Payment, PlategaSubscription, RollyPaySubscription, WataSubscription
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


async def managed_schedule(session, sub, provider, currency, scale):
    if provider in {
        "cispay_subscription_card",
        "cispay_subscription_sbp",
        "cryptomus_subscription",
    }:
        statement = (
            select(ProviderMandate, Payment)
            .join(Payment, Payment.payment_id == ProviderMandate.anchor_payment_id)
            .where(
                ProviderMandate.user_id == sub.user_id,
                ProviderMandate.provider == provider,
                ProviderMandate.status == "active",
                Payment.currency == currency,
                Payment.provider == provider,
                Payment.user_id == sub.user_id,
                Payment.tariff_key == sub.tariff_key,
                (
                    Payment.renewal_subscription_id.is_(None)
                    | (Payment.renewal_subscription_id == sub.subscription_id)
                ),
            )
            .limit(2)
        )
        rows = (await session.execute(statement)).all()
        if len(rows) != 1:
            return None
        row, payment = rows[0]
        if not row.last_charge_at or row.period_days <= 0:
            return None
        return RenewalSchedule(
            aware_utc(row.last_charge_at) + timedelta(days=row.period_days),
            amount_to_minor(payment.amount, scale=scale),
            True,
            days=row.period_days,
        )
    model = {
        "rollypay_subscription": RollyPaySubscription,
        "wata": WataSubscription,
        "platega": PlategaSubscription,
    }.get(provider)
    if model is None:
        return None
    active = (
        (model.billing_status == "enabled")
        if provider == "rollypay_subscription"
        else (model.status == "active")
    )
    statement = (
        select(model)
        .where(
            model.user_id == sub.user_id,
            model.tariff_key == sub.tariff_key,
            model.currency == currency,
            active,
        )
        .limit(2)
    )
    if model in (WataSubscription, RollyPaySubscription):
        statement = statement.join(Payment, Payment.payment_id == model.anchor_payment_id).where(
            Payment.user_id == sub.user_id,
            Payment.provider == provider,
            Payment.renewal_subscription_id.is_(None)
            | (Payment.renewal_subscription_id == sub.subscription_id),
        )
    rows = (await session.scalars(statement)).all()
    if len(rows) != 1:
        return None
    row = rows[0]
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
