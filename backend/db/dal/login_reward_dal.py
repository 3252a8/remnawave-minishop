"""Durable login-family and credential eligibility after registration, unlink and merge."""

import hashlib

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.reward_models import LoginRewardMethod, LoginRewardSubject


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
