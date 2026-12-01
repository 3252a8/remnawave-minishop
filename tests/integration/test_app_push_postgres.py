"""PostgreSQL and Redis integration coverage for the built-in app_push plugin."""

from __future__ import annotations

import asyncio
import os
import unittest
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, patch

from redis.asyncio import Redis
from sqlalchemy import inspect, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.plugins.builtin.app_push import AppPushPlugin
from bot.plugins.builtin.app_push.provider import AppPushChannelProvider
from bot.plugins.builtin.app_push.sender_fcm import AppPushDeliveryStatus, AppPushSendResult
from bot.plugins.builtin.app_push.store import (
    DELIVERY_SENT,
    DELIVERY_SKIPPED,
    AppPushStore,
)
from bot.plugins.builtin.app_push.worker import AppPushDeliveryWorker
from bot.plugins.builtin.web_push.provider import WebPushChannelProvider
from bot.plugins.builtin.web_push.store import WebPushStore
from bot.services import broadcast_channels
from bot.services import notification_channels as channels
from bot.services.notification_channels import (
    ChannelOutcomeStatus,
    NotificationOccurrence,
    fanout_push_occurrence,
)
from bot.services.user_notification_policy import UserNotificationCategory
from db.app_push_models import AppPushDelivery, AppPushDevice
from db.base import Base
from db.broadcast_models import AdminBroadcast, AdminBroadcastDelivery
from db.message_image_models import MessageImage
from db.migrator.chain_0117_split_push_notification_preferences import (
    CHAIN_0117_SPLIT_PUSH_NOTIFICATION_PREFERENCES,
)
from db.migrator.chain_0118_broadcast_mobile_push_platform import (
    CHAIN_0118_BROADCAST_MOBILE_PUSH_PLATFORM,
)
from db.models import User
from db.web_push_models import WebPushDelivery, WebPushSubscription
from tests.unit import test_app_push_plugin as app_push_tests
from tests.unit.test_app_push_plugin import (
    FCM_TOKEN_1,
    FCM_TOKEN_2,
    WEB_ENDPOINT,
    WEB_KEYS,
    _FakeFcmSender,
    _make_settings,
)

DATABASE_URL = os.environ.get("CORE_PERFORMANCE_TEST_DATABASE_URL", "")
REDIS_URL = os.environ.get("CORE_PERFORMANCE_TEST_REDIS_URL", "")
_TEST_TABLES = [
    User.__table__,
    MessageImage.__table__,
    AdminBroadcast.__table__,
    AdminBroadcastDelivery.__table__,
    WebPushSubscription.__table__,
    WebPushDelivery.__table__,
    AppPushDevice.__table__,
    AppPushDelivery.__table__,
]


@unittest.skipUnless(DATABASE_URL, "Disposable PostgreSQL URL is required")
class AppPushPostgresTests(app_push_tests.AppPushPluginTests):
    """Run the full App Push suite plus concurrency/migration tests on PostgreSQL."""

    async def asyncSetUp(self) -> None:
        self.schema = "app_push_test_" + uuid.uuid4().hex
        self.admin_engine = create_async_engine(DATABASE_URL)
        self.addAsyncCleanup(self._cleanup_schema)
        async with self.admin_engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{self.schema}"'))
        self.engine = create_async_engine(
            DATABASE_URL,
            connect_args={"server_settings": {"search_path": self.schema}},
        )
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all, tables=_TEST_TABLES)
        self.factory = async_sessionmaker(self.engine, expire_on_commit=False)
        self.settings = _make_settings()
        self.store = AppPushStore(self.settings, self.factory)
        self.web_store = WebPushStore(self.settings, self.factory)
        async with self.factory() as session:
            session.add_all(
                [
                    User(user_id=1, language_code="en"),
                    User(user_id=2, language_code="ru"),
                    User(user_id=3, language_code="en", is_banned=True),
                    User(
                        user_id=4,
                        language_code="en",
                        push_notifications_enabled=True,
                        system_notifications_push_enabled=True,
                        marketing_notifications_push_enabled=False,
                    ),
                    User(
                        user_id=5,
                        language_code="en",
                        push_notifications_enabled=True,
                        system_notifications_push_enabled=False,
                        marketing_notifications_push_enabled=False,
                    ),
                ]
            )
            await session.commit()

        self._saved_notification_providers = dict(channels._CHANNEL_PROVIDERS)
        channels._CHANNEL_PROVIDERS.clear()
        channels._notification_delivery_cache.clear()
        broadcast_channels.registered_broadcast_channel_names()
        self._saved_broadcast_providers = dict(broadcast_channels._CHANNEL_PROVIDERS)

    async def _cleanup_schema(self) -> None:
        try:
            async with self.admin_engine.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA IF EXISTS "{self.schema}" CASCADE'))
        finally:
            await self.admin_engine.dispose()

    async def asyncTearDown(self) -> None:
        channels._CHANNEL_PROVIDERS.clear()
        channels._CHANNEL_PROVIDERS.update(self._saved_notification_providers)
        channels._notification_delivery_cache.clear()
        broadcast_channels._CHANNEL_PROVIDERS.clear()
        broadcast_channels._CHANNEL_PROVIDERS.update(self._saved_broadcast_providers)

    async def test_postgres_migrations_0117_0118_and_app_push_initial(self) -> None:
        mig_schema = "app_push_mig_" + uuid.uuid4().hex
        async with self.admin_engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{mig_schema}"'))
        mig_engine = create_async_engine(
            DATABASE_URL,
            connect_args={"server_settings": {"search_path": mig_schema}},
        )
        try:
            async with mig_engine.begin() as connection:
                await connection.execute(
                    text(
                        "CREATE TABLE users ("
                        "user_id BIGINT PRIMARY KEY, "
                        "push_notifications_enabled BOOLEAN NOT NULL DEFAULT TRUE)"
                    )
                )
                await connection.execute(
                    text(
                        "INSERT INTO users (user_id, push_notifications_enabled) "
                        "VALUES (10, TRUE), (20, FALSE)"
                    )
                )
                await connection.execute(
                    text("CREATE TABLE admin_broadcasts (broadcast_id BIGINT PRIMARY KEY)")
                )

                def _run_migrations(sync_conn: Any) -> tuple[set[str], set[str], list[Any]]:
                    for migration in (
                        *CHAIN_0117_SPLIT_PUSH_NOTIFICATION_PREFERENCES,
                        *CHAIN_0118_BROADCAST_MOBILE_PUSH_PLATFORM,
                        *AppPushPlugin().migrations(),
                    ):
                        migration.upgrade(sync_conn)
                        migration.upgrade(sync_conn)
                    insp = inspect(sync_conn)
                    tables = set(insp.get_table_names())
                    broadcast_cols = {
                        column["name"] for column in insp.get_columns("admin_broadcasts")
                    }
                    rows = sync_conn.execute(
                        text(
                            "SELECT user_id, system_notifications_push_enabled, "
                            "marketing_notifications_push_enabled FROM users ORDER BY user_id"
                        )
                    ).all()
                    return tables, broadcast_cols, list(rows)

                tables, broadcast_cols, rows = await connection.run_sync(_run_migrations)
            assert "ext_app_push_devices" in tables
            assert "ext_app_push_deliveries" in tables
            assert "mobile_push_platform" in broadcast_cols
            assert [(int(r[0]), bool(r[1]), bool(r[2])) for r in rows] == [
                (10, True, True),
                (20, False, False),
            ]
        finally:
            await mig_engine.dispose()
            async with self.admin_engine.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA "{mig_schema}" CASCADE'))

    async def test_postgres_concurrent_claim_due_deliveries_skip_locked(self) -> None:
        dev1, _, _ = await self.store.upsert_device(user_id=1, token=FCM_TOKEN_1)
        dev2, _, _ = await self.store.upsert_device(user_id=2, token=FCM_TOKEN_2)
        now = datetime.now(UTC)
        await self.store.enqueue_notification(
            user_id=1,
            device_id=dev1.id,
            occurrence_id="pg-claim-1",
            category="payments",
            event_type="payment_succeeded",
            title="Paid 1",
            body="Done 1",
            route="/payments",
            tag=None,
            now=now,
        )
        await self.store.enqueue_notification(
            user_id=2,
            device_id=dev2.id,
            occurrence_id="pg-claim-2",
            category="payments",
            event_type="payment_succeeded",
            title="Paid 2",
            body="Done 2",
            route="/payments",
            tag=None,
            now=now,
        )

        # Two independent stores claiming concurrently must never claim the same row.
        store_a = AppPushStore(self.settings, self.factory)
        store_b = AppPushStore(self.settings, self.factory)
        claimed_a, claimed_b = await asyncio.gather(
            store_a.claim_due_deliveries(now=now, batch_size=1),
            store_b.claim_due_deliveries(now=now, batch_size=1),
        )
        ids_a = {item.id for item in claimed_a}
        ids_b = {item.id for item in claimed_b}
        assert len(ids_a) == 1
        assert len(ids_b) == 1
        assert ids_a.isdisjoint(ids_b)

    async def test_postgres_reassign_during_worker_discovery_prevents_cross_account_send(
        self,
    ) -> None:
        dev, _, _ = await self.store.upsert_device(user_id=1, token=FCM_TOKEN_1)
        await self.store.enqueue_notification(
            user_id=1,
            device_id=dev.id,
            occurrence_id="pg-race-reassign",
            category="payments",
            event_type="payment_succeeded",
            title="User 1 Private",
            body="Secret notice for user 1",
            route="/payments",
            tag=None,
        )
        sender = _FakeFcmSender(AppPushSendResult(AppPushDeliveryStatus.SENT))
        worker = AppPushDeliveryWorker(self.settings, self.factory, fcm_sender=sender)
        original_load = worker._load_context

        async def load_then_reassign(delivery: Any) -> Any:
            result = await original_load(delivery)
            await self.store.upsert_device(user_id=2, token=FCM_TOKEN_1, device_label="User 2")
            return result

        with patch.object(worker, "_load_context", load_then_reassign):
            await worker._tick()

        assert sender.calls == []
        async with self.factory() as session:
            row = (
                await session.execute(
                    select(AppPushDelivery).where(
                        AppPushDelivery.occurrence_id == "pg-race-reassign"
                    )
                )
            ).scalar_one()
        assert row.state == DELIVERY_SKIPPED
        assert row.error_code == "account_reassigned"

    async def test_postgres_unregister_serializes_with_inflight_send(self) -> None:
        dev, _, _ = await self.store.upsert_device(user_id=1, token=FCM_TOKEN_1)
        await self.store.enqueue_notification(
            user_id=1,
            device_id=dev.id,
            occurrence_id="pg-race-unregister",
            category="payments",
            event_type="payment_succeeded",
            title="User 1 Notice",
            body="Payment received",
            route="/payments",
            tag=None,
        )

        entered_send = asyncio.Event()
        release_send = asyncio.Event()
        events: list[str] = []

        class _BlockingSender:
            async def send(self, **kwargs: Any) -> AppPushSendResult:
                del kwargs
                events.append("send_start")
                entered_send.set()
                await release_send.wait()
                events.append("send_end")
                return AppPushSendResult(AppPushDeliveryStatus.SENT)

            async def close(self) -> None:
                return None

        worker = AppPushDeliveryWorker(self.settings, self.factory, fcm_sender=_BlockingSender())
        tick_task = asyncio.create_task(worker._tick())
        await entered_send.wait()

        async def _do_revoke() -> Any:
            result = await self.store.revoke_device(user_id=1, device_id=dev.id)
            events.append("revoked")
            return result

        revoke_task = asyncio.create_task(_do_revoke())
        await asyncio.sleep(0.05)
        # Advisory transaction lock keeps revocation blocked until send transaction commits.
        assert not revoke_task.done()
        release_send.set()
        await tick_task
        revoked = await revoke_task
        assert revoked.found is True
        assert events == ["send_start", "send_end", "revoked"]

        async with self.factory() as session:
            row = (
                await session.execute(
                    select(AppPushDelivery).where(
                        AppPushDelivery.occurrence_id == "pg-race-unregister"
                    )
                )
            ).scalar_one()
        assert row.state == DELIVERY_SENT


@unittest.skipUnless(
    bool(DATABASE_URL and REDIS_URL),
    "Disposable PostgreSQL and Redis URLs are required",
)
class AppPushPostgresRedisFanoutTests(unittest.IsolatedAsyncioTestCase):
    """Verify mixed Web Push + App Push fan-out and Redis dedupe across providers."""

    async def asyncSetUp(self) -> None:
        self.schema = "app_push_redis_" + uuid.uuid4().hex
        self.admin_engine = create_async_engine(DATABASE_URL)
        self.addAsyncCleanup(self._cleanup_schema)
        async with self.admin_engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{self.schema}"'))
        self.engine = create_async_engine(
            DATABASE_URL,
            connect_args={"server_settings": {"search_path": self.schema}},
        )
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all, tables=_TEST_TABLES)
        self.factory = async_sessionmaker(self.engine, expire_on_commit=False)
        self.redis_prefix = "app-push-redis-" + uuid.uuid4().hex
        self.settings = _make_settings(
            REDIS_URL=REDIS_URL,
            REDIS_KEY_PREFIX=self.redis_prefix,
        )
        self.redis = Redis.from_url(REDIS_URL, decode_responses=True)
        self.addAsyncCleanup(self._cleanup_redis)
        async with self.factory() as session:
            session.add(User(user_id=1, language_code="en"))
            await session.commit()
        self._saved_providers = dict(channels._CHANNEL_PROVIDERS)
        channels._CHANNEL_PROVIDERS.clear()
        channels._notification_delivery_cache.clear()

    async def _cleanup_schema(self) -> None:
        try:
            async with self.admin_engine.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA IF EXISTS "{self.schema}" CASCADE'))
        finally:
            await self.admin_engine.dispose()

    async def _cleanup_redis(self) -> None:
        try:
            keys = [key async for key in self.redis.scan_iter(f"{self.redis_prefix}:*")]
            if keys:
                await self.redis.delete(*keys)
        finally:
            await self.redis.aclose()

    async def asyncTearDown(self) -> None:
        channels._CHANNEL_PROVIDERS.clear()
        channels._CHANNEL_PROVIDERS.update(self._saved_providers)
        channels._notification_delivery_cache.clear()

    async def test_redis_dedupe_keeps_web_and_app_push_independent_across_processes(self) -> None:
        web_store = WebPushStore(self.settings, self.factory)
        app_store = AppPushStore(self.settings, self.factory)
        web_sub, _, _ = await web_store.upsert_subscription(
            user_id=1, endpoint=WEB_ENDPOINT, subscription_keys=WEB_KEYS, label="Browser"
        )
        app_dev, _, _ = await app_store.upsert_device(
            user_id=1, token=FCM_TOKEN_1, platform="android", transport="fcm"
        )

        channels.register_notification_channel_provider(
            WebPushChannelProvider(self.settings, self.factory)
        )
        channels.register_notification_channel_provider(
            AppPushChannelProvider(self.settings, self.factory)
        )

        async with self.factory() as session:
            user = await session.get(User, 1)
        assert user is not None

        occurrence = NotificationOccurrence(
            occurrence_id="redis-mixed-fanout:101",
            category=UserNotificationCategory.PAYMENTS,
            user_id=1,
            push_title="Payment received",
            push_body="Subscription extended.",
            push_url="/payments",
        )

        with patch.object(channels, "get_redis", AsyncMock(return_value=self.redis)):
            first_outcomes = await fanout_push_occurrence(
                settings=self.settings,
                user=user,
                occurrence=occurrence,
            )
            assert {(o.destination, o.status) for o in first_outcomes} == {
                (f"web:{web_sub.id}", ChannelOutcomeStatus.SENT),
                (f"app:{app_dev.id}", ChannelOutcomeStatus.SENT),
            }

            # Simulate a second process (empty local cache) replaying the same occurrence:
            # Redis done markers must suppress both independently.
            channels._notification_delivery_cache.clear()
            replay_outcomes = await fanout_push_occurrence(
                settings=self.settings,
                user=user,
                occurrence=occurrence,
            )
            assert {(o.destination, o.status, o.reason) for o in replay_outcomes} == {
                (f"web:{web_sub.id}", ChannelOutcomeStatus.SKIPPED, "duplicate"),
                (f"app:{app_dev.id}", ChannelOutcomeStatus.SKIPPED, "duplicate"),
            }
