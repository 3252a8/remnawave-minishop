"""Filters and totals of the admin payments list."""

from datetime import datetime
from typing import Literal

from sqlalchemy import and_, case, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from db.models import Payment, User
from db.payment_history import AWAITING_PAYMENT_STATUSES, PROCESSING_PAYMENT_STATUSES

# The groups an admin picks from; each one matches a status label of the list.
PaymentStatusGroup = Literal["paid", "pending", "canceled", "refunded", "failed"]

_PAID = ("succeeded", "paid", "succeeded_pending_finalization", "succeeded_pending_review")
_CANCELED = ("canceled", "cancelled", "pre_cancelled", "expired")
_REFUNDED = ("refunded", "reversed")
_WAITING = tuple(sorted(AWAITING_PAYMENT_STATUSES | PROCESSING_PAYMENT_STATUSES))


def payment_status_condition(group: PaymentStatusGroup) -> ColumnElement[bool]:
    """Match a status group; providers store statuses in either case."""
    status = func.lower(func.trim(func.coalesce(Payment.status, "")))
    waiting = or_(status.in_(_WAITING), status.startswith("pending_", autoescape=True))
    if group == "paid":
        return status.in_(_PAID)
    if group == "pending":
        return waiting
    if group == "canceled":
        return status.in_(_CANCELED)
    if group == "refunded":
        return status.in_(_REFUNDED)
    return and_(status.not_in((*_PAID, *_CANCELED, *_REFUNDED)), ~waiting)


def payment_selection_condition(
    *,
    status: PaymentStatusGroup | None = None,
    provider: str = "",
    start: datetime | None = None,
    end: datetime | None = None,
) -> ColumnElement[bool]:
    """Combine the list filters; ``end`` is exclusive."""
    conditions: list[ColumnElement[bool]] = []
    if status:
        conditions.append(payment_status_condition(status))
    if provider:
        conditions.append(Payment.provider == provider)
    if start is not None:
        conditions.append(Payment.created_at >= start)
    if end is not None:
        conditions.append(Payment.created_at < end)
    return and_(true(), *conditions)


async def payment_selection_totals(
    session: AsyncSession,
    condition: ColumnElement[bool],
    *,
    paid_only: bool,
) -> tuple[int, dict[str, float]]:
    """Count the selected payments and add up their amounts per currency."""
    amount = (
        case((payment_status_condition("paid"), Payment.amount), else_=0)
        if paid_only
        else Payment.amount
    )
    rows = (
        await session.execute(
            select(Payment.currency, func.count(), func.sum(amount))
            .select_from(Payment)
            .outerjoin(User, User.user_id == Payment.user_id)
            .where(condition)
            .group_by(Payment.currency)
            .order_by(Payment.currency)
        )
    ).all()
    total = 0
    amounts: dict[str, float] = {}
    for currency, count, value in rows:
        total += int(count or 0)
        code = str(currency or "").upper()
        summed = round(amounts.get(code, 0.0) + float(value or 0), 2)
        if summed:
            amounts[code] = summed
    return total, amounts


async def list_payment_providers(session: AsyncSession) -> list[str]:
    """Providers that have at least one payment, for the list filter."""
    rows = await session.execute(select(Payment.provider).distinct().order_by(Payment.provider))
    return [str(provider) for provider in rows.scalars().all() if provider]
