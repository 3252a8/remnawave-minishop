"""Durable login-family and credential eligibility after registration, unlink and merge."""

import hashlib
from datetime import UTC, datetime

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Payment, Subscription
from db.reward_models import LoginRewardMethod, LoginRewardSubject

SUBSCRIPTION_PURCHASE_MODES = ("subscription", "traffic", "traffic_package")


async def has_active_paid_subscription(session: AsyncSession, user_id: int) -> bool:
    """Require a funded purchase for an active, non-trial entitlement."""
    paid = (
        select(Payment.payment_id)
        .where(
            Payment.user_id == Subscription.user_id,
            Payment.status == "succeeded",
            Payment.provider == Subscription.provider,
            or_(
                Payment.amount > 0,
                Payment.funding_source.in_(("internal_user_balance", "internal_partner_balance"))
                & (Payment.checkout_total_amount > 0),
            ),
            or_(
                Payment.sale_mode.in_(SUBSCRIPTION_PURCHASE_MODES),
                *(
                    Payment.sale_mode.like(f"{mode}{separator}%")
                    for mode in SUBSCRIPTION_PURCHASE_MODES
                    for separator in ("@", "|")
                ),
                Payment.sale_mode.is_(None)
                & or_(
                    Payment.subscription_duration_days > 0,
                    Payment.subscription_duration_months > 0,
                ),
            ),
        )
        .exists()
    )
    active = (
        select(Subscription.subscription_id)
        .where(
            Subscription.user_id == user_id,
            Subscription.is_active.is_(True),
            Subscription.end_date > datetime.now(UTC),
            Subscription.suspended_at.is_(None),
            Subscription.provider != "trial",
            func.upper(func.coalesce(Subscription.status_from_panel, "")) != "TRIAL",
            paid,
        )
        .exists()
    )
    return bool(await session.scalar(select(active)))


async def reserve_method(session: AsyncSession, user_id: int, method: str, subject: str) -> bool:
    normalized = subject.strip().lower() if method == "email" else subject
    digest = hashlib.sha256(f"{method}:{normalized}".encode()).hexdigest()
    first_subject = await session.scalar(
        insert(LoginRewardSubject)
        .values(digest=digest)
        .on_conflict_do_nothing()
        .returning(LoginRewardSubject.digest)
    )
    first_method = await session.scalar(
        insert(LoginRewardMethod)
        .values(user_id=user_id, method=method)
        .on_conflict_do_nothing()
        .returning(LoginRewardMethod.method)
    )
    return bool(first_subject and first_method)


async def used_methods(session: AsyncSession, user_id: int) -> set[str]:
    return set(
        await session.scalars(
            select(LoginRewardMethod.method).where(LoginRewardMethod.user_id == user_id)
        )
    )


async def merge_link_history(session: AsyncSession, source_id: int, target_id: int) -> None:
    methods = (
        await session.execute(
            select(LoginRewardMethod.method).where(LoginRewardMethod.user_id == source_id)
        )
    ).scalars()
    for method in methods.all():
        await session.execute(
            insert(LoginRewardMethod)
            .values(user_id=target_id, method=method)
            .on_conflict_do_nothing()
        )
    await session.execute(delete(LoginRewardMethod).where(LoginRewardMethod.user_id == source_id))
