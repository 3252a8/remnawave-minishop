from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

from aiogram import types
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import GetChatMember
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.handlers.user.giveaway import giveaway_join_callback
from bot.keyboards.inline.user_keyboards_menus import get_main_menu_inline_keyboard
from bot.middlewares.i18n import JsonI18n
from bot.services.subscription_service_impl.core import SubscriptionService
from config.settings import Settings
from db.base import Base
from db.models import MessageLog, User


def _settings(**overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        BOT_TOKEN="123456789:AA_test_bot_token",
        POSTGRES_USER="test",
        POSTGRES_PASSWORD="test",
        **overrides,
    )


@asynccontextmanager
async def _sqlite_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            yield session
    finally:
        await engine.dispose()


def _make_callback(
    *,
    telegram_id: int = 5001,
    username: str = "alice",
    first_name: str = "Alice",
    bot: Any = None,
) -> Any:
    message = SimpleNamespace(answer=AsyncMock(), edit_text=AsyncMock())
    return SimpleNamespace(
        from_user=SimpleNamespace(id=telegram_id, username=username, first_name=first_name),
        data="giveaway:join",
        message=message,
        bot=bot,
        answer=AsyncMock(),
    )


def test_main_menu_shows_giveaway_button_only_when_enabled() -> None:
    i18n = JsonI18n(str(Path("locales")), default="en")

    disabled_markup = get_main_menu_inline_keyboard("ru", i18n, _settings(GIVEAWAY_ENABLED=False))
    disabled_callbacks = [
        btn.callback_data
        for row in disabled_markup.inline_keyboard
        for btn in row
        if btn.callback_data
    ]
    assert "giveaway:join" not in disabled_callbacks

    enabled_markup = get_main_menu_inline_keyboard("ru", i18n, _settings(GIVEAWAY_ENABLED=True))
    enabled_callbacks = [
        btn.callback_data
        for row in enabled_markup.inline_keyboard
        for btn in row
        if btn.callback_data
    ]
    assert "giveaway:join" in enabled_callbacks


def test_giveaway_join_inactive_returns_alert_without_logging() -> None:
    async def run() -> None:
        i18n = JsonI18n(str(Path("locales")), default="ru")
        callback = _make_callback()
        sub_service = cast(
            SubscriptionService, SimpleNamespace(has_active_subscription=AsyncMock())
        )

        async with _sqlite_session() as session:
            session.add(User(user_id=10, telegram_id=5001, username="alice"))
            await session.commit()

            await giveaway_join_callback(
                cast(types.CallbackQuery, callback),
                _settings(GIVEAWAY_ENABLED=False),
                {"current_language": "ru", "i18n_instance": i18n},
                sub_service,
                session,
            )

            logs = (await session.execute(select(MessageLog))).scalars().all()
            assert logs == []
            callback.answer.assert_awaited_once_with(
                i18n.gettext("ru", "giveaway_inactive"),
                show_alert=True,
            )

    asyncio.run(run())


def test_giveaway_join_blocks_non_member_and_sends_subscribe_prompt() -> None:
    async def run() -> None:
        i18n = JsonI18n(str(Path("locales")), default="ru")
        bot = SimpleNamespace(
            get_chat_member=AsyncMock(return_value=SimpleNamespace(status="left"))
        )
        callback = _make_callback(bot=bot)
        sub_service = cast(
            SubscriptionService,
            SimpleNamespace(has_active_subscription=AsyncMock(return_value=True)),
        )

        async with _sqlite_session() as session:
            session.add(User(user_id=11, telegram_id=5001, username="alice"))
            await session.commit()

            await giveaway_join_callback(
                cast(types.CallbackQuery, callback),
                _settings(
                    GIVEAWAY_ENABLED=True,
                    GIVEAWAY_SLUG="giveaway-ym",
                    GIVEAWAY_CHANNEL_CHAT_ID="@mrfreemanvpn",
                    GIVEAWAY_CHANNEL_URL="https://t.me/mrfreemanvpn",
                ),
                {"current_language": "ru", "i18n_instance": i18n},
                sub_service,
                session,
            )

            logs = (await session.execute(select(MessageLog))).scalars().all()
            assert logs == []
            bot.get_chat_member.assert_awaited_once_with("@mrfreemanvpn", 5001)
            callback.message.answer.assert_awaited_once()
            reply_markup = callback.message.answer.await_args.kwargs["reply_markup"]
            urls = [btn.url for row in reply_markup.inline_keyboard for btn in row if btn.url]
            assert urls == ["https://t.me/mrfreemanvpn"]
            callback.answer.assert_awaited_once_with(
                i18n.gettext("ru", "giveaway_channel_required_alert"),
                show_alert=True,
            )

    asyncio.run(run())


def test_giveaway_join_channel_api_error_does_not_record_entry() -> None:
    async def run() -> None:
        i18n = JsonI18n(str(Path("locales")), default="en")
        err = TelegramBadRequest(
            method=GetChatMember(chat_id="@mrfreemanvpn", user_id=5001),
            message="Bad Request: chat not found",
        )
        bot = SimpleNamespace(get_chat_member=AsyncMock(side_effect=err))
        callback = _make_callback(bot=bot)
        sub_service = cast(
            SubscriptionService,
            SimpleNamespace(has_active_subscription=AsyncMock(return_value=True)),
        )

        async with _sqlite_session() as session:
            session.add(User(user_id=12, telegram_id=5001, username="alice"))
            await session.commit()

            await giveaway_join_callback(
                cast(types.CallbackQuery, callback),
                _settings(
                    GIVEAWAY_ENABLED=True,
                    GIVEAWAY_CHANNEL_CHAT_ID="@mrfreemanvpn",
                ),
                {"current_language": "en", "i18n_instance": i18n},
                sub_service,
                session,
            )

            logs = (await session.execute(select(MessageLog))).scalars().all()
            assert logs == []
            callback.answer.assert_awaited_once_with(
                i18n.gettext("en", "giveaway_channel_check_failed"),
                show_alert=True,
            )

    asyncio.run(run())


def test_giveaway_join_records_entry_once_and_reports_access_status() -> None:
    async def run() -> None:
        i18n = JsonI18n(str(Path("locales")), default="ru")
        bot = SimpleNamespace(
            get_chat_member=AsyncMock(return_value=SimpleNamespace(status="member"))
        )
        callback = _make_callback(bot=bot)
        sub_service = cast(
            SubscriptionService,
            SimpleNamespace(has_active_subscription=AsyncMock(return_value=True)),
        )
        cfg = _settings(
            GIVEAWAY_ENABLED=True,
            GIVEAWAY_SLUG="giveaway-ym",
            GIVEAWAY_CHANNEL_CHAT_ID="-1001234567890",
        )

        async with _sqlite_session() as session:
            session.add(User(user_id=13, telegram_id=5001, username="alice", first_name="Alice"))
            await session.commit()

            await giveaway_join_callback(
                cast(types.CallbackQuery, callback),
                cfg,
                {"current_language": "ru", "i18n_instance": i18n},
                sub_service,
                session,
            )
            # Second tap must be idempotent and not create a duplicate log entry.
            await giveaway_join_callback(
                cast(types.CallbackQuery, callback),
                cfg,
                {"current_language": "ru", "i18n_instance": i18n},
                sub_service,
                session,
            )

            logs = (await session.execute(select(MessageLog))).scalars().all()
            assert len(logs) == 1
            assert logs[0].user_id == 13
            assert logs[0].event_type == "giveaway_join"
            assert logs[0].content == "slug=giveaway-ym telegram_id=5001 channel_verified=true"
            bot.get_chat_member.assert_any_await(-1001234567890, 5001)
            assert callback.answer.await_count == 2
            assert callback.answer.await_args_list[0].args == (
                i18n.gettext("ru", "giveaway_joined_active"),
            )
            assert callback.answer.await_args_list[1].args == (
                i18n.gettext("ru", "giveaway_already_joined"),
            )

    asyncio.run(run())


def test_giveaway_join_without_channel_and_without_active_access() -> None:
    async def run() -> None:
        i18n = JsonI18n(str(Path("locales")), default="en")
        callback = _make_callback(bot=None)
        sub_service = cast(
            SubscriptionService,
            SimpleNamespace(has_active_subscription=AsyncMock(return_value=False)),
        )

        async with _sqlite_session() as session:
            session.add(User(user_id=14, telegram_id=5001, username="alice"))
            await session.commit()

            await giveaway_join_callback(
                cast(types.CallbackQuery, callback),
                _settings(GIVEAWAY_ENABLED=True, GIVEAWAY_SLUG="stage-sim"),
                {"current_language": "en", "i18n_instance": i18n},
                sub_service,
                session,
            )

            logs = (await session.execute(select(MessageLog))).scalars().all()
            assert len(logs) == 1
            assert (
                logs[0].content == "slug=stage-sim telegram_id=5001 channel_verified=not_configured"
            )
            callback.answer.assert_awaited_once_with(
                i18n.gettext("en", "giveaway_joined_need_access"),
                show_alert=True,
            )

    asyncio.run(run())
