import asyncio
from types import SimpleNamespace

import pytest

from bot.services import notification_channels
from bot.services.notification_channels import (
    ChannelOutcomeStatus,
    CompositeNotificationChannelProvider,
    NotificationChannel,
    NotificationChannelOutcome,
)
from bot.services.user_notification_policy import (
    UserNotificationCategory,
    resolve_user_notification_delivery_plan,
    user_notification_delivery_plan,
)


def _settings(**overrides):
    values = {
        "email_auth_configured": True,
        "smtp_delivery_configured": True,
        "USER_NOTIFICATION_PUSH_ENABLED": True,
        "USER_NOTIFICATION_PAYMENTS_NATIVE_PUSH_ENABLED": True,
        "USER_NOTIFICATION_PAYMENTS_WEB_PUSH_ENABLED": True,
        "USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED": True,
        "USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED": True,
        "USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _user(*, telegram_id=42, email="user@example.com", status="enabled", **preferences):
    return SimpleNamespace(
        user_id=7,
        telegram_id=telegram_id,
        email=email,
        telegram_notifications_status=status,
        **preferences,
    )


@pytest.mark.parametrize(
    ("telegram_selected", "email_selected", "telegram_id", "email", "expected"),
    [
        (True, True, 42, "user@example.com", (True, False)),
        (True, False, 42, "user@example.com", (True, False)),
        (False, True, 42, "user@example.com", (False, True)),
        (False, False, 42, "user@example.com", (False, False)),
        (True, False, None, "user@example.com", (False, True)),
        (False, True, 42, "", (True, False)),
        (True, False, None, "", (False, False)),
    ],
)
def test_delivery_matrix_and_single_channel_fallback(
    telegram_selected,
    email_selected,
    telegram_id,
    email,
    expected,
):
    settings = _settings(
        USER_NOTIFICATION_PAYMENTS_NATIVE_PUSH_ENABLED=False,
        USER_NOTIFICATION_PAYMENTS_WEB_PUSH_ENABLED=False,
        USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED=telegram_selected,
        USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED=email_selected,
    )

    plan = user_notification_delivery_plan(
        settings,
        UserNotificationCategory.PAYMENTS,
        _user(telegram_id=telegram_id, email=email),
    )

    assert (plan.telegram, plan.email) == expected


def test_fallback_can_be_disabled():
    plan = user_notification_delivery_plan(
        _settings(
            USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED=True,
            USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED=False,
            USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED=False,
        ),
        UserNotificationCategory.PAYMENTS,
        _user(telegram_id=None),
    )

    assert not plan.any_enabled


@pytest.mark.parametrize("status", ["needs_start", "blocked"])
def test_unreachable_telegram_is_unavailable_for_fallback(status):
    plan = user_notification_delivery_plan(
        _settings(
            USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED=False,
            USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED=True,
        ),
        UserNotificationCategory.PAYMENTS,
        _user(email="", status=status),
    )

    assert not plan.any_enabled


def test_email_requires_configured_delivery():
    plan = user_notification_delivery_plan(
        _settings(smtp_delivery_configured=False),
        UserNotificationCategory.PAYMENTS,
        _user(telegram_id=None),
    )

    assert not plan.any_enabled


def test_system_opt_out_never_falls_back_to_disabled_channel():
    plan = user_notification_delivery_plan(
        _settings(
            USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED=True,
            USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED=False,
        ),
        UserNotificationCategory.PAYMENTS,
        _user(
            telegram_id=42,
            system_notifications_telegram_enabled=False,
            system_notifications_email_enabled=True,
        ),
    )

    assert not plan.any_enabled


def test_system_channels_respect_independent_user_preferences():
    plan = user_notification_delivery_plan(
        _settings(),
        UserNotificationCategory.PAYMENTS,
        _user(
            system_notifications_telegram_enabled=False,
            system_notifications_email_enabled=True,
        ),
    )

    assert (plan.telegram, plan.email) == (False, True)


def test_support_replies_are_not_suppressed_by_system_opt_out():
    settings = _settings(
        USER_NOTIFICATION_SUPPORT_TELEGRAM_ENABLED=True,
        USER_NOTIFICATION_SUPPORT_EMAIL_ENABLED=True,
    )
    plan = user_notification_delivery_plan(
        settings,
        UserNotificationCategory.SUPPORT,
        _user(
            system_notifications_telegram_enabled=False,
            system_notifications_email_enabled=False,
        ),
    )

    assert (plan.telegram, plan.email) == (True, False)


@pytest.mark.parametrize(
    "category",
    [UserNotificationCategory.SUBSCRIPTIONS, UserNotificationCategory.SUPPORT],
)
def test_banned_user_has_no_notification_channels_even_when_both_are_available(category):
    plan = user_notification_delivery_plan(
        _settings(),
        category,
        _user(is_banned=True),
        telegram_available=True,
        email_available=True,
        native_push_available=True,
        web_push_available=True,
    )

    assert not plan.any_enabled


@pytest.mark.parametrize(
    ("availability", "expected_channel"),
    [
        ((True, True, True, True), "native_push"),
        ((False, True, True, True), "web_push"),
        ((False, False, True, True), "telegram"),
        ((False, False, False, True), "email"),
        ((False, False, False, False), None),
    ],
)
def test_strict_four_channel_priority_order(availability, expected_channel):
    native_avail, web_avail, tg_avail, email_avail = availability
    plan = user_notification_delivery_plan(
        _settings(),
        UserNotificationCategory.PAYMENTS,
        _user(),
        native_push_available=native_avail,
        web_push_available=web_avail,
        telegram_available=tg_avail,
        email_available=email_avail,
    )

    assert plan.selected_channel == expected_channel
    assert sum((plan.native_push, plan.web_push, plan.telegram, plan.email)) == (
        1 if expected_channel else 0
    )


def test_global_push_master_switch_disables_native_and_web_push():
    plan = user_notification_delivery_plan(
        _settings(USER_NOTIFICATION_PUSH_ENABLED=False),
        UserNotificationCategory.PAYMENTS,
        _user(),
        native_push_available=True,
        web_push_available=True,
        telegram_available=True,
        email_available=True,
    )

    assert plan.selected_channel == "telegram"
    assert plan.push is False


def test_push_only_row_falls_back_in_priority_order_when_push_unavailable():
    settings = _settings(
        USER_NOTIFICATION_PAYMENTS_NATIVE_PUSH_ENABLED=True,
        USER_NOTIFICATION_PAYMENTS_WEB_PUSH_ENABLED=True,
        USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED=False,
        USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED=False,
        USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED=True,
    )
    plan = user_notification_delivery_plan(
        settings,
        UserNotificationCategory.PAYMENTS,
        _user(),
        native_push_available=False,
        web_push_available=False,
        telegram_available=True,
        email_available=True,
    )
    assert plan.selected_channel == "telegram"

    no_fallback = user_notification_delivery_plan(
        _settings(
            USER_NOTIFICATION_PAYMENTS_NATIVE_PUSH_ENABLED=True,
            USER_NOTIFICATION_PAYMENTS_WEB_PUSH_ENABLED=True,
            USER_NOTIFICATION_PAYMENTS_TELEGRAM_ENABLED=False,
            USER_NOTIFICATION_PAYMENTS_EMAIL_ENABLED=False,
            USER_NOTIFICATION_SINGLE_CHANNEL_FALLBACK_ENABLED=False,
        ),
        UserNotificationCategory.PAYMENTS,
        _user(),
        native_push_available=False,
        web_push_available=False,
        telegram_available=True,
        email_available=True,
    )
    assert not no_fallback.any_enabled


def test_resolve_delivery_plan_prefers_native_push_over_web_push_and_short_circuits(monkeypatch):
    class _FakeSubProvider:
        name = NotificationChannel.PUSH

        def __init__(self, destinations):
            self._destinations = list(destinations)
            self.calls = 0

        def is_configured(self, settings):
            return True

        def destinations_for_user(self, settings, user):
            return ()

        async def resolve_destinations(self, settings, user, *, category=None):
            self.calls += 1
            return tuple(self._destinations)

        async def deliver(self, *, settings, user, occurrence, destination):
            return NotificationChannelOutcome(
                channel=NotificationChannel.PUSH,
                destination=destination,
                status=ChannelOutcomeStatus.SENT,
            )

    app_provider = _FakeSubProvider(["app-token-1"])
    web_provider = _FakeSubProvider(["web-sub-1"])
    composite = CompositeNotificationChannelProvider(
        NotificationChannel.PUSH,
        [("web", web_provider), ("app", app_provider)],
    )
    monkeypatch.setattr(
        notification_channels,
        "_CHANNEL_PROVIDERS",
        {NotificationChannel.PUSH.value: composite},
    )

    plan = asyncio.run(
        resolve_user_notification_delivery_plan(
            _settings(),
            UserNotificationCategory.PAYMENTS,
            _user(),
        )
    )
    assert plan.selected_channel == "native_push"
    assert plan.push_namespaces == ("app",)
    assert app_provider.calls == 1
    assert web_provider.calls == 0

    # Disabling Native Push for Payments selects Web Push instead.
    plan_web = asyncio.run(
        resolve_user_notification_delivery_plan(
            _settings(USER_NOTIFICATION_PAYMENTS_NATIVE_PUSH_ENABLED=False),
            UserNotificationCategory.PAYMENTS,
            _user(),
        )
    )
    assert plan_web.selected_channel == "web_push"
    assert plan_web.push_namespaces == ("web",)
    assert web_provider.calls == 1

    # Disabling both push columns selects Telegram without querying providers.
    app_calls_before = app_provider.calls
    web_calls_before = web_provider.calls
    plan_tg = asyncio.run(
        resolve_user_notification_delivery_plan(
            _settings(
                USER_NOTIFICATION_PAYMENTS_NATIVE_PUSH_ENABLED=False,
                USER_NOTIFICATION_PAYMENTS_WEB_PUSH_ENABLED=False,
            ),
            UserNotificationCategory.PAYMENTS,
            _user(),
        )
    )
    assert plan_tg.selected_channel == "telegram"
    assert app_provider.calls == app_calls_before
    assert web_provider.calls == web_calls_before
