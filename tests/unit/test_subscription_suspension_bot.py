import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import AnswerInlineQuery, AnswerPreCheckoutQuery

from bot.middlewares.ban_check_middleware import BanCheckMiddleware


class SubscriptionSuspensionBotTests(unittest.IsolatedAsyncioTestCase):
    async def test_menu_and_support_reach_handlers_and_old_personal_checkouts_do_not(self):
        middleware = BanCheckMiddleware(Mock(), Mock())
        account = SimpleNamespace(is_banned=False, language_code="ru", suspended_subscription_id=82)
        data = {"session": Mock(), "event_from_user": SimpleNamespace(id=42), "bot": Mock()}
        with patch("db.dal.user_dal.get_user_by_telegram_id", AsyncMock(return_value=account)):
            for button, invoice, allowed in (
                (None, None, True),
                ("support", None, True),
                ("pay_stars:1:10:subscription", None, False),
                ("pay_stars:1:10:subscription|gift", None, True),
                ("tariff_change:pay:premium:49:bot", None, False),
                (None, "1:1:subscription", False),
                (None, "1:1:subscription|gift", True),
            ):
                callback = SimpleNamespace(data=button, answer=AsyncMock()) if button else None
                checkout = (
                    SimpleNamespace(invoice_payload=invoice, answer=AsyncMock())
                    if invoice
                    else None
                )
                event = SimpleNamespace(callback_query=callback, pre_checkout_query=checkout)
                handler = AsyncMock()
                with self.subTest(button=button, invoice=invoice):
                    await middleware(handler, event, data)
                    self.assertEqual(handler.await_count, int(allowed))
                    if not allowed:
                        (callback or checkout).answer.assert_awaited_once()

    async def test_banned_user_pre_checkout_and_inline_queries_are_answered_cleanly(self):
        i18n = SimpleNamespace(gettext=lambda lang, key: f"{lang}:{key}")
        mw = BanCheckMiddleware(
            SimpleNamespace(DEFAULT_LANGUAGE="en", support_settings=SimpleNamespace(link=None)),
            i18n,
        )
        bot = SimpleNamespace(send_message=AsyncMock())
        user = SimpleNamespace(is_banned=True, language_code="ru", suspended_subscription_id=None)
        data = {
            "session": Mock(),
            "event_from_user": SimpleNamespace(id=42, username="banned"),
            "bot": bot,
            "i18n_data": {"i18n_instance": i18n, "current_language": "ru"},
            "telegram_account_lookup": (42, user),
        }
        p_err = TelegramBadRequest(
            method=AnswerPreCheckoutQuery(pre_checkout_query_id="1", ok=False), message="expired"
        )
        i_err = TelegramBadRequest(
            method=AnswerInlineQuery(inline_query_id="1", results=[]), message="expired"
        )
        for err_p, err_i in ((None, None), (p_err, i_err)):
            pre_q, inl_q = (
                SimpleNamespace(answer=AsyncMock(side_effect=err_p)),
                SimpleNamespace(answer=AsyncMock(side_effect=err_i)),
            )
            for ev in (
                SimpleNamespace(pre_checkout_query=pre_q),
                SimpleNamespace(inline_query=inl_q),
            ):
                handler = AsyncMock()
                await mw(handler, ev, data)
                self.assertEqual(handler.await_count, 0)
            pre_q.answer.assert_awaited_once_with(ok=False, error_message="ru:user_is_banned")
            inl_q.answer.assert_awaited_once_with(results=[], cache_time=1, is_personal=True)
            bot.send_message.assert_not_awaited()
