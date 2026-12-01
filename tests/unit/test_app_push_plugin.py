"""Unit & integration tests for the built-in app_push plugin and Phase 2 wiring."""

from __future__ import annotations

import asyncio
import base64
import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.app.web import context as web_context
from bot.app.web.webapp.subscription_reissue import fanout_subscription_reissue_push
from bot.plugins.builtin.app_push import AppPushPlugin
from bot.plugins.builtin.app_push import routes as app_push_routes
from bot.plugins.builtin.app_push.broadcast import (
    MOBILE_PUSH_CHANNEL_NAME,
    AppPushBroadcastChannelProvider,
)
from bot.plugins.builtin.app_push.callbacks import report_pending_broadcast_callbacks
from bot.plugins.builtin.app_push.payload import (
    build_fcm_data_payload,
    normalize_app_push_route,
    payload_varies_without_credentials,
    priority_for,
)
from bot.plugins.builtin.app_push.provider import AppPushChannelProvider
from bot.plugins.builtin.app_push.sender_fcm import (
    AppPushDeliveryStatus,
    AppPushSendResult,
    FcmHttpV1Sender,
    build_service_account_jwt,
    classify_fcm_response,
)
from bot.plugins.builtin.app_push.store import (
    DELIVERY_FAILED,
    DELIVERY_QUEUED,
    DELIVERY_SKIPPED,
    REGISTER_NEW,
    REGISTER_REASSIGNED,
    AppPushStore,
)
from bot.plugins.builtin.app_push.worker import AppPushDeliveryWorker
from bot.plugins.builtin.web_push import WebPushPlugin
from bot.plugins.builtin.web_push.crypto import b64url_encode, public_key_bytes
from bot.plugins.builtin.web_push.store import WebPushStore
from bot.plugins.spec import WEB_SCOPE_WEBAPP, PluginContext
from bot.services import broadcast_channels
from bot.services import notification_channels as channels
from bot.services.admin_broadcast_delivery import AdminBroadcastDeliveryService
from bot.services.event_reactions import CoreEventReactions
from bot.services.notification_channels import (
    ChannelOutcomeStatus,
    NotificationOccurrence,
    fanout_push_occurrence,
)
from bot.services.notification_partner import NotificationPartnerMixin
from bot.services.user_notification_policy import UserNotificationCategory
from config.settings_app_push import load_fcm_service_account
from db.app_push_models import AppPushDelivery, AppPushDevice
from db.base import Base
from db.broadcast_models import AdminBroadcast, AdminBroadcastDelivery
from db.dal import broadcast_dal
from db.models import User
from db.web_push_models import WebPushDelivery, WebPushSubscription

FCM_TOKEN_1 = "fcm_device_token_alpha_1234567890"
FCM_TOKEN_2 = "fcm_device_token_beta_0987654321"
WEB_ENDPOINT = "https://fcm.googleapis.com/fcm/send/browser-sub-1"
WEB_KEYS = {
    "p256dh": (
        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
    ),
    "auth": "BTBZMqHH6r4Tts7J_aSIgg",
}


def _generate_sa_json(project_id: str = "freeman-test") -> tuple[str, rsa.RSAPrivateKey]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    raw = json.dumps(
        {
            "type": "service_account",
            "project_id": project_id,
            "client_email": f"fcm@{project_id}.iam.gserviceaccount.com",
            "private_key": pem,
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )
    return raw, key


def _make_settings(**overrides: Any) -> Any:
    vapid_private = ec.generate_private_key(ec.SECP256R1())
    sa_json, _ = _generate_sa_json()
    values: dict[str, Any] = {
        "APP_PUSH_ENABLED": True,
        "FCM_PROJECT_ID": "freeman-test",
        "FCM_SERVICE_ACCOUNT_JSON": SecretStr(sa_json),
        "APP_PUSH_STORAGE_KEY": SecretStr("test-app-push-storage-secret-key"),
        "APP_PUSH_DELIVERY_TTL_SECONDS": 86400,
        "app_push_configured": True,
        "app_push_fcm_configured": True,
        "app_push_transports": ("fcm",),
        "WEB_PUSH_ENABLED": True,
        "WEB_PUSH_VAPID_PUBLIC_KEY": b64url_encode(public_key_bytes(vapid_private)),
        "WEB_PUSH_VAPID_PRIVATE_KEY": SecretStr(
            b64url_encode(vapid_private.private_numbers().private_value.to_bytes(32, "big"))
        ),
        "WEB_PUSH_VAPID_SUBJECT": "mailto:ops@example.com",
        "WEB_PUSH_DELIVERY_TTL_SECONDS": 3600,
        "web_push_configured": True,
        "WEBAPP_TITLE": "FreemanVPN",
        "WEBAPP_ENABLED": True,
        "PWA_ENABLED": True,
        "SUBSCRIPTION_MINI_APP_URL": "https://app.example.test/",
        "USER_NOTIFICATION_PUSH_ENABLED": True,
        "USER_NOTIFICATION_PREFERENCES_ENABLED": True,
        "DEFAULT_LANGUAGE": "en",
        "REDIS_URL": None,
        "REDIS_KEY_PREFIX": "test",
        "LOG_PARTNER_THREAD_ID": None,
        "trusted_proxies": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class _FakeFcmSender:
    def __init__(self, result: AppPushSendResult | None = None) -> None:
        self.result = result or AppPushSendResult(AppPushDeliveryStatus.SENT)
        self.results_by_token: dict[str, AppPushSendResult] = {}
        self.calls: list[dict[str, Any]] = []
        self.closed = False

    async def send(
        self,
        *,
        token: str,
        data: dict[str, str],
        priority: str = "normal",
        collapse_key: str | None = None,
        ttl_seconds: int | None = None,
    ) -> AppPushSendResult:
        self.calls.append(
            {
                "token": token,
                "data": dict(data),
                "priority": priority,
                "collapse_key": collapse_key,
                "ttl_seconds": ttl_seconds,
            }
        )
        return self.results_by_token.get(token, self.result)

    async def close(self) -> None:
        self.closed = True


class _FakeResponse:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self._body = body
        self.content = self

    async def read(self, limit: int = -1) -> bytes:
        return self._body[:limit] if limit > 0 else self._body

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *_args: object) -> bool:
        return False


class _FakeHttpSession:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self._responses = list(responses)
        self.requests: list[dict[str, Any]] = []

    def post(self, url: str, **kwargs: Any) -> _FakeResponse:
        self.requests.append({"url": url, **kwargs})
        assert self._responses, f"Unexpected POST to {url}"
        return self._responses.pop(0)

    async def close(self) -> None:
        return None


class AppPushPluginTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        db_path = Path(self._tmpdir.name) / "app_push.db"
        self.engine = create_async_engine(
            f"sqlite+aiosqlite:///{db_path}",
            connect_args={"timeout": 30},
        )
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:
            await connection.run_sync(
                Base.metadata.create_all,
                tables=[
                    User.__table__,
                    AdminBroadcast.__table__,
                    AdminBroadcastDelivery.__table__,
                    WebPushSubscription.__table__,
                    WebPushDelivery.__table__,
                    AppPushDevice.__table__,
                    AppPushDelivery.__table__,
                ],
            )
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

    async def asyncTearDown(self) -> None:
        channels._CHANNEL_PROVIDERS.clear()
        channels._CHANNEL_PROVIDERS.update(self._saved_notification_providers)
        channels._notification_delivery_cache.clear()
        broadcast_channels._CHANNEL_PROVIDERS.clear()
        broadcast_channels._CHANNEL_PROVIDERS.update(self._saved_broadcast_providers)

    async def test_concurrent_web_push_and_fcm_fanout_with_namespaced_destinations(self) -> None:
        ctx = PluginContext(settings=self.settings, session_factory=self.factory)
        WebPushPlugin().setup(ctx)
        AppPushPlugin().setup(ctx)

        web_sub, _, _ = await self.web_store.upsert_subscription(
            user_id=1,
            endpoint=WEB_ENDPOINT,
            subscription_keys=WEB_KEYS,
            label="Chrome",
        )
        app_dev, outcome, _ = await self.store.upsert_device(
            user_id=1,
            token=FCM_TOKEN_1,
            platform="android",
            transport="fcm",
            device_label="Pixel 8",
            app_version="1.0.7",
            app_flavor="play",
            locale="en",
        )
        assert outcome == REGISTER_NEW

        async with self.factory() as session:
            user = await session.get(User, 1)

        occurrence = NotificationOccurrence(
            occurrence_id="payment-succeeded:77",
            category=UserNotificationCategory.PAYMENTS,
            user_id=1,
            push_title="Payment received",
            push_body="Your subscription is active.",
            push_url="/payments",
            event_type="payment_succeeded",
        )
        outcomes = await fanout_push_occurrence(
            settings=self.settings,
            user=user,
            occurrence=occurrence,
        )
        assert {o.destination for o in outcomes} == {
            f"web:{web_sub.id}",
            f"app:{app_dev.id}",
        }
        assert all(o.status == ChannelOutcomeStatus.SENT for o in outcomes)

        # Replay is suppressed independently for both namespaces.
        replay = await fanout_push_occurrence(
            settings=self.settings,
            user=user,
            occurrence=occurrence,
        )
        assert [(o.status, o.reason) for o in replay] == [
            (ChannelOutcomeStatus.SKIPPED, "duplicate"),
            (ChannelOutcomeStatus.SKIPPED, "duplicate"),
        ]

        async with self.factory() as session:
            web_rows = list((await session.execute(select(WebPushDelivery))).scalars().all())
            app_rows = list((await session.execute(select(AppPushDelivery))).scalars().all())
        assert len(web_rows) == 1
        assert len(app_rows) == 1
        assert app_rows[0].priority == "high"
        assert app_rows[0].category == "payments"
        assert app_rows[0].event_type == "payment_succeeded"
        assert app_rows[0].route == "/payments"

    async def test_support_bypasses_opt_out_while_system_and_marketing_respect_split(self) -> None:
        ctx = PluginContext(settings=self.settings, session_factory=self.factory)
        AppPushPlugin().setup(ctx)
        dev, _, _ = await self.store.upsert_device(user_id=5, token=FCM_TOKEN_1)

        async with self.factory() as session:
            user_opted_out = await session.get(User, 5)

        system_outcomes = await fanout_push_occurrence(
            settings=self.settings,
            user=user_opted_out,
            occurrence=NotificationOccurrence(
                occurrence_id="subscription-notice:5:before_3d:1",
                category=UserNotificationCategory.SUBSCRIPTIONS,
                user_id=5,
                push_title="Expiring soon",
                push_body="Renew soon",
            ),
        )
        assert [(o.status, o.reason) for o in system_outcomes] == [
            (ChannelOutcomeStatus.SKIPPED, "user_opted_out")
        ]

        support_outcomes = await fanout_push_occurrence(
            settings=self.settings,
            user=user_opted_out,
            occurrence=NotificationOccurrence(
                occurrence_id="support-admin-reply:99",
                category=UserNotificationCategory.SUPPORT,
                user_id=5,
                push_title="New reply in ticket #9",
                push_body="We checked your account.",
                push_url="/support/9",
            ),
        )
        assert [(o.status, o.destination) for o in support_outcomes] == [
            (ChannelOutcomeStatus.SENT, f"app:{dev.id}")
        ]

        sender = _FakeFcmSender()
        worker = AppPushDeliveryWorker(self.settings, self.factory, fcm_sender=sender)
        await worker._tick()
        assert len(sender.calls) == 1
        assert sender.calls[0]["priority"] == "high"
        assert sender.calls[0]["data"]["route"] == "/support/9"
        assert sender.calls[0]["data"]["v"] == "1"

    async def test_account_reassignment_skips_previous_user_deliveries_and_flushes_callback(
        self,
    ) -> None:
        dev, _, _ = await self.store.upsert_device(
            user_id=1,
            token=FCM_TOKEN_1,
            hwid_token="user1-private-hwid",
            device_label="User 1 Private Phone",
            app_version="1.0.6",
            app_flavor="play",
            locale="ru",
        )
        await self.store.enqueue_notification(
            user_id=1,
            device_id=dev.id,
            occurrence_id="private-user-1",
            category="payments",
            event_type="payment_succeeded",
            title="Private A",
            body="Private body A",
            route="/payments",
            tag=None,
        )
        # Also enqueue a broadcast delivery for user 1 on that device.
        async with self.factory() as session:
            broadcast = AdminBroadcast(
                status="running",
                target="all",
                channels=[MOBILE_PUSH_CHANNEL_NAME],
                texts={"en": "Promo"},
                email_subjects={},
                buttons=[],
                scheduled_at=datetime.now(UTC),
                recipient_count=1,
                total_deliveries=1,
                channel_stats={},
            )
            session.add(broadcast)
            await session.flush()
            core_delivery = AdminBroadcastDelivery(
                broadcast_id=broadcast.broadcast_id,
                user_id=1,
                channel=MOBILE_PUSH_CHANNEL_NAME,
                destination_key=dev.id,
                destination=dev.id,
                status="queued",
            )
            session.add(core_delivery)
            await session.commit()
            broadcast_id = int(broadcast.broadcast_id)
            core_delivery_id = int(core_delivery.delivery_id)

        await self.store.enqueue_broadcast_push(
            broadcast_id=broadcast_id,
            broadcast_delivery_id=core_delivery_id,
            user_id=1,
            device_id=dev.id,
            title="Promo",
            body="Promo body",
            route="/",
        )

        # User 2 signs in on the same device and registers the same FCM token with minimal fields.
        reassigned, outcome, skipped_broadcasts = await self.store.upsert_device(
            user_id=2,
            token=FCM_TOKEN_1,
            device_label="User 2 phone",
        )
        assert reassigned.id == dev.id
        assert reassigned.user_id == 2
        assert outcome == REGISTER_REASSIGNED
        assert skipped_broadcasts == (core_delivery_id,)
        # Previous account metadata must never carry over across account reassignment.
        assert reassigned.hwid_token is None
        assert reassigned.device_label == "User 2 phone"
        assert reassigned.app_version == ""
        assert reassigned.app_flavor == ""
        assert reassigned.locale == ""

        sender = _FakeFcmSender()
        worker = AppPushDeliveryWorker(self.settings, self.factory, fcm_sender=sender)
        await worker._tick()
        assert sender.calls == []

        async with self.factory() as session:
            deliveries = list((await session.execute(select(AppPushDelivery))).scalars().all())
            core_row = await session.get(AdminBroadcastDelivery, core_delivery_id)
        assert all(row.state == DELIVERY_SKIPPED for row in deliveries)
        assert all(row.error_code == "account_reassigned" for row in deliveries)
        assert core_row is not None
        assert core_row.status == "failed"
        assert core_row.error == "account_reassigned"

    async def test_worker_auto_revokes_unregistered_token_and_retries_transient_errors(
        self,
    ) -> None:
        dev_gone, _, _ = await self.store.upsert_device(user_id=1, token=FCM_TOKEN_1)
        dev_retry, _, _ = await self.store.upsert_device(user_id=2, token=FCM_TOKEN_2)

        await self.store.enqueue_notification(
            user_id=1,
            device_id=dev_gone.id,
            occurrence_id="gone:1",
            category="payments",
            event_type="payment_succeeded",
            title="First",
            body="First body",
            route="/",
            tag=None,
        )
        await self.store.enqueue_notification(
            user_id=1,
            device_id=dev_gone.id,
            occurrence_id="gone:2",
            category="payments",
            event_type="payment_succeeded",
            title="Second",
            body="Second body",
            route="/",
            tag=None,
        )
        await self.store.enqueue_notification(
            user_id=2,
            device_id=dev_retry.id,
            occurrence_id="retry:1",
            category="subscriptions",
            event_type="subscription_notice",
            title="Reminder",
            body="Renew soon",
            route="/billing",
            tag=None,
        )

        sender = _FakeFcmSender()
        sender.results_by_token[FCM_TOKEN_1] = AppPushSendResult(
            AppPushDeliveryStatus.GONE, "token_unregistered"
        )
        sender.results_by_token[FCM_TOKEN_2] = AppPushSendResult(
            AppPushDeliveryStatus.RETRY, "http_503"
        )
        worker = AppPushDeliveryWorker(self.settings, self.factory, fcm_sender=sender)
        await worker._tick()

        async with self.factory() as session:
            revoked_device = await session.get(AppPushDevice, dev_gone.id)
            gone_rows = {
                row.occurrence_id: row
                for row in (
                    await session.execute(
                        select(AppPushDelivery).where(AppPushDelivery.device_id == dev_gone.id)
                    )
                )
                .scalars()
                .all()
            }
            retry_row = (
                await session.execute(
                    select(AppPushDelivery).where(AppPushDelivery.device_id == dev_retry.id)
                )
            ).scalar_one()

        assert revoked_device is not None and revoked_device.revoked_at is not None
        assert {row.state for row in gone_rows.values()} == {DELIVERY_FAILED, DELIVERY_SKIPPED}
        assert retry_row.state == DELIVERY_QUEUED
        assert retry_row.attempts == 1

    async def test_fcm_sender_jwt_oauth_caching_and_401_refresh(self) -> None:
        sa_json, rsa_key = _generate_sa_json("my-fcm-proj")
        account = load_fcm_service_account(sa_json)
        assert account is not None

        jwt_token = build_service_account_jwt(account, now=1_700_000_000)
        header_b64, claims_b64, sig_b64 = jwt_token.split(".")
        signature = base64.urlsafe_b64decode(sig_b64 + "=" * (-len(sig_b64) % 4))
        rsa_key.public_key().verify(
            signature,
            f"{header_b64}.{claims_b64}".encode("ascii"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )

        http = _FakeHttpSession(
            [
                _FakeResponse(200, b'{"access_token": "tok-1", "expires_in": 3600}'),
                _FakeResponse(401, b'{"error": {"status": "UNAUTHENTICATED"}}'),
                _FakeResponse(200, b'{"access_token": "tok-2", "expires_in": 3600}'),
                _FakeResponse(200, b'{"name": "projects/my-fcm-proj/messages/1"}'),
                _FakeResponse(200, b'{"name": "projects/my-fcm-proj/messages/2"}'),
            ]
        )
        sender = FcmHttpV1Sender(
            _make_settings(
                FCM_PROJECT_ID="my-fcm-proj",
                FCM_SERVICE_ACCOUNT_JSON=SecretStr(sa_json),
            ),
            http_session=cast(Any, http),
        )
        data = {"v": "1", "title": "Hi", "body": "Body", "route": "/"}
        first = await sender.send(token=FCM_TOKEN_1, data=data, priority="high", collapse_key="t1")
        second = await sender.send(token=FCM_TOKEN_2, data=data, priority="normal")
        assert first.status == AppPushDeliveryStatus.SENT
        assert second.status == AppPushDeliveryStatus.SENT
        # 2 OAuth calls (initial + 401 refresh) + 3 FCM send calls (401 retry + second cached send)
        assert len(http.requests) == 5
        fcm_req = http.requests[3]
        assert fcm_req["url"] == "https://fcm.googleapis.com/v1/projects/my-fcm-proj/messages:send"
        assert fcm_req["allow_redirects"] is False
        assert fcm_req["headers"]["Authorization"] == "Bearer tok-2"
        assert "notification" not in fcm_req["json"]["message"]
        assert fcm_req["json"]["message"]["android"]["priority"] == "high"
        assert fcm_req["json"]["message"]["android"]["collapse_key"] == "t1"
        assert fcm_req["json"]["message"]["data"] == data

        # Transient OAuth 503 maps to RETRY; HTTP 403 SENDER_ID_MISMATCH maps to GONE without
        # triggering a redundant OAuth refresh.
        http_transient = _FakeHttpSession(
            [
                _FakeResponse(503, b'{"error": "temporarily_unavailable"}'),
                _FakeResponse(200, b'{"access_token": "tok-3", "expires_in": 3600}'),
                _FakeResponse(
                    403,
                    b'{"error":{"status":"PERMISSION_DENIED","details":[{"errorCode":"SENDER_ID_MISMATCH"}]}}',
                ),
            ]
        )
        sender2 = FcmHttpV1Sender(
            _make_settings(
                FCM_PROJECT_ID="my-fcm-proj",
                FCM_SERVICE_ACCOUNT_JSON=SecretStr(sa_json),
            ),
            http_session=cast(Any, http_transient),
        )
        oauth_retry = await sender2.send(token=FCM_TOKEN_1, data=data)
        assert oauth_retry.status == AppPushDeliveryStatus.RETRY
        assert oauth_retry.error_code == "oauth_http_503"
        sender_mismatch = await sender2.send(token=FCM_TOKEN_1, data=data)
        assert sender_mismatch.status == AppPushDeliveryStatus.GONE
        assert sender_mismatch.error_code == "token_sender_mismatch"
        assert len(http_transient.requests) == 3

    def test_fcm_response_classification_and_credential_redaction(self) -> None:
        assert (
            classify_fcm_response(
                404,
                b'{"error":{"status":"NOT_FOUND","details":[{"errorCode":"UNREGISTERED"}]}}',
            ).status
            == AppPushDeliveryStatus.GONE
        )
        bad_token_body = (
            b'{"error":{"status":"INVALID_ARGUMENT",'
            b'"message":"The registration token is not valid"}}'
        )
        assert classify_fcm_response(400, bad_token_body).status == AppPushDeliveryStatus.GONE
        assert classify_fcm_response(429, b"{}").status == AppPushDeliveryStatus.RETRY
        assert classify_fcm_response(503, b"{}").status == AppPushDeliveryStatus.RETRY
        assert classify_fcm_response(403, b"{}").status == AppPushDeliveryStatus.TERMINAL

        assert normalize_app_push_route("/support/42", self.settings) == "/support/42"
        assert normalize_app_push_route("/servers", self.settings) == "/servers"
        assert normalize_app_push_route("/update", self.settings) == "/update"
        assert normalize_app_push_route("https://evil.example/support/1", self.settings) == "/"
        assert normalize_app_push_route("/s/secret-share-token", self.settings) == "/"
        assert normalize_app_push_route("/devices?token=abc", self.settings) == "/"
        assert normalize_app_push_route("/support/../../etc/passwd", self.settings) == "/"

        assert payload_varies_without_credentials({"title": "Paid", "body": "Active", "route": "/"})
        assert not payload_varies_without_credentials(
            {"title": "Link", "body": "vless://uuid@host:443"}
        )
        assert not payload_varies_without_credentials(
            {"title": "Auth", "body": "Bearer eyJhbGciOi..."}
        )
        assert not payload_varies_without_credentials(
            {"title": "Share", "body": "Open https://app.example.test/s/abc12345"}
        )

        assert priority_for("support", "support_admin_reply") == "high"
        assert priority_for("payments", "payment_succeeded") == "high"
        assert priority_for("device_limit", "device_limit") == "high"
        assert priority_for("limits", "torrent_blocked") == "high"
        assert priority_for("subscriptions", "subscription_notice") == "normal"
        assert priority_for("marketing", "broadcast") == "normal"
        assert priority_for("subscriptions", "subscription_reissued") == "high"

        fcm_data = build_fcm_data_payload(
            SimpleNamespace(
                id="d1",
                user_id=42,
                occurrence_id="support-admin-reply:15",
                broadcast_id=None,
                category="support",
                event_type="",
                title="Reply",
                body="Hello",
                route="/support/15",
                tag="abc123",
            ),
            sent_at=1796076000,
        )
        assert fcm_data == {
            "v": "1",
            "occurrence_id": "support-admin-reply:15",
            "category": "support",
            "event_type": "support_admin_reply",
            "user_id": "42",
            "title": "Reply",
            "body": "Hello",
            "route": "/support/15",
            "tag": "abc123",
            "sent_at": "1796076000",
        }

    async def test_mobile_push_broadcast_platform_filtering_and_callback_flow(self) -> None:
        provider = AppPushBroadcastChannelProvider(self.settings, self.factory)
        broadcast_channels.register_broadcast_channel_provider(provider)

        descriptor = provider.describe(self.settings)
        assert descriptor.name == "mobile_push"
        assert descriptor.order == 35
        assert descriptor.available is True
        assert descriptor.destination_level == "endpoint"

        android_dev, _, _ = await self.store.upsert_device(
            user_id=1, token=FCM_TOKEN_1, platform="android", transport="fcm"
        )
        desktop_dev, _, _ = await self.store.upsert_device(
            user_id=2, token=FCM_TOKEN_2, platform="linux", transport="fcm"
        )
        # User 4 opted out of marketing_push; user 3 is banned.
        await self.store.upsert_device(
            user_id=4, token="fcm_token_user4", platform="android", transport="fcm"
        )
        await self.store.upsert_device(
            user_id=3, token="fcm_token_user3", platform="android", transport="fcm"
        )

        async with self.factory() as session:
            all_rec = await provider.resolve_recipients(
                session,
                user_ids=[1, 2, 3, 4],
                exclude_blocked_telegram=False,
                platform="all",
            )
            android_rec = await provider.resolve_recipients(
                session,
                user_ids=[1, 2, 3, 4],
                exclude_blocked_telegram=False,
                platform="android",
            )
            desktop_rec = await provider.resolve_recipients(
                session,
                user_ids=[1, 2, 3, 4],
                exclude_blocked_telegram=False,
                platform="desktop",
            )

        assert [r.destination for r in all_rec] == [android_dev.id, desktop_dev.id]
        assert [r.destination for r in android_rec] == [android_dev.id]
        assert [r.destination for r in desktop_rec] == [desktop_dev.id]

        # End-to-end AdminBroadcastDeliveryService dispatch + worker + callback outbox.
        async with self.factory() as session:
            broadcast = await broadcast_dal.create_broadcast(
                session,
                actor_id=1,
                target="all",
                user_ids=[1, 2, 3, 4],
                channels=[MOBILE_PUSH_CHANNEL_NAME],
                mobile_push_platform="android",
                exclude_blocked_telegram=False,
                texts={"en": "Android Update\n\nVersion 1.0.8 is available."},
                email_subjects={},
                buttons=[
                    {"kind": "url", "label": "Update", "url": "https://app.example.test/update"}
                ],
                scheduled_at=datetime.now(UTC),
            )
            broadcast.status = "running"
            broadcast.started_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(broadcast)
            broadcast_id = int(broadcast.broadcast_id)

        class _Audience:
            panel_service = None

            async def resolve_user_ids(self, target: str) -> list[int]:
                del target
                return [1, 2, 3, 4]

        delivery_service = AdminBroadcastDeliveryService(
            settings=self.settings,
            session_factory=self.factory,
            i18n=cast(Any, SimpleNamespace(gettext=lambda lang, key, **kw: key)),
            audience_service=cast(Any, _Audience()),
            queue_manager=None,
            bot_username=None,
        )
        with patch.object(broadcast_dal, "begin_broadcast", AsyncMock(return_value=broadcast)):
            dispatch_result = await delivery_service.dispatch(broadcast_id)
        assert dispatch_result.queued == 1
        assert dispatch_result.failed == 0

        sender = _FakeFcmSender(AppPushSendResult(AppPushDeliveryStatus.SENT))
        worker = AppPushDeliveryWorker(self.settings, self.factory, fcm_sender=sender)
        await worker._tick()
        assert len(sender.calls) == 1
        assert sender.calls[0]["token"] == FCM_TOKEN_1
        assert sender.calls[0]["data"]["route"] == "/update"
        assert sender.calls[0]["data"]["title"] == "Android Update"
        assert sender.calls[0]["priority"] == "normal"

        reported = await report_pending_broadcast_callbacks(self.settings, self.factory)
        assert reported == 1
        async with self.factory() as session:
            finished = await broadcast_dal.get_broadcast(session, broadcast_id)
        assert finished is not None
        assert finished.status == "completed"
        assert finished.successful_deliveries == 1

    async def test_device_routes_status_register_and_unregister(self) -> None:
        current_user = {"id": 1}

        app = web.Application()
        app[web_context.SETTINGS] = self.settings
        app[web_context.SESSION_FACTORY] = self.factory
        app[web_context.WEBAPP_RATE_LIMIT_BUCKETS] = {}
        app[web_context.WEBAPP_RATE_LIMIT_LOCK] = asyncio.Lock()
        AppPushPlugin().setup_web(
            PluginContext(settings=self.settings, session_factory=self.factory),
            app,
            scope=WEB_SCOPE_WEBAPP,
        )

        with patch.object(
            app_push_routes,
            "_require_user_id",
            lambda _request: current_user["id"],
        ):
            async with TestClient(TestServer(app)) as client:
                resp = await client.get("/api/push/devices/status")
                assert resp.status == 200
                status_body = await resp.json()
                assert status_body["ok"] is True
                assert status_body["configured"] is True
                assert status_body["transports"] == ["fcm"]
                assert status_body["preference"] == {
                    "system_push": True,
                    "marketing_push": True,
                }
                assert status_body["devices"] == []

                reg = await client.post(
                    "/api/push/devices/register",
                    json={
                        "token": FCM_TOKEN_1,
                        "platform": "android",
                        "transport": "fcm",
                        "hwid_token": "hwid-abc",
                        "device_label": "Pixel 9",
                        "app_version": "1.0.7",
                        "app_flavor": "direct",
                        "locale": "ru",
                    },
                )
                assert reg.status == 200
                reg_body = await reg.json()
                assert reg_body["ok"] is True
                assert reg_body["outcome"] == "created"
                device_id = reg_body["device_id"]
                assert reg_body["current_device_id"] == device_id
                assert len(reg_body["devices"]) == 1
                assert reg_body["devices"][0]["hwid_token"] == "hwid-abc"
                # Plaintext push token must never be returned by the API.
                assert FCM_TOKEN_1 not in json.dumps(reg_body)

                unreg = await client.post(
                    "/api/push/devices/unregister",
                    json={"device_id": device_id},
                )
                assert unreg.status == 200
                unreg_body = await unreg.json()
                assert unreg_body["ok"] is True
                assert unreg_body["revoked"] is True
                assert unreg_body["devices"] == []

                # Banned user is rejected.
                current_user["id"] = 3
                banned = await client.get("/api/push/devices/status")
                assert banned.status == 403

    async def test_partner_security_and_reissue_notifications_fanout_safely(self) -> None:
        provider = AppPushChannelProvider(self.settings, self.factory)
        channels.register_notification_channel_provider(provider)
        dev, _, _ = await self.store.upsert_device(user_id=1, token=FCM_TOKEN_1)
        assert dev.id

        async with self.factory() as session:
            user = await session.get(User, 1)
        assert user is not None

        # 1. Partner notification (no Telegram ID -> still reaches App Push).
        class _PartnerNotifier(NotificationPartnerMixin):
            def __init__(self, settings: Any, factory: Any) -> None:
                self.bot = cast(Any, None)
                self.bot_username = "freeman_test_bot"
                self.settings = settings
                self.i18n = None
                self.session_factory = factory

            async def _send_to_log_channel(
                self,
                message: str,
                thread_id: int | None = None,
                reply_markup: Any = None,
            ) -> None:
                del message, thread_id, reply_markup

        partner_notifier = _PartnerNotifier(self.settings, self.factory)
        await partner_notifier.notify_partner_application_decided(
            application_id=12,
            user=user,
            status="approved",
            decided_at=datetime.now(UTC),
        )
        await partner_notifier.notify_partner_withdrawal_status_changed(
            withdrawal_id=33,
            user=user,
            status="paid",
            amount_minor=150000,
            currency="RUB",
            currency_scale=2,
        )

        # 2. Account security events (email linked, external linked, merged).
        fake_notification_service = SimpleNamespace(
            notify_account_email_linked=AsyncMock(),
            notify_account_external_identity_linked=AsyncMock(),
            notify_account_merged=AsyncMock(),
        )
        reactions = CoreEventReactions(
            PluginContext(
                settings=self.settings,
                session_factory=self.factory,
            )
        )
        with patch.object(
            reactions, "_notification_service", return_value=fake_notification_service
        ):
            await reactions.on_account_email_linked(
                "account.email_linked",
                {"user_id": 1, "email": "secret-user@example.com", "first_link": True},
            )
            await reactions.on_account_external_identity_linked(
                "account.external_identity_linked",
                {"user_id": 1, "provider": "google"},
            )
            await reactions.on_account_merged(
                "account.merged",
                {"target_user_id": 1, "source_user_id": 2, "reason": "email_link"},
            )

        # 3. Subscription reissue push (must never leak shortUuid or subscriptionUrl).
        await fanout_subscription_reissue_push(
            settings=self.settings,
            i18n=None,
            db_user=user,
            updated_panel_user={
                "shortUuid": "top-secret-short-uuid-999",
                "subscriptionUrl": "https://app.example.test/s/top-secret-short-uuid-999",
            },
        )

        async with self.factory() as session:
            deliveries = list((await session.execute(select(AppPushDelivery))).scalars().all())

        event_types = {row.event_type for row in deliveries}
        assert {
            "partner_application_decided",
            "partner_withdrawal_status",
            "account_security_email_linked",
            "account_security_external_linked",
            "account_merged",
            "subscription_reissued",
        } <= event_types

        for row in deliveries:
            data = build_fcm_data_payload(row)
            assert payload_varies_without_credentials(data)
            joined = " ".join(data.values())
            assert "secret-user@example.com" not in joined
            assert "top-secret-short-uuid-999" not in joined
            assert "/s/" not in joined

    async def test_send_holds_lock_against_reassignment(self) -> None:
        dev, _, _ = await self.store.upsert_device(user_id=1, token=FCM_TOKEN_1)
        await self.store.enqueue_notification(
            user_id=1,
            device_id=dev.id,
            occurrence_id="lock-race:1",
            category="payments",
            event_type="payment_succeeded",
            title="A",
            body="Private",
            route="/",
            tag=None,
        )
        entered = asyncio.Event()
        release = asyncio.Event()
        sender = _FakeFcmSender(AppPushSendResult(AppPushDeliveryStatus.SENT))
        original = sender.send

        async def blocked_send(**kwargs: Any) -> AppPushSendResult:
            entered.set()
            await release.wait()
            return await original(**kwargs)

        worker = AppPushDeliveryWorker(self.settings, self.factory, fcm_sender=sender)
        with patch.object(sender, "send", blocked_send):
            sending = asyncio.create_task(worker._tick())
            await asyncio.wait_for(entered.wait(), 2)
            reassigning = asyncio.create_task(
                self.store.upsert_device(user_id=2, token=FCM_TOKEN_1)
            )
            try:
                with self.assertRaises(TimeoutError):
                    await asyncio.wait_for(asyncio.shield(reassigning), 0.05)
            finally:
                release.set()
                await asyncio.gather(sending, reassigning)
        assert len(sender.calls) == 1
