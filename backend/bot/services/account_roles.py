"""Account-owned authorization, independent of the login transport."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from db.auth_models import AccountRole, AccountRoleEvent, UserEmailAddress
from db.models import User

ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ADMIN_ROLES = (ROLE_OWNER, ROLE_ADMIN)
_ROLE_LOCK_ID = 68533712981372
_VIA_API_TOKEN: ContextVar[bool] = ContextVar("_account_roles_via_api_token", default=False)


@contextmanager
def api_token_actor_scope() -> Iterator[None]:
    """Mark the current async task as acting through an admin API token."""
    token = _VIA_API_TOKEN.set(True)
    try:
        yield
    finally:
        _VIA_API_TOKEN.reset(token)


async def has_role(session: AsyncSession, user_id: int, role: str) -> bool:
    result = await session.execute(
        select(AccountRole.user_id).where(
            AccountRole.user_id == user_id,
            AccountRole.role == role,
            AccountRole.revoked_at.is_(None),
        )
    )
    return result.scalar_one_or_none() is not None


async def is_admin(session: AsyncSession, user_id: int) -> bool:
    result = await session.execute(
        select(AccountRole.user_id)
        .where(
            AccountRole.user_id == user_id,
            AccountRole.role.in_(ADMIN_ROLES),
            AccountRole.revoked_at.is_(None),
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def active_admin_user_ids(session: AsyncSession) -> list[int]:
    result = await session.execute(
        select(AccountRole.user_id)
        .where(AccountRole.role.in_(ADMIN_ROLES), AccountRole.revoked_at.is_(None))
        .distinct()
    )
    return list(result.scalars().all())


async def can_moderate_account(
    session: AsyncSession,
    actor_id: int | None,
    target_id: int,
    *,
    via_api_token: bool = False,
) -> bool:
    """Serialize moderation of privileged accounts with role changes until commit."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": _ROLE_LOCK_ID})
    if actor_id == target_id:
        return False
    target_is_owner = await has_role(session, target_id, ROLE_OWNER)
    target_is_admin = target_is_owner or await has_role(session, target_id, ROLE_ADMIN)
    if not target_is_admin:
        return True
    if via_api_token or _VIA_API_TOKEN.get():
        return False
    if actor_id is None or not await has_role(session, actor_id, ROLE_OWNER):
        return False
    if not target_is_owner:
        return True
    accessible_owners = await session.scalar(
        select(func.count())
        .select_from(AccountRole)
        .join(User, User.user_id == AccountRole.user_id)
        .where(
            AccountRole.role == ROLE_OWNER,
            AccountRole.revoked_at.is_(None),
            User.is_banned.is_(False),
            User.user_id != target_id,
        )
    )
    return bool(accessible_owners)


async def can_ban_account(session: AsyncSession, actor_id: int | None, target_id: int) -> bool:
    """Serialize owner/admin protection with role changes until the caller commits."""
    return await can_moderate_account(session, actor_id, target_id)


def _verified_email_matches(email: str) -> ColumnElement[bool]:
    return or_(
        and_(func.lower(User.email) == email, User.email_verified_at.is_not(None)),
        select(UserEmailAddress.user_id)
        .where(
            UserEmailAddress.user_id == User.user_id,
            func.lower(UserEmailAddress.email) == email,
            UserEmailAddress.verified_at.is_not(None),
        )
        .exists(),
    )


async def bootstrap_configured_owner(
    session: AsyncSession,
    user_id: int,
    *,
    telegram_id: int | None = None,
    email: str | None = None,
) -> bool:
    """Consume the optional first-owner configuration for an authenticated account.

    Persisted, verified identities are authoritative, never request payloads or
    numeric account keys. Retained owner assignments (including revoked ones)
    prevent a stale environment from elevating another account later.
    The caller commits the role and audit event in the same transaction.
    """
    if telegram_id is None and not email:
        return False
    owner_query = select(AccountRole.user_id).where(AccountRole.role == ROLE_OWNER).limit(1)
    if await session.scalar(owner_query) is not None:
        return False
    identities: list[ColumnElement[bool]] = []
    if telegram_id is not None:
        identities.append(User.telegram_id == telegram_id)
    if email:
        identities.append(_verified_email_matches(email.strip().lower()))
    candidate_query = select(User.user_id).where(
        User.user_id == user_id, User.is_banned.is_(False), or_(*identities)
    )
    if await session.scalar(candidate_query) is None:
        return False
    await session.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": _ROLE_LOCK_ID})
    if await session.scalar(owner_query) is not None:
        return False
    if await session.scalar(candidate_query.with_for_update()) is None:
        return False
    await grant_role(session, user_id, ROLE_OWNER, source="configured_bootstrap")
    return True


async def bootstrap_owner(
    session: AsyncSession,
    email: str | None = None,
    minishop_id: str | None = None,
    telegram_id: int | None = None,
) -> int:
    """Grant the first owner to an existing account from a trusted shell.

    Email accounts require verification. A Minishop ID identifies an existing
    account through the trusted shell, including Telegram-only installations.
    Registration alone never grants the role.
    """
    await session.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": _ROLE_LOCK_ID})
    owner_count = await session.scalar(
        select(func.count())
        .select_from(AccountRole)
        .where(AccountRole.role == ROLE_OWNER, AccountRole.revoked_at.is_(None))
    )
    if owner_count:
        raise ValueError("Owner already exists")
    if sum((bool(email), bool(minishop_id), telegram_id is not None)) != 1:
        raise ValueError("Provide exactly one account identifier")
    if minishop_id:
        user = await session.scalar(
            select(User).where(User.minishop_id == minishop_id.strip().lower())
        )
    elif telegram_id is not None:
        user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    else:
        normalized = (email or "").strip().lower()
        user = await session.scalar(select(User).where(_verified_email_matches(normalized)))
    if user is None:
        raise ValueError("An existing account with the supplied identifier is required")
    if user.is_banned:
        raise ValueError("A banned account cannot become the owner")
    await grant_role(session, int(user.user_id), ROLE_OWNER, source="bootstrap")
    return int(user.user_id)


async def migrate_legacy_admin_ids(session: AsyncSession, admin_ids: list[int]) -> tuple[int, int]:
    """Import explicit Telegram identities once, never by matching numeric PKs."""
    if not admin_ids:
        return (0, 0)
    await session.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": _ROLE_LOCK_ID})
    done = await session.scalar(
        text("SELECT 1 FROM account_role_legacy_migrations WHERE source = 'admin_ids'")
    )
    if done:
        return (0, 0)
    linked = (
        (await session.execute(select(User).where(User.telegram_id.in_(admin_ids)))).scalars().all()
    )
    for user in linked:
        await grant_role(session, int(user.user_id), ROLE_ADMIN, source="legacy_admin_ids")
    unresolved = len(set(admin_ids)) - len(linked)
    await session.execute(
        text("""
            INSERT INTO account_role_legacy_migrations (source, unresolved_count)
            VALUES ('admin_ids', :unresolved)
        """),
        {"unresolved": unresolved},
    )
    return (len(linked), unresolved)


async def grant_role(
    session: AsyncSession,
    user_id: int,
    role: str,
    *,
    actor_user_id: int | None = None,
    source: str = "admin_api",
) -> None:
    if role not in ADMIN_ROLES:
        raise ValueError("Unsupported role")
    await session.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": _ROLE_LOCK_ID})
    user = await session.get(User, user_id)
    if user is None:
        raise ValueError("Account does not exist")
    assignment = await session.get(AccountRole, (user_id, role), with_for_update=True)
    if assignment is not None and assignment.revoked_at is None:
        return
    now = datetime.now(UTC)
    if assignment is None:
        session.add(
            AccountRole(user_id=user_id, role=role, granted_by=actor_user_id, granted_at=now)
        )
    else:
        assignment.granted_at = now
        assignment.granted_by = actor_user_id
        assignment.revoked_at = None
        assignment.revoked_by = None
    session.add(
        AccountRoleEvent(
            user_id=user_id, role=role, action="grant", actor_user_id=actor_user_id, source=source
        )
    )
    await session.flush()


async def revoke_role(
    session: AsyncSession,
    user_id: int,
    role: str,
    *,
    actor_user_id: int,
) -> None:
    if role not in ADMIN_ROLES:
        raise ValueError("Unsupported role")
    await session.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": _ROLE_LOCK_ID})
    assignment = await session.get(AccountRole, (user_id, role), with_for_update=True)
    if assignment is None or assignment.revoked_at is not None:
        return
    if role == ROLE_OWNER:
        owner_count = await session.scalar(
            select(func.count())
            .select_from(AccountRole)
            .join(User, User.user_id == AccountRole.user_id)
            .where(
                AccountRole.role == ROLE_OWNER,
                AccountRole.revoked_at.is_(None),
                User.is_banned.is_(False),
                User.user_id != user_id,
            )
        )
        if not owner_count:
            raise ValueError("Cannot revoke the last owner")
    assignment.revoked_at = datetime.now(UTC)
    assignment.revoked_by = actor_user_id
    session.add(
        AccountRoleEvent(
            user_id=user_id,
            role=role,
            action="revoke",
            actor_user_id=actor_user_id,
            source="admin_api",
        )
    )
    await session.flush()
