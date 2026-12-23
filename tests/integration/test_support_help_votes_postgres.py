"""The help migration and the votes on PostgreSQL, an older release included."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from db.activity_models import SupportHelpVote
from db.dal import support_help_dal
from db.dal.support_help_dal import HelpArticleCounts
from db.dal.user_merge_dal import merge_users
from db.migrator.chain_0163_support_help import CHAIN_0163_SUPPORT_HELP
from db.models import Base, SupportTicket, User

DATABASE_URL = os.environ.get("CORE_PERFORMANCE_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="Disposable PostgreSQL URL is required")


def run_after_the_migration(scenario: Callable[[Any], Awaitable[None]]) -> None:
    """A shop of the release before: its tables, then the migration, twice."""

    async def run() -> None:
        schema = "support_help_test_" + uuid.uuid4().hex
        admin = create_async_engine(DATABASE_URL)
        async with admin.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine: AsyncEngine = create_async_engine(
            DATABASE_URL, connect_args={"server_settings": {"search_path": schema}}
        )
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
                await connection.execute(text("DROP TABLE support_help_votes"))
                await connection.execute(text("ALTER TABLE support_tickets DROP help_article"))
                for _ in range(2):
                    await connection.run_sync(CHAIN_0163_SUPPORT_HELP[0].upgrade)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add_all(User(user_id=item, language_code="en") for item in (1, 2, 3))
                await session.commit()
            await scenario(factory)
        finally:
            await engine.dispose()
            async with admin.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await admin.dispose()

    asyncio.run(run())


def test_votes_are_counted_renamed_merged_and_deleted_with_the_customer() -> None:
    async def scenario(factory: Any) -> None:
        async def press(slug: str, user_id: int) -> None:
            async with factory() as session:
                await support_help_dal.mark_article_helped(session, slug, user_id)
                await session.commit()

        # Pressed twice, also at the same time from two devices.
        await asyncio.gather(*(press("install", 1) for _ in range(4)))
        for slug, user_id in (("install", 2), ("setup", 2), ("speed", 1), ("speed", 3)):
            await press(slug, user_id)

        async with factory() as session:
            for user_id in (1, 2):
                session.add(SupportTicket(user_id=user_id, subject="Help", help_article="speed"))
            await support_help_dal.rename_help_article(session, "install", "setup")
            await session.commit()
            assert await support_help_dal.help_article_counts(session) == {
                "setup": HelpArticleCounts(helped=2),
                "speed": HelpArticleCounts(helped=2, wrote=2),
            }

            await merge_users(session, source_user_id=1, target_user_id=2, reason="email_link")
            await session.commit()
            assert await support_help_dal.help_article_counts(session) == {
                "setup": HelpArticleCounts(helped=1),
                "speed": HelpArticleCounts(helped=2, wrote=1),
            }

            # How a release without this table deletes an account.
            await session.execute(text("DELETE FROM users WHERE user_id = 3"))
            await session.commit()
            rows = await session.execute(select(SupportHelpVote.slug, SupportHelpVote.user_id))
            assert set(rows.all()) == {("setup", 2), ("speed", 2)}

    run_after_the_migration(scenario)
