from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from bot.handlers.user import checkout_email as bot
from bot.services.checkout_email import checkout_email_missing


class CheckoutEmailRequirementTests(IsolatedAsyncioTestCase):
    async def test_existing_verified_secondary_and_legacy_primary(self):
        settings = SimpleNamespace(
            CHECKOUT_VERIFIED_EMAIL_REQUIRED=True, smtp_delivery_configured=True
        )
        user = SimpleNamespace(user_id=123, email="buyer@example.test", email_verified_at=None)
        with patch(
            "bot.services.checkout_email.user_email_dal.list_user_email_addresses",
            new_callable=AsyncMock,
        ) as addresses:
            addresses.return_value = []
            self.assertTrue(await checkout_email_missing(None, settings, user))
            addresses.return_value = [SimpleNamespace(verified_at=datetime.now(UTC))]
            self.assertFalse(await checkout_email_missing(None, settings, user))
            addresses.reset_mock()
            user.email_verified_at = datetime.now(UTC)
            self.assertFalse(await checkout_email_missing(None, settings, user))
            addresses.assert_not_awaited()
            user.email_verified_at = None
            settings.smtp_delivery_configured = False
            self.assertFalse(await checkout_email_missing(None, settings, user))
            addresses.assert_not_awaited()

    async def test_bot_challenges_stars_creation_and_preserves_exact_callback(self):
        settings = SimpleNamespace(
            CHECKOUT_VERIFIED_EMAIL_REQUIRED=True, smtp_delivery_configured=True
        )
        user = SimpleNamespace(user_id=123, email=None, email_verified_at=None)
        callback = SimpleNamespace(
            data="pay_stars:1:45:subscription",
            from_user=SimpleNamespace(id=986),
            message=AsyncMock(),
            answer=AsyncMock(),
        )
        data = {
            "session": AsyncMock(),
            "settings": settings,
            "state": AsyncMock(),
            "i18n_data": {"i18n_instance": MagicMock(), "current_language": "en"},
        }
        data["i18n_data"]["i18n_instance"].gettext.side_effect = lambda lang, key: key
        with (
            patch.object(bot.user_dal, "get_user_by_telegram_id", AsyncMock(return_value=user)),
            patch.object(
                bot.user_email_dal, "list_user_email_addresses", AsyncMock(return_value=[])
            ),
            patch.object(bot, "callback_message", return_value=callback.message),
        ):
            self.assertTrue(await bot.prompt_if_required(callback, data))
            data["state"].update_data.assert_awaited_once_with(
                checkout_resume=callback.data, checkout_account=123
            )
            callback.data = "main_action:back_to_main"
            self.assertFalse(await bot.prompt_if_required(callback, data))

    async def test_conflict_requires_explicit_merge_after_email_proof(self):
        user = SimpleNamespace(user_id=17, email=None, email_verified_at=None, is_banned=False)
        source = SimpleNamespace(user_id=18)
        state = AsyncMock()
        state.get_data.return_value = {
            "checkout_account": 17,
            "checkout_resume": "pay_stars:1:50:subscription",
            "checkout_address": "buyer@example.test",
        }
        session = AsyncMock()
        message = AsyncMock(text="123456")
        email = AsyncMock()
        email.verify_code.return_value = SimpleNamespace(ok=True)
        strings = {"i18n_instance": MagicMock(), "current_language": "en"}
        strings["i18n_instance"].gettext.side_effect = lambda lang, key: key
        with (
            patch.object(bot, "target", AsyncMock(return_value=user)),
            patch.object(bot.user_dal, "lock_user_by_id", AsyncMock(return_value=user)),
            patch.object(bot, "owner", AsyncMock(return_value=source)),
            patch.object(bot, "merge_confirmed_accounts", new_callable=AsyncMock) as merge_now,
        ):
            await bot.code(message, state, strings, session, email, AsyncMock())
            state.set_state.assert_awaited_once_with(bot.VerifyCheckoutEmail.merge)
            merge_now.assert_not_awaited()
            email.verify_code.assert_awaited_once_with(
                session,
                email="buyer@example.test",
                purpose="link_email",
                code="123456",
                target_user_id=17,
            )

    async def test_confirmed_merge_refreshes_both_cabinet_profiles(self):
        user = SimpleNamespace(user_id=17, is_banned=False, panel_user_uuid=None)
        source = SimpleNamespace(user_id=18, is_banned=False, panel_user_uuid=None)
        state = AsyncMock()
        state.get_data.return_value = {
            "checkout_account": 17,
            "checkout_source": 18,
            "checkout_until": datetime.now(UTC).timestamp() + 60,
            "checkout_address": "buyer@example.test",
        }
        callback = MagicMock(from_user=SimpleNamespace(id=17))
        callback.answer = AsyncMock()
        settings = SimpleNamespace()
        subscriptions = AsyncMock()
        with (
            patch.object(bot.user_dal, "get_user_by_telegram_id", AsyncMock(return_value=user)),
            patch.object(bot, "owner", AsyncMock(return_value=source)),
            patch.object(bot, "callback_message", return_value=AsyncMock()),
            patch.object(bot, "merge_confirmed_accounts", AsyncMock(return_value=user)) as merge,
            patch.object(bot, "invalidate_webapp_user_caches", AsyncMock()) as invalidate,
            patch.object(bot, "finish", AsyncMock()) as finish,
        ):
            await bot.merge(callback, state, {}, AsyncMock(), settings, subscriptions)
        self.assertEqual(merge.await_args.kwargs["source_user_id"], 18)
        self.assertEqual(merge.await_args.kwargs["target_user_id"], 17)
        invalidate.assert_awaited_once_with(settings, 17, 18, include_devices=True)
        finish.assert_awaited_once()

    async def test_confirmed_merge_removes_source_panel_user_only_after_target_exists(self):
        for target_exists in (False, True):
            with self.subTest(target_exists=target_exists):
                user = SimpleNamespace(user_id=17, is_banned=False, panel_user_uuid="panel-target")
                source = SimpleNamespace(
                    user_id=18, is_banned=False, panel_user_uuid="panel-source"
                )
                state = AsyncMock()
                state.get_data.return_value = {
                    "checkout_account": 17,
                    "checkout_source": 18,
                    "checkout_until": datetime.now(UTC).timestamp() + 60,
                    "checkout_address": "buyer@example.test",
                }
                callback = MagicMock(from_user=SimpleNamespace(id=17))
                callback.answer = AsyncMock()
                panel = SimpleNamespace(
                    get_user_by_uuid=AsyncMock(
                        return_value={"uuid": "panel-target"} if target_exists else None
                    ),
                    delete_user_from_panel=AsyncMock(return_value=True),
                )
                subscriptions = SimpleNamespace(
                    panel_service=panel, sync_main_traffic_limit_to_panel=AsyncMock()
                )
                with (
                    patch.object(
                        bot.user_dal, "get_user_by_telegram_id", AsyncMock(return_value=user)
                    ),
                    patch.object(bot, "owner", AsyncMock(return_value=source)),
                    patch.object(bot, "callback_message", return_value=AsyncMock()),
                    patch.object(bot, "merge_confirmed_accounts", AsyncMock(return_value=user)),
                    patch.object(bot, "invalidate_webapp_user_caches", AsyncMock()),
                    patch.object(bot, "finish", AsyncMock()),
                ):
                    await bot.merge(
                        callback, state, {}, AsyncMock(), SimpleNamespace(), subscriptions
                    )
                if target_exists:
                    panel.delete_user_from_panel.assert_awaited_once_with(
                        "panel-source", log_response=False
                    )
                else:
                    panel.delete_user_from_panel.assert_not_awaited()
                panel.get_user_by_uuid.assert_awaited_once_with("panel-target", use_cache=False)
                subscriptions.sync_main_traffic_limit_to_panel.assert_awaited_once()


def _strings():
    strings = {"i18n_instance": MagicMock(), "current_language": "en"}
    strings["i18n_instance"].gettext.side_effect = lambda lang, key, **kw: (
        f"{key}:{kw['email']}" if "email" in kw else f"{key}:{kw['seconds']}" if kw else key
    )
    return strings


def _buttons(markup):
    return [(row[0].text, row[0].callback_data) for row in markup.inline_keyboard]


CODE_EXITS = [
    ("wa_resend_code", "checkout_email:resend"),
    ("wa_checkout_email_bot_other", "checkout_email:begin"),
    ("cancel_button", "main_action:back_to_main"),
]


class CheckoutEmailExitTests(IsolatedAsyncioTestCase):
    def _state(self, current=None, **data):
        state = AsyncMock()
        state.get_data.return_value = {
            "checkout_account": 17,
            "checkout_resume": "pay_stars:1:50:subscription",
            **data,
        }
        state.get_state.return_value = current
        return state

    async def test_code_prompt_and_wrong_code_offer_resend_other_address_and_cancel(self):
        user = SimpleNamespace(user_id=17, is_banned=False)
        strings = _strings()
        email = AsyncMock()
        email.request_code.return_value = SimpleNamespace(ok=True)
        message = AsyncMock(text="Buyer@Example.test")
        state = self._state()
        with patch.object(bot, "target", AsyncMock(return_value=user)):
            await bot.address(message, state, strings, AsyncMock(), email)
            state.set_state.assert_awaited_once_with(bot.VerifyCheckoutEmail.code)
            prompt = message.answer.await_args
            self.assertEqual(prompt.args, ("wa_checkout_email_bot_code",))
            self.assertEqual(_buttons(prompt.kwargs["reply_markup"]), CODE_EXITS)

            message = AsyncMock(text="000000")
            email.verify_code.return_value = SimpleNamespace(ok=False)
            state = self._state(checkout_address="buyer@example.test")
            await bot.code(message, state, strings, AsyncMock(), email, AsyncMock())
        error = message.answer.await_args
        self.assertEqual(error.args, ("wa_checkout_email_bot_error",))
        self.assertEqual(_buttons(error.kwargs["reply_markup"]), CODE_EXITS)
        state.set_state.assert_not_awaited()

    async def test_merge_question_offers_other_address_and_cancel_and_repeats_on_text(self):
        user = SimpleNamespace(user_id=17, email=None, email_verified_at=None, is_banned=False)
        strings = _strings()
        email = AsyncMock()
        email.verify_code.return_value = SimpleNamespace(ok=True)
        message = AsyncMock(text="123456")
        state = self._state(checkout_address="buyer@example.test")
        expected = [
            ("wa_checkout_email_bot_merge", "checkout_email:merge"),
            ("wa_checkout_email_bot_other", "checkout_email:begin"),
            ("cancel_button", "main_action:back_to_main"),
        ]
        with (
            patch.object(bot, "target", AsyncMock(return_value=user)),
            patch.object(bot.user_dal, "lock_user_by_id", AsyncMock(return_value=user)),
            patch.object(bot, "owner", AsyncMock(return_value=SimpleNamespace(user_id=18))),
        ):
            await bot.code(message, state, strings, AsyncMock(), email, AsyncMock())
            conflict = message.answer.await_args
            self.assertEqual(_buttons(conflict.kwargs["reply_markup"]), expected)

            reply = AsyncMock(text="another@example.test")
            await bot.merge_pending(reply, state, strings, AsyncMock())
        reply.answer.assert_awaited_once()
        self.assertEqual(reply.answer.await_args.args, ("wa_checkout_email_bot_conflict",))
        self.assertEqual(_buttons(reply.answer.await_args.kwargs["reply_markup"]), expected)

    async def test_address_prompt_offers_cancel(self):
        callback = SimpleNamespace(message=AsyncMock(), answer=AsyncMock())
        state = self._state()
        with patch.object(bot, "callback_message", return_value=callback.message):
            await bot.begin(callback, state, _strings())
        state.set_state.assert_awaited_once_with(bot.VerifyCheckoutEmail.address)
        markup = callback.message.answer.await_args.kwargs["reply_markup"]
        self.assertEqual(_buttons(markup), [("cancel_button", "main_action:back_to_main")])

    async def test_resend_requests_a_new_code_for_the_saved_address(self):
        user = SimpleNamespace(user_id=17, is_banned=False)
        session = AsyncMock()
        email = AsyncMock()
        email.request_code.return_value = SimpleNamespace(ok=True)
        callback = SimpleNamespace(from_user=SimpleNamespace(id=986), answer=AsyncMock())
        state = self._state(bot.VerifyCheckoutEmail.code.state, checkout_address="b@example.test")
        with patch.object(bot.user_dal, "get_user_by_telegram_id", AsyncMock(return_value=user)):
            await bot.resend(callback, state, _strings(), session, email)
            email.request_code.assert_awaited_once_with(
                session,
                email="b@example.test",
                purpose="link_email",
                language_code="en",
                target_user_id=17,
            )
            callback.answer.assert_awaited_once_with("wa_email_sent_to:b@example.test")

            callback.answer.reset_mock()
            email.request_code.return_value = SimpleNamespace(
                ok=False, error="rate_limited", retry_after=42
            )
            await bot.resend(callback, state, _strings(), session, email)
            callback.answer.assert_awaited_once_with("wa_auth_resend_wait:42", show_alert=True)

    async def test_resend_outside_code_step_does_not_send_mail(self):
        email = AsyncMock()
        callback = SimpleNamespace(from_user=SimpleNamespace(id=986), answer=AsyncMock())
        for state in (
            self._state(bot.VerifyCheckoutEmail.merge.state, checkout_address="b@example.test"),
            self._state(bot.VerifyCheckoutEmail.code.state),
        ):
            callback.answer.reset_mock()
            await bot.resend(callback, state, _strings(), AsyncMock(), email)
            callback.answer.assert_awaited_once_with("wa_checkout_email_bot_error", show_alert=True)
        email.request_code.assert_not_awaited()

    def test_router_handles_resend_and_text_during_merge(self):
        router = bot.build_checkout_email_router()
        callbacks = {handler.callback for handler in router.callback_query.handlers}
        messages = {handler.callback for handler in router.message.handlers}
        self.assertIn(bot.resend, callbacks)
        self.assertIn(bot.merge_pending, messages)
