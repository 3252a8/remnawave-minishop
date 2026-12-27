"""Refresh shared bot controls in the worker before handling a Telegram update."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy.orm import sessionmaker

from bot.services.panel_maintenance import PANEL_MAINTENANCE_SETTING_KEYS
from bot.services.settings_override_service import refresh_overrides_from_db
from config.settings import Settings
from config.telegram_menu import TELEGRAM_MENU_SETTING_KEYS


class TelegramMenuSettingsMiddleware(BaseMiddleware):
    def __init__(self, settings: Settings, session_factory: sessionmaker) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self._lock = asyncio.Lock()
        self._expires = 0.0
        self._keys = {*TELEGRAM_MENU_SETTING_KEYS, *PANEL_MAINTENANCE_SETTING_KEYS}
        self._previous: dict[str, Any] = dict.fromkeys(self._keys, object())

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if time.monotonic() >= self._expires:
            async with self._lock:
                if time.monotonic() >= self._expires:
                    await refresh_overrides_from_db(
                        self.settings,
                        self.session_factory,
                        keys=self._keys,
                        previous=self._previous,
                        scoped=True,
                    )
                    self._expires = time.monotonic() + 2.0
        return await handler(event, data)
