"""Shared priority-order channel policy for automatic user notifications."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from bot.services.telegram_notifications import (
    TELEGRAM_NOTIFICATIONS_BLOCKED,
    TELEGRAM_NOTIFICATIONS_NEEDS_START,
    normalize_telegram_notification_status,
)
from bot.services.user_notification_preferences import UserNotificationPreferences


class UserNotificationCategory(StrEnum):
    MARKETING = "marketing"
    PAYMENTS = "payments"
    SUBSCRIPTIONS = "subscriptions"
    TRAFFIC = "traffic"
    DEVICES = "devices"
    DEVICE_ACTIVITY = "device_activity"
    DEVICE_LIMIT = "device_limit"
    LIMITS = "limits"
    SUPPORT = "support"
    REFERRALS = "referrals"


NOTIFICATION_CHANNEL_PRIORITY: tuple[str, ...] = (
    "native_push",
    "web_push",
    "telegram",
    "email",
)
PUSH_NAMESPACE_TO_CHANNEL: dict[str, str] = {
    "app": "native_push",
    "web": "web_push",
}
CHANNEL_TO_PUSH_NAMESPACE: dict[str, str] = {
    "native_push": "app",
    "web_push": "web",
}


@dataclass(frozen=True)
class UserNotificationDeliveryPlan:
    telegram: bool = False
    email: bool = False
    native_push: bool = False
    web_push: bool = False

    @property
    def push(self) -> bool:
        return self.native_push or self.web_push

    @property
    def push_namespaces(self) -> tuple[str, ...]:
        namespaces: list[str] = []
        if self.native_push:
            namespaces.append("app")
        if self.web_push:
            namespaces.append("web")
        return tuple(namespaces)

    @property
    def selected_channel(self) -> str | None:
        if self.native_push:
            return "native_push"
        if self.web_push:
            return "web_push"
        if self.telegram:
            return "telegram"
        if self.email:
            return "email"
        return None

    @property
    def any_enabled(self) -> bool:
        return self.native_push or self.web_push or self.telegram or self.email


PUSH_NOTIFICATIONS_ENABLED_SETTING = "USER_NOTIFICATION_PUSH_ENABLED"


@dataclass(frozen=True)
class _CategorySettingKeys:
    native_push: str
    web_push: str
    telegram: str
    email: str


_CATEGORY_SETTING_KEYS: dict[UserNotificationCategory, _CategorySettingKeys] = {
    UserNotificationCategory.MARKETING: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_MARKETING_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_MARKETING_WEB_PUSH_ENABLED",
        telegram="USER_NOTIFICATION_MARKETING_TELEGRAM_ENABLED",
        email="USER_NOTIFICATION_MARKETING_EMAIL_ENABLED",
    ),
    UserNotificationCategory.PAYMENTS: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_PAYMENTS_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_PAYMENTS_WEB_PUSH_ENABLED",
        telegram="USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED",
        email="USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED",
    ),
    UserNotificationCategory.SUBSCRIPTIONS: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_SUBSCRIPTIONS_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_SUBSCRIPTIONS_WEB_PUSH_ENABLED",
        telegram="SUBSCRIPTION_NOTIFICATIONS_ENABLED",
        email="SUBSCRIPTION_EMAIL_NOTIFICATIONS_ENABLED",
    ),
    UserNotificationCategory.TRAFFIC: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_TRAFFIC_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_TRAFFIC_WEB_PUSH_ENABLED",
        telegram="USER_NOTIFICATION_TRAFFIC_TELEGRAM_ENABLED",
        email="USER_NOTIFICATION_TRAFFIC_EMAIL_ENABLED",
    ),
    UserNotificationCategory.DEVICES: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_DEVICES_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_DEVICES_WEB_PUSH_ENABLED",
        telegram="USER_NOTIFICATION_DEVICES_TELEGRAM_ENABLED",
        email="USER_NOTIFICATION_DEVICES_EMAIL_ENABLED",
    ),
    UserNotificationCategory.DEVICE_ACTIVITY: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_DEVICE_ACTIVITY_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_DEVICE_ACTIVITY_WEB_PUSH_ENABLED",
        telegram="USER_NOTIFICATION_DEVICE_ACTIVITY_TELEGRAM_ENABLED",
        email="USER_NOTIFICATION_DEVICE_ACTIVITY_EMAIL_ENABLED",
    ),
    UserNotificationCategory.DEVICE_LIMIT: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_DEVICE_LIMIT_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_DEVICE_LIMIT_WEB_PUSH_ENABLED",
        telegram="USER_NOTIFICATION_DEVICE_LIMIT_TELEGRAM_ENABLED",
        email="USER_NOTIFICATION_DEVICE_LIMIT_EMAIL_ENABLED",
    ),
    UserNotificationCategory.LIMITS: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_LIMITS_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_LIMITS_WEB_PUSH_ENABLED",
        telegram="TORRENT_BLOCKER_TELEGRAM_NOTIFICATIONS_ENABLED",
        email="TORRENT_BLOCKER_EMAIL_NOTIFICATIONS_ENABLED",
    ),
    UserNotificationCategory.SUPPORT: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_SUPPORT_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_SUPPORT_WEB_PUSH_ENABLED",
        telegram="USER_NOTIFICATION_SUPPORT_TELEGRAM_ENABLED",
        email="USER_NOTIFICATION_SUPPORT_EMAIL_ENABLED",
    ),
    UserNotificationCategory.REFERRALS: _CategorySettingKeys(
        native_push="USER_NOTIFICATION_REFERRALS_NATIVE_PUSH_ENABLED",
        web_push="USER_NOTIFICATION_REFERRALS_WEB_PUSH_ENABLED",
        telegram="USER_NOTIFICATION_REFERRALS_TELEGRAM_ENABLED",
        email="USER_NOTIFICATION_REFERRALS_EMAIL_ENABLED",
    ),
}


def push_notifications_master_enabled(settings: Any) -> bool:
    """Global kill-switch for automatic push notifications across all namespaces."""

    return bool(getattr(settings, PUSH_NOTIFICATIONS_ENABLED_SETTING, True))


def push_notifications_selected(
    settings: Any,
    category: UserNotificationCategory,
    *,
    channel: str | None = None,
) -> bool:
    """Whether automatic push delivery is enabled for ``category`` (or a specific push channel)."""

    if not push_notifications_master_enabled(settings):
        return False
    keys = _CATEGORY_SETTING_KEYS[category]
    if channel == "native_push":
        return bool(getattr(settings, keys.native_push, True))
    if channel == "web_push":
        return bool(getattr(settings, keys.web_push, True))
    return bool(getattr(settings, keys.native_push, True)) or bool(
        getattr(settings, keys.web_push, True)
    )


def user_notification_channel_selected(
    settings: Any,
    category: UserNotificationCategory,
    channel: str,
) -> bool:
    if channel == "push":
        return push_notifications_selected(settings, category)
    if channel in ("native_push", "web_push"):
        return push_notifications_selected(settings, category, channel=channel)
    if channel not in ("telegram", "email"):
        # Unknown channels never fall through to another channel (in
        # particular, never to email): they are simply not selected.
        return False
    keys = _CATEGORY_SETTING_KEYS[category]
    key = keys.telegram if channel == "telegram" else keys.email
    return bool(getattr(settings, key, True))


def push_notifications_allowed(
    user: Any,
    category: UserNotificationCategory | None = None,
) -> bool:
    """Return the user's push opt-in for ``category`` (or overall when omitted).

    Support replies, direct admin messages, and security notices (mapped to
    ``UserNotificationCategory.SUPPORT``) always bypass opt-out, matching
    Telegram and email policy. Marketing checks ``marketing_push`` and all
    other service categories check ``system_push``.
    """

    if category == UserNotificationCategory.SUPPORT:
        return True
    preferences = UserNotificationPreferences.from_user(user)
    if category is None:
        return preferences.push_enabled
    if category == UserNotificationCategory.MARKETING:
        return preferences.marketing_push
    return preferences.system_push


def user_notification_channel_allowed(
    user: Any,
    category: UserNotificationCategory,
    channel: str,
) -> bool:
    """Return the user's opt-in independently from channel availability."""

    if channel in ("push", "native_push", "web_push"):
        return push_notifications_allowed(user, category)
    preferences = UserNotificationPreferences.from_user(user)
    if channel not in ("telegram", "email"):
        # Unknown channels never fall through to another channel (in
        # particular, never to email): they are simply not allowed.
        return False
    if category == UserNotificationCategory.SUPPORT:
        return True
    if category == UserNotificationCategory.MARKETING:
        return (
            preferences.marketing_telegram if channel == "telegram" else preferences.marketing_email
        )
    return preferences.system_telegram if channel == "telegram" else preferences.system_email


def telegram_recipient(user: Any, fallback_user_id: Any = None) -> int | None:
    """Return a reachable linked Telegram chat id, if one is known."""

    del fallback_user_id
    chat_id = 0
    for candidate in (getattr(user, "telegram_id", None),):
        if not isinstance(candidate, (int, float, str)):
            continue
        try:
            chat_id = int(candidate or 0)
        except (TypeError, ValueError):
            continue
        if chat_id > 0:
            break
    if chat_id <= 0:
        return None
    status = normalize_telegram_notification_status(
        getattr(user, "telegram_notifications_status", None)
    )
    if status in {TELEGRAM_NOTIFICATIONS_NEEDS_START, TELEGRAM_NOTIFICATIONS_BLOCKED}:
        return None
    return chat_id


def smtp_delivery_available(settings: Any) -> bool:
    """Use the SMTP capability independently of email login settings."""
    try:
        return bool(settings.smtp_delivery_configured)
    except AttributeError:
        return False


def email_recipient(settings: Any, user: Any) -> str:
    """Return a linked email only when the application can deliver email."""

    if not smtp_delivery_available(settings):
        return ""
    return (
        str(getattr(user, "notification_email", None) or getattr(user, "email", "") or "")
        .strip()
        .lower()
    )


def user_notifications_blocked(user: Any) -> bool:
    """Do not deliver automatic notifications to banned accounts."""

    return bool(getattr(user, "is_banned", False))


def _single_channel_plan(channel: str) -> UserNotificationDeliveryPlan:
    if channel == "native_push":
        return UserNotificationDeliveryPlan(native_push=True)
    if channel == "web_push":
        return UserNotificationDeliveryPlan(web_push=True)
    if channel == "telegram":
        return UserNotificationDeliveryPlan(telegram=True)
    if channel == "email":
        return UserNotificationDeliveryPlan(email=True)
    return UserNotificationDeliveryPlan()


def _select_priority_plan(
    *,
    settings: Any,
    selected: dict[str, bool],
    allowed: dict[str, bool],
    available: dict[str, bool],
) -> UserNotificationDeliveryPlan:
    if not any(selected.values()):
        return UserNotificationDeliveryPlan()

    for channel in NOTIFICATION_CHANNEL_PRIORITY:
        if selected[channel] and allowed[channel] and available[channel]:
            return _single_channel_plan(channel)

    fallback_enabled = bool(
        getattr(settings, "USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED", True)
    )
    if not fallback_enabled:
        return UserNotificationDeliveryPlan()

    # Never fall back when the user has opted out of every selected channel or
    # explicitly opted out of a selected channel that is available to them.
    if not any(selected[ch] and allowed[ch] for ch in NOTIFICATION_CHANNEL_PRIORITY):
        return UserNotificationDeliveryPlan()
    if any(
        selected[ch] and available[ch] and not allowed[ch] for ch in NOTIFICATION_CHANNEL_PRIORITY
    ):
        return UserNotificationDeliveryPlan()

    for channel in NOTIFICATION_CHANNEL_PRIORITY:
        if allowed[channel] and available[channel]:
            return _single_channel_plan(channel)
    return UserNotificationDeliveryPlan()


def _sync_push_namespace_available(settings: Any, user: Any, namespace: str) -> bool:
    from bot.services.notification_channels import sync_push_namespace_available

    return sync_push_namespace_available(settings, user, namespace)


def user_notification_delivery_plan(
    settings: Any,
    category: UserNotificationCategory,
    user: Any,
    *,
    telegram_available: bool | None = None,
    email_available: bool | None = None,
    native_push_available: bool | None = None,
    web_push_available: bool | None = None,
    push_available: bool | None = None,
) -> UserNotificationDeliveryPlan:
    """Resolve the single winning delivery channel in priority order.

    Priority order is strictly ``native_push → web_push → telegram → email``.
    At most one channel is enabled in the returned plan so users never receive
    duplicate automatic notifications across transports.

    When none of the selected channels are available for a user and
    ``USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED`` is enabled, delivery
    falls back to the highest-priority other available & allowed channel.
    Disabling all channels in a row or explicitly opting out of an available
    selected channel never triggers fallback.
    """

    if user_notifications_blocked(user):
        return UserNotificationDeliveryPlan()

    selected = {
        channel: user_notification_channel_selected(settings, category, channel)
        for channel in NOTIFICATION_CHANNEL_PRIORITY
    }
    if not any(selected.values()):
        return UserNotificationDeliveryPlan()

    allowed = {
        channel: user_notification_channel_allowed(user, category, channel)
        for channel in NOTIFICATION_CHANNEL_PRIORITY
    }

    push_master_enabled = push_notifications_master_enabled(settings)
    if native_push_available is not None:
        resolved_native = bool(native_push_available and push_master_enabled)
    elif push_available is not None:
        resolved_native = bool(push_available and push_master_enabled)
    else:
        resolved_native = bool(
            push_master_enabled and _sync_push_namespace_available(settings, user, "app")
        )

    if web_push_available is not None:
        resolved_web = bool(web_push_available and push_master_enabled)
    elif push_available is not None:
        resolved_web = bool(push_available and push_master_enabled)
    else:
        resolved_web = bool(
            push_master_enabled and _sync_push_namespace_available(settings, user, "web")
        )

    if telegram_available is None:
        telegram_available = telegram_recipient(user) is not None
    resolved_telegram = bool(telegram_available and getattr(settings, "TELEGRAM_ENABLED", True))

    if email_available is None:
        email_available = bool(email_recipient(settings, user))
    resolved_email = bool(email_available)

    return _select_priority_plan(
        settings=settings,
        selected=selected,
        allowed=allowed,
        available={
            "native_push": resolved_native,
            "web_push": resolved_web,
            "telegram": resolved_telegram,
            "email": resolved_email,
        },
    )


async def resolve_user_notification_delivery_plan(
    settings: Any,
    category: UserNotificationCategory,
    user: Any,
    *,
    telegram_available: bool | None = None,
    email_available: bool | None = None,
    native_push_available: bool | None = None,
    web_push_available: bool | None = None,
) -> UserNotificationDeliveryPlan:
    """Async delivery-plan resolver checking real push device/subscription availability.

    Short-circuits DB lookups: when a higher-priority channel is already
    selected, allowed, and available, lower-priority push namespaces are not
    queried.
    """

    if user_notifications_blocked(user):
        return UserNotificationDeliveryPlan()

    selected = {
        channel: user_notification_channel_selected(settings, category, channel)
        for channel in NOTIFICATION_CHANNEL_PRIORITY
    }
    if not any(selected.values()):
        return UserNotificationDeliveryPlan()

    allowed = {
        channel: user_notification_channel_allowed(user, category, channel)
        for channel in NOTIFICATION_CHANNEL_PRIORITY
    }

    push_master_enabled = push_notifications_master_enabled(settings)

    if telegram_available is None:
        telegram_available = telegram_recipient(user) is not None
    resolved_telegram = bool(telegram_available and getattr(settings, "TELEGRAM_ENABLED", True))

    if email_available is None:
        email_available = bool(email_recipient(settings, user))
    resolved_email = bool(email_available)

    from bot.services.notification_channels import push_namespace_has_destinations

    checked_push: dict[str, bool] = {}

    async def _push_available(channel: str, explicit: bool | None) -> bool:
        if channel in checked_push:
            return checked_push[channel]
        if not push_master_enabled:
            checked_push[channel] = False
            return False
        if explicit is not None:
            result = bool(explicit)
        else:
            namespace = CHANNEL_TO_PUSH_NAMESPACE[channel]
            result = await push_namespace_has_destinations(
                settings,
                user,
                namespace,
                category=category,
            )
        checked_push[channel] = result
        return result

    # Primary pass in strict priority order, short-circuiting before extra DB queries.
    if (
        selected["native_push"]
        and allowed["native_push"]
        and await _push_available("native_push", native_push_available)
    ):
        return UserNotificationDeliveryPlan(native_push=True)
    if (
        selected["web_push"]
        and allowed["web_push"]
        and await _push_available("web_push", web_push_available)
    ):
        return UserNotificationDeliveryPlan(web_push=True)
    if selected["telegram"] and allowed["telegram"] and resolved_telegram:
        return UserNotificationDeliveryPlan(telegram=True)
    if selected["email"] and allowed["email"] and resolved_email:
        return UserNotificationDeliveryPlan(email=True)

    fallback_enabled = bool(
        getattr(settings, "USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED", True)
    )
    if not fallback_enabled:
        return UserNotificationDeliveryPlan()

    if not any(selected[ch] and allowed[ch] for ch in NOTIFICATION_CHANNEL_PRIORITY):
        return UserNotificationDeliveryPlan()

    # Check whether the user explicitly opted out of an available selected channel.
    if selected["telegram"] and resolved_telegram and not allowed["telegram"]:
        return UserNotificationDeliveryPlan()
    if selected["email"] and resolved_email and not allowed["email"]:
        return UserNotificationDeliveryPlan()

    # Fallback pass in strict priority order.
    if allowed["native_push"] and await _push_available("native_push", native_push_available):
        return UserNotificationDeliveryPlan(native_push=True)
    if allowed["web_push"] and await _push_available("web_push", web_push_available):
        return UserNotificationDeliveryPlan(web_push=True)
    if allowed["telegram"] and resolved_telegram:
        return UserNotificationDeliveryPlan(telegram=True)
    if allowed["email"] and resolved_email:
        return UserNotificationDeliveryPlan(email=True)
    return UserNotificationDeliveryPlan()
