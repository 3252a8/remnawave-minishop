"""One validation policy for HTTP, Telegram and import callers."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

RESERVED = re.compile(
    r"^(?:ref_|p_|promo_|plan_|gift_|family_|admin_|ticket_|webapp_auth_|page_)|^notifications$",
    re.I,
)
# Shared access took the prefix later and claims only whole tokens: older codes keep working.
_OLDER_THAN_SHARING = re.compile(r"^family_(?![a-z0-9_-]{43}$)", re.I)
UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term")


def is_reserved(code: str) -> bool:
    """Whether a link with this code opens something else, not an advertisement."""
    return bool(RESERVED.search(code)) and not _OLDER_THAN_SHARING.search(code)


def start_code(value: str, *, published: bool = False) -> str:
    """``published`` allows a code that works but can no longer be taken."""
    value = value.strip()
    reserved = is_reserved(value) if published else RESERVED.search(value)
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,64}", value) or reserved:
        raise ValueError("invalid_ad_start_param")
    return value


def money(value: object) -> Decimal:
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("invalid_ad_amount") from error
    if not result.is_finite() or result < 0 or result > 100_000_000:
        raise ValueError("invalid_ad_amount")
    return result


def currency_scale(currency: str) -> int:
    return {"XTR": 0, "TON": 9, "JPY": 0, "KRW": 0}.get(currency.upper(), 2)


def minor_units(value: object, currency: str) -> int:
    scaled = money(value) * (10 ** currency_scale(currency))
    if scaled != scaled.to_integral_value():
        raise ValueError("invalid_ad_amount_precision")
    return int(scaled)


def normalize_utm(values: dict[str, str]) -> dict[str, str]:
    result = {key: str(values.get(key, "")).strip() for key in UTM_KEYS}
    if any(len(value) > 256 or any(ord(char) < 32 for char in value) for value in result.values()):
        raise ValueError("invalid_ad_utm")
    return {key: value for key, value in result.items() if value}


def landing_path(value: str) -> str:
    parsed = urlsplit(value)
    if (
        not value.startswith("/")
        or value.startswith("//")
        or parsed.netloc
        or parsed.scheme
        or "\\" in value
    ):
        raise ValueError("invalid_ad_landing_path")
    if len(value) > 512:
        raise ValueError("invalid_ad_landing_path")
    return value
