import unittest
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from db.base import Base
from db.dal.user_email_dal import (
    get_user_by_verified_email_address,
    list_user_email_addresses,
    upsert_user_email_address,
)
from db.models import User, UserEmailAddress, UserExternalIdentity

NOW = datetime(2026, 10, 7, 12, 0, tzinfo=UTC)


class UserEmailDalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.factory() as session:
            session.add_all([User(user_id=42), User(user_id=43)])
            await session.commit()

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def _upsert(
        self, s: AsyncSession, uid: int, email: str, source: str = "email", primary: bool = False
    ) -> UserEmailAddress:
        return await upsert_user_email_address(
            s,
            user_id=uid,
            email=email,
            source=source,
            verified_at=NOW,
            is_primary=primary,
            is_notification=primary,
        )

    async def test_primary_email_change_revokes_previous_primary_address(self) -> None:
        async with self.factory() as s:
            await self._upsert(s, 42, "old@example.com", primary=True)
            await self._upsert(s, 42, "linked@gmail.com", source="google")
            await self._upsert(s, 42, "new@example.com", primary=True)
            await s.commit()

            self.assertIsNone(await get_user_by_verified_email_address(s, "old@example.com"))
            new_owner = await get_user_by_verified_email_address(s, "new@example.com")
            self.assertIsNotNone(new_owner)
            assert new_owner is not None
            self.assertEqual(new_owner.user_id, 42)
            addrs = await list_user_email_addresses(s, 42)
            self.assertEqual([a.email for a in addrs], ["new@example.com", "linked@gmail.com"])
            await self._upsert(s, 43, "old@example.com", primary=True)

    async def test_primary_change_demotes_provider_backed_address_without_deleting(self) -> None:
        async with self.factory() as s:
            s.add(
                UserExternalIdentity(
                    user_id=42,
                    provider="google",
                    subject="sub-42",
                    email="oauth@gmail.com",
                    email_verified=True,
                )
            )
            addr = await self._upsert(s, 42, "oauth@gmail.com", source="google", primary=True)
            await self._upsert(s, 42, "new@example.com", primary=True)
            await s.delete(addr)
            await s.commit()
            remaining = await list_user_email_addresses(s, 42)

        self.assertEqual([a.email for a in remaining], ["new@example.com"])
