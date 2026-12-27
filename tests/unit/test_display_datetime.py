from datetime import UTC, datetime
from types import SimpleNamespace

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
