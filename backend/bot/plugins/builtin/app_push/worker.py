"""Durable native App Push delivery worker with leases, retries and auto-revocation."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from bot.services.user_notification_policy import (
    UserNotificationCategory,
    push_notifications_allowed,
)
from db.app_push_models import AppPushDelivery, AppPushDevice
from db.dal import user_dal

from .callbacks import report_pending_broadcast_callbacks
from .locking import device_transaction
from .payload import (
    build_fcm_data_payload,
    normalize_app_push_route,
    payload_varies_without_credentials,
)
from .provider import app_push_configured, app_push_transports
from .sender_fcm import AppPushDeliveryStatus, AppPushSendResult, FcmHttpV1Sender
from .store import (
    DELIVERY_FAILED,
    DELIVERY_QUEUED,
    DELIVERY_RUNNING,
    DELIVERY_SENT,
    DELIVERY_SKIPPED,
    AppPushStorageError,
    AppPushStore,
    ClaimedAppDelivery,
)

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 2.0
DELIVERY_CONCURRENCY = 8


def _utc_now() -> datetime:
    return datetime.now(UTC)


class AppPushSender(Protocol):
    async def send(
        self,
        *,
        token: str,
        data: dict[str, str],
        priority: str = "normal",
        collapse_key: str | None = None,
        ttl_seconds: int | None = None,
    ) -> AppPushSendResult: ...

    async def close(self) -> None: ...


class AppPushDeliveryWorker:
    def __init__(
        self,
        settings: Any,
        session_factory: sessionmaker,
        *,
        fcm_sender: AppPushSender | None = None,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.store = AppPushStore(settings, session_factory)
        self.fcm_sender = fcm_sender or FcmHttpV1Sender(settings)

    async def run(self) -> None:
        try:
            while True:
                try:
                    await self._tick()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("App Push delivery worker tick failed.")
                await asyncio.sleep(POLL_INTERVAL_SECONDS)
        finally:
            await self.fcm_sender.close()

    async def _tick(self) -> None:
        try:
            await report_pending_broadcast_callbacks(self.settings, self.session_factory)
        except Exception:
            logger.exception("App Push broadcast callback outbox flush failed.")
        deliveries = await self.store.claim_due_deliveries(now=_utc_now())
        if not deliveries:
            return
        semaphore = asyncio.Semaphore(DELIVERY_CONCURRENCY)

        async def run_one(delivery: ClaimedAppDelivery) -> None:
            async with semaphore:
                try:
                    await self._deliver(delivery)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("App Push delivery %s failed unexpectedly.", delivery.id)
                    await self._retry_or_fail(delivery, "internal_error")

        await asyncio.gather(*(run_one(delivery) for delivery in deliveries))

    async def _deliver(self, delivery: ClaimedAppDelivery) -> None:
        await self._load_context(delivery)
        async with device_transaction(self.session_factory, delivery.device_id) as guard:
            session = guard.session
            row = await session.scalar(
                select(AppPushDelivery)
                .where(
                    AppPushDelivery.id == delivery.id,
                    AppPushDelivery.state == DELIVERY_RUNNING,
                    AppPushDelivery.lease_token == delivery.lease_token,
                )
                .with_for_update()
            )
            if row is None:
                return
            device = await session.get(AppPushDevice, delivery.device_id)
            user = await user_dal.get_user_by_id(session, int(row.user_id))
            reason = self._authorization_failure(row, device, user)
            if reason:
                self._finish(row, DELIVERY_SKIPPED, reason)
                return
            assert device is not None
            await self._send_authorized(session, row, device)

    @staticmethod
    def _delivery_category(delivery: AppPushDelivery) -> UserNotificationCategory:
        if str(delivery.kind or "") == "broadcast":
            return UserNotificationCategory.MARKETING
        raw = str(delivery.category or "").strip().lower()
        try:
            return UserNotificationCategory(raw)
        except ValueError:
            return UserNotificationCategory.SUBSCRIPTIONS

    def _authorization_failure(
        self,
        delivery: AppPushDelivery,
        device: AppPushDevice | None,
        user: Any,
    ) -> str:
        if device is None:
            return "device_missing"
        if device.revoked_at is not None:
            return "device_revoked"
        if int(device.user_id) != int(delivery.user_id):
            return "account_mismatch"
        if user is None:
            return "user_inactive"
        if bool(getattr(user, "is_banned", False)):
            return "user_banned"
        category = self._delivery_category(delivery)
        if not push_notifications_allowed(user, category):
            return "preference_disabled"
        if not bool(getattr(self.settings, "USER_NOTIFICATION_PUSH_ENABLED", True)) or not (
            app_push_configured(self.settings)
        ):
            return "provider_disabled"
        if str(device.transport or "") not in app_push_transports(self.settings):
            return "transport_unavailable"
        return ""

    async def _send_authorized(
        self,
        session: AsyncSession,
        row: AppPushDelivery,
        device: AppPushDevice,
    ) -> None:
        try:
            token = self.store.decrypt_token(device.token_ciphertext)
        except (AppPushStorageError, UnicodeDecodeError):
            logger.warning("App Push device %s cannot be decrypted; revoking it.", device.id)
            await self.store.revoke_device_id(
                str(device.id),
                reason="storage_key_rotated",
                session=session,
            )
            return

        now = _utc_now()
        data = build_fcm_data_payload(
            _PayloadView(
                id=str(row.id),
                user_id=int(row.user_id),
                occurrence_id=row.occurrence_id,
                broadcast_id=row.broadcast_id,
                category=str(row.category or "subscriptions"),
                event_type=str(row.event_type or ""),
                title=str(row.title or ""),
                body=str(row.body or ""),
                route=normalize_app_push_route(row.route, self.settings),
                tag=row.tag,
            ),
            sent_at=now,
        )
        if not payload_varies_without_credentials(data):
            self._finish(row, DELIVERY_SKIPPED, "sensitive_content")
            return

        if str(device.transport) != "fcm":
            self._finish(row, DELIVERY_SKIPPED, "transport_unsupported")
            return

        result = await self.fcm_sender.send(
            token=token,
            data=data,
            priority=str(row.priority or "normal"),
            collapse_key=str(row.tag) if row.tag else None,
        )
        if result.status == AppPushDeliveryStatus.SENT:
            self._finish(row, DELIVERY_SENT)
            row.sent_at = _utc_now()
            device.last_seen_at = _utc_now()
        elif result.status == AppPushDeliveryStatus.GONE:
            reason = result.error_code or "token_unregistered"
            await self.store.revoke_device_id(
                str(device.id),
                reason=reason,
                exclude_delivery_id=str(row.id),
                session=session,
            )
            self._finish(row, DELIVERY_FAILED, reason)
        elif result.status == AppPushDeliveryStatus.TERMINAL:
            self._finish(row, DELIVERY_FAILED, result.error_code or "delivery_rejected")
        elif row.attempts >= row.max_attempts:
            self._finish(row, DELIVERY_FAILED, result.error_code or "transient_error")
        else:
            self._finish(row, DELIVERY_QUEUED)
            row.next_attempt_at = _utc_now() + timedelta(
                seconds=min(2 ** max(1, int(row.attempts)), 60 * 60)
            )

    @staticmethod
    def _finish(row: AppPushDelivery, state: str, reason: str = "") -> None:
        row.state = state
        row.error_code = reason[:64] or None
        row.lease_token = None
        row.lease_until = None
        row.updated_at = _utc_now()

    async def _load_context(
        self,
        delivery: ClaimedAppDelivery,
    ) -> tuple[AppPushDevice | None, Any | None]:
        async with self.session_factory() as session:
            device = (
                await session.execute(
                    select(AppPushDevice).where(AppPushDevice.id == delivery.device_id)
                )
            ).scalar_one_or_none()
            user = await user_dal.get_user_by_id(session, int(delivery.user_id))
            return device, user

    async def _retry_or_fail(self, delivery: ClaimedAppDelivery, reason: str) -> None:
        if delivery.attempts >= delivery.max_attempts:
            await self.store.mark_failed(delivery.id, delivery.lease_token, reason)
            return
        await self.store.reschedule(
            delivery.id,
            delivery.lease_token,
            attempts=delivery.attempts,
        )


class _PayloadView:
    def __init__(
        self,
        *,
        id: str,
        user_id: int,
        occurrence_id: str | None,
        broadcast_id: int | None,
        category: str,
        event_type: str,
        title: str,
        body: str,
        route: str,
        tag: str | None,
    ) -> None:
        self.id = id
        self.user_id = user_id
        self.occurrence_id = occurrence_id
        self.broadcast_id = broadcast_id
        self.category = category
        self.event_type = event_type
        self.title = title
        self.body = body
        self.route = route
        self.tag = tag


__all__ = ["POLL_INTERVAL_SECONDS", "AppPushDeliveryWorker", "AppPushSender"]
