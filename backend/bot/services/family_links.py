"""Single-use links that turn into shared access."""

from urllib.parse import urlencode, urlsplit

from bot.services.gift_links import GIFT_TOKEN_PATTERN
from bot.utils.mini_app_url import bot_start_deep_link

FAMILY_TOKEN_PATTERN = GIFT_TOKEN_PATTERN
FAMILY_START_PREFIX = "family_"


def family_url(base_url: str, token: str) -> str:
    parsed = urlsplit(base_url)
    return f"{parsed.scheme}://{parsed.netloc}/?{urlencode({'family': token})}"


def family_telegram_url(bot_username: str | None, token: str) -> str | None:
    return bot_start_deep_link(bot_username, f"{FAMILY_START_PREFIX}{token}")
