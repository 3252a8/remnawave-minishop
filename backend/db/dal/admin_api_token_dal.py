"""Persistence for administrator API tokens."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth_models import AdminApiToken
from ..models import User


async def create_token(
    session: AsyncSession,
    *,
    owner_user_id: int,
    name: str,
    token_hash: str,
    token_hint: str,
    scopes: Sequence[str],
    expires_at: datetime | None,
) -> AdminApiToken:
    token = AdminApiToken(
        owner_user_id=owner_user_id,
        name=name,
        token_hash=token_hash,
        token_hint=token_hint,
        scopes=list(scopes),
        expires_at=expires_at,
    )
    session.add(token)
    await session.flush()
    return token


async def get_token_by_hash(session: AsyncSession, token_hash: str) -> AdminApiToken | None:
    return await session.scalar(select(AdminApiToken).where(AdminApiToken.token_hash == token_hash))


async def get_token(session: AsyncSession, token_id: int) -> AdminApiToken | None:
    return await session.get(AdminApiToken, token_id)


async def list_tokens(
    session: AsyncSession,
    *,
    owner_user_id: int | None,
) -> list[tuple[AdminApiToken, User | None]]:
    """Return tokens newest first, with their owner; ``None`` lists every owner."""

    stmt = (
        select(AdminApiToken, User)
        .join(User, User.user_id == AdminApiToken.owner_user_id, isouter=True)
        .order_by(AdminApiToken.created_at.desc(), AdminApiToken.token_id.desc())
    )
    if owner_user_id is not None:
        stmt = stmt.where(AdminApiToken.owner_user_id == owner_user_id)
    rows = (await session.execute(stmt)).all()
    return [(token, owner) for token, owner in rows]


async def revoke_token(
    session: AsyncSession,
    token: AdminApiToken,
    *,
    actor_user_id: int,
    now: datetime,
) -> bool:
    """Revoke an active token; return ``False`` when it was already revoked."""

    if token.revoked_at is not None:
        return False
    token.revoked_at = now
    token.revoked_by = actor_user_id
    await session.flush()
    return True


async def touch_last_used(
    session: AsyncSession,
    token_id: int,
    *,
    now: datetime,
    stale_before: datetime,
    ip: str | None,
) -> None:
    """Record usage unless another request already did so after ``stale_before``."""

    await session.execute(
        update(AdminApiToken)
        .where(
            AdminApiToken.token_id == token_id,
            or_(
                AdminApiToken.last_used_at.is_(None),
                AdminApiToken.last_used_at <= stale_before,
            ),
        )
        .values(last_used_at=now, last_used_ip=(ip or None))
    )
