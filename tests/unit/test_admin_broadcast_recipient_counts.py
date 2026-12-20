"""Planned broadcast totals persist before the worker prepares any deliveries."""

import json
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch

from aiogram import Dispatcher
from aiohttp.test_utils import make_mocked_request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

from bot.app.web.admin_api_impl import broadcast as broadcast_routes
from bot.app.web.admin_api_impl import user_broadcast_audiences as user_audience_routes
from bot.app.web.webapp.application import create_subscription_webapp_application
from bot.plugins import PluginContext
from bot.plugins.extensions import (
    BroadcastChannel,
    BroadcastRejected,
    ExtensionContributions,
    ExtensionError,
)
from bot.plugins.extensions.broadcasts import list_deliveries
from bot.plugins.extensions.registry import ExtensionRegistry, get_registry, set_registry
from bot.services.admin_broadcast_delivery import AdminBroadcastDeliveryService
from bot.services.audience_segmentation import (
    AUDIENCE_WITHOUT_REQUIRED_CHANNEL,
    AudienceSegmentationService,
    AudienceUnavailableError,
)
from db.base import Base
from db.broadcast_models import AdminBroadcast, AdminBroadcastDelivery, BroadcastAudienceExclusion
from db.dal import broadcast_dal, telegram_state_dal, user_dal
from db.models import AccountRole, Subscription, User
from tests.support.settings_stub import settings_stub


class BroadcastRecipientCountTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        from db.client_audience import ClientAudience, SavedAudience

        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:
            await connection.run_sync(
                Base.metadata.create_all,
                tables=[
                    User.__table__,
                    Subscription.__table__,
                    AccountRole.__table__,
                    AdminBroadcast.__table__,
                    AdminBroadcastDelivery.__table__,
                    BroadcastAudienceExclusion.__table__,
                    ClientAudience.__table__,
                    SavedAudience.__table__,
                ],
            )
        self.factory = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.factory() as session:
            session.add_all(
                [
                    User(user_id=1, telegram_id=101, email="one@example.test"),
                    User(user_id=2, telegram_id=202),
                    User(user_id=3, notification_email="three@example.test"),
                    User(
                        user_id=4,
                        telegram_id=404,
                        telegram_notifications_status="blocked",
                        email="four@example.test",
                    ),
                    User(user_id=5, telegram_id=505, email="five@example.test", is_banned=True),
                    User(
                        user_id=6,
                        telegram_id=606,
                        email="six@example.test",
                        marketing_notifications_telegram_enabled=False,
                        marketing_notifications_email_enabled=False,
                    ),
                    User(user_id=7),
                ]
            )
            await session.commit()

    async def test_base_audience_counts_match_individual_recipient_rules(self) -> None:
        now = datetime.now(UTC)
        async with self.factory.begin() as session:
            for uid, active, days, status in (
                (1, True, 2, "ACTIVE"),
                (1, False, -1, "EXPIRED"),
                (2, False, 2, None),
                (3, False, 2, "DISABLED"),
                (4, True, -2, "ACTIVE"),
                (5, True, 1, None),
                (6, False, 1, "eXpIrEd"),
            ):
                session.add(
                    Subscription(
                        user_id=uid,
                        panel_user_uuid=str(uid),
                        is_active=active,
                        end_date=now + timedelta(days=days),
                        status_from_panel=status,
                    )
                )
            await session.flush()
            observed = await user_dal.count_base_broadcast_audiences(session)
            legacy = {
                "all": await user_dal.count_all_active_users_for_broadcast(session),
                "active": await user_dal.count_users_with_active_subscription_for_broadcast(
                    session
                ),
                "inactive": await user_dal.count_users_without_active_subscription_for_broadcast(
                    session
                ),
                "expired": await user_dal.count_users_with_expired_subscription_for_broadcast(
                    session
                ),
                "never": await user_dal.count_users_without_any_subscription_for_broadcast(session),
            }
            self.assertEqual(observed, legacy)
            self.assertEqual(
                observed, {"all": 6, "active": 1, "inactive": 5, "expired": 3, "never": 1}
            )

    async def test_client_version_and_platform_must_match_the_same_registered_device(self) -> None:
        from bot.services.client_version_audiences import device_client, version_key
        from db.client_audience import ClientAudience

        target = "client:happ:lt:2.10:os:android"
        self.assertLess(version_key("v2.10-beta"), version_key("2.10.0"))
        self.assertEqual(version_key("2.10.0"), version_key("2.10"))
        self.assertEqual(device_client("RabbitHole/185")[1], version_key("185"))
        panel = SimpleNamespace(get_user_devices=AsyncMock())
        panel.get_user_devices.side_effect = lambda ref, **_: {
            "11": [
                {"hwid": "one", "platform": "Android", "userAgent": "Happ/2.9"},
                {"hwid": "two", "platform": "Android", "userAgent": "Happ/3"},
            ],
            "22": [
                {"hwid": "one", "platform": "iOS", "userAgent": "Happ/2.9"},
                {"hwid": "two", "platform": "Android", "userAgent": "Happ/2.10"},
                {"hwid": "three", "platform": "Android", "userAgent": "Happ"},
            ],
        }[ref]
        async with self.factory.begin() as session:
            for uid in (1, 2):
                user = await session.get(User, uid)
                assert user
                user.panel_user_uuid = str(uid * 11)
            session.add(ClientAudience(target=target))
        service = AudienceSegmentationService(cast(Any, self.factory), panel_service=panel)
        self.assertEqual(await service.resolve_targets([target]), [1])
        self.assertEqual((await service.platform_groups())[target].user_ids, {1})
        self.assertEqual(panel.get_user_devices.await_count, 2)

    async def test_registered_platforms_count_and_send_unique_eligible_users(self) -> None:
        panel = SimpleNamespace(get_user_devices=AsyncMock(), get_user_by_uuid_lookup=AsyncMock())
        panel.get_user_devices.side_effect = lambda ref, **_: {
            "11": [{"hwid": "phone", "platform": "iOS"}, {"hwid": "tablet", "platform": " IOS "}],
            "22": [{"hwid": "phone", "platform": "Android"}, {"hwid": "tablet", "platform": "ios"}],
            "33": [{"hwid": "desktop", "platform": None}],
        }[ref]
        async with self.factory.begin() as session:
            for uid in (1, 2, 3, 5):
                user = await session.get(User, uid)
                assert user
                user.panel_user_uuid = str(uid * 11)
            session.add(BroadcastAudienceExclusion(user_id=2, target="platform:ios"))
        service = AudienceSegmentationService(cast(Any, self.factory), panel_service=panel)
        groups = await service.platform_groups()
        self.assertEqual({group.label for group in groups.values()}, {"iOS", "Android"})
        self.assertEqual((await service.counts(groups))["platform:ios"], 1)
        self.assertEqual(await service.resolve_user_ids("platform:ios"), [1])
        self.assertEqual(
            await service.resolve_targets(["platform:ios", "platform:android"]), [1, 2]
        )
        self.assertEqual(await service.platform_groups(user_id=5), {})
        panel.get_user_devices.side_effect = None
        panel.get_user_devices.return_value = None
        panel.get_user_by_uuid_lookup.return_value = {"not_found": False}
        with self.assertRaises(AudienceUnavailableError):
            await service.resolve_targets(["all", "platform:ios"])

    async def test_inventory_after_panel_upgrade_uses_only_confirmed_references(self) -> None:
        from bot.services.device_platform_audiences import (
            DeviceInventoryUnavailable,
            visit_device_inventory,
        )

        owners = {f"former-{i}": {i} for i in range(32)}
        legacy = "2b9fb219-f647-40f2-9cf1-0eb2e61305f0"
        owners.update({"3": {910000002}, legacy: {90}})
        panel = SimpleNamespace(
            get_all_panel_users=AsyncMock(return_value=[{"id": 3}, {"uuid": legacy}]),
            get_user_devices=AsyncMock(side_effect=lambda ref, **_: [{"hwid": "device-" + ref}]),
            get_user_by_uuid_lookup=AsyncMock(),
        )
        devices = []
        await visit_device_inventory(
            panel, owners, lambda device, ids: devices.append((device["hwid"], ids))
        )
        self.assertEqual(devices, [("device-3", {910000002}), ("device-" + legacy, {90})])
        panel.get_all_panel_users.assert_awaited_once_with(use_cache=False)
        panel.get_user_by_uuid_lookup.assert_not_awaited()
        panel.get_all_panel_users.return_value = None
        with self.assertRaises(DeviceInventoryUnavailable):
            await visit_device_inventory(panel, owners, lambda *_: None)

        panel.get_user_devices.side_effect = None
        panel.get_user_devices.return_value = None
        panel.get_user_by_uuid_lookup.return_value = {"reference_incompatible": True}
        await visit_device_inventory(panel, {"former": {42}}, lambda *_: self.fail())
        panel.get_user_by_uuid_lookup.return_value = {"not_found": False}
        with self.assertRaises(DeviceInventoryUnavailable):
            await visit_device_inventory(panel, {"current": {90}}, lambda *_: None)

    async def test_platform_inventory_pages_collect_only_local_owners(self) -> None:
        async with self.factory.begin() as session:
            session.add_all(User(user_id=i, panel_user_uuid=str(i)) for i in range(50, 82))
        panel = AsyncMock()
        panel.get_hwid_devices_page.side_effect = [
            (3, [{"userId": 65, "platform": "iOS", "hwid": "one"}]),
            (
                3,
                [
                    {"userId": 99, "platform": "iOS", "hwid": "external"},
                    {"userId": 61, "platform": "Android", "hwid": "two"},
                ],
            ),
        ]
        service = AudienceSegmentationService(cast(Any, self.factory), panel_service=panel)
        self.assertEqual(
            await service.resolve_targets(["platform:ios", "platform:android"]), [65, 61]
        )
        panel.get_hwid_devices_page.assert_awaited_with(start=1, size=500)
        panel.get_user_devices.assert_not_awaited()

    async def test_webapp_discovery_returns_platforms_and_distinguishes_unavailable(self) -> None:
        panel = SimpleNamespace(
            get_user_devices=AsyncMock(),
            get_user_by_uuid_lookup=AsyncMock(return_value={"not_found": False}),
        )
        async with self.factory.begin() as session:
            user = await session.get(User, 1)
            assert user
            user.panel_user_uuid = "11"
        settings = settings_stub()
        factory = cast(sessionmaker, self.factory)
        service = AudienceSegmentationService(factory, panel_service=panel, settings=settings)
        app = create_subscription_webapp_application(
            Dispatcher(audience_segmentation_service=service), None, settings, factory
        )
        request = make_mocked_request("GET", "/api/admin/broadcast/audience-counts", app=app)
        with patch.object(broadcast_routes, "_require_admin_user_id", return_value=99):
            local = make_mocked_request(
                "GET", "/api/admin/broadcast/audience-counts?scope=local", app=app
            )
            local_response = await broadcast_routes.admin_broadcast_audience_counts_route(local)
            data = json.loads(local_response.text or "")
            self.assertEqual(data["counts"]["all"], 6)
            self.assertFalse(
                any("device-platforms-" in item["target"] for item in data["audiences"])
            )
            panel.get_user_devices.assert_not_awaited()
            for devices, target, available, count in (
                ([{"hwid": "phone", "platform": "iOS"}], "platform:ios", True, 1),
                ([{"hwid": "phone", "platform": None}], "device-platforms-empty", False, None),
                (None, "device-platforms-unavailable", False, None),
            ):
                with self.subTest(target=target):
                    panel.get_user_devices.return_value = devices
                    response = await broadcast_routes.admin_broadcast_audience_counts_route(request)
                    data = json.loads(response.text or "")
                    options = [
                        item
                        for item in data["audiences"]
                        if item["group_label_key"] == "broadcast_audience_group_platforms"
                    ]
                    self.assertEqual(
                        [(item["target"], item["available"]) for item in options],
                        [(target, available)],
                    )
                    self.assertEqual(data["counts"].get(target), count)

    async def test_required_channel_audience_and_user_settings(self) -> None:
        channel_id = -1001234567890
        settings = settings_stub(REQUIRED_CHANNEL_ID=channel_id)
        service = AudienceSegmentationService(cast(Any, self.factory), settings=settings)
        target = AUDIENCE_WITHOUT_REQUIRED_CHANNEL
        request = cast(
            Any,
            SimpleNamespace(
                app={
                    "async_session_factory": self.factory,
                    "audience_segmentation_service": service,
                },
                match_info={"user_id": "1"},
            ),
        )
        now = datetime.now(UTC)
        async with self.factory.begin() as session:
            for user_id, telegram_id, channel, member in (
                (1, 101, channel_id, False),
                (2, 202, channel_id - 1, False),
                (4, 404, channel_id, True),
                (5, 505, channel_id, False),
            ):
                await telegram_state_dal.record_channel_membership(
                    session, user_id, telegram_id, channel, member, now
                )
        self.assertEqual(await service.resolve_user_ids(target), [1])
        self.assertEqual((await service.counts())[target], 1)
        with patch.object(user_audience_routes, "_require_admin_user_id", return_value=99):
            response = await user_audience_routes.admin_user_broadcast_audiences_get_route(request)
            self.assertIn(target, json.loads(response.text)["targets"])
            for action in ("exclude", "exclude_all", "reset"):
                body = user_audience_routes.UserBroadcastExclusionsBody(
                    action=action, target=target if action == "exclude" else None
                )
                with patch.object(
                    user_audience_routes, "parse_body_or_400", AsyncMock(return_value=body)
                ):
                    response = (
                        await user_audience_routes.admin_user_broadcast_audiences_patch_route(
                            request
                        )
                    )
                self.assertEqual(response.status, 200)
                excluded = json.loads(response.text)["excluded"]
                self.assertEqual(target in excluded, action != "reset")
                self.assertEqual("all" in excluded, action == "exclude_all")
                self.assertEqual(
                    await service.resolve_user_ids(target), [1] if action == "reset" else []
                )
                self.assertEqual((await service.counts())[target], int(action == "reset"))
        settings.REQUIRED_CHANNEL_ID = None
        self.assertNotIn(target, {audience.target for audience in service.audiences()})
        with self.assertRaises(AudienceUnavailableError):
            await service.resolve_user_ids(target)

    async def _create(
        self,
        *,
        scheduled: bool = True,
        channels: list[str] | None = None,
        exclude_blocked: bool = True,
        user_ids: list[int] | None = None,
    ) -> AdminBroadcast:
        async with self.factory() as session:
            return await broadcast_dal.create_broadcast(
                session,
                actor_id=99,
                target="all",
                user_ids=user_ids if user_ids is not None else [1, 2, 3, 4, 5, 6, 7, 1, 3, 999],
                channels=channels if channels is not None else ["telegram", "email"],
                exclude_blocked_telegram=exclude_blocked,
                texts={"en": "Hello"},
                email_subjects={},
                buttons=[],
                scheduled_at=datetime.now(UTC) + timedelta(hours=1 if scheduled else -1),
            )

    async def test_queued_and_scheduled_history_has_totals_before_delivery_preparation(
        self,
    ) -> None:
        for scheduled in (False, True):
            with self.subTest(scheduled=scheduled):
                item = await self._create(scheduled=scheduled)
                self.assertEqual(item.status, "scheduled" if scheduled else "queued")
                self.assertEqual(item.recipient_count, 4)
                self.assertEqual(item.total_deliveries, 5)
        request = cast(Any, SimpleNamespace(app={"async_session_factory": self.factory}))
        with patch.object(broadcast_routes, "_require_admin_user_id", return_value=99):
            response = await broadcast_routes.admin_broadcasts_list_route(request)
        history = json.loads(response.text)["broadcasts"]
        self.assertEqual(len(history), 2)
        for item in history:
            self.assertEqual(item["recipient_count"], 4)
            self.assertEqual(item["total_deliveries"], 5)
            self.assertEqual(item["successful_deliveries"], 0)
            self.assertEqual(item["failed_deliveries"], 0)
        async with self.factory() as session:
            self.assertEqual(
                await session.scalar(select(func.count(AdminBroadcastDelivery.delivery_id))), 0
            )

    async def test_draft_round_trip_never_queues_until_consumed_once(self) -> None:
        from tests.unit.test_admin_broadcast_buttons import _FakeBroadcastRequest

        settings = settings_stub(
            DEFAULT_LANGUAGE="en", ADMIN_BROADCAST_EXCLUDE_BLOCKED_TELEGRAM=False
        )
        app = {
            "settings": settings,
            "async_session_factory": self.factory,
            "i18n": None,
            "bot_username": "demo_bot",
            "audience_segmentation_service": AudienceSegmentationService(
                cast(sessionmaker, self.factory), settings=settings
            ),
        }
        actor = self.enterContext(
            patch.object(broadcast_routes, "_require_admin_user_id", return_value=99)
        )
        payload: dict[str, Any] = {
            "save_as_draft": True,
            "scheduled_at": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
            "target": "all",
            "texts": {"en": "Hello", "ru": "Привет"},
            "buttons": [{"kind": "webapp_section", "section": "gift-new", "label": "Gift"}],
        }

        async def submit() -> dict[str, Any]:
            response = await broadcast_routes.admin_broadcast_route(
                cast(Any, _FakeBroadcastRequest(payload, app))
            )
            return dict(json.loads(response.text or ""))

        draft = (await submit())["broadcast"]
        self.assertEqual(draft["status"], "draft_scheduled")
        self.assertEqual(draft["texts"], payload["texts"])
        self.assertEqual(draft["buttons"][0]["section"], "gift-new")
        payload.update(draft_id=draft["broadcast_id"], draft_updated_at=draft["updated_at"])
        actor.return_value = 98
        self.assertFalse((await submit())["ok"])
        async with self.factory() as session:
            self.assertEqual(await broadcast_dal.list_broadcasts(session), [])
            self.assertEqual(await broadcast_dal.list_drafts(session, 98), [])
            self.assertIsNone(
                await broadcast_dal.delete_broadcast(session, draft["broadcast_id"], actor_id=98)
            )
            self.assertEqual(await broadcast_dal.due_broadcast_ids(session), [])
        actor.return_value = 99
        payload.update(texts={"en": "Updated"})
        saved = (await submit())["broadcast"]
        self.assertEqual(saved["broadcast_id"], draft["broadcast_id"])
        self.assertFalse((await submit())["ok"])
        payload.update(save_as_draft=False, draft_updated_at=saved["updated_at"])
        self.assertFalse((await submit())["ok"])
        payload.update(scheduled_at=(datetime.now(UTC) + timedelta(days=1)).isoformat())
        response = await submit()
        self.assertTrue(response["ok"], response)
        sent = response["broadcast"]
        self.assertEqual(sent["status"], "scheduled")
        self.assertFalse((await submit())["ok"])
        async with self.factory() as session:
            self.assertEqual(await broadcast_dal.list_drafts(session, 99), [])
            self.assertEqual(len(await broadcast_dal.list_broadcasts(session)), 1)

    async def test_plugin_transport_from_editor_to_persisted_statuses(self) -> None:
        from tests.unit.test_admin_broadcast_buttons import _FakeBroadcastRequest

        self.addCleanup(set_registry, get_registry())
        registry = ExtensionRegistry()
        set_registry(registry)
        send = AsyncMock(side_effect=[True, RuntimeError("private provider response")])
        notify = AsyncMock(side_effect=RuntimeError("subscriber offline"))
        recipients = AsyncMock(return_value={1, 2, 5, 999})

        def prepare(text: str, language: str) -> str:
            if "forbidden" in text:
                raise BroadcastRejected("Unsupported character")
            return f"{language} / {text.upper()}"

        spec = BroadcastChannel("push", "Push", recipients, send, prepare, notify)
        channel = "long_plugin_name:push"
        registry.register(
            "long_plugin_name", "1", ExtensionContributions(broadcast_channels=(spec,))
        )
        factory = cast(sessionmaker, self.factory)
        settings = settings_stub(
            DEFAULT_LANGUAGE="en", ADMIN_BROADCAST_EXCLUDE_BLOCKED_TELEGRAM=False
        )
        ctx = PluginContext(settings=settings, session_factory=factory)
        service = AudienceSegmentationService(factory, settings=settings)
        app = {
            "settings": settings,
            "async_session_factory": factory,
            "i18n": None,
            "audience_segmentation_service": service,
            "bot_username": "demo",
        }
        self.enterContext(patch.object(broadcast_routes, "_require_admin_user_id", return_value=99))
        req = _FakeBroadcastRequest({}, app)
        req.query["scope"] = "local"
        catalog = await broadcast_routes.admin_broadcast_audience_counts_route(cast(Any, req))
        assert json.loads(catalog.text or "")["plugin_channels"][0]["key"] == channel
        with self.assertRaisesRegex(ExtensionError, "duplicate_extension_identifier"):
            registry.register("other", "1", ExtensionContributions(broadcast_channels=(spec, spec)))
        payload: dict[str, object] = {
            "target": "all",
            "channels": [channel, channel],
            "texts": {"ru": "forbidden", "en": "hello"},
        }
        rejected = await broadcast_routes.admin_broadcast_route(
            cast(Any, _FakeBroadcastRequest(payload, app))
        )
        assert rejected.status == 400
        assert json.loads(rejected.text or "")["error"] == "broadcast_channel_rejected"
        recipients.assert_not_awaited()
        payload["texts"] = {"ru": "hello", "en": "hello"}
        created = await broadcast_routes.admin_broadcast_route(
            cast(Any, _FakeBroadcastRequest(payload, app))
        )
        data = json.loads(created.text or "")["broadcast"]
        assert data["channels"] == [channel]
        assert data["recipient_count"] == data["total_deliveries"] == 2
        assert recipients.await_args is not None
        assert 5 not in recipients.await_args.args[0]
        bid = data["broadcast_id"]
        worker = AdminBroadcastDeliveryService(
            settings=settings,
            session_factory=factory,
            i18n=cast(Any, object()),
            audience_service=service,
            queue_manager=None,
            bot_username="demo",
        )
        # SQLite strips the time zone, so supply its naive UTC clock for the claim.
        with patch.object(
            broadcast_dal, "utc_now", side_effect=lambda: datetime.now(UTC).replace(tzinfo=None)
        ):
            await worker.dispatch(bid)
            await worker.dispatch(bid)
        assert send.await_count == 2 and notify.await_count == 2
        assert send.await_args_list[0].args[0].text == "ru / HELLO"
        first = (await list_deliveries(ctx, spec, bid, limit=1))[0]
        assert first.user_id == 1 and first.status == "sent"
        failed = (await list_deliveries(ctx, spec, bid, after_id=first.delivery_id))[0]
        assert failed.status == "failed" and failed.error == "broadcast_delivery_failed"
        assert failed.user_id == 2
        assert notify.await_args is not None
        assert notify.await_args.args[0] == failed
        history = await broadcast_routes.admin_broadcasts_list_route(cast(Any, req))
        item = json.loads(history.text or "")["broadcasts"][0]
        assert item["status"] == "completed_with_errors"
        assert item["channel_stats"] == {channel: {"sent": 1, "failed": 1}}
        assert item["email_sent"] == item["email_failed"] == 0
        set_registry(ExtensionRegistry())
        with self.assertRaisesRegex(ExtensionError, "unknown_broadcast_channel"):
            await list_deliveries(ctx, spec, bid)
        missing = await self._create(scheduled=False, channels=[channel], user_ids=[1])
        with patch.object(
            broadcast_dal, "utc_now", side_effect=lambda: datetime.now(UTC).replace(tzinfo=None)
        ):
            await worker.dispatch(int(missing.broadcast_id), user_ids=[1])
        async with factory() as session:
            count, errors = await broadcast_dal.list_failed_deliveries(
                session, int(missing.broadcast_id), limit=10, offset=0
            )
            assert count == 1 and errors[0].error == "broadcast_channel_unavailable"
        assert send.await_count == 2

    async def test_only_selected_channels_contribute_to_totals(self) -> None:
        for channel, expected in (("telegram", 2), ("email", 3)):
            with self.subTest(channel=channel):
                item = await self._create(channels=[channel])
                self.assertEqual(item.recipient_count, expected)
                self.assertEqual(item.total_deliveries, expected)

    async def test_blocked_telegram_filter_does_not_remove_email_delivery(self) -> None:
        item = await self._create(exclude_blocked=False)
        self.assertEqual(item.recipient_count, 4)
        self.assertEqual(item.total_deliveries, 6)

    async def test_empty_audience_has_zero_totals(self) -> None:
        item = await self._create(user_ids=[])
        self.assertEqual(item.recipient_count, 0)
        self.assertEqual(item.total_deliveries, 0)

    async def test_worker_replaces_planned_totals_with_current_audience(self) -> None:
        item = await self._create()
        audience = SimpleNamespace(resolve_user_ids=AsyncMock(return_value=[2]))
        service = AdminBroadcastDeliveryService(
            settings=cast(Any, object()),
            session_factory=cast(Any, self.factory),
            i18n=cast(Any, object()),
            audience_service=cast(Any, audience),
            queue_manager=cast(Any, object()),
            bot_username=None,
        )
        with (
            patch.object(broadcast_dal, "begin_broadcast", AsyncMock(return_value=item)),
            patch.object(service, "_queue_deliveries", AsyncMock()),
        ):
            await service.dispatch(int(item.broadcast_id))
        audience.resolve_user_ids.assert_awaited_once_with("all")
        async with self.factory() as session:
            actual = await broadcast_dal.get_broadcast(session, int(item.broadcast_id))
            self.assertIsNotNone(actual)
            assert actual is not None
            self.assertEqual(actual.recipient_count, 1)
            self.assertEqual(actual.total_deliveries, 1)
