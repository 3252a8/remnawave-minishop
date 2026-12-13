"""Admin lists name people the way the users list does, never by a bare id."""

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace

from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl import advertising, promos
from db.base import Base
from db.models import User, UserTelegramAvatar
from db.partner_models import PartnerProfile


class AdminListPeopleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.sessions.begin() as session:
            session.add_all(
                [
                    User(user_id=1, panel_user_uuid="1", first_name="Ada", username="ada"),
                    User(user_id=-2, panel_user_uuid="2", email="bea@example.com"),
                    UserTelegramAvatar(
                        user_id=1,
                        image_bytes=b"jpeg",
                        size_bytes=4,
                        updated_at=datetime(2026, 5, 1, tzinfo=UTC),
                    ),
                    PartnerProfile(
                        partner_id=7,
                        user_id=1,
                        partner_code="ada",
                        display_label_snapshot="Ada · @ada",
                    ),
                ]
            )

    async def test_touches_carry_the_users_list_cell_fields(self):
        touches = [SimpleNamespace(user_id=1), SimpleNamespace(user_id=-2)]
        touches.append(SimpleNamespace(user_id=None))
        async with self.sessions() as session:
            people = await advertising.touch_users(session, touches)
        self.assertEqual(set(people), {1, -2})
        self.assertEqual((people[1].first_name, people[1].username), ("Ada", "ada"))
        self.assertTrue(str(people[1].avatar_url).startswith("/api/admin/users/1/avatar?v="))
        self.assertEqual((people[-2].email, people[-2].first_name), ("bea@example.com", None))

    def test_touch_order_follows_the_column_and_keeps_pages_stable(self):
        def sql(sort: str) -> str:
            clauses = advertising.touch_order(sort)
            return ", ".join(
                str(clause.compile(dialect=postgresql.dialect())) for clause in clauses
            )

        self.assertEqual(
            sql("date_desc"),
            "ad_touchpoints.occurred_at DESC NULLS LAST, ad_touchpoints.id DESC",
        )
        self.assertTrue(sql("channel_asc").startswith("ad_touchpoints.channel ASC NULLS LAST"))
        self.assertTrue(sql("account_desc").startswith("ad_touchpoints.is_new_user DESC"))
        self.assertTrue(sql("unknown_asc").endswith("ad_touchpoints.id ASC"))

    async def test_partner_codes_name_their_partner(self):
        codes = [SimpleNamespace(partner_id=7), SimpleNamespace(partner_id=None)]
        async with self.sessions() as session:
            labels = await promos._partner_labels(session, codes)
        self.assertEqual(set(labels), {7})
        label, person = labels[7]
        self.assertEqual(label, "Ada · @ada")
        self.assertIsNotNone(person)
        assert person is not None
        self.assertEqual((person.user_id, person.first_name, person.username), (1, "Ada", "ada"))
        self.assertTrue(str(person.avatar_url).startswith("/api/admin/users/1/avatar?v="))
