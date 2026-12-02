"""Shared types and pure helpers for user notification channels."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from bot.services.user_notification_policy import UserNotificationCategory


class NotificationChannel(StrEnum):
    """Known user notification channels."""

    TELEGRAM = "telegram"
    EMAIL = "email"
    PUSH = "push"


class ChannelOutcomeStatus(StrEnum):
    """Delivery outcome for one channel/destination pair."""

    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class NotificationChannelOutcome:
    """Per-channel, per-destination outcome of one fan-out."""

    channel: str
    destination: str
    status: ChannelOutcomeStatus
    reason: str

    @property
    def delivered(self) -> bool:
        return self.status == ChannelOutcomeStatus.SENT


@dataclass(frozen=True)
class NotificationOccurrence:
    """One business occurrence dispatched with channel-appropriate content.

    ``occurrence_id`` is the stable idempotency identity shared by backend
    and worker (for example
    ``"subscription-notice:42:before_3d:1780272000"``, where the trailing part
    is the period identity so a renewed period redelivers anew). Push
    content is plain text plus an optional same-origin action URL; Telegram
    keeps its HTML message and keyboards, email keeps subject plus HTML body.
    """

    occurrence_id: str
    category: UserNotificationCategory
    user_id: int
    push_title: str = ""
    push_body: str = ""
    push_url: str | None = None
    event_type: str = ""
    sensitive: bool = False
    admin_only: bool = False
    dedupe_ttl_seconds: int = 24 * 60 * 60

    def __post_init__(self) -> None:
        if not str(self.occurrence_id or "").strip():
            raise ValueError("NotificationOccurrence requires a stable occurrence_id")


class NotificationChannelProvider(Protocol):
    """Transport interface registered for one notification channel.

    Implemented by Core for built-in transports and by plugins (for example
    the Web Push and App Push plugins) for additional ones.
    ``destinations_for_user`` must stay cheap. Authorization, endpoint
    ownership rechecks, and retry/backoff live in the provider.
    """

    @property
    def name(self) -> str:
        """Channel this provider delivers, for example ``"push"``."""
        ...

    def is_configured(self, settings: Any) -> bool:
        """Whether the provider has the credentials/config to deliver."""
        ...

    def destinations_for_user(self, settings: Any, user: Any) -> tuple[str, ...]:
        """Delivery destinations for a user (for push: subscribed devices)."""
        ...

    async def deliver(
        self,
        *,
        settings: Any,
        user: Any,
        occurrence: NotificationOccurrence,
        destination: str,
    ) -> NotificationChannelOutcome:
        """Deliver one occurrence to one destination and report the outcome."""
        ...


class NotificationDeliveryClaim(StrEnum):
    """Result of attempting one occurrence/channel/destination delivery.

    ``ACQUIRED`` means this caller holds the delivery and must proceed;
    ``IN_PROGRESS`` means another backend/worker holds the short-lived lock
    (retryable: this attempt skips but nothing is permanently suppressed);
    ``COMPLETED`` means the delivery already finished (duplicate).
    """

    ACQUIRED = "acquired"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


def parse_notification_channel(value: Any) -> NotificationChannel | None:
    """Resolve a channel name; unknown names resolve to ``None``.

    Unknown channels never fall through to another channel (in particular,
    never to email): callers must treat ``None`` as "no such channel".
    """

    if isinstance(value, NotificationChannel):
        return value
    try:
        return NotificationChannel(str(value or "").strip().lower())
    except ValueError:
        return None


_TAG_RE = re.compile(r"<[^>]*>")
_WHITESPACE_RE = re.compile(r"\s+")


def plaintext_for_push(value: Any, *, limit: int = 240) -> str:
    """Render channel-appropriate plain text for push from an HTML message."""

    text = _WHITESPACE_RE.sub(" ", html.unescape(_TAG_RE.sub("", str(value or "")))).strip()
    if limit > 0 and len(text) > limit:
        text = text[: max(0, limit - 1)].rstrip() + "…"
    return text


def occurrence_id_for(*parts: Any) -> str:
    """Build a stable occurrence identity from id parts (skips empties)."""

    cleaned = [str(part).strip() for part in parts if part is not None and str(part).strip()]
    if not cleaned:
        raise ValueError("occurrence_id_for requires at least one non-empty part")
    return ":".join(cleaned)


@dataclass(frozen=True)
class NotificationIntent:
    """Declarative intent for one occurrence across channels.

    Documents which channels an occurrence targets; unknown channels are kept
    as-is so dispatch can report them instead of falling through to email.
    """

    occurrence: NotificationOccurrence
    channels: tuple[str, ...] = field(
        default=(
            NotificationChannel.TELEGRAM.value,
            NotificationChannel.EMAIL.value,
            NotificationChannel.PUSH.value,
        )
    )

    def known_channels(self) -> tuple[NotificationChannel, ...]:
        return tuple(
            channel
            for channel in (parse_notification_channel(name) for name in self.channels)
            if channel is not None
        )

    def unknown_channels(self) -> tuple[str, ...]:
        return tuple(
            str(name) for name in self.channels if parse_notification_channel(name) is None
        )
