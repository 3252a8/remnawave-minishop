"""Transport long private keyboard actions without truncating checkout context."""

from __future__ import annotations

import logging
import secrets
from collections import OrderedDict
from time import monotonic

from aiogram import Bot
from aiogram.client.session.base import TelegramType
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.methods import Response, TelegramMethod
from aiogram.types import InlineKeyboardMarkup

from bot.infra.redis import get_redis, redis_key
from config.settings import Settings

logger = logging.getLogger(__name__)
PREFIX = "cb64:"
_TTL = 86400
_recent: OrderedDict[tuple[int, int, str], tuple[float, str]] = OrderedDict()


async def compact_markup(
    markup: InlineKeyboardMarkup, settings: Settings, bot_id: int, chat_id: int
) -> InlineKeyboardMarkup:
    actions: dict[str, str] = {}
    for row in markup.inline_keyboard:
        for button in row:
            action = button.callback_data
            if action and len(action.encode("utf-8")) > 64:
                prefix = "pay_" + PREFIX if action.startswith("pay_") else PREFIX
                actions.setdefault(action, prefix + secrets.token_urlsafe(16))
    if not actions:
        return markup
    now = monotonic()
    for action, token in actions.items():
        _recent[bot_id, chat_id, token] = (now + _TTL, action)
    while len(_recent) > 4096:
        _recent.popitem(last=False)
    try:
        client = await get_redis(settings)
        if client is not None:
            async with client.pipeline(transaction=False) as pipe:
                for action, token in actions.items():
                    pipe.set(
                        redis_key(settings, "callback", bot_id, chat_id, token), action, ex=_TTL
                    )
                await pipe.execute()
    except Exception:
        logger.warning("Long keyboard actions are available only in the sending process")
    result = markup.model_copy(deep=True)
    for row in result.inline_keyboard:
        for button in row:
            if button.callback_data and button.callback_data in actions:
                button.callback_data = actions[button.callback_data]
    return result


async def resolve_action(settings: Settings, bot_id: int, chat_id: int, token: str) -> str | None:
    key = (bot_id, chat_id, token)
    cached = _recent.get(key)
    if cached:
        if cached[0] > monotonic():
            return cached[1]
        del _recent[key]
        return None
    try:
        client = await get_redis(settings)
        if client is not None:
            value = await client.get(redis_key(settings, "callback", *key))
            if isinstance(value, str):
                return value
    except Exception:
        logger.warning("Could not retrieve keyboard action")
    return None


class CallbackPayloadMiddleware(BaseRequestMiddleware):
    def __init__(self, settings: Settings):
        self.settings = settings

    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[TelegramType],
        bot: Bot,
        method: TelegramMethod[TelegramType],
    ) -> Response[TelegramType]:
        markup = getattr(method, "reply_markup", None)
        chat_id = getattr(method, "chat_id", None)
        if isinstance(markup, InlineKeyboardMarkup) and isinstance(chat_id, int) and chat_id > 0:
            packed = await compact_markup(markup, self.settings, bot.id, chat_id)
            if packed is not markup:
                method = method.model_copy(update={"reply_markup": packed})
        return await make_request(bot, method)
