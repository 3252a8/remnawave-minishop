# SQLAlchemy legacy Column declarations expose instance attributes as Column[T]
# to mypy; this DAL intentionally reads loaded ORM instances.
# mypy: disable-error-code="assignment,arg-type,operator"

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, case, desc, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import aliased

from ..models import Payment, Subscription, User
from .user_subscription_segments import (
    active_subscription_exists_for_user,
    active_subscription_segment_flags_sq,
    expired_subscription_condition,
    expired_subscription_exists_for_user,
    subscription_segment_condition,
)


async def get_all_active_user_ids_for_broadcast(
    session: AsyncSession, *, user_id: int | None = None
) -> list[int]:
    stmt = select(User.user_id).where(User.is_banned == False)
    if user_id is not None:
        stmt = stmt.where(User.user_id == user_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_all_active_users_for_broadcast(session: AsyncSession) -> int:
    stmt = select(func.count(User.user_id)).where(User.is_banned == False)
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def count_base_broadcast_audiences(session: AsyncSession) -> dict[str, int]:
    """Count eligible users once, with one row per user's subscription history."""
    now = datetime.now(UTC)
    active = and_(Subscription.is_active.is_(True), Subscription.end_date > now)
    flags = (
        select(
            Subscription.user_id,
            func.max(case((active, 1), else_=0)).label("active"),
            func.max(case((expired_subscription_condition(Subscription, now), 1), else_=0)).label(
                "expired"
            ),
        )
        .group_by(Subscription.user_id)
        .subquery()
    )
    total, active_count, expired, never = (
        await session.execute(
            select(
                func.count(User.user_id),
                func.count().filter(flags.c.active == 1),
                func.count().filter(and_(flags.c.active == 0, flags.c.expired == 1)),
                func.count().filter(flags.c.user_id.is_(None)),
            )
            .select_from(User)
            .outerjoin(flags, flags.c.user_id == User.user_id)
            .where(User.is_banned.is_(False))
        )
    ).one()
    return {
        "all": total,
        "active": active_count,
        "inactive": total - active_count,
        "expired": expired,
        "never": never,
    }


async def get_email_recipients_for_broadcast(
    session: AsyncSession,
    user_ids: list[int],
    *,
    chunk_size: int = 900,
) -> list[tuple[int, str, str | None]]:
    """Return ``(user_id, email, language_code)`` for the given users with an email set.

    The audience id list can be large, so the ``IN`` lookup is chunked.
    """
    recipients: list[tuple[int, str, str | None]] = []
    for start in range(0, len(user_ids), chunk_size):
        chunk = user_ids[start : start + chunk_size]
        recipient_email = func.coalesce(User.notification_email, User.email)
        stmt = select(User.user_id, recipient_email, User.language_code).where(
            User.user_id.in_(chunk),
            User.is_banned == False,
            User.marketing_notifications_email_enabled == True,
            recipient_email.is_not(None),
            recipient_email != "",
        )
        result = await session.execute(stmt)
        recipients.extend(
            (int(user_id), str(email), language_code)
            for user_id, email, language_code in result.all()
        )
    return recipients


async def get_telegram_recipients_for_broadcast(
    session: AsyncSession,
    user_ids: list[int],
    *,
    exclude_blocked: bool = False,
    chunk_size: int = 900,
) -> list[tuple[int, int]]:
    """Return ``(user_id, telegram_chat_id)`` for Telegram broadcast delivery.

    A delivery target must have an explicit, linked Telegram identity.
    """
    if not user_ids:
        return []

    normalized_user_ids = [int(user_id) for user_id in dict.fromkeys(user_ids)]
    chat_ids_by_user_id: dict[int, int] = {}
    for start in range(0, len(normalized_user_ids), chunk_size):
        chunk = normalized_user_ids[start : start + chunk_size]
        stmt = select(
            User.user_id,
            User.telegram_id,
            User.telegram_notifications_status,
            User.is_banned,
            User.marketing_notifications_telegram_enabled,
        ).where(User.user_id.in_(chunk))
        result = await session.execute(stmt)
        for (
            user_id,
            telegram_id,
            notification_status,
            is_banned,
            marketing_enabled,
        ) in result.all():
            local_user_id = int(user_id)
            if bool(is_banned) or not bool(marketing_enabled):
                continue
            if exclude_blocked and str(notification_status or "").lower() == "blocked":
                continue
            chat_id = int(telegram_id or 0)
            if chat_id > 0:
                chat_ids_by_user_id[local_user_id] = chat_id

    recipients: list[tuple[int, int]] = []
    seen_chat_ids: set[int] = set()
    for user_id in normalized_user_ids:
        chat_id = chat_ids_by_user_id.get(user_id)
        if chat_id is None or chat_id in seen_chat_ids:
            continue
        recipients.append((user_id, chat_id))
        seen_chat_ids.add(chat_id)
    return recipients


async def eligible_plugin_recipients(session: AsyncSession, user_ids: list[int]) -> set[int]:
    """Only actual, non-banned shop accounts can be passed to a plugin transport."""
    result: set[int] = set()
    for start in range(0, len(user_ids), 900):
        result.update(
            await session.scalars(
                select(User.user_id).where(
                    User.user_id.in_(user_ids[start : start + 900]), User.is_banned.is_(False)
                )
            )
        )
    return result


async def get_language_codes_for_broadcast(
    session: AsyncSession,
    user_ids: list[int],
    *,
    chunk_size: int = 900,
) -> dict[int, str | None]:
    """Return preferred languages for a potentially large recipient set."""

    languages: dict[int, str | None] = {}
    normalized = [int(user_id) for user_id in dict.fromkeys(user_ids)]
    for start in range(0, len(normalized), chunk_size):
        chunk = normalized[start : start + chunk_size]
        result = await session.execute(
            select(User.user_id, User.language_code).where(User.user_id.in_(chunk))
        )
        languages.update(
            {int(user_id): (str(language) if language else None) for user_id, language in result}
        )
    return languages


async def get_all_users_with_panel_uuid(session: AsyncSession) -> list[User]:
    stmt = select(User).where(User.panel_user_uuid.is_not(None))
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def active_subscription_counts(
    session: AsyncSession, now: datetime
) -> tuple[int, int, int, int]:
    active_subscription_flags_sq = active_subscription_segment_flags_sq(now)
    paid_segment = subscription_segment_condition("paid", active_subscription_flags_sq)
    trial_segment = subscription_segment_condition("trial", active_subscription_flags_sq)
    free_segment = subscription_segment_condition("free", active_subscription_flags_sq)

    subscription_counts_stmt = select(
        func.count(active_subscription_flags_sq.c.user_id),
        func.coalesce(func.sum(case((paid_segment, 1), else_=0)), 0),
        func.coalesce(func.sum(case((trial_segment, 1), else_=0)), 0),
        func.coalesce(func.sum(case((free_segment, 1), else_=0)), 0),
    )
    subscription_counts = (await session.execute(subscription_counts_stmt)).one()
    return (
        int(subscription_counts[0]),
        int(subscription_counts[1]),
        int(subscription_counts[2]),
        int(subscription_counts[3]),
    )


async def get_enhanced_user_statistics(
    session: AsyncSession, *, now: datetime | None = None
) -> dict[str, Any]:
    """Get comprehensive user statistics including active users, trial users, etc."""
    from datetime import datetime

    # Use timezone-aware UTC to avoid naive/aware comparison issues in SQL queries
    now = now or datetime.now(UTC)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    audience = User.is_banned.is_not(True)
    user_counts_stmt = select(
        func.count(User.user_id).filter(audience),
        func.count(User.user_id).filter(User.is_banned.is_(True)),
        func.count(User.user_id).filter(audience, User.registration_date >= today_start),
        func.count(User.user_id).filter(audience, User.referred_by_id.is_not(None)),
    )
    user_counts = (await session.execute(user_counts_stmt)).one()
    total_users = int(user_counts[0] or 0)
    banned_users = int(user_counts[1] or 0)
    active_today = int(user_counts[2] or 0)
    referral_users = int(user_counts[3] or 0)

    (
        active_subscription_users,
        paid_subs_users,
        trial_users,
        free_subscription_users,
    ) = await active_subscription_counts(session, now)
    inactive_users = total_users - active_subscription_users
    expired_subscription_users = await count_users_with_expired_subscription(session, now=now)

    return {
        "total_users": total_users,
        "banned_users": banned_users,
        "active_today": active_today,
        "active_subscriptions": active_subscription_users,
        "paid_subscriptions": paid_subs_users,
        "trial_users": trial_users,
        "free_subscription_users": free_subscription_users,
        "inactive_users": max(0, inactive_users),
        "expired_subscription_users": expired_subscription_users,
        "referral_users": referral_users,
    }


async def get_user_ids_with_active_subscription(
    session: AsyncSession, *, user_id: int | None = None
) -> list[int]:
    """Return non-banned user IDs who have any active subscription."""
    from datetime import datetime

    now = datetime.now(UTC)

    stmt = (
        select(func.distinct(Subscription.user_id))
        .join(User, Subscription.user_id == User.user_id)
        .where(
            and_(
                User.is_banned == False,
                Subscription.is_active == True,
                Subscription.end_date > now,
            )
        )
    )
    if user_id is not None:
        stmt = stmt.where(User.user_id == user_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_users_with_active_subscription_for_broadcast(session: AsyncSession) -> int:
    """Count non-banned users who have any active subscription."""
    from datetime import datetime

    now = datetime.now(UTC)

    stmt = (
        select(func.count(func.distinct(Subscription.user_id)))
        .join(User, Subscription.user_id == User.user_id)
        .where(
            and_(
                User.is_banned == False,
                Subscription.is_active == True,
                Subscription.end_date > now,
            )
        )
    )
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def get_user_ids_without_active_subscription(
    session: AsyncSession, *, user_id: int | None = None
) -> list[int]:
    """Return non-banned user IDs who do NOT have any active subscription."""
    from datetime import datetime

    now = datetime.now(UTC)

    active_subs = aliased(Subscription)

    stmt = (
        select(User.user_id)
        .outerjoin(
            active_subs,
            and_(
                active_subs.user_id == User.user_id,
                active_subs.is_active == True,
                active_subs.end_date > now,
            ),
        )
        .where(
            and_(
                User.is_banned == False,
                active_subs.user_id.is_(None),
            )
        )
    )
    if user_id is not None:
        stmt = stmt.where(User.user_id == user_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_users_without_active_subscription_for_broadcast(session: AsyncSession) -> int:
    """Count non-banned users who do NOT have any active subscription."""
    from datetime import datetime

    now = datetime.now(UTC)

    stmt = select(func.count(User.user_id)).where(
        User.is_banned == False,
        ~active_subscription_exists_for_user(now),
    )
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def get_user_ids_without_any_subscription(
    session: AsyncSession, *, user_id: int | None = None
) -> list[int]:
    """Return non-banned user IDs who never had any subscription or trial.

    These are users who registered but have no ``Subscription`` rows at all —
    no active, no expired and no trial history. In other words, accounts that
    signed up and never did anything.
    """
    any_sub = aliased(Subscription)

    stmt = (
        select(User.user_id)
        .outerjoin(any_sub, any_sub.user_id == User.user_id)
        .where(
            and_(
                User.is_banned == False,
                any_sub.user_id.is_(None),
            )
        )
    )
    if user_id is not None:
        stmt = stmt.where(User.user_id == user_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_users_without_any_subscription_for_broadcast(session: AsyncSession) -> int:
    """Count non-banned users who never had any subscription or trial."""
    any_sub = aliased(Subscription)

    stmt = (
        select(func.count(User.user_id))
        .outerjoin(any_sub, any_sub.user_id == User.user_id)
        .where(
            and_(
                User.is_banned == False,
                any_sub.user_id.is_(None),
            )
        )
    )
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def count_users_with_expired_subscription(
    session: AsyncSession, *, now: datetime | None = None
) -> int:
    """Count unblocked users with expired history and no currently active subscription."""
    now = now or datetime.now(UTC)
    stmt = select(func.count(User.user_id)).where(
        User.is_banned.is_not(True),
        expired_subscription_exists_for_user(now),
        ~active_subscription_exists_for_user(now),
    )
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def count_users_with_expired_subscription_for_broadcast(session: AsyncSession) -> int:
    """Count non-banned users with an expired subscription and no active one."""
    from datetime import datetime

    now = datetime.now(UTC)
    stmt = select(func.count(User.user_id)).where(
        User.is_banned == False,
        expired_subscription_exists_for_user(now),
        ~active_subscription_exists_for_user(now),
    )
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def get_user_ids_with_expired_subscription(
    session: AsyncSession, *, user_id: int | None = None
) -> list[int]:
    """Return non-banned user IDs with an expired subscription and no active one."""
    from datetime import datetime

    now = datetime.now(UTC)
    stmt = select(User.user_id).where(
        User.is_banned == False,
        expired_subscription_exists_for_user(now),
        ~active_subscription_exists_for_user(now),
    )
    if user_id is not None:
        stmt = stmt.where(User.user_id == user_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_top_users_by_traffic_used(
    session: AsyncSession,
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Return top users by total used traffic across all subscriptions."""
    safe_limit = max(1, limit)

    total_traffic_used = func.coalesce(func.sum(Subscription.traffic_used_bytes), 0)

    stmt = (
        select(
            User.user_id,
            User.username,
            User.first_name,
            total_traffic_used.label("traffic_used_bytes"),
        )
        .join(Subscription, Subscription.user_id == User.user_id, isouter=True)
        .group_by(User.user_id, User.username, User.first_name)
        .having(total_traffic_used > 0)
        .order_by(desc("traffic_used_bytes"), User.user_id.asc())
        .limit(safe_limit)
    )

    result = await session.execute(stmt)
    return [dict(row._mapping) for row in result]


async def get_top_users_by_lifetime_traffic_used(
    session: AsyncSession,
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Return top users by lifetime used traffic from panel data."""
    safe_limit = max(1, limit)
    lifetime_used = func.coalesce(User.lifetime_used_traffic_bytes, 0)

    stmt = (
        select(
            User.user_id,
            User.username,
            User.first_name,
            lifetime_used.label("lifetime_used_traffic_bytes"),
        )
        .where(lifetime_used > 0)
        .order_by(desc("lifetime_used_traffic_bytes"), User.user_id.asc())
        .limit(safe_limit)
    )

    result = await session.execute(stmt)
    return [dict(row._mapping) for row in result]


async def get_top_users_by_referrals_count(
    session: AsyncSession,
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Return top users by number of invited users."""
    safe_limit = max(1, limit)
    referred_user = aliased(User)

    invited_count = func.count(referred_user.user_id)

    stmt = (
        select(
            User.user_id,
            User.username,
            User.first_name,
            invited_count.label("invited_count"),
        )
        .join(referred_user, referred_user.referred_by_id == User.user_id, isouter=True)
        .group_by(User.user_id, User.username, User.first_name)
        .having(invited_count > 0)
        .order_by(desc("invited_count"), User.user_id.asc())
        .limit(safe_limit)
    )

    result = await session.execute(stmt)
    return [dict(row._mapping) for row in result]


async def get_top_users_by_referral_revenue(
    session: AsyncSession,
    *,
    limit: int = 10,
    currency: str = "RUB",
) -> list[dict[str, Any]]:
    """Return top users by total revenue brought by all invited users."""
    safe_limit = max(1, limit)
    referred_user = aliased(User)

    referral_revenue = func.coalesce(func.sum(Payment.amount), 0.0)

    stmt = (
        select(
            User.user_id,
            User.username,
            User.first_name,
            referral_revenue.label("referral_revenue"),
        )
        .join(referred_user, referred_user.referred_by_id == User.user_id, isouter=True)
        .join(
            Payment,
            and_(
                Payment.user_id == referred_user.user_id,
                func.upper(Payment.currency) == currency.upper(),
                Payment.status == "succeeded",
                Payment.funding_source == "external",
            ),
            isouter=True,
        )
        .group_by(User.user_id, User.username, User.first_name)
        .having(referral_revenue > 0)
        .order_by(desc("referral_revenue"), User.user_id.asc())
        .limit(safe_limit)
    )

    result = await session.execute(stmt)
    return [dict(row._mapping) for row in result]


async def get_user_ids_with_active_subscription_on_tariff(
    session: AsyncSession, tariff_key: str, *, user_id: int | None = None
) -> list[int]:
    """Return non-banned user IDs holding an active subscription on one tariff."""
    now = datetime.now(UTC)

    stmt = (
        select(func.distinct(Subscription.user_id))
        .join(User, Subscription.user_id == User.user_id)
        .where(
            and_(
                User.is_banned == False,
                Subscription.is_active == True,
                Subscription.end_date > now,
                Subscription.tariff_key == tariff_key,
            )
        )
    )
    if user_id is not None:
        stmt = stmt.where(User.user_id == user_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_active_subscriptions_per_tariff(session: AsyncSession) -> dict[str, int]:
    """Count broadcast-eligible users per tariff in one pass.

    One grouped query keeps the audience list cheap no matter how many tariffs
    are configured.
    """
    now = datetime.now(UTC)

    stmt = (
        select(
            Subscription.tariff_key,
            func.count(func.distinct(Subscription.user_id)),
        )
        .join(User, Subscription.user_id == User.user_id)
        .where(
            and_(
                User.is_banned == False,
                Subscription.is_active == True,
                Subscription.end_date > now,
                Subscription.tariff_key.is_not(None),
            )
        )
        .group_by(Subscription.tariff_key)
    )
    result = await session.execute(stmt)
    return {str(key): int(total) for key, total in result.all() if key}
