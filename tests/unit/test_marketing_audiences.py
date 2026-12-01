import json
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl import marketing_audiences as api
from bot.services.audience_segmentation import AudienceNotFoundError, AudienceSegmentationService
from bot.services.marketing_audiences import AudienceFilters
from db.base import Base
from db.client_audience import SavedAudience
from db.models import Subscription, User, UserTelegramAvatar


class NamedAudienceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        target = "saved:" + "a" * 32
        self.target = target
        async with self.sessions.begin() as session:
            session.add_all(
                [User(user_id=uid, panel_user_uuid=str(uid), first_name="Ada") for uid in (1, 2, 3)]
            )
            session.add(
                SavedAudience(
                    target=target,
                    name="Android Happ",
                    filters={"app": "happ", "version": "2.10", "platform": "android", "q": "Ada"},
                )
            )
        panel = SimpleNamespace(get_user_devices=AsyncMock(side_effect=self.devices))
        self.segments = AudienceSegmentationService(self.sessions, panel_service=panel)

    async def test_members_explain_saved_and_automatic_matches_without_exposing_other_devices(self):
        now = datetime.now(UTC)
        async with self.sessions.begin() as session:
            session.add(
                Subscription(
                    user_id=1,
                    panel_user_uuid="1",
                    start_date=now,
                    end_date=now + timedelta(days=6),
                    is_active=True,
                    provider="paid",
                    tariff_key="family",
                )
            )
        for target, expected in [
            (self.target.upper(), [(1, ["Happ/2.9.0", "Happ/2.8"])]),
            ("CLIENT:HAPP:LT:2.10:OS:ANDROID", [(1, ["Happ/2.9.0"])]),
            ("platform:android", [(1, ["Happ/2.9.0"]), (2, ["Happ/2.11"]), (3, ["Happ/unknown"])]),
        ]:
            with (
                self.subTest(target=target),
                patch.object(api, "_require_admin_user_id"),
                patch.object(api, "_resolve_audience_service", return_value=self.segments),
                patch.object(api, "get_session_factory", return_value=self.sessions),
                patch.object(
                    api,
                    "parse_body_or_400",
                    new=AsyncMock(return_value=api.AudienceMembersBody(target=target)),
                ),
            ):
                response = await api.admin_audience_members_route(None)
                self.assertEqual(response.status, 200)
                page = api.AudienceMembers.model_validate(
                    {k: v for k, v in json.loads(response.text).items() if k != "ok"}
                )
                self.assertEqual(
                    [(u.user_id, [d.client for d in u.devices]) for u in page.users], expected
                )
                for u in page.users:
                    self.assertEqual(u.status, "active" if u.user_id == 1 else "bot_only")
                    if u.user_id == 1:
                        self.assertEqual(u.tariff_key, "family")
                        self.assertIsNotNone(u.expires_at)
                    self.assertIsNotNone(u.registered_at)
                    self.assertEqual(u.payments_count, 0)
                    if not target.lower().startswith("saved:"):
                        self.assertTrue(all(d.platform == "Android" for d in u.devices))

    async def test_members_carry_the_avatar_sources_of_the_users_list(self):
        cached_at = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
        async with self.sessions.begin() as session:
            first = await session.get(User, 1)
            first.telegram_photo_url = "https://t.me/i/userpic/320/ada.jpg"
            (await session.get(User, 2)).email = "ada@example.com"
            session.add(
                UserTelegramAvatar(
                    user_id=1, image_bytes=b"jpeg", size_bytes=4, updated_at=cached_at
                )
            )
        with (
            patch.object(api, "_require_admin_user_id"),
            patch.object(api, "_resolve_audience_service", return_value=self.segments),
            patch.object(api, "get_session_factory", return_value=self.sessions),
            patch.object(
                api,
                "parse_body_or_400",
                new=AsyncMock(return_value=api.AudienceMembersBody(target="platform:android")),
            ),
        ):
            response = await api.admin_audience_members_route(None)
        self.assertEqual(response.status, 200)
        page = api.AudienceMembers.model_validate(
            {k: v for k, v in json.loads(response.text).items() if k != "ok"}
        )
        avatars = {u.user_id: (u.avatar_url, u.telegram_photo_url, u.email) for u in page.users}
        self.assertEqual(
            avatars[1],
            (
                f"/api/admin/users/1/avatar?v={cached_at.replace(tzinfo=None).isoformat()}",
                "https://t.me/i/userpic/320/ada.jpg",
                None,
            ),
        )
        self.assertEqual(avatars[2], (None, None, "ada@example.com"))
        self.assertEqual(avatars[3], (None, None, None))

    async def members_page(self, **body):
        with (
            patch.object(api, "_require_admin_user_id"),
            patch.object(api, "_resolve_audience_service", return_value=self.segments),
            patch.object(api, "get_session_factory", return_value=self.sessions),
            patch.object(
                api,
                "parse_body_or_400",
                new=AsyncMock(return_value=api.AudienceMembersBody(**body)),
            ),
        ):
            response = await api.admin_audience_members_route(None)
        self.assertEqual(response.status, 200)
        return api.AudienceMembers.model_validate(
            {k: v for k, v in json.loads(response.text).items() if k != "ok"}
        )

    async def test_members_sort_the_whole_audience_and_name_email_only_users(self):
        now = datetime.now(UTC)
        async with self.sessions.begin() as session:
            first = await session.get(User, 1)
            first.first_name, first.username = None, "zed"
            first.registration_date = now - timedelta(days=3)
            second = await session.get(User, 2)
            second.first_name, second.email = None, "bea@example.com"
            second.registration_date = now - timedelta(days=1)
            third = await session.get(User, 3)
            third.last_name = "Lovelace"
            third.registration_date = now - timedelta(days=2)
            for uid, days, active in ((2, 9, True), (3, -4, False)):
                session.add(
                    Subscription(
                        user_id=uid,
                        panel_user_uuid=str(uid),
                        start_date=now - timedelta(days=30),
                        end_date=now + timedelta(days=days),
                        is_active=active,
                        provider="paid",
                    )
                )
        target = "platform:android"
        page = await self.members_page(target=target)
        self.assertEqual([u.user_id for u in page.users], [1, 2, 3])
        named = {u.user_id: (u.name, u.first_name, u.last_name, u.email) for u in page.users}
        self.assertEqual(named[2], ("bea@example.com", None, None, "bea@example.com"))
        self.assertEqual(named[3], ("Ada Lovelace", "Ada", "Lovelace", None))
        for sort, expected in [
            ("user_asc", [3, 2, 1]),
            ("user_desc", [1, 2, 3]),
            ("registered_desc", [2, 3, 1]),
            ("status_asc", [2, 3, 1]),
            ("expires_asc", [3, 2, 1]),
            ("expires_desc", [2, 3, 1]),
            ("payments_desc", [1, 2, 3]),
        ]:
            with self.subTest(sort=sort):
                page = await self.members_page(target=target, sort=sort)
                self.assertEqual([u.user_id for u in page.users], expected)
        page = await self.members_page(target=target, sort="user_asc", page=1, page_size=2)
        self.assertEqual(([u.user_id for u in page.users], page.total), ([1], 3))

    async def devices(self, ref, **kwargs):
        return {
            "1": [
                {"hwid": "one", "platform": "Android", "userAgent": "Happ/2.9.0"},
                {"hwid": "tv", "platform": "Android TV", "userAgent": "Happ/2.8"},
            ],
            "2": [
                {"hwid": "two", "platform": "Android", "userAgent": "Happ/2.11"},
                {"hwid": "other", "platform": "iOS", "userAgent": "Happ/2.9"},
            ],
            "3": [{"hwid": "three", "platform": "Android", "userAgent": "Happ/unknown"}],
        }[ref]

    async def test_membership_matches_same_device_and_updates(self):
        self.assertEqual(await self.segments.resolve_targets([self.target]), [1])
        async with self.sessions.begin() as session:
            stored = await session.get(SavedAudience, self.target)
            stored.filters = {
                "app": "happ",
                "version": "2.10",
                "comparison": "gte",
                "platform": "android",
            }
        self.assertEqual(await self.segments.resolve_targets([self.target]), [2])
        async with self.sessions.begin() as session:
            await session.delete(await session.get(SavedAudience, self.target))
        with self.assertRaises(AudienceNotFoundError):
            await self.segments.resolve_targets([self.target])

    def test_incomplete_and_unknown_criteria_do_not_broaden_audience(self):
        for criteria in (
            {"version": "2.0"},
            {"app": "happ", "version": "beta"},
            {"unexpected": 1},
            {"expires_from": "2026-03-01", "expires_to": "2026-01-01"},
        ):
            with self.subTest(criteria=criteria), self.assertRaises(ValidationError):
                AudienceFilters.model_validate(criteria)
