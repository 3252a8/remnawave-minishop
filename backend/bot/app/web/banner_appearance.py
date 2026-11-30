"""Appearance shared by customer-facing announcements and their administration."""

import asyncio

from aiohttp import web

from bot.app.web.context import get_optional_bot, get_settings
from bot.app.web.telegram_emoji_media import emoji_media_response
from bot.app.web.webapp.common import _require_user_id
from bot.services import telegram_emoji_storage
from bot.services.telegram_emoji_catalog import TelegramEmojiError, media
from config.telegram_menu import CUSTOM_EMOJI_ID_RE, parse_emoji_library


async def banner_emoji_route(request: web.Request) -> web.Response:
    _require_user_id(request)
    emoji_id = request.match_info["emoji_id"]
    bot = get_optional_bot(request)
    if bot is None or not CUSTOM_EMOJI_ID_RE.fullmatch(emoji_id):
        raise web.HTTPNotFound()
    library = parse_emoji_library(get_settings(request).TELEGRAM_CUSTOM_EMOJI_LIBRARY_JSON)
    if emoji_id not in library.manual_ids:
        item = await asyncio.to_thread(telegram_emoji_storage.read_item, bot.id, emoji_id)
        if (
            not item
            or not item.set_name
            or item.set_name.casefold() not in {name.casefold() for name in library.sets}
        ):
            raise web.HTTPNotFound()
    try:
        async with asyncio.timeout(20):
            content, mime = await media(bot, emoji_id)
    except (TelegramEmojiError, OSError, TimeoutError) as error:
        raise web.HTTPNotFound() from error
    return emoji_media_response(request, content, mime, bot.id, emoji_id)
