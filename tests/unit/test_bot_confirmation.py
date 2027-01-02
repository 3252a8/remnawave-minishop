import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from aiogram import Bot, Dispatcher, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Update

from bot.handlers.user import checkout_email
from bot.keyboards.inline.user_keyboards_context import payment_methods_back_callback
from bot.keyboards.inline.user_keyboards_payments import get_yk_autopay_choice_keyboard
from bot.middlewares.confirmation import ConfirmationMiddleware, protect_confirmation


@pytest.mark.parametrize(
    "action",
    [
        "autorenew:confirm:5:0:bot",
        "tariff_change:apply:standard:d:bot",
        "tariff_change:pay:premium:49:bot",
        "trial_action:confirm_activate",
        "pm:delete:8:p1:bot",
        "pay_yk_use_saved:8:1:100:subscription",
        "broadcast_final_action:send",
        "promo_unlimited_validity",
        "bulk_promo_unlimited_validity",
        "promo_delete_confirm:8:1",
        "admin_ads:delete_confirm:8:1",
        "user_action:set_tariff:8:standard",
    ],
)
def test_confirmation_can_dispatch_once_on_the_bound_message(action):
    async def check():
        storage = MemoryStorage()
        dispatcher = Dispatcher(storage=storage, events_isolation=SimpleEventIsolation())
        root = Router()
        root.callback_query.outer_middleware(ConfirmationMiddleware())
        child = Router()
        root.include_router(child)
        dispatcher.include_router(root)
        mutations = []

        @child.callback_query(F.data == action)
        async def apply(callback):
            await asyncio.sleep(0)
            assert callback.bot is not None
            mutations.append(callback.data)

        @child.callback_query(F.data == "return")
        async def return_to_original_view(callback):
            return callback.data

        bot = Bot("123:testing")
        state = FSMContext(storage, StorageKey(bot_id=123, chat_id=42, user_id=42))
        i18n = SimpleNamespace(gettext=lambda lang, key: key)
        settings = SimpleNamespace(DEFAULT_LANGUAGE="en")

        async def tap(n, value, message_id=20):
            update = Update.model_validate(
                {
                    "update_id": n,
                    "callback_query": {
                        "id": str(n),
                        "chat_instance": "chat",
                        "from": {"id": 42, "first_name": "Test", "is_bot": False},
                        "data": value,
                        "message": {
                            "message_id": message_id,
                            "chat": {"id": 42, "type": "private"},
                            "date": 1_700_000_000,
                            "text": "Confirm",
                        },
                    },
                }
            )
            await dispatcher.feed_update(bot, update, settings=settings, i18n_instance=i18n)

        async def render():
            original = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="Yes", callback_data=action)]]
            )
            protected = await protect_confirmation(state, original, message_id=20)
            token = protected.inline_keyboard[0][0].callback_data
            assert token and token.startswith("confirm:") and len(token.encode()) <= 64
            assert original.inline_keyboard[0][0].callback_data == action
            return token

        try:
            with patch.object(Bot, "__call__", new_callable=AsyncMock, return_value=True) as answer:
                old_token = await render()
                token = await render()
                assert token != old_token
                await tap(1, old_token)
                await tap(2, token, message_id=21)
                await tap(3, action)
                assert mutations == []
                await asyncio.gather(tap(4, token), tap(5, token))
                assert mutations == [action]
                token = await render()
                await tap(6, "return")
                await tap(7, token)
                assert mutations == [action]
                assert answer.await_count == 5
        finally:
            await bot.session.close()

    asyncio.run(check())


def _run_with_confirmation(action: str, body, *, outer_mw=None, extra_data=None):
    async def check():
        storage = MemoryStorage()
        dispatcher = Dispatcher(storage=storage, events_isolation=SimpleEventIsolation())
        if outer_mw is not None:
            dispatcher.update.outer_middleware(outer_mw)
        root = Router()
        root.callback_query.outer_middleware(ConfirmationMiddleware())
        received: list[str] = []

        @root.callback_query(F.data == action)
        async def on_action(callback):
            received.append(callback.data)

        dispatcher.include_router(root)
        bot = Bot("123:testing")
        state = FSMContext(storage, StorageKey(bot_id=123, chat_id=42, user_id=42))
        i18n = SimpleNamespace(gettext=lambda lang, key: key)
        settings = SimpleNamespace(DEFAULT_LANGUAGE="en")

        async def tap(uid: int, data: str, mid: int = 20):
            msg = {"message_id": mid, "chat": {"id": 42, "type": "private"}, "date": 1_700_000_000}
            user = {"id": 42, "first_name": "Test", "is_bot": False}
            cb = {"id": str(uid), "chat_instance": "c", "from": user, "data": data, "message": msg}
            update = Update.model_validate({"update_id": uid, "callback_query": cb})
            await dispatcher.feed_update(
                bot, update, settings=settings, i18n_instance=i18n, **(extra_data or {})
            )

        try:
            with patch.object(Bot, "__call__", new_callable=AsyncMock, return_value=True) as call:
                await body(state, i18n, tap, received, call)
        finally:
            await bot.session.close()

    asyncio.run(check())


@pytest.mark.parametrize(
    ("action", "protected"),
    [
        ("tariff_change:pay:premium:49:bot", True),
        ("pay_yk_use_saved:1:100.0:8:subscription", True),
        ("pay_stars:1:50:subscription", False),
        (None, False),
    ],
)
def test_checkout_email_finish_protects_resumed_confirmation_actions(action, protected):
    async def body(state, i18n, tap, received, _call):
        await state.set_state(checkout_email.VerifyCheckoutEmail.code)
        await state.update_data(checkout_resume=action, checkout_account=42)
        msg = SimpleNamespace(answer=AsyncMock(return_value=SimpleNamespace(message_id=30)))
        await checkout_email.finish(msg, state, {"i18n_instance": i18n, "current_language": "en"})
        assert await state.get_state() is None
        if action is None:
            assert msg.answer.await_args.kwargs == {}
            return
        button = msg.answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        assert button.callback_data.startswith("confirm:") is protected
        await tap(1, button.callback_data, 30)
        await tap(2, button.callback_data, 30)
        assert received == ([action] if protected else [action, action])

    _run_with_confirmation(action or "", body)


@pytest.mark.parametrize("suffix", ["", ":bot"])
def test_tariff_upgrade_back_button_passes_confirmation_middleware(suffix):
    sale_mode = f"tariff_upgrade@plan{'|bot' if suffix else ''}"
    expected = f"tariff_change:confirm_pay:plan:150.0{suffix}"

    async def body(_state, i18n, tap, received, call):
        kb = get_yk_autopay_choice_keyboard(1, 150.0, "en", i18n, False, sale_mode)
        back = kb.inline_keyboard[-1][0].callback_data
        assert payment_methods_back_callback("1", sale_mode, price=150.0) == expected == back
        await tap(1, back)
        assert received == [expected]
        call.assert_not_awaited()

    _run_with_confirmation(expected, body)


def test_long_checkout_actions_roundtrip_only_for_the_recipient():
    from unittest.mock import Mock

    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    from bot.middlewares.callback_payload import compact_markup, resolve_action
    from bot.payment_providers import iter_provider_specs
    from config.settings import Settings

    async def run():
        settings = Mock(spec=Settings)
        settings.REDIS_URL = ""
        sale_mode = "subscription@длинный_тариф|d30|bot|hwid_renewal"
        actions = [
            spec.callback_data(value="1", rub_price=299.0, stars_price=300, sale_mode=sale_mode)
            for spec in iter_provider_specs()
            if spec.callback_prefix
        ]
        assert actions
        actions.extend(
            [
                f"pay_yk_saved_list:1:299.0:{sale_mode}",
                f"tariff_change:confirm_pay:1:299.0:{sale_mode}",
            ]
        )
        for raw in actions:
            assert raw and len(raw.encode("utf-8")) > 64
            markup = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(text="Pay", callback_data=raw),
                        InlineKeyboardButton(text="Back", callback_data="back"),
                    ]
                ]
            )
            converted = await compact_markup(markup, settings, 1, 42)
            token = converted.inline_keyboard[0][0].callback_data
            assert token and len(token.encode()) <= 64
            assert await resolve_action(settings, 1, 42, token) == raw
            assert await resolve_action(settings, 1, 43, token) is None
            assert markup.inline_keyboard[0][0].callback_data == raw
            assert converted.inline_keyboard[0][1].callback_data == "back"

    asyncio.run(run())


def test_confirmation_expired_uses_i18n_data_language():
    i18n = SimpleNamespace(gettext=lambda lang, key: f"{lang}:{key}")

    async def body(_state, _i18n, tap, _received, call):
        await tap(1, "confirm:stale")
        assert call.await_args
        assert call.await_args.args[0].text == "ru:telegram_confirmation_expired"

    _run_with_confirmation(
        "unused", body, extra_data={"i18n_data": {"i18n_instance": i18n, "current_language": "ru"}}
    )


@pytest.mark.parametrize(
    ("action", "mode", "allowed"),
    [
        ("pay_yk_use_saved:1:100.0:8:subscription", "confirm", False),
        ("tariff_change:pay:premium:49:bot", "confirm", False),
        ("pm:delete:8:p1:bot", "confirm", True),
        ("pay_stars:1:299.0:subscription@long_plan_name", "cb64", False),
    ],
)
def test_suspended_user_cannot_bypass_via_confirmation_or_cb64(action, mode, allowed):
    from bot.middlewares.ban_check_middleware import BanCheckMiddleware

    i18n = SimpleNamespace(gettext=lambda lang, key: f"{lang}:{key}")
    acct = SimpleNamespace(is_banned=False, language_code="ru", suspended_subscription_id=82)
    extra = {
        "session": SimpleNamespace(),
        "i18n_data": {"i18n_instance": i18n, "current_language": "ru"},
        "telegram_account_lookup": (42, acct),
    }

    async def body(state, _i18n, tap, received, call):
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="Go", callback_data=action)]]
        )
        token = "cb64:tok"
        if mode == "confirm":
            token = (await protect_confirmation(state, kb, message_id=20)).inline_keyboard[0][
                0
            ].callback_data or ""
        with patch("bot.middlewares.confirmation.resolve_action", AsyncMock(return_value=action)):
            await tap(1, token)
        assert received == ([action] if allowed else [])
        if not allowed:
            assert call.await_args
            assert call.await_args.args[0].text == "ru:wa_subscription_suspended"

    _run_with_confirmation(
        action,
        body,
        outer_mw=BanCheckMiddleware(SimpleNamespace(DEFAULT_LANGUAGE="en"), i18n),
        extra_data=extra,
    )
