import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch

from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.infra import events
from bot.plugins import PluginContext, subscriptions
from bot.plugins.capabilities import CORE_PLUGIN_CAPABILITIES
from bot.plugins.subscriptions import SubscriptionOperationError
from bot.services import subscription_suspension as transitions
from bot.services.subscription_service_impl.core import SubscriptionService
from db.base import Base
from db.models import Subscription, User
from tests.contracts.test_plugin_contract import make_settings


class PluginSubscriptions(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        self.addAsyncCleanup(engine.dispose)

        @event.listens_for(engine.sync_engine, "connect")
        def install_lock(connection, _record):
            connection.create_function("pg_advisory_xact_lock", 1, lambda _key: 1)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.factory = async_sessionmaker(engine, expire_on_commit=False)
        self.expiry = datetime.now(UTC) + timedelta(days=4)
        async with self.factory() as session:
            session.add(User(user_id=-7, panel_user_uuid="p"))
            for key in (1, 2):
                session.add(
                    Subscription(
                        subscription_id=key,
                        user_id=-7,
                        panel_user_uuid="p",
                        end_date=self.expiry,
                        is_active=key == 2,
                    )
                )
            await session.commit()
        self.remote = {"status": "ACTIVE", "expireAt": self.expiry.isoformat()}
        self.panel = AsyncMock()
        self.panel.get_user_by_uuid.side_effect = lambda *a, **k: dict(self.remote)

        async def change_status(_ref, enabled):
            self.remote["status"] = "ACTIVE" if enabled else "DISABLED"
            return False  # Lost response after the panel applied the change.

        async def change_expiry(_ref, values):
            self.remote.update(values)
            return dict(self.remote)

        self.panel.update_user_status_on_panel.side_effect = change_status
        self.panel.update_user_details_on_panel.side_effect = change_expiry
        self.service = SubscriptionService(make_settings(), self.panel)
        ctx = PluginContext(
            settings=self.service.settings,
            session_factory=Mock(side_effect=self.factory),
            services={"subscription_service": self.service},
        )
        self.api = ctx.require_subscription_management()
        self.emitted = self.enterContext(patch.object(events, "emit_model", AsyncMock()))
        self.enterContext(patch.object(transitions, "invalidate_subscription_views", AsyncMock()))
        # Device limits and link reissues use the binding imported by the plugin.
        self.invalidate = self.enterContext(
            patch.object(subscriptions, "invalidate_subscription_views", AsyncMock())
        )

    async def test_history_and_transitions(self):
        assert CORE_PLUGIN_CAPABILITIES["subscription_management"] == 1
        first = (await self.api.history(-7, limit=1))[0]
        assert first.subscription_id == 2 and first.is_active
        assert (await self.api.history(-7, before_id=2))[0].subscription_id == 1
        assert await self.api.get(7, 2) is None
        with self.assertRaisesRegex(SubscriptionOperationError, "not_found"):
            await self.api.suspend(7, 2)
        with self.assertRaisesRegex(SubscriptionOperationError, "subscription_not_current"):
            await self.api.suspend(-7, 1)
        self.panel.update_user_status_on_panel.assert_not_called()
        paused = await self.api.suspend(-7, 2)
        assert not paused.is_active and paused.suspended_at and not paused.suspension_pending
        assert await self.api.suspend(-7, 2) == paused
        async with self.factory() as session:
            assert not (await session.get(User, -7)).is_banned
            sub = await session.get(Subscription, 2)
            sub.suspended_at -= timedelta(days=2)
            await session.commit()
        restored = await self.api.resume(-7, 2)
        assert restored.end_date >= self.expiry + timedelta(days=2)
        assert restored.is_active and not restored.suspended_at
        assert await self.api.resume(-7, 2) == restored
        assert self.panel.update_user_status_on_panel.await_count == 2
        self.panel.update_user_details_on_panel.assert_awaited_once()
        assert [c.args[0].EVENT_NAME for c in self.emitted.await_args_list] == [
            "subscription.suspended",
            "subscription.resumed",
        ]

    async def test_uncertain_pause_and_partial_resume(self):
        self.panel.get_user_by_uuid.side_effect = [dict(self.remote), None]
        with self.assertRaisesRegex(SubscriptionOperationError, "panel_status_update_failed"):
            await self.api.suspend(-7, 2)
        assert (await self.api.get(-7, 2)).suspension_pending
        self.emitted.assert_not_called()
        self.remote["status"] = "DISABLED"
        self.panel.get_user_by_uuid.side_effect = lambda *a, **k: dict(self.remote)
        assert not (await self.api.suspend(-7, 2)).suspension_pending
        self.panel.update_user_status_on_panel.assert_not_called()
        self.panel.update_user_status_on_panel.side_effect = None
        self.panel.update_user_status_on_panel.return_value = False
        with self.assertRaisesRegex(SubscriptionOperationError, "panel_status_update_failed"):
            await self.api.resume(-7, 2)
        assert (await self.api.get(-7, 2)).suspended_at
        self.remote["status"] = "ACTIVE"
        restored = await self.api.resume(-7, 2)
        assert restored.end_date.isoformat() == self.remote["expireAt"]
        self.panel.update_user_details_on_panel.assert_awaited_once()

    async def test_known_failure_and_device_limit_rollback(self):
        self.panel.update_user_status_on_panel.side_effect = None
        self.panel.update_user_status_on_panel.return_value = False
        with self.assertRaisesRegex(SubscriptionOperationError, "panel_status_update_failed"):
            await self.api.suspend(-7, 2)
        assert (await self.api.get(-7, 2)).is_active
        self.emitted.assert_not_called()
        with patch.object(
            self.service, "sync_hwid_device_limit_to_panel", AsyncMock(side_effect=[None, 6])
        ):
            with self.assertRaisesRegex(SubscriptionOperationError, "panel_update_failed"):
                await self.api.set_device_limit(-7, 2, 4)
            assert (await self.api.get(-7, 2)).hwid_device_limit is None
            self.invalidate.assert_not_awaited()
            assert await self.api.set_device_limit(-7, 2, 4) == 6
            self.invalidate.assert_awaited_once_with(self.service.settings, -7)
            assert (await self.api.get(-7, 2)).hwid_device_limit == 4
        with self.assertRaisesRegex(SubscriptionOperationError, "subscription_not_current"):
            await self.api.reissue_link(-7, 1)
