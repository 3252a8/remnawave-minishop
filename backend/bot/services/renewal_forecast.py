"""Read current paid entitlements, project events and persist only aggregates."""

import asyncio
import logging
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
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
from db.dal import partner_dal, tariff_read_batch, user_balance_dal
from db.dal.payment_reporting_dal import (
    get_renewal_revenue,
    load_reporting_fee_rates,
    ranked_active_purchases,
)
from db.models import Subscription, User, UserPaymentMethod
from db.partner_models import PartnerProfile
from db.renewal_forecast import RenewalForecast, RenewalForecastMonth

from .renewal_forecast_mandates import load_mandates, managed_schedule
from .renewal_forecast_schedule import RenewalSchedule, add_months

logger = logging.getLogger(__name__)

HISTORY_MONTHS = 6


async def _prefetch_page(session, service, subs, currency, now):
    from .subscription_service_impl.renewal import RenewalMixin

    managed = defaultdict(list)
    users = defaultdict(set)
    regular = []
    for sub in subs:
        provider = renewal_provider(sub)
        if sub.auto_renew_enabled and (
            provider_manages_recurring(provider) or provider == "tribute"
        ):
            managed[provider].append(sub)
        else:
            regular.append(sub)
            users[provider].add(sub.user_id)
    if regular and isinstance(service, RenewalMixin):
        ids = {sub.user_id for sub in regular}
        active = {}
        if service.settings.MY_DEVICES_SECTION_ENABLED:
            query = (
                select(Subscription)
                .join(User, User.user_id == Subscription.user_id)
                .where(
                    Subscription.user_id.in_(ids),
                    Subscription.is_active.is_(True),
                    Subscription.suspended_at.is_(None),
                    Subscription.end_date > now,
                    User.panel_user_uuid == Subscription.panel_user_uuid,
                    User.panel_user_uuid != "",
                )
                .order_by(Subscription.end_date.desc())
            )
            for row in await session.scalars(query):
                active.setdefault(row.user_id, row)
        await tariff_read_batch.prefetch_tariff_read_batch(session, [*regular, *active.values()])
        batch = tariff_read_batch.current_tariff_read_batch(session)
        if batch is not None:
            batch.renewal_subscriptions = active
    mandates = {
        provider: await load_mandates(session, group, provider, currency)
        for provider, group in managed.items()
    }
    saved_ids = {
        uid
        for provider, group in users.items()
        if provider not in BALANCE_RECURRING_PROVIDERS and provider_supports_recurring(provider)
        for uid in group
    }
    methods = Counter()
    if saved_ids:
        methods.update(
            (uid, provider)
            for uid, provider in await session.execute(
                select(UserPaymentMethod.user_id, UserPaymentMethod.provider).where(
                    UserPaymentMethod.user_id.in_(saved_ids), UserPaymentMethod.is_default.is_(True)
                )
            )
        )
    wallets = await user_balance_dal.balance_minor_by_user_ids(
        session, list(users["user_balance"]), currency
    )
    partners = {}
    if users["partner_balance"]:
        active_ids = list(
            await session.scalars(
                select(PartnerProfile.user_id).where(
                    PartnerProfile.user_id.in_(users["partner_balance"]),
                    PartnerProfile.status == "active",
                )
            )
        )
        partners = await partner_dal.balance_minor_by_user_ids(session, active_ids, currency)
    return mandates, methods, wallets, partners


async def _schedule(session, service, sub, currency, scale, *, page=None):
    provider = renewal_provider(sub)
    if sub.auto_renew_enabled and (provider_manages_recurring(provider) or provider == "tribute"):
        return await managed_schedule(
            session, sub, provider, currency, scale, batch=page[0][provider] if page else None
        )
    quote = await service.quote_subscription_renewal(session, sub)
    if quote is None or quote.currency != currency:
        return None
    days = checkout_duration_days(service.settings, quote.months, quote.sale_mode)
    if not days:
        return None

    async def has_method():
        if page is None:
            return bool(await get_recurring_payment_method(session, sub.user_id, provider=provider))
        if provider in BALANCE_RECURRING_PROVIDERS:
            return True
        count = page[1][sub.user_id, provider]
        if count > 1:
            raise MultipleResultsFound()
        return count == 1

    automatic = (
        bool(sub.auto_renew_enabled)
        and provider_supports_recurring(provider)
        and service_supports_recurring(recurring_service_for(service, provider))
        and await has_method()
    )
    wallet = None
    if provider in BALANCE_RECURRING_PROVIDERS:
        wallet = 0
        if provider == "user_balance":
            config = service.settings.balance_settings
            if config.enabled and config.currency == currency:
                wallet = max(
                    0,
                    page[2].get(sub.user_id, 0)
                    if page
                    else await user_balance_dal.balance_minor(session, sub.user_id, currency),
                )
        elif provider == "partner_balance":
            profile = (
                None if page else await partner_dal.get_profile_by_user_id(session, sub.user_id)
            )
            config = service.settings.partner_settings
            if (
                (page is not None or (profile and profile.status == "active"))
                and config.enabled
                and config.balance_payment_enabled
            ):
                wallet = max(
                    0,
                    page[3].get(sub.user_id, 0)
                    if page
                    else await partner_dal.balance_minor(session, profile.partner_id, currency),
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


async def build_forecast(session, service, currency, now, *, release_pages=False):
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
    last = None
    while True:
        query = statement if last is None else statement.where(purchases.c.subscription_id > last)
        rows = (await session.execute(query.limit(500))).all()
        if not rows:
            break
        last = rows[-1][0].subscription_id
        try:
            page = await _prefetch_page(
                session,
                service,
                [row[0] for row in rows if row[1] == currency and currency != "XTR"],
                currency,
                now,
            )
            for sub, paid_currency, paid_provider, paid_method in rows:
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
                    schedule = await _schedule(session, service, sub, currency, scale, page=page)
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
        finally:
            tariff_read_batch.clear_tariff_read_batch(session)
        if release_pages:
            await session.commit()
        if len(rows) < 500:
            break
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


async def past_results(session, currency, now):
    """What was expected before each finished month and what its renewals brought, newest first."""
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    saved = (
        await session.execute(
            select(RenewalForecastMonth.month, RenewalForecastMonth.expected)
            .where(
                RenewalForecastMonth.currency == currency,
                RenewalForecastMonth.month < start.date(),
                RenewalForecastMonth.month >= add_months(start, -HISTORY_MONTHS).date(),
            )
            .order_by(RenewalForecastMonth.month.desc())
        )
    ).all()
    if not saved:
        return []
    scale = currency_scale(currency)
    fee_rates = await load_reporting_fee_rates(session)
    results = []
    for month, expected in saved:
        since = datetime(month.year, month.month, 1, tzinfo=UTC)
        # Read again each time: a later refund lowers the result of a finished month.
        revenue, fees = await get_renewal_revenue(
            session,
            currency=currency,
            since=since,
            until=add_months(since, 1) - timedelta(microseconds=1),
            provider_fee_rates=fee_rates,
        )
        received = amount_to_minor(revenue, scale=scale) - amount_to_minor(fees, scale=scale)
        results.append(
            {
                "month": month.isoformat(),
                "expected": expected,
                "received": minor_to_decimal_string(received, scale=scale),
            }
        )
    return results


async def save_forecast(session, currency, now, summary):
    """Replace the live forecast and the one for the next month, which stays once it begins."""
    live = insert(RenewalForecast).values(currency=currency, observed_at=now, summary=summary)
    await session.execute(
        live.on_conflict_do_update(
            index_elements=[RenewalForecast.currency],
            set_={"observed_at": now, "summary": summary},
            where=RenewalForecast.observed_at < now,
        )
    )
    following = summary["months"][1]
    month, expected = date.fromisoformat(following["month"]), following["total"]
    ahead = insert(RenewalForecastMonth).values(
        currency=currency, month=month, observed_at=now, expected=expected
    )
    await session.execute(
        ahead.on_conflict_do_update(
            index_elements=[RenewalForecastMonth.currency, RenewalForecastMonth.month],
            set_={"observed_at": now, "expected": expected},
            where=RenewalForecastMonth.observed_at < now,
        )
    )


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
            async with ctx.require_session_factory()() as session:
                summary = await build_forecast(
                    session, ctx.require_subscription_service(), currency, now, release_pages=True
                )
                summary["history"] = await past_results(session, currency, now)
                await save_forecast(session, currency, now, summary)
                await session.commit()
        except Exception:
            logger.exception("Could not update renewal forecast")
        await asyncio.sleep(900)
