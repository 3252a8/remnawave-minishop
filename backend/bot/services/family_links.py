"""Single-use links that turn into shared access."""

import re
from urllib.parse import urlencode, urlsplit

from bot.services.gift_links import GIFT_TOKEN_PATTERN
from bot.utils.mini_app_url import bot_start_deep_link

FAMILY_TOKEN_PATTERN = GIFT_TOKEN_PATTERN
FAMILY_START_PREFIX = "family_"


def family_link_token(value: str | None) -> str | None:
    """The token of an invitation link. Shorter values may be the code of an advertisement."""
    match = re.fullmatch(f"{FAMILY_START_PREFIX}({FAMILY_TOKEN_PATTERN})", value or "")
    return match[1] if match else None


def family_url(base_url: str, token: str) -> str:
    parsed = urlsplit(base_url)
    return f"{parsed.scheme}://{parsed.netloc}/?{urlencode({'family': token})}"


def family_telegram_url(bot_username: str | None, token: str) -> str | None:
    return bot_start_deep_link(bot_username, f"{FAMILY_START_PREFIX}{token}")
