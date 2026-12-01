"""Native App Push (``mobile_push``) delivery channel for admin broadcasts.

Registers alongside Web Push (``push``) with ``order = 35`` so admins can
target mobile/desktop app users independently and optionally filter by device
platform (``all``, ``android``, ``ios``, ``desktop``).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sqlalchemy import select

from bot.plugins.builtin.web_push.broadcast import split_broadcast_push_text
from bot.services.broadcast_channels import (
    BroadcastChannelDescriptor,
    BroadcastChannelDispatch,
    BroadcastChannelMessage,
    BroadcastChannelProvider,
    BroadcastDispatchContext,
    BroadcastRecipient,
)
from db.app_push_models import AppPushDevice
from db.models import User

from .payload import PUSH_BODY_MAX_LENGTH, PUSH_TITLE_MAX_LENGTH, normalize_app_push_route
from .provider import app_push_configured, app_push_transports
from .store import DESKTOP_PLATFORMS, AppPushStore

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.orm import sessionmaker

    from config.settings import Settings

logger = logging.getLogger(__name__)

MOBILE_PUSH_CHANNEL_NAME = "mobile_push"
MOBILE_PUSH_TEXT_MAX_LENGTH = PUSH_TITLE_MAX_LENGTH + PUSH_BODY_MAX_LENGTH
MOBILE_PUSH_PLATFORM_FILTERS = frozenset({"all", "android", "ios", "desktop"})

_BROADCAST_SESSION_FACTORY: sessionmaker | None = None


def configure_broadcast_session_factory(session_factory: sessionmaker) -> None:
    global _BROADCAST_SESSION_FACTORY
    _BROADCAST_SESSION_FACTORY = session_factory


def get_broadcast_session_factory() -> sessionmaker | None:
    return _BROADCAST_SESSION_FACTORY


def normalize_mobile_push_platform_filter(value: str | None) -> str:
    cleaned = str(value or "all").strip().lower() or "all"
    if cleaned not in MOBILE_PUSH_PLATFORM_FILTERS:
        raise ValueError(f"Unsupported mobile_push platform filter: {value!r}")
    return cleaned


def _platforms_for_filter(platform_filter: str) -> tuple[str, ...] | None:
    normalized = normalize_mobile_push_platform_filter(platform_filter)
    if normalized == "all":
        return None
    if normalized == "desktop":
        return tuple(sorted(DESKTOP_PLATFORMS))
    return (normalized,)


def mobile_push_click_route(message: BroadcastChannelMessage, settings: Settings) -> str:
    """Return the first URL button target normalized to a safe app route."""

    for button in message.buttons:
        if button.kind == "url":
            return normalize_app_push_route(button.url, settings)
    return "/"


class AppPushBroadcastChannelProvider(BroadcastChannelProvider):
    """Endpoint-level broadcast provider for native App Push devices."""

    name = MOBILE_PUSH_CHANNEL_NAME

    def __init__(self, settings: Settings, session_factory: sessionmaker) -> None:
        self.settings = settings
        self.session_factory = session_factory

    def describe(self, settings: Settings) -> BroadcastChannelDescriptor:
        enabled = bool(getattr(settings, "APP_PUSH_ENABLED", False))
        configured = app_push_configured(settings)
        kill_switch = bool(getattr(settings, "USER_NOTIFICATION_PUSH_ENABLED", True))
        if not enabled:
            reason = "app_push_disabled"
        elif not configured:
            reason = "app_push_not_configured"
        elif not kill_switch:
            reason = "user_notification_push_disabled"
        else:
            reason = ""
        return BroadcastChannelDescriptor(
            name=self.name,
            label_key="broadcast_channel_mobile_push",
            fallback_label="Mobile App Push",
            order=35,
            available=not reason,
            reason=reason,
            supports_html=False,
            supports_subject=False,
            supports_image=False,
            supports_buttons=True,
            max_text_length=MOBILE_PUSH_TEXT_MAX_LENGTH,
            supports_push_preview=True,
            destination_level="endpoint",
        )

    async def resolve_recipients(
        self,
        session: AsyncSession,
        *,
        user_ids: list[int],
        exclude_blocked_telegram: bool,
        platform: str | None = None,
    ) -> list[BroadcastRecipient]:
        del exclude_blocked_telegram
        if not user_ids:
            return []
        transports = app_push_transports(self.settings)
        if not transports:
            return []

        allowed_platforms = _platforms_for_filter(platform or "all")
        normalized_user_ids = [int(user_id) for user_id in dict.fromkeys(user_ids)]
        recipients: list[BroadcastRecipient] = []
        chunk_size = 900
        for start in range(0, len(normalized_user_ids), chunk_size):
            chunk = normalized_user_ids[start : start + chunk_size]
            conditions = [
                AppPushDevice.user_id.in_(chunk),
                AppPushDevice.revoked_at.is_(None),
                AppPushDevice.transport.in_(transports),
                User.is_banned.is_(False),
                User.push_notifications_enabled.is_(True),
                User.marketing_notifications_push_enabled.is_(True),
            ]
            if allowed_platforms is not None:
                conditions.append(AppPushDevice.platform.in_(allowed_platforms))
            rows = (
                await session.execute(
                    select(
                        AppPushDevice.id,
                        AppPushDevice.user_id,
                        User.language_code,
                        User.is_banned,
                        User.push_notifications_enabled,
                        User.marketing_notifications_push_enabled,
                    )
                    .join(User, User.user_id == AppPushDevice.user_id)
                    .where(*conditions)
                    .order_by(AppPushDevice.user_id, AppPushDevice.id)
                )
            ).all()
            for (
                device_id,
                user_id,
                language_code,
                is_banned,
                push_enabled,
                marketing_push_enabled,
            ) in rows:
                if bool(is_banned) or not bool(push_enabled) or not bool(marketing_push_enabled):
                    continue
                recipients.append(
                    BroadcastRecipient(
                        user_id=int(user_id),
                        destination=str(device_id),
                        destination_key=str(device_id),
                        language_code=str(language_code) if language_code else None,
                    )
                )
        recipients.sort(key=lambda recipient: (recipient.user_id, recipient.destination_key))
        return recipients

    async def dispatch(self, context: BroadcastDispatchContext) -> BroadcastChannelDispatch:
        store = AppPushStore(context.settings, context.session_factory)
        fallback_title = str(context.settings.WEBAPP_TITLE or "")
        broadcast_id = int(context.broadcast.broadcast_id)
        queued = 0
        failed = 0
        seen_deliveries: set[int] = set()

        for message in context.messages:
            if message.delivery_id in seen_deliveries:
                continue
            seen_deliveries.add(message.delivery_id)
            title, body = split_broadcast_push_text(message.text, fallback_title)
            route = mobile_push_click_route(message, context.settings)
            try:
                await store.enqueue_broadcast_push(
                    broadcast_id=broadcast_id,
                    broadcast_delivery_id=message.delivery_id,
                    user_id=message.user_id,
                    device_id=message.destination,
                    title=title,
                    body=body,
                    route=route,
                )
            except Exception:
                logger.exception(
                    "Failed to enqueue App Push broadcast delivery %s.",
                    message.delivery_id,
                )
                failed += 1
                try:
                    await store.record_broadcast_failure(
                        broadcast_id=broadcast_id,
                        broadcast_delivery_id=message.delivery_id,
                        user_id=message.user_id,
                        error_code="enqueue_failed",
                    )
                except Exception:
                    logger.exception(
                        "Failed to persist enqueue failure for App Push broadcast delivery %s.",
                        message.delivery_id,
                    )
                try:
                    await context.on_result(message.delivery_id, False, "enqueue_failed")
                except Exception:
                    logger.exception(
                        "Failed to record enqueue failure for App Push broadcast delivery %s.",
                        message.delivery_id,
                    )
                continue

            queued += 1
            try:
                await context.on_queued(message.delivery_id)
            except Exception:
                logger.exception(
                    "Failed to record queued App Push broadcast delivery %s.",
                    message.delivery_id,
                )

        return BroadcastChannelDispatch(queued=queued, failed=failed)


__all__ = [
    "MOBILE_PUSH_CHANNEL_NAME",
    "MOBILE_PUSH_PLATFORM_FILTERS",
    "MOBILE_PUSH_TEXT_MAX_LENGTH",
    "AppPushBroadcastChannelProvider",
    "configure_broadcast_session_factory",
    "get_broadcast_session_factory",
    "mobile_push_click_route",
    "normalize_mobile_push_platform_filter",
]
