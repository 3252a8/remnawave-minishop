"""Core contract for extensible user notification channels.

This module owns the provider registry, composite namespaced push routing,
and Redis/in-process delivery deduplication for user notification channels
(Telegram, email, Native Push, and Web Push). Eligibility, priority order
(``native_push → web_push → telegram → email``), category toggles, ban
handling, and user opt-in policy live in
:mod:`bot.services.user_notification_policy`.
"""

from __future__ import annotations

import inspect
import logging
import time
from collections import OrderedDict
from typing import Any

from bot.infra.redis import get_redis, redis_key
from bot.services.notification_channel_types import (
    ChannelOutcomeStatus,
    NotificationChannel,
    NotificationChannelOutcome,
    NotificationChannelProvider,
    NotificationDeliveryClaim,
    NotificationIntent,
    NotificationOccurrence,
    occurrence_id_for,
    parse_notification_channel,
    plaintext_for_push,
)
from bot.services.user_notification_policy import (
    PUSH_NAMESPACE_TO_CHANNEL,
    UserNotificationCategory,
    push_notifications_allowed,
    push_notifications_master_enabled,
    push_notifications_selected,
    user_notifications_blocked,
)

logger = logging.getLogger(__name__)


class CompositeNotificationChannelProvider:
    """Compose multiple namespaced providers under one logical channel.

    Each child provider is keyed by a short namespace (for example ``"app"``
    for native mobile/desktop App Push and ``"web"`` for browser Web Push).
    Destinations are namespaced as ``"<namespace>:<destination>"`` so Redis
    delivery deduplication keeps transports independent.
    """

    def __init__(
        self,
        name: str,
        providers: dict[str, NotificationChannelProvider] | None = None,
    ) -> None:
        self.name = str(name).strip().lower()
        self._providers: dict[str, NotificationChannelProvider] = dict(providers or {})

    def with_provider(
        self,
        namespace: str,
        provider: NotificationChannelProvider,
    ) -> CompositeNotificationChannelProvider:
        updated = dict(self._providers)
        updated[namespace] = provider
        return CompositeNotificationChannelProvider(self.name, updated)

    def without_provider(
        self,
        namespace: str,
    ) -> tuple[CompositeNotificationChannelProvider, bool]:
        if namespace not in self._providers:
            return self, False
        updated = dict(self._providers)
        updated.pop(namespace, None)
        return CompositeNotificationChannelProvider(self.name, updated), True

    def providers(self) -> dict[str, NotificationChannelProvider]:
        return dict(self._providers)

    def is_empty(self) -> bool:
        return not self._providers

    def is_configured(self, settings: Any) -> bool:
        for namespace, provider in self._providers.items():
            try:
                if provider.is_configured(settings):
                    return True
            except Exception:
                logger.exception(
                    "Notification channel provider %s/%s configuration check failed.",
                    self.name,
                    namespace,
                )
        return False

    def destinations_for_user(self, settings: Any, user: Any) -> tuple[str, ...]:
        destinations: list[str] = []
        for namespace, provider in self._providers.items():
            try:
                if not provider.is_configured(settings):
                    continue
                raw = provider.destinations_for_user(settings, user) or ()
            except Exception:
                logger.exception(
                    "Notification channel provider %s/%s destination lookup failed.",
                    self.name,
                    namespace,
                )
                continue
            for destination in raw:
                cleaned = str(destination or "").strip()
                if cleaned:
                    destinations.append(f"{namespace}:{cleaned}")
        return tuple(destinations)

    async def resolve_destinations(
        self,
        settings: Any,
        user: Any,
        *,
        category: UserNotificationCategory | None = None,
        namespaces: set[str] | None = None,
    ) -> tuple[str, ...]:
        destinations: list[str] = []
        for namespace, provider in self._providers.items():
            if namespaces is not None and namespace not in namespaces:
                continue
            try:
                if not provider.is_configured(settings):
                    continue
                raw = await resolve_channel_destinations(
                    provider,
                    settings,
                    user,
                    category=category,
                )
            except Exception:
                logger.exception(
                    "Notification channel provider %s/%s async destination lookup failed.",
                    self.name,
                    namespace,
                )
                continue
            for destination in raw:
                cleaned = str(destination or "").strip()
                if cleaned:
                    destinations.append(f"{namespace}:{cleaned}")
        return tuple(destinations)

    async def deliver(
        self,
        *,
        settings: Any,
        user: Any,
        occurrence: NotificationOccurrence,
        destination: str,
    ) -> NotificationChannelOutcome:
        if ":" not in destination:
            return _skipped(self.name, destination, "provider_absent")
        namespace, raw_destination = destination.split(":", 1)
        provider = self._providers.get(namespace)
        if provider is None:
            return _skipped(self.name, destination, "provider_absent")
        outcome = await provider.deliver(
            settings=settings,
            user=user,
            occurrence=occurrence,
            destination=raw_destination,
        )
        return NotificationChannelOutcome(
            channel=outcome.channel,
            destination=destination,
            status=outcome.status,
            reason=outcome.reason,
        )


_CHANNEL_PROVIDERS: dict[str, NotificationChannelProvider] = {}


def _provider_namespace(provider: Any, provider_key: str | None = None) -> str:
    raw = provider_key if provider_key is not None else getattr(provider, "provider_namespace", "")
    return str(raw or "").strip().lower()


def register_notification_channel_provider(
    provider: NotificationChannelProvider,
    *,
    provider_key: str | None = None,
) -> None:
    """Register (or replace) a provider for ``provider.name``.

    Providers declaring ``provider_namespace`` (or passed with
    ``provider_key``) are composed under a
    :class:`CompositeNotificationChannelProvider` with namespaced destinations
    so multiple transports (for example Web Push and native App Push) can
    coexist under ``NotificationChannel.PUSH``.
    """

    channel = parse_notification_channel(provider.name)
    if channel is None:
        raise ValueError(f"Cannot register provider for unknown channel {provider.name!r}")
    namespace = _provider_namespace(provider, provider_key)
    if not namespace:
        _CHANNEL_PROVIDERS[channel.value] = provider
        return
    existing = _CHANNEL_PROVIDERS.get(channel.value)
    if isinstance(existing, CompositeNotificationChannelProvider):
        _CHANNEL_PROVIDERS[channel.value] = existing.with_provider(namespace, provider)
        return
    composite = CompositeNotificationChannelProvider(channel.value)
    if existing is not None:
        existing_ns = _provider_namespace(existing) or "default"
        composite = composite.with_provider(existing_ns, existing)
    _CHANNEL_PROVIDERS[channel.value] = composite.with_provider(namespace, provider)


def unregister_notification_channel_provider(
    name: Any,
    *,
    provider_key: str | None = None,
) -> bool:
    """Remove a registered provider (or one namespaced member)."""

    channel = parse_notification_channel(name)
    if channel is None:
        return False
    if provider_key is not None:
        namespace = str(provider_key or "").strip().lower()
        existing = _CHANNEL_PROVIDERS.get(channel.value)
        if not isinstance(existing, CompositeNotificationChannelProvider):
            return False
        updated, removed = existing.without_provider(namespace)
        if not removed:
            return False
        if updated.is_empty():
            _CHANNEL_PROVIDERS.pop(channel.value, None)
        else:
            _CHANNEL_PROVIDERS[channel.value] = updated
        return True
    return _CHANNEL_PROVIDERS.pop(channel.value, None) is not None


def get_notification_channel_provider(name: Any) -> NotificationChannelProvider | None:
    """Return the provider for a channel, or ``None`` when absent/unknown."""

    channel = parse_notification_channel(name)
    if channel is None:
        return None
    return _CHANNEL_PROVIDERS.get(channel.value)


def get_notification_channel_providers(name: Any) -> tuple[NotificationChannelProvider, ...]:
    """Return all registered providers for a channel."""

    provider = get_notification_channel_provider(name)
    if provider is None:
        return ()
    if isinstance(provider, CompositeNotificationChannelProvider):
        return tuple(provider.providers().values())
    return (provider,)


def registered_notification_channel_names() -> tuple[str, ...]:
    return tuple(sorted(_CHANNEL_PROVIDERS))


def _accepts_keyword(fn: Any, keyword: str) -> bool:
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    if keyword in params:
        return True
    return any(param.kind == inspect.Parameter.VAR_KEYWORD for param in params.values())


async def resolve_channel_destinations(
    provider: NotificationChannelProvider,
    settings: Any,
    user: Any,
    *,
    category: UserNotificationCategory | None = None,
) -> tuple[str, ...]:
    """Resolve a provider's destinations asynchronously when it supports it.

    The base protocol keeps ``destinations_for_user`` synchronous for
    compatibility. Providers whose destinations live in the database (Web Push
    subscriptions, native App Push devices) implement an additive
    ``resolve_destinations`` coroutine; callers must use this helper so every
    dispatch path resolves the same set.
    """

    resolver = getattr(provider, "resolve_destinations", None)
    if callable(resolver):
        if category is not None and _accepts_keyword(resolver, "category"):
            resolved = await resolver(settings, user, category=category)
        else:
            resolved = await resolver(settings, user)
        return tuple(resolved or ())
    return tuple(provider.destinations_for_user(settings, user) or ())


def _push_provider_for_namespace(namespace: str) -> NotificationChannelProvider | None:
    target = str(namespace or "").strip().lower()
    provider = get_notification_channel_provider(NotificationChannel.PUSH)
    if provider is None:
        return None
    if isinstance(provider, CompositeNotificationChannelProvider):
        return provider.providers().get(target)
    provider_ns = _provider_namespace(provider)
    if provider_ns == target:
        return provider
    # Un-namespaced custom/test push providers resolve under the web_push slot.
    if not provider_ns and target == "web":
        return provider
    return None


def push_provider_available(settings: Any) -> bool:
    """Whether any push provider is registered and configured to deliver."""

    provider = get_notification_channel_provider(NotificationChannel.PUSH)
    if provider is None:
        return False
    try:
        return bool(provider.is_configured(settings))
    except Exception:
        logger.exception("Push provider availability check failed.")
        return False


def sync_push_namespace_available(settings: Any, user: Any, namespace: str) -> bool:
    """Synchronous destination availability check for one push namespace.

    Returns ``True`` only when a provider for ``namespace`` is configured and
    exposes at least one synchronous destination for ``user``. DB-backed
    providers return ``()`` from ``destinations_for_user`` and are resolved via
    :func:`push_namespace_has_destinations`.
    """

    provider = _push_provider_for_namespace(namespace)
    if provider is None:
        return False
    try:
        if not provider.is_configured(settings):
            return False
        destinations = provider.destinations_for_user(settings, user) or ()
    except Exception:
        logger.exception("Sync push availability check failed for namespace %s.", namespace)
        return False
    return any(str(dest or "").strip() for dest in destinations)


async def push_namespace_has_destinations(
    settings: Any,
    user: Any,
    namespace: str,
    *,
    category: UserNotificationCategory | None = None,
) -> bool:
    """Whether ``user`` currently has at least one active push destination in ``namespace``."""

    provider = _push_provider_for_namespace(namespace)
    if provider is None:
        return False
    try:
        if not provider.is_configured(settings):
            return False
        destinations = await resolve_channel_destinations(
            provider,
            settings,
            user,
            category=category,
        )
    except Exception:
        logger.exception("Async push availability check failed for namespace %s.", namespace)
        return False
    return any(str(dest or "").strip() for dest in destinations)


_NOTIFICATION_DELIVERY_TTL_SECONDS = 24 * 60 * 60
_NOTIFICATION_IN_PROGRESS_TTL_SECONDS = 5 * 60
_NOTIFICATION_DELIVERY_DONE_VALUE = "done"
_NOTIFICATION_DELIVERY_IN_PROGRESS_VALUE = "in-progress"
_NOTIFICATION_DELIVERY_CACHE_MAX = 4096

_notification_delivery_cache: OrderedDict[str, tuple[str, float]] = OrderedDict()


def _notification_delivery_cache_key(
    settings: Any,
    occurrence_id: str,
    channel: str,
    destination: str,
) -> str:
    return redis_key(settings, "notification-delivery", occurrence_id, channel, destination)


def _claim_local_notification_delivery(cache_key: str, ttl_seconds: int) -> bool:
    now = time.monotonic()
    for key, (_state, expires_at) in list(_notification_delivery_cache.items()):
        if expires_at <= now:
            _notification_delivery_cache.pop(key, None)
    if cache_key in _notification_delivery_cache:
        _notification_delivery_cache.move_to_end(cache_key)
        return False
    _notification_delivery_cache[cache_key] = (
        _NOTIFICATION_DELIVERY_IN_PROGRESS_VALUE,
        now + max(1, int(ttl_seconds)),
    )
    while len(_notification_delivery_cache) > _NOTIFICATION_DELIVERY_CACHE_MAX:
        _notification_delivery_cache.popitem(last=False)
    return True


def _peek_local_notification_delivery(cache_key: str) -> str | None:
    now = time.monotonic()
    entry = _notification_delivery_cache.get(cache_key)
    if entry is None:
        return None
    state, expires_at = entry
    if expires_at <= now:
        _notification_delivery_cache.pop(cache_key, None)
        return None
    _notification_delivery_cache.move_to_end(cache_key)
    return state


def _complete_local_notification_delivery(cache_key: str, ttl_seconds: int) -> None:
    now = time.monotonic()
    _notification_delivery_cache[cache_key] = (
        _NOTIFICATION_DELIVERY_DONE_VALUE,
        now + max(1, int(ttl_seconds)),
    )
    _notification_delivery_cache.move_to_end(cache_key)
    while len(_notification_delivery_cache) > _NOTIFICATION_DELIVERY_CACHE_MAX:
        _notification_delivery_cache.popitem(last=False)


def _refresh_local_notification_delivery(cache_key: str, ttl_seconds: int) -> None:
    """Mirror a remotely observed in-progress lock without completing it."""

    now = time.monotonic()
    _notification_delivery_cache[cache_key] = (
        _NOTIFICATION_DELIVERY_IN_PROGRESS_VALUE,
        now + max(1, int(ttl_seconds)),
    )
    _notification_delivery_cache.move_to_end(cache_key)
    while len(_notification_delivery_cache) > _NOTIFICATION_DELIVERY_CACHE_MAX:
        _notification_delivery_cache.popitem(last=False)


async def _read_remote_delivery_state(
    redis: Any,
    cache_key: str,
) -> tuple[str | None, int | None]:
    """Return the shared ``(value, remaining_ttl_seconds)`` for a delivery key.

    Unknown/unreadable remotes report ``(None, None)`` so the caller treats
    the contention as a retryable in-progress lock, never as completion.
    """

    value: str | None = None
    remaining: int | None = None
    getter = getattr(redis, "get", None)
    if callable(getter):
        try:
            raw = await getter(cache_key)
        except Exception:
            logger.warning("Notification delivery dedupe read failed for %s.", cache_key)
            return None, None
        if raw is not None:
            value = raw.decode() if isinstance(raw, bytes) else str(raw)
    ttl_fn = getattr(redis, "ttl", None)
    if callable(ttl_fn):
        try:
            ttl_raw = await ttl_fn(cache_key)
        except Exception:
            logger.warning("Notification delivery dedupe TTL read failed for %s.", cache_key)
        else:
            try:
                ttl_seconds = int(ttl_raw)
            except (TypeError, ValueError):
                ttl_seconds = None
            if ttl_seconds is not None and ttl_seconds >= 0:
                remaining = ttl_seconds
    return value, remaining


async def try_claim_notification_delivery(
    settings: Any,
    occurrence_id: str,
    channel: str,
    destination: str,
    *,
    ttl_seconds: int = _NOTIFICATION_DELIVERY_TTL_SECONDS,
) -> NotificationDeliveryClaim:
    """Claim one occurrence/channel/destination delivery (backend+worker safe)."""

    ttl = max(1, int(ttl_seconds))
    lock_ttl = max(1, min(ttl, _NOTIFICATION_IN_PROGRESS_TTL_SECONDS))
    cache_key = _notification_delivery_cache_key(settings, occurrence_id, channel, destination)
    local_state = _peek_local_notification_delivery(cache_key)
    if local_state == _NOTIFICATION_DELIVERY_DONE_VALUE:
        try:
            redis = await get_redis(settings)
        except Exception:
            redis = None
        if redis is not None:
            try:
                await redis.set(
                    cache_key,
                    _NOTIFICATION_DELIVERY_DONE_VALUE,
                    nx=True,
                    ex=ttl,
                )
            except Exception:
                logger.warning(
                    "Notification delivery dedupe reconciliation failed for %s.", cache_key
                )
        logger.info(
            "Skipping duplicate %s delivery for occurrence %s destination %s.",
            channel,
            occurrence_id,
            destination,
        )
        return NotificationDeliveryClaim.COMPLETED
    if local_state == _NOTIFICATION_DELIVERY_IN_PROGRESS_VALUE:
        logger.info(
            "Skipping in-progress %s delivery for occurrence %s destination %s.",
            channel,
            occurrence_id,
            destination,
        )
        return NotificationDeliveryClaim.IN_PROGRESS
    try:
        redis = await get_redis(settings)
    except Exception as exc:
        logger.warning("Notification delivery dedupe fell back to process memory: %s", exc)
        redis = None
    if redis is not None:
        try:
            claimed = await redis.set(
                cache_key,
                _NOTIFICATION_DELIVERY_IN_PROGRESS_VALUE,
                nx=True,
                ex=lock_ttl,
            )
        except Exception as exc:
            logger.warning("Notification delivery Redis dedupe failed, using memory: %s", exc)
        else:
            if claimed:
                _claim_local_notification_delivery(cache_key, lock_ttl)
                return NotificationDeliveryClaim.ACQUIRED
            remote_value, remote_ttl = await _read_remote_delivery_state(redis, cache_key)
            if remote_value == _NOTIFICATION_DELIVERY_DONE_VALUE:
                completed_ttl = max(1, min(ttl, remote_ttl)) if remote_ttl is not None else ttl
                _complete_local_notification_delivery(cache_key, completed_ttl)
                logger.info(
                    "Skipping duplicate %s delivery for occurrence %s destination %s.",
                    channel,
                    occurrence_id,
                    destination,
                )
                return NotificationDeliveryClaim.COMPLETED
            in_progress_ttl = (
                max(1, min(lock_ttl, remote_ttl)) if remote_ttl is not None else lock_ttl
            )
            _refresh_local_notification_delivery(cache_key, in_progress_ttl)
            logger.info(
                "Skipping in-progress %s delivery for occurrence %s destination %s.",
                channel,
                occurrence_id,
                destination,
            )
            return NotificationDeliveryClaim.IN_PROGRESS
    claimed_local = _claim_local_notification_delivery(cache_key, lock_ttl)
    if not claimed_local:
        logger.info(
            "Skipping duplicate in-process %s delivery for occurrence %s destination %s.",
            channel,
            occurrence_id,
            destination,
        )
        return NotificationDeliveryClaim.IN_PROGRESS
    return NotificationDeliveryClaim.ACQUIRED


async def claim_notification_delivery(
    settings: Any,
    occurrence_id: str,
    channel: str,
    destination: str,
    *,
    ttl_seconds: int = _NOTIFICATION_DELIVERY_TTL_SECONDS,
) -> bool:
    """Claim one occurrence/channel/destination delivery (backend+worker safe)."""

    claim = await try_claim_notification_delivery(
        settings,
        occurrence_id,
        channel,
        destination,
        ttl_seconds=ttl_seconds,
    )
    return claim == NotificationDeliveryClaim.ACQUIRED


async def complete_notification_delivery(
    settings: Any,
    occurrence_id: str,
    channel: str,
    destination: str,
    *,
    ttl_seconds: int = _NOTIFICATION_DELIVERY_TTL_SECONDS,
) -> None:
    """Mark one claimed delivery complete (long-lived duplicate suppression)."""

    ttl = max(1, int(ttl_seconds))
    cache_key = _notification_delivery_cache_key(settings, occurrence_id, channel, destination)
    try:
        redis = await get_redis(settings)
    except Exception:
        redis = None
    if redis is not None:
        try:
            await redis.set(
                cache_key,
                _NOTIFICATION_DELIVERY_DONE_VALUE,
                ex=ttl,
            )
        except Exception:
            logger.exception(
                "Failed to record %s delivery completion for occurrence %s.",
                channel,
                occurrence_id,
            )
    _complete_local_notification_delivery(cache_key, ttl)


async def release_notification_delivery(
    settings: Any,
    occurrence_id: str,
    channel: str,
    destination: str,
) -> None:
    """Release a claim so a failed destination delivery can be retried."""

    cache_key = _notification_delivery_cache_key(settings, occurrence_id, channel, destination)
    try:
        redis = await get_redis(settings)
    except Exception:
        redis = None
    if redis is not None:
        try:
            await redis.delete(cache_key)
        except Exception:
            logger.exception(
                "Failed to release %s delivery claim for occurrence %s.",
                channel,
                occurrence_id,
            )
    _notification_delivery_cache.pop(cache_key, None)


def _skipped(channel: str, destination: str, reason: str) -> NotificationChannelOutcome:
    return NotificationChannelOutcome(
        channel=channel,
        destination=destination,
        status=ChannelOutcomeStatus.SKIPPED,
        reason=reason,
    )


def _permitted_composite_namespaces(
    provider: CompositeNotificationChannelProvider,
    settings: Any,
    category: UserNotificationCategory,
    *,
    allowed_namespaces: tuple[str, ...] | None,
    enforce_category_selection: bool,
) -> set[str]:
    if allowed_namespaces is not None:
        return {str(ns).strip().lower() for ns in allowed_namespaces if str(ns or "").strip()}
    permitted: set[str] = set()
    for namespace in provider.providers():
        if not enforce_category_selection:
            permitted.add(namespace)
            continue
        policy_channel = PUSH_NAMESPACE_TO_CHANNEL.get(namespace)
        if policy_channel is None or push_notifications_selected(
            settings,
            category,
            channel=policy_channel,
        ):
            permitted.add(namespace)
    return permitted


async def fanout_push_occurrence(
    *,
    settings: Any,
    user: Any,
    occurrence: NotificationOccurrence,
    provider: NotificationChannelProvider | None = None,
    allowed_namespaces: tuple[str, ...] | None = None,
    enforce_category_selection: bool = True,
) -> list[NotificationChannelOutcome]:
    """Dispatch one occurrence to permitted subscribed push destinations.

    Never raises: per-destination failures are reported as ``failed``
    outcomes and never suppress other destinations. When ``allowed_namespaces``
    is provided (for example ``plan.push_namespaces`` from the priority-order
    delivery plan), only those namespaces are targeted.
    """

    channel = NotificationChannel.PUSH.value
    try:
        expected_user_id = int(getattr(user, "user_id", 0) or 0)
    except (TypeError, ValueError):
        return [_skipped(channel, "", "unknown_user")]
    if int(occurrence.user_id or 0) != expected_user_id or expected_user_id <= 0:
        return [_skipped(channel, "", "user_mismatch")]

    if user_notifications_blocked(user):
        return [_skipped(channel, "", "banned")]
    if occurrence.sensitive:
        return [_skipped(channel, "", "sensitive_content")]
    if occurrence.admin_only:
        return [_skipped(channel, "", "admin_only")]
    if not push_notifications_master_enabled(settings):
        return [_skipped(channel, "", "channel_disabled")]
    if enforce_category_selection and not push_notifications_selected(
        settings, occurrence.category
    ):
        return [_skipped(channel, "", "channel_disabled")]
    if allowed_namespaces is not None and not allowed_namespaces:
        return [_skipped(channel, "", "channel_disabled")]
    if not push_notifications_allowed(user, occurrence.category):
        return [_skipped(channel, "", "user_opted_out")]

    active_provider = provider
    if active_provider is None:
        active_provider = get_notification_channel_provider(NotificationChannel.PUSH)
    if active_provider is None:
        return [_skipped(channel, "", "provider_absent")]
    try:
        configured = bool(active_provider.is_configured(settings))
    except Exception:
        logger.exception("Push provider configuration check failed.")
        return [_skipped(channel, "", "provider_error")]
    if not configured:
        return [_skipped(channel, "", "provider_not_configured")]

    try:
        if isinstance(active_provider, CompositeNotificationChannelProvider):
            permitted = _permitted_composite_namespaces(
                active_provider,
                settings,
                occurrence.category,
                allowed_namespaces=allowed_namespaces,
                enforce_category_selection=enforce_category_selection,
            )
            if not permitted:
                return [_skipped(channel, "", "channel_disabled")]
            destinations = await active_provider.resolve_destinations(
                settings,
                user,
                category=occurrence.category,
                namespaces=permitted,
            )
        else:
            provider_ns = _provider_namespace(active_provider)
            if allowed_namespaces is not None and provider_ns:
                allowed_set = {
                    str(ns).strip().lower() for ns in allowed_namespaces if str(ns or "").strip()
                }
                if provider_ns not in allowed_set:
                    return [_skipped(channel, "", "channel_disabled")]
            elif (
                enforce_category_selection
                and provider_ns in PUSH_NAMESPACE_TO_CHANNEL
                and not push_notifications_selected(
                    settings,
                    occurrence.category,
                    channel=PUSH_NAMESPACE_TO_CHANNEL[provider_ns],
                )
            ):
                return [_skipped(channel, "", "channel_disabled")]
            destinations = await resolve_channel_destinations(
                active_provider,
                settings,
                user,
                category=occurrence.category,
            )
    except Exception:
        logger.exception("Push provider destination lookup failed.")
        return [_skipped(channel, "", "destinations_error")]
    destinations = tuple(
        str(destination).strip() for destination in destinations if str(destination or "").strip()
    )
    if not destinations:
        return [_skipped(channel, "", "no_destinations")]

    outcomes: list[NotificationChannelOutcome] = []
    for destination in destinations:
        claim = await try_claim_notification_delivery(
            settings,
            occurrence.occurrence_id,
            channel,
            destination,
            ttl_seconds=occurrence.dedupe_ttl_seconds,
        )
        if claim != NotificationDeliveryClaim.ACQUIRED:
            reason = "duplicate" if claim == NotificationDeliveryClaim.COMPLETED else "in_progress"
            outcomes.append(_skipped(channel, destination, reason))
            continue
        try:
            outcome = await active_provider.deliver(
                settings=settings,
                user=user,
                occurrence=occurrence,
                destination=destination,
            )
        except Exception as exc:
            logger.exception(
                "Push delivery failed for occurrence %s destination %s.",
                occurrence.occurrence_id,
                destination,
            )
            await release_notification_delivery(
                settings, occurrence.occurrence_id, channel, destination
            )
            outcomes.append(
                NotificationChannelOutcome(
                    channel=channel,
                    destination=destination,
                    status=ChannelOutcomeStatus.FAILED,
                    reason=f"delivery_error:{type(exc).__name__}",
                )
            )
            continue
        if outcome.status == ChannelOutcomeStatus.FAILED:
            await release_notification_delivery(
                settings, occurrence.occurrence_id, channel, destination
            )
        else:
            await complete_notification_delivery(
                settings,
                occurrence.occurrence_id,
                channel,
                destination,
                ttl_seconds=occurrence.dedupe_ttl_seconds,
            )
        outcomes.append(outcome)
    return outcomes


__all__ = [
    "ChannelOutcomeStatus",
    "CompositeNotificationChannelProvider",
    "NotificationChannel",
    "NotificationChannelOutcome",
    "NotificationChannelProvider",
    "NotificationDeliveryClaim",
    "NotificationIntent",
    "NotificationOccurrence",
    "claim_notification_delivery",
    "complete_notification_delivery",
    "fanout_push_occurrence",
    "get_notification_channel_provider",
    "get_notification_channel_providers",
    "occurrence_id_for",
    "parse_notification_channel",
    "plaintext_for_push",
    "push_namespace_has_destinations",
    "push_provider_available",
    "register_notification_channel_provider",
    "registered_notification_channel_names",
    "release_notification_delivery",
    "resolve_channel_destinations",
    "sync_push_namespace_available",
    "try_claim_notification_delivery",
    "unregister_notification_channel_provider",
]
