"""Read-only user queries.

Split out of ``user_dal`` (which re-exports everything here for
compatibility); keep this module free of mutations.
"""

from datetime import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import func, literal, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import InstrumentedAttribute, load_only, undefer
from sqlalchemy.sql.elements import ColumnElement

from ..models import (
    LegacyReferralCode,
    Subscription,
    User,
    UserTelegramAvatar,
)


async def get_user_by_id(
    session: AsyncSession, user_id: int, *, with_suspension: bool = False
) -> User | None:
    stmt = select(User).where(User.user_id == user_id)
    if with_suspension:
        stmt = stmt.options(undefer(User.suspended_subscription_id))
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_user_labels(
    session: AsyncSession, user_ids: list[int]
) -> dict[int, tuple[str | None, str | None]]:
    """Batch ``user_id -> (username, display name)`` for admin listings.

    Returns scalars only, so a caller can serialize them after the session is
    closed without triggering a lazy load.
    """

    unique = {int(value) for value in user_ids}
    if not unique:
        return {}
    stmt = select(User.user_id, User.username, User.first_name, User.last_name).where(
        User.user_id.in_(unique)
    )
    rows = await session.execute(stmt)
    labels: dict[int, tuple[str | None, str | None]] = {}
    for user_id, username, first_name, last_name in rows.all():
        parts = [str(part).strip() for part in (first_name, last_name) if str(part or "").strip()]
        labels[int(user_id)] = (
            str(username).strip() or None if username else None,
            " ".join(parts) or None,
        )
    return labels


async def get_referrer_for_user(session: AsyncSession, user: User) -> User | None:
    referred_by_id = getattr(user, "referred_by_id", None)
    if referred_by_id is None:
        return None
    return await get_user_by_id(session, int(referred_by_id))


async def get_users_referred_by(
    session: AsyncSession,
    user_id: int,
    *,
    limit: int = 50,
    offset: int = 0,
    sort: str = "registration_desc",
) -> list[User]:
    safe_limit = max(1, min(500, int(limit or 50)))
    safe_offset = max(0, int(offset or 0))
    sort_columns: dict[str, ColumnElement[Any]] = {
        "user": func.coalesce(User.first_name, User.username, User.email),
        "id": User.user_id,
        "registration": User.registration_date,
    }
    sort_key, _, direction = (sort or "registration_desc").lower().rpartition("_")
    column = sort_columns.get(sort_key, User.registration_date)
    descending = direction != "asc"
    order = column.desc().nullslast() if descending else column.asc().nullslast()
    tie_breaker = User.user_id.desc() if descending else User.user_id.asc()
    stmt = (
        select(User)
        .where(User.referred_by_id == user_id)
        .order_by(order, tie_breaker)
        .offset(safe_offset)
        .limit(safe_limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_users_referred_by(session: AsyncSession, user_id: int) -> int:
    stmt = select(func.count(User.user_id)).where(User.referred_by_id == user_id)
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def get_user_by_username(session: AsyncSession, username: str) -> User | None:
    clean_username = username.lstrip("@").lower()
    stmt = select(User).where(func.lower(User.username) == clean_username)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    clean_email = (email or "").strip().lower()
    if not clean_email:
        return None
    stmt = select(User).where(func.lower(User.email) == clean_email)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_user_by_telegram_id(
    session: AsyncSession, telegram_id: int, *, with_suspension: bool = False
) -> User | None:
    stmt = select(User).where(User.telegram_id == telegram_id)
    if with_suspension:
        stmt = stmt.options(undefer(User.suspended_subscription_id))
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_user_telegram_avatar(
    session: AsyncSession,
    user_id: int,
    *,
    metadata_only: bool = False,
) -> UserTelegramAvatar | None:
    stmt = select(UserTelegramAvatar).where(UserTelegramAvatar.user_id == user_id)
    if metadata_only:
        updated_at = cast(InstrumentedAttribute[datetime], UserTelegramAvatar.updated_at)
        stmt = stmt.options(load_only(updated_at, raiseload=True))
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_user_by_panel_uuid(
    session: AsyncSession, panel_uuid: str, *, with_suspension: bool = False
) -> User | None:
    stmt = select(User).where(User.panel_user_uuid == panel_uuid)
    if with_suspension:
        stmt = stmt.options(undefer(User.suspended_subscription_id))
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_user_by_referral_code(
    session: AsyncSession,
    referral_code: str,
    *,
    include_legacy: bool = False,
) -> User | None:
    normalized = referral_code.strip()
    if not normalized:
        return None

    stmt = select(User).where(User.referral_code == normalized)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    if user:
        return user

    upper_normalized = normalized.upper()
    if upper_normalized != normalized:
        stmt = select(User).where(User.referral_code == upper_normalized)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        if user:
            return user

    stmt = (
        select(User)
        .join(LegacyReferralCode, LegacyReferralCode.user_id == User.user_id)
        .where(
            LegacyReferralCode.code == normalized,
            LegacyReferralCode.is_active == True,
            or_(LegacyReferralCode.source == "core-account-merge", literal(include_legacy)),
        )
        .limit(1)
    )
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    if user:
        return user

    if upper_normalized != normalized:
        stmt = (
            select(User)
            .join(LegacyReferralCode, LegacyReferralCode.user_id == User.user_id)
            .where(
                LegacyReferralCode.code == upper_normalized,
                LegacyReferralCode.is_active == True,
                or_(LegacyReferralCode.source == "core-account-merge", literal(include_legacy)),
            )
            .limit(1)
        )
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        if user:
            return user

    return None


async def get_banned_users(session: AsyncSession) -> list[User]:
    """Get all banned users"""
    stmt = select(User).where(User.is_banned == True).order_by(User.registration_date.desc())
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_all_users_paginated(
    session: AsyncSession, *, page: int = 0, page_size: int = 15
) -> list[User]:
    """Return a slice of users ordered by newest registration first."""
    safe_page = max(page, 0)
    safe_page_size = max(page_size, 1)

    stmt = (
        select(User)
        .order_by(User.registration_date.desc())
        .offset(safe_page * safe_page_size)
        .limit(safe_page_size)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_all_users(session: AsyncSession) -> int:
    """Count total number of users."""
    result = await session.execute(select(func.count(User.user_id)))
    return result.scalar_one()


def panel_user_reference(value: Any) -> str:
    raw = str(value or "").strip()
    if raw.isdecimal():
        return str(int(raw)) if int(raw) > 0 else ""
    try:
        return str(UUID(raw))
    except ValueError:
        return ""


async def get_panel_user_uuids_for_user(
    session: AsyncSession,
    user_id: int,
    *,
    user: User | None = None,
) -> list[str]:
    """Return every valid Remnawave user reference linked to a bot user.

    Remnawave 2.x uses UUIDs while 3.x uses positive numeric ids. The canonical
    reference normally lives on ``users.panel_user_uuid``, but older or
    partially-synced records can still have references only on subscription rows.
    Import-only synthetic markers are deliberately excluded because they are
    local history keys, not valid Remnawave user references.
    """

    if user is None:
        user = await get_user_by_id(session, user_id)

    panel_uuids: list[str] = []
    seen: set[str] = set()

    def add_uuid(value: Any) -> None:
        panel_uuid = panel_user_reference(value)
        if panel_uuid and panel_uuid not in seen:
            seen.add(panel_uuid)
            panel_uuids.append(panel_uuid)

    add_uuid(getattr(user, "panel_user_uuid", None))

    stmt = select(Subscription.panel_user_uuid).where(Subscription.user_id == user_id)
    result = await session.execute(stmt)
    for panel_uuid in result.scalars().all():
        add_uuid(panel_uuid)

    return panel_uuids
