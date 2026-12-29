"""Profile previews must reuse local reads without changing charge-time calculations."""

import tempfile
from datetime import UTC, datetime, timedelta
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from sqlalchemy import event, inspect, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web.webapp.common import _ensure_cached_telegram_avatar, _telegram_avatar_url
from bot.app.web.webapp.serializers_checkout import (
    _attach_hwid_renewal_quotes_to_plans,
    attach_checkout_pricing_context_to_plans,
)
from bot.services.subscription_service_impl.profile import ProfileSubscription
from db.dal import user_dal
from db.models import (
    FlexibleTrafficLimit,
    HwidDevicePurchase,
    Subscription,
    User,
    UserTelegramAvatar,
)
from tests.unit.test_hwid_device_topup import _make_service, _make_settings, _tariffs_config_payload


class WebAppProfileReadTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as conn:
            await conn.run_sync(
                User.metadata.create_all,
                tables=[
                    User.__table__,
                    Subscription.__table__,
                    HwidDevicePurchase.__table__,
                    FlexibleTrafficLimit.__table__,
                    UserTelegramAvatar.__table__,
                ],
            )
        self.factory = async_sessionmaker(engine, expire_on_commit=False)
        self.now = datetime.now(UTC)
        async with self.factory.begin() as session:
            session.add_all(
                [
                    User(user_id=42, panel_user_uuid="panel", telegram_id=123),
                    UserTelegramAvatar(
                        user_id=42, image_bytes=b"avatar", size_bytes=6, updated_at=self.now
                    ),
                    Subscription(
                        user_id=42,
                        panel_user_uuid="panel",
                        subscription_id=7,
                        tariff_key="standard",
                        provider="yookassa",
                        end_date=self.now + timedelta(days=30),
                    ),
                    HwidDevicePurchase(subscription_id=7, purchased_devices=1),
                    HwidDevicePurchase(
                        subscription_id=7,
                        purchased_devices=3,
                        valid_from=self.now + timedelta(days=2),
                    ),
                ]
            )
        self.queries = []
        event.listen(
            engine.sync_engine,
            "before_cursor_execute",
            lambda _conn, _cursor, sql, *_: self.queries.append(sql),
        )

    async def test_pricing_reads_do_not_scale_with_periods_or_currencies(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = _make_settings(
                tmpdir,
                _tariffs_config_payload(
                    enabled_periods=[1, 3, 6, 12],
                    prices_rub={"1": 100, "3": 300, "6": 600, "12": 1200},
                    hwid_device_packages={
                        "rub": [{"count": 1, "price": 50}],
                        "stars": [{"count": 1, "price": 20}],
                    },
                ),
            )
            service = _make_service(settings)
            service.panel_service.get_user_by_uuid.return_value = None
            async with self.factory() as session:
                user = await user_dal.get_user_by_id(session, 42, with_suspension=True)
                profile = await ProfileSubscription.load(session, user)
                details = await service.get_active_subscription_details(
                    session, 42, prefer_local=True, profile=profile
                )
                self.assertEqual(details["extra_hwid_devices"], 1)
                self.assertEqual(len(self.queries), 4)
                plans = [
                    {
                        "tariff_key": "standard",
                        "months": months,
                        "checkout_addons": {"devices": {"enabled": True}},
                    }
                    for months in (1, 3, 6, 12)
                ]
                await _attach_hwid_renewal_quotes_to_plans(
                    session,
                    service,
                    user_id=42,
                    settings=settings,
                    active=details,
                    profile=profile,
                    plans=plans,
                )
                self.assertEqual(len(self.queries), 4)
                await attach_checkout_pricing_context_to_plans(
                    session, settings, local_sub=profile.active, profile=profile, plans=plans
                )
                self.assertEqual(len(self.queries), 6)
                for plan in plans:
                    self.assertEqual(plan["checkout_addons"], {})
                    for currency, key in (("rub", "price"), ("stars", "stars_price")):
                        charge = await service.quote_hwid_device_renewal_for_subscription(
                            session,
                            user_id=42,
                            target_tariff_key="standard",
                            months=plan["months"],
                            currency=currency,
                            now=profile.at,
                        )
                        self.assertEqual(plan["hwid_renewal"][key], charge["price"])
                        self.assertEqual(plan["hwid_renewal"]["device_count"], 1)
                # The actual payment path must still re-read the current entitlements.
                await session.execute(
                    update(HwidDevicePurchase)
                    .where(HwidDevicePurchase.valid_from.is_(None))
                    .values(purchased_devices=2)
                )
                latest = await service.quote_hwid_device_renewal_for_subscription(
                    session, user_id=42, target_tariff_key="standard", months=1
                )
                self.assertEqual(latest["device_count"], 2)

    async def test_suspension_and_account_boundaries_apply_to_the_snapshot(self):
        async with self.factory.begin() as session:
            await session.execute(update(Subscription).values(suspended_at=self.now))
        with tempfile.TemporaryDirectory() as tmpdir:
            service = _make_service(_make_settings(tmpdir, _tariffs_config_payload()))
            async with self.factory() as session:
                user = await user_dal.get_user_by_id(session, 42, with_suspension=True)
                profile = await ProfileSubscription.load(session, user)
                self.assertIsNone(profile.active)
                self.assertEqual(profile.last.subscription_id, 7)
                self.assertIsNone(
                    await service.get_active_subscription_details(
                        session, 42, prefer_local=True, profile=profile
                    )
                )
                with self.assertRaises(ValueError):
                    await service.get_active_subscription_details(
                        session, 43, prefer_local=True, profile=profile
                    )
                with self.assertRaises(ValueError):
                    await service.quote_hwid_device_renewal_for_subscription(
                        session, user_id=43, target_tariff_key="standard", months=1, profile=profile
                    )
                service.panel_service.get_user_by_uuid.assert_not_awaited()

    async def test_avatar_version_does_not_read_the_image(self):
        async with self.factory() as session:
            user = await user_dal.get_user_by_id(session, 42)
            avatar = await _ensure_cached_telegram_avatar(
                AsyncMock(), session, user, allow_fetch=False, metadata_only=True
            )
            self.assertIn("image_bytes", inspect(avatar).unloaded)
            self.assertEqual(
                _telegram_avatar_url(avatar), f"/api/account/avatar?v={int(self.now.timestamp())}"
            )
            self.assertNotIn("image_bytes", self.queries[-1])
            self.assertEqual(
                (await user_dal.get_user_telegram_avatar(session, 42)).image_bytes, b"avatar"
            )
