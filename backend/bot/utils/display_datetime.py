"""Localize expiry at the presentation boundary. Naive database values are UTC."""

import logging
from datetime import UTC, datetime, tzinfo
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@lru_cache(maxsize=32)
def _zone(name: str) -> tzinfo:
    if name == "UTC":
        return UTC
    try:
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError, OSError):
        logging.getLogger(__name__).warning("Invalid DISPLAY_TIMEZONE %r, using UTC", name)
        return UTC


def display_expiry(
    value: datetime | None, settings: object, language: str, *, with_time: bool = False
) -> str:
    if not value:
        return ""
    name = settings.DISPLAY_TIMEZONE if hasattr(settings, "DISPLAY_TIMEZONE") else None
    zone = _zone(name.strip() if isinstance(name, str) and name.strip() else "Europe/Moscow")
    local = (value if value.tzinfo else value.replace(tzinfo=UTC)).astimezone(zone)
    ru = str(language).lower().split("-")[0].split("_")[0] == "ru"
    result = local.strftime("%d.%m.%Y" if ru else "%Y-%m-%d")
    if with_time:
        result += (", " if ru else " ") + local.strftime("%H:%M %Z")
    return result
