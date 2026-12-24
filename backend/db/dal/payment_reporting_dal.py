from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Date, and_, case, cast, exists, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from db.gift_models import SubscriptionGift
from db.models import Payment, Subscription, User

from .app_settings_dal import get_override_values
from .user_subscription_plans import user_subscription_plans_sq


async def load_reporting_fee_rates(
    session: AsyncSession, provider: str | None = None
) -> dict[str, dict[str, float]]:
    """Read persisted rates in one statement, using the original env values as defaults."""
    from bot.payment_providers.registry import reporting_fee_sources

    sources = reporting_fee_sources(provider)
    overrides = await get_override_values(
        session,
        {
            key
            for methods in sources.values()
            for candidates in methods.values()
            for key, _ in candidates
        },
    )
    rates: dict[str, dict[str, float]] = {}
    for provider_key, methods in sources.items():
        for method, candidates in methods.items():
            for key, default in candidates:
                value = overrides.get(key, default)
                if (
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and 0 <= value <= 100
                ):
                    rates.setdefault(provider_key, {})[method] = float(value)
                    break
    return rates


async def snapshot_payment_provider_fee(session: AsyncSession, payment: Payment) -> None:
    """Record a configured fee once, inside the transaction confirming the payment."""
    if (
        getattr(payment, "funding_source", None) != "external"
        or getattr(payment, "provider_fee_amount", None) is not None
    ):
        return
    provider = str(payment.provider)
    method = str(getattr(payment, "provider_method", None) or "")
    rates = (await load_reporting_fee_rates(session, provider)).get(provider, {})
    rate = rates.get(method, rates.get(""))
    if rate is not None:
        payment.provider_fee_amount = float(payment.amount) * (rate / 100)
        await session.flush([payment])


def _external_revenue_filters(currency: str | None) -> list[ColumnElement[bool]]:
    filters = [Payment.status == "succeeded", Payment.funding_source == "external"]
    if currency is not None:
        filters.append(Payment.currency == currency)
    return filters


def _reported_fee(
    provider_fee_rates: Mapping[str, Mapping[str, float]] | None,
) -> ColumnElement[float]:
    """Recorded fee of a payment, or an estimate at the current rate when there is none."""
    estimated_fee: ColumnElement[float] = literal(0.0)
    if provider_fee_rates:
        fallback = case(
            {provider: rates.get("", 0) / 100 for provider, rates in provider_fee_rates.items()},
            value=Payment.provider,
            else_=0.0,
        )
        method_rates = [
            (and_(Payment.provider == provider, Payment.provider_method == method), rate / 100)
            for provider, rates in provider_fee_rates.items()
            for method, rate in rates.items()
            if method
        ]
        estimated_fee = Payment.amount * (
            case(*method_rates, else_=fallback) if method_rates else fallback
        )
    return func.coalesce(Payment.provider_fee_amount, estimated_fee)


async def _daily_revenue_series_utc(
    session: AsyncSession,
    days: int | None = 14,
    *,
    currency: str | None = None,
    fee: ColumnElement[float] | None = None,
) -> list[dict[str, Any]]:
    """Succeeded external-payment totals per UTC calendar day.

    ``days=None`` returns the complete series beginning with the first matching
    payment. The result remains dense so calendar presets and KPI slices keep
    their exact day semantics.
    """

    now = datetime.now(UTC)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    range_start = today_start - timedelta(days=days - 1) if days is not None else None
    paid_at = func.coalesce(Payment.fulfilled_at, Payment.created_at)
    day_col = cast(func.date_trunc("day", paid_at), Date).label("d")
    filters = _external_revenue_filters(currency)
    if range_start is not None:
        filters.append(paid_at >= range_start)
    fee = fee if fee is not None else func.coalesce(Payment.provider_fee_amount, 0.0)
    result = await session.execute(
        select(day_col, func.sum(Payment.amount), func.sum(fee))
        .where(*filters)
        .group_by(day_col)
        .order_by(day_col)
    )
    by_day: dict[date, tuple[float, float]] = {}
    for day, amount, fees in result.all():
        if isinstance(day, datetime):
            day = day.date()
        by_day[day] = (float(amount or 0), float(fees or 0))
    if range_start is None:
        first_day = min(by_day, default=today_start.date())
        first_day = min(first_day, today_start.date())
        range_start = datetime.combine(first_day, datetime.min.time(), tzinfo=UTC)
        days = (today_start.date() - first_day).days + 1
    assert days is not None
    series: list[dict[str, Any]] = []
    for index in range(days):
        day = (range_start + timedelta(days=index)).date()
        amount, fees = by_day.get(day, (0.0, 0.0))
        series.append({"date": day.isoformat(), "amount": amount, "fees": fees})
    return series


async def get_financial_statistics(
    session: AsyncSession,
    *,
    currency: str | None = None,
    provider_fee_rates: Mapping[str, Mapping[str, float]] | None = None,
) -> dict[str, Any]:
    """Get cash-revenue statistics, excluding internal balance payments."""

    now = datetime.now(UTC)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    paid_at = func.coalesce(Payment.fulfilled_at, Payment.created_at)
    periods = (today_start, now - timedelta(days=7), now - timedelta(days=30))
    filters = _external_revenue_filters(currency)
    fee = _reported_fee(provider_fee_rates)
    revenue_row = (
        await session.execute(
            select(
                *(
                    func.sum(case((paid_at >= start, value), else_=0))
                    for value in (Payment.amount, fee)
                    for start in periods
                ),
                func.sum(Payment.amount),
                func.sum(fee),
                func.count().filter(paid_at >= today_start),
            ).where(*filters)
        )
    ).one()
    free_gifts = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(
                    func.sum(case((SubscriptionGift.status == "activated", 1), else_=0)), 0
                ),
            )
            .select_from(SubscriptionGift)
            .join(Payment, Payment.payment_id == SubscriptionGift.payment_id)
            .where(
                Payment.provider == "admin_gift",
                Payment.funding_source == "admin_grant",
                Payment.status == "succeeded",
                SubscriptionGift.status != "revoked",
            )
        )
    ).one()
    return {
        "admin_gifts_count": int(free_gifts[0] or 0),
        "admin_gifts_activated_count": int(free_gifts[1] or 0),
        "today_revenue": float(revenue_row[0] or 0),
        "week_revenue": float(revenue_row[1] or 0),
        "month_revenue": float(revenue_row[2] or 0),
        "today_fees": float(revenue_row[3] or 0),
        "week_fees": float(revenue_row[4] or 0),
        "month_fees": float(revenue_row[5] or 0),
        "all_time_revenue": float(revenue_row[6] or 0),
        "all_time_fees": float(revenue_row[7] or 0),
        "today_payments_count": int(revenue_row[8] or 0),
        "daily_series": await _daily_revenue_series_utc(
            session, days=None, currency=currency, fee=fee
        ),
    }


def ranked_active_purchases(now: datetime, *, exclude_gifts: bool = False):
    """Settled period purchases belonging to the user's current access chain."""
    plans = user_subscription_plans_sq(now, active_only=True)
    paid_at = func.coalesce(Payment.fulfilled_at, Payment.updated_at, Payment.created_at)
    amount = func.coalesce(Payment.checkout_total_amount, Payment.amount)
    months = func.coalesce(
        func.nullif(Payment.checkout_charged_months, 0), Payment.subscription_duration_months
    )
    days = func.coalesce(
        func.nullif(Payment.checkout_charged_days, 0), Payment.subscription_duration_days
    )
    fixed_days = or_(Payment.period_semantics == "fixed_days", months.is_(None), months <= 0)
    monthly_amount = case(
        (fixed_days, amount * 30.0 / func.nullif(days, 0)),
        else_=amount / func.nullif(months, 0),
    )
    mode = func.coalesce(Payment.sale_mode, "subscription")
    own_purchase = (~mode.like("%|gift"), ~mode.like("%|gift|%")) if exclude_gifts else ()
    linked = Payment.renewal_subscription_id == Subscription.subscription_id
    # Legacy status updates can precede activation within one transaction.
    # Historical offline payments have only a date, stored at noon UTC even
    # when the grant started later that day. Keep exact times for other orders.
    same_day_start = and_(
        Payment.provider == Subscription.provider,
        or_(
            Payment.fulfilled_at.is_(None),
            and_(Payment.provider == "offline", Payment.fulfillment_source == "admin"),
        ),
        func.date(paid_at) == func.date(Subscription.start_date),
    )
    return (
        select(
            Subscription.subscription_id.label("subscription_id"),
            Payment.currency.label("currency"),
            Payment.provider.label("provider"),
            Payment.provider_method.label("provider_method"),
            func.max(
                case(
                    (Payment.funding_source.in_(("external", "internal_user_balance")), 1), else_=0
                )
            )
            .over(partition_by=Subscription.subscription_id)
            .label("has_personal"),
            monthly_amount.label("monthly_amount"),
            func.row_number()
            .over(
                partition_by=Subscription.subscription_id,
                order_by=(paid_at.desc(), Payment.payment_id.desc()),
            )
            .label("rank"),
        )
        .select_from(plans)
        .join(Subscription, Subscription.subscription_id == plans.c.subscription_id)
        .join(Payment, Payment.user_id == Subscription.user_id)
        .where(
            plans.c.is_trial.is_(False),
            *own_purchase,
            Payment.status == "succeeded",
            Payment.funding_source.in_(
                ("external", "internal_user_balance", "internal_partner_balance")
            ),
            or_(mode == "subscription", mode.like("subscription@%"), mode.like("subscription|%")),
            or_(linked, Payment.renewal_subscription_id.is_(None)),
            or_(
                paid_at >= Subscription.start_date,
                same_day_start,
                and_(linked, Subscription.start_date.is_(None)),
            ),
            paid_at <= now,
            amount > 0,
            case((fixed_days, days > 0), else_=months > 0),
        )
        .subquery()
    )


async def get_active_subscription_mrr(
    session: AsyncSession, *, currency: str, now: datetime
) -> float:
    """Monthly run rate from the latest settled period purchase per live plan."""
    purchases = ranked_active_purchases(now)
    # Rank before filtering currencies so an older payment in the reporting
    # currency cannot replace the current purchase made in another currency.
    result = await session.scalar(
        select(func.sum(purchases.c.monthly_amount)).where(
            purchases.c.rank == 1, purchases.c.currency == currency
        )
    )
    return float(result or 0)


def _own_period_purchase(payment: Any) -> ColumnElement[bool]:
    """A settled subscription purchase the customer made for their own access."""
    mode = func.coalesce(payment.sale_mode, "subscription")
    return and_(
        payment.status == "succeeded",
        payment.funding_source.in_(
            ("external", "internal_user_balance", "internal_partner_balance")
        ),
        or_(mode == "subscription", mode.like("subscription@%"), mode.like("subscription|%")),
        ~mode.like("%|gift"),
        ~mode.like("%|gift|%"),
        payment.amount > 0,
    )


async def get_renewal_revenue(
    session: AsyncSession,
    *,
    currency: str,
    since: datetime,
    until: datetime,
    provider_fee_rates: Mapping[str, Mapping[str, float]] | None = None,
) -> tuple[float, float]:
    """Amount and fees of external renewals settled in the period, without first purchases."""
    earlier = aliased(Payment)
    # A later edit of an old order moves ``updated_at``, so it cannot date the payment.
    paid_at = func.coalesce(Payment.fulfilled_at, Payment.created_at)
    earlier_paid_at = func.coalesce(earlier.fulfilled_at, earlier.created_at)
    result = await session.execute(
        select(func.sum(Payment.amount), func.sum(_reported_fee(provider_fee_rates))).where(
            *_external_revenue_filters(currency),
            _own_period_purchase(Payment),
            paid_at >= since,
            paid_at <= until,
            exists().where(
                earlier.user_id == Payment.user_id,
                _own_period_purchase(earlier),
                or_(
                    earlier_paid_at < paid_at,
                    and_(earlier_paid_at == paid_at, earlier.payment_id < Payment.payment_id),
                ),
            ),
        )
    )
    amount, fees = result.one()
    return float(amount or 0), float(fees or 0)


async def get_user_total_paid(
    session: AsyncSession, user_id: int, *, currency: str = "RUB"
) -> float:
    result = await session.execute(
        select(func.sum(Payment.amount)).where(
            Payment.user_id == user_id,
            Payment.status == "succeeded",
            Payment.funding_source == "external",
            func.upper(Payment.currency) == currency.upper(),
        )
    )
    return float(result.scalar() or 0)


async def get_referral_revenue(
    session: AsyncSession, referrer_id: int, *, currency: str = "RUB"
) -> float:
    result = await session.execute(
        select(func.sum(Payment.amount))
        .join(User, Payment.user_id == User.user_id)
        .where(
            User.referred_by_id == referrer_id,
            Payment.status == "succeeded",
            Payment.funding_source == "external",
            func.upper(Payment.currency) == currency.upper(),
        )
    )
    return float(result.scalar() or 0)


__all__ = [
    "get_active_subscription_mrr",
    "get_financial_statistics",
    "get_referral_revenue",
    "get_renewal_revenue",
    "get_user_total_paid",
    "load_reporting_fee_rates",
    "snapshot_payment_provider_fee",
]
