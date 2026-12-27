import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from bot.utils.display_datetime import display_expiry


@pytest.mark.parametrize(
    ("zone", "hour", "minute", "language", "expected"),
    [
        ("Europe/Moscow", 22, 30, "ru", "27.02.2027, 01:30 MSK"),
        ("Europe/Moscow", 20, 59, "ru", "26.02.2027, 23:59 MSK"),
        ("Europe/Moscow", 21, 0, "ru-RU", "27.02.2027, 00:00 MSK"),
        ("UTC", 22, 30, "ru", "26.02.2027, 22:30 UTC"),
        ("America/New_York", 1, 30, "en", "2027-02-25 20:30 EST"),
        ("bad/zone", 22, 30, "en", "2027-02-26 22:30 UTC"),
    ],
)
def test_local_expiry(zone, hour, minute, language, expected):
    settings = SimpleNamespace(DISPLAY_TIMEZONE=zone)
    value = datetime(2027, 2, 26, hour, minute, tzinfo=UTC)
    assert display_expiry(value, settings, language, with_time=True) == expected
    assert display_expiry(value.replace(tzinfo=None), settings, language) == expected[:10]
    assert display_expiry(None, settings, language) == ""


def test_default_expiry_is_moscow(monkeypatch):
    from config.settings import Settings

    monkeypatch.delenv("DISPLAY_TIMEZONE", raising=False)
    assert Settings.model_fields["DISPLAY_TIMEZONE"].default == "Europe/Moscow"
    assert (
        display_expiry(datetime(2027, 2, 26, 22, 30, tzinfo=UTC), None, "ru", with_time=True)
        == "27.02.2027, 01:30 MSK"
    )


@pytest.mark.parametrize(
    ("zone", "language", "expected"),
    [
        ("Europe/Moscow", "ru", "27.02.2099, 01:30 MSK"),
        ("UTC", "en", "2099-02-26 22:30 UTC"),
    ],
)
def test_bot_grace_deadline_uses_store_timezone_and_customer_language(zone, language, expected):
    from bot.handlers.user.subscription import core_status
    from bot.middlewares.i18n import JsonI18n

    message = SimpleNamespace(answer=AsyncMock())
    latest = SimpleNamespace(
        grace_until=datetime(2099, 2, 26, 22, 30, tzinfo=UTC),
        grace_applied_at=datetime(2099, 2, 25, tzinfo=UTC),
    )
    with (
        patch.object(core_status, "_event_user_id", return_value=42),
        patch.object(
            core_status.subscription_dal, "get_latest_subscription_by_user_id", return_value=latest
        ),
    ):
        asyncio.run(
            core_status.my_subscription_command_handler(
                message,
                {"current_language": language, "i18n_instance": JsonI18n("locales")},
                SimpleNamespace(DEFAULT_LANGUAGE="en", DISPLAY_TIMEZONE=zone),
                object(),
                SimpleNamespace(get_active_subscription_details=AsyncMock(return_value=None)),
                AsyncMock(),
                AsyncMock(),
            )
        )
    assert expected in message.answer.await_args.args[0]
