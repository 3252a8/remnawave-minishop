"""Read current paid entitlements, project events and persist only aggregates."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import MultipleResultsFound

from bot.infra.auto_renew import recurring_service_for
from bot.payment_providers import provider_manages_recurring, provider_supports_recurring
from bot.payment_providers.shared.recurring import (
    get_recurring_payment_method,
    service_supports_recurring,
)
from bot.services.partner_common import amount_to_minor, currency_scale, minor_to_decimal_string
from bot.utils.traffic_reset import aware_utc
from config.subscription_periods import checkout_duration_days
from config.tariffs_config import default_payment_currency_code_for_settings
from db.balance_renewal import BALANCE_RECURRING_PROVIDERS, renewal_provider
from db.dal import partner_dal, user_balance_dal
from db.dal.payment_reporting_dal import (
    get_renewal_revenue,
    load_reporting_fee_rates,
    ranked_active_purchases,
)
from db.models import Subscription, User
from db.renewal_forecast import RenewalForecast

from .renewal_forecast_mandates import managed_schedule
from .renewal_forecast_schedule import RenewalSchedule, add_months

logger = logging.getLogger(__name__)


async def _schedule(session, service, sub, currency, scale):
    provider = renewal_provider(sub)
    if sub.auto_renew_enabled and (provider_manages_recurring(provider) or provider == "tribute"):
        return await managed_schedule(session, sub, provider, currency, scale)
    quote = await service.quote_subscription_renewal(session, sub)
    if quote is None or quote.currency != currency:
        return None
    days = checkout_duration_days(service.settings, quote.months, quote.sale_mode)
    if not days:
        return None
    automatic = (
        bool(sub.auto_renew_enabled)
        and provider_supports_recurring(provider)
        and service_supports_recurring(recurring_service_for(service, provider))
        and bool(await get_recurring_payment_method(session, sub.user_id, provider=provider))
    )
    wallet = None
    if provider in BALANCE_RECURRING_PROVIDERS:
        wallet = 0
        if provider == "user_balance":
            config = service.settings.balance_settings
            if config.enabled and config.currency == currency:
                wallet = max(
                    0, await user_balance_dal.balance_minor(session, sub.user_id, currency)
                )
        elif provider == "partner_balance":
            profile = await partner_dal.get_profile_by_user_id(session, sub.user_id)
            config = service.settings.partner_settings
            if (
                profile
                and profile.status == "active"
                and config.enabled
                and config.balance_payment_enabled
            ):
                wallet = max(
                    0, await partner_dal.balance_minor(session, profile.partner_id, currency)
                )
    return RenewalSchedule(
        aware_utc(sub.end_date),
        amount_to_minor(quote.amount, scale=scale),
        automatic,
        days=days,
        wallet=wallet,
    )


def _fee_minor(amount, rates, provider, method):
    by_method = rates.get(provider, {})
    rate = by_method.get(method or "", by_method.get("", 0))
    return amount_to_minor(Decimal(amount) * Decimal(str(rate)) / 100, scale=0)


async def build_forecast(session, service, currency, now):
    """Expected and settled renewals per month; external amounts are net of provider fees."""
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    next_month, month_end = add_months(start, 1), add_months(start, 2)
    horizons = {days: now + timedelta(days=days) for days in (30, 90)}
    stop = max(month_end, *horizons.values())
    rolling_external = dict.fromkeys(horizons, 0)
    scale = currency_scale(currency)
    totals = {
        m: {"automatic": 0, "manual": 0, "balance": 0, "fees": 0} for m in (start, next_month)
    }
    fee_rates = await load_reporting_fee_rates(session)
    unknown = other_currency = 0
    purchases = ranked_active_purchases(now, exclude_gifts=True)
    statement = (
        select(
            Subscription,
            purchases.c.currency,
            purchases.c.provider,
            purchases.c.provider_method,
        )
        .join(purchases, purchases.c.subscription_id == Subscription.subscription_id)
        .join(User, User.user_id == Subscription.user_id)
        .where(
            purchases.c.rank == 1,
            purchases.c.has_personal == 1,
            User.is_banned.is_not(True),
            Subscription.suspended_at.is_(None),
        )
        .order_by(Subscription.subscription_id)
    )
    result = await session.stream(statement.execution_options(yield_per=200))
    async for sub, paid_currency, paid_provider, paid_method in result:
        if paid_currency != currency or paid_currency == "XTR":
            other_currency += 1
            continue
        provider = renewal_provider(sub)
        if aware_utc(sub.end_date) >= stop and not (
            sub.auto_renew_enabled
            and (provider_manages_recurring(provider) or provider == "tribute")
        ):
            continue
        try:
            schedule = await _schedule(session, service, sub, currency, scale)
            if schedule is None or schedule.due < now:
                unknown += 1
                continue
            events = list(schedule.events(now, stop))
        except (ValueError, TypeError, ArithmeticError, MultipleResultsFound):
            unknown += 1
            continue
        for due, kind, amount in events:
            # The next charge is expected through the provider of the last payment.
            fee = (
                0
                if kind == "balance"
                else _fee_minor(amount, fee_rates, paid_provider, paid_method)
            )
            if due < month_end:
                month = totals[start if due < next_month else next_month]
                month[kind] += amount - fee
                month["fees"] += fee
            if kind != "balance":
                for days, end in horizons.items():
                    if due < end:
                        rolling_external[days] += amount - fee
    # A settled renewal leaves the schedule, so the current month keeps it here.
    revenue, revenue_fees = await get_renewal_revenue(
        session, currency=currency, since=start, until=now, provider_fee_rates=fee_rates
    )
    received_fees = amount_to_minor(revenue_fees, scale=scale)
    totals[start]["fees"] += received_fees
    received = {start: amount_to_minor(revenue, scale=scale) - received_fees, next_month: 0}
    months = []
    for month, values in totals.items():
        external = values["automatic"] + values["manual"]
        amounts = {
            **values,
            "external": external,
            "received": received[month],
            "total": received[month] + external,
        }
        months.append(
            {
                "month": month.date().isoformat(),
                **{k: minor_to_decimal_string(v, scale=scale) for k, v in amounts.items()},
            }
        )
    return {
        "as_of": now.isoformat(),
        "currency": currency,
        "months": months,
        "rolling": [
            {"days": days, "external": minor_to_decimal_string(amount, scale=scale)}
            for days, amount in rolling_external.items()
        ],
        "unknown": unknown,
        "other_currency": other_currency,
    }


async def read_forecast(session, currency, now):
    cutoff = max(
        now - timedelta(hours=1), now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    )
    summary = await session.scalar(
        select(RenewalForecast.summary).where(
            RenewalForecast.currency == currency, RenewalForecast.observed_at >= cutoff
        )
    )
    # During a rolling upgrade the previous worker's gross estimates can still be fresh.
    if (
        not summary
        or not summary.get("months")
        or any(month.get("total") is None for month in summary["months"])
    ):
        return None
    return summary


async def run_renewal_forecasts(ctx):
    while True:
        try:
            now = datetime.now(UTC)
            currency = default_payment_currency_code_for_settings(ctx.settings)
            async with ctx.require_session_factory()() as session, session.begin():
                summary = await build_forecast(
                    session, ctx.require_subscription_service(), currency, now
                )
                stmt = insert(RenewalForecast).values(
                    currency=currency, observed_at=now, summary=summary
                )
                await session.execute(
                    stmt.on_conflict_do_update(
                        index_elements=[RenewalForecast.currency],
                        set_={"observed_at": now, "summary": summary},
                        where=RenewalForecast.observed_at < now,
                    )
                )
        except Exception:
            logger.exception("Could not update renewal forecast")
        await asyncio.sleep(900)
