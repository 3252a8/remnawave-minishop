"""Core notification-channel provider backed by durable native App Push deliveries."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import sessionmaker

from bot.services.notification_channels import (
    ChannelOutcomeStatus,
    NotificationChannelOutcome,
    NotificationOccurrence,
)
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    push_notifications_allowed,
    push_notifications_selected,
)

from .payload import (
    event_type_for,
    normalize_app_push_route,
    payload_varies_without_credentials,
    priority_for,
    push_tag_for,
    sanitize_app_push_content,
)
from .store import AppPushStore

logger = logging.getLogger(__name__)

PUSH_CHANNEL_NAME = "push"
APP_PUSH_PROVIDER_NAMESPACE = "app"


def app_push_configured(settings: Any) -> bool:
    try:
        return bool(getattr(settings, "app_push_configured", False))
    except Exception:
        return False


def app_push_transports(settings: Any) -> tuple[str, ...]:
    try:
        raw = getattr(settings, "app_push_transports", None)
        if raw is not None:
            return tuple(str(item) for item in raw if str(item))
    except Exception:
        return ()
    return ("fcm",) if app_push_configured(settings) else ()


class AppPushChannelProvider:
    """Persist a notification for each active native app device; the worker sends it."""

    name = PUSH_CHANNEL_NAME
    provider_namespace = APP_PUSH_PROVIDER_NAMESPACE

    def __init__(self, settings: Any, session_factory: sessionmaker) -> None:
        self.settings = settings
        self.store = AppPushStore(settings, session_factory)

    def is_configured(self, settings: Any) -> bool:
        return app_push_configured(settings)

    def destinations_for_user(self, settings: Any, user: Any) -> tuple[str, ...]:
        """Compatibility fallback; fan-out uses ``resolve_destinations``."""

        del settings, user
        return ()

    async def resolve_destinations(
        self,
        settings: Any,
        user: Any,
        *,
        category: UserNotificationCategory | None = None,
    ) -> tuple[str, ...]:
        user_id = int(getattr(user, "user_id", 0) or 0)
        if user_id <= 0:
            return ()
        if not push_notifications_allowed(user, category):
            return ()
        transports = app_push_transports(settings)
        if not transports:
            return ()
        try:
            rows = await self.store.list_active_devices(user_id, transports=transports)
        except Exception:
            logger.exception("Failed to load App Push devices for user %s.", user_id)
            return ()
        return tuple(str(row.id) for row in rows if row.id)

    async def deliver(
        self,
        *,
        settings: Any,
        user: Any,
        occurrence: NotificationOccurrence,
        destination: str,
    ) -> NotificationChannelOutcome:
        channel = PUSH_CHANNEL_NAME
        user_id = int(getattr(user, "user_id", 0) or 0)
        if user_id <= 0 or int(occurrence.user_id or 0) != user_id:
            return _outcome(channel, destination, ChannelOutcomeStatus.SKIPPED, "user_mismatch")
        if occurrence.sensitive or occurrence.admin_only:
            return _outcome(channel, destination, ChannelOutcomeStatus.SKIPPED, "ineligible")
        if not push_notifications_selected(settings, occurrence.category):
            return _outcome(channel, destination, ChannelOutcomeStatus.SKIPPED, "provider_disabled")
        if not push_notifications_allowed(user, occurrence.category):
            return _outcome(
                channel,
                destination,
                ChannelOutcomeStatus.SKIPPED,
                "preference_disabled",
            )
        if not app_push_configured(settings):
            return _outcome(channel, destination, ChannelOutcomeStatus.SKIPPED, "not_configured")

        try:
            device = await self.store.find_device_by_id(str(destination))
        except Exception:
            logger.exception(
                "Failed to load App Push device for user %s occurrence %s.",
                user_id,
                occurrence.occurrence_id,
            )
            return _outcome(channel, destination, ChannelOutcomeStatus.FAILED, "storage_error")
        if device is None or int(device.user_id) != user_id or device.revoked_at is not None:
            return _outcome(channel, destination, ChannelOutcomeStatus.SKIPPED, "device_revoked")
        if str(device.transport or "") not in app_push_transports(settings):
            return _outcome(
                channel, destination, ChannelOutcomeStatus.SKIPPED, "transport_unavailable"
            )

        fallback_title = str(getattr(settings, "WEBAPP_TITLE", "") or "")
        title, body = sanitize_app_push_content(
            occurrence.push_title,
            occurrence.push_body,
            fallback_title=fallback_title,
        )
        route = normalize_app_push_route(occurrence.push_url, settings)
        if not payload_varies_without_credentials({"title": title, "body": body, "route": route}):
            return _outcome(channel, destination, ChannelOutcomeStatus.SKIPPED, "sensitive_content")

        category_value = occurrence.category.value
        event_type = event_type_for(occurrence.occurrence_id, occurrence.event_type)
        priority = priority_for(category_value, event_type)
        try:
            queued = await self.store.enqueue_notification(
                user_id=user_id,
                device_id=str(device.id),
                occurrence_id=occurrence.occurrence_id,
                category=category_value,
                event_type=event_type,
                title=title,
                body=body,
                route=route,
                tag=push_tag_for(occurrence.occurrence_id),
                priority=priority,
                now=datetime.now(UTC),
            )
        except Exception:
            logger.exception(
                "Failed to enqueue App Push delivery for user %s occurrence %s.",
                user_id,
                occurrence.occurrence_id,
            )
            return _outcome(channel, destination, ChannelOutcomeStatus.FAILED, "storage_error")
        return _outcome(
            channel,
            destination,
            ChannelOutcomeStatus.SENT,
            "queued" if queued else "duplicate",
        )


def _outcome(
    channel: str,
    destination: str,
    status: ChannelOutcomeStatus,
    reason: str,
) -> NotificationChannelOutcome:
    return NotificationChannelOutcome(
        channel=channel,
        destination=destination,
        status=status,
        reason=reason,
    )


__all__ = [
    "APP_PUSH_PROVIDER_NAMESPACE",
    "PUSH_CHANNEL_NAME",
    "AppPushChannelProvider",
    "app_push_configured",
    "app_push_transports",
]
