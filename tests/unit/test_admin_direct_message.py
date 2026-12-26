import unittest
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage

from bot.handlers.admin import user_management_state as state_handlers
from bot.handlers.admin import user_management_subscription as sub_handlers

_I18N: Any = SimpleNamespace(gettext=lambda _lang, key, **_kw: key)
_SETTINGS: Any = SimpleNamespace(DEFAULT_LANGUAGE="ru")


class _Msg:
    caption = photo = video = animation = document = audio = voice = sticker = video_note = None

    def __init__(self, text: str = "Hi") -> None:
        self.text, self.answer = text, AsyncMock()


def _state(uid: int = 1_000_000_000_042, origin: str = "l0") -> Any:
    data = {"target_user_id": uid, "card_origin": origin}
    return SimpleNamespace(
        get_data=AsyncMock(return_value=data), clear=AsyncMock(), set_state=AsyncMock()
    )


def _user(uid: int, tg_id: int | None) -> Any:
    return SimpleNamespace(user_id=uid, telegram_id=tg_id, minishop_id="ms_1", referred_by_id=None)


class AdminDirectMessageTests(unittest.IsolatedAsyncioTestCase):
    async def _run(self, user: Any, *, text: str = "Hi", send_err: Exception | None = None) -> Any:
        msg: Any = _Msg(text)
        st, send_dm = _state(user.user_id), AsyncMock(side_effect=send_err)
        with (
            patch.object(state_handlers.user_dal, "get_user_by_id", AsyncMock(return_value=user)),
            patch.object(state_handlers, "send_direct_message", send_dm),
            patch("bot.services.panel_api_service.PanelApiService", return_value=AsyncMock()),
            patch.object(state_handlers, "_resolve_bot_username", AsyncMock(return_value="bot")),
            patch.object(state_handlers, "format_user_card", AsyncMock(return_value="Card")),
            patch.object(state_handlers, "_send_with_profile_link_fallback", AsyncMock()),
        ):
            await state_handlers.process_direct_message_handler(
                msg, st, _SETTINGS, {"i18n_instance": _I18N}, AsyncMock(), AsyncMock()
            )
        return msg, st, send_dm

    async def test_uses_telegram_id_instead_of_surrogate_user_id(self) -> None:
        msg, st, send_dm = await self._run(_user(1_000_000_000_042, 555000111))
        self.assertEqual(send_dm.await_args.args[1], 555000111)
        msg.answer.assert_awaited_once_with("admin_user_message_sent_success")
        st.clear.assert_awaited_once()

    async def test_email_only_user_clears_state_and_blocks_prompt(self) -> None:
        user = _user(1_000_000_000_099, None)
        msg, st, send_dm = await self._run(user)
        send_dm.assert_not_awaited()
        msg.answer.assert_awaited_once_with("admin_error_no_telegram_account")
        st.clear.assert_awaited_once()
        cb: Any = SimpleNamespace(answer=AsyncMock())
        st2 = _state(user.user_id)
        await sub_handlers.handle_send_message_prompt(cb, st2, user, _I18N, "ru")
        cb.answer.assert_awaited_once_with("admin_error_no_telegram_account", show_alert=True)
        st2.set_state.assert_not_awaited()

    async def test_delivery_and_html_bad_request_handling(self) -> None:
        user, req = _user(1_000_000_000_042, 555000111), SendMessage(chat_id=555000111, text="Hi")
        msg, st, _ = await self._run(user, send_err=TelegramBadRequest(req, "chat not found"))
        msg.answer.assert_awaited_once_with("admin_user_message_sent_error")
        st.clear.assert_awaited_once()
        html_err = TelegramBadRequest(req, "Bad Request: can't parse entities: Can't find end tag")
        msg2, st2, _ = await self._run(user, text="<b>x", send_err=html_err)
        self.assertEqual(msg2.answer.await_args.args, ("admin_broadcast_invalid_html",))
        markup = msg2.answer.await_args.kwargs["reply_markup"]
        self.assertEqual(markup.inline_keyboard[0][0].callback_data, "uc:1000000000042:l0")
        st2.clear.assert_not_awaited()
