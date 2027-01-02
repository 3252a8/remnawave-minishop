"""The bot's side of shared access: the invitation by its link and the button that accepts it."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.handlers.user import family, start_pages
from bot.handlers.user.subscription import core_topup
from bot.middlewares.i18n import JsonI18n
from bot.services import family_notifications
from bot.services.family_access import FamilyAccessError, FamilyPlan
from bot.services.family_links import family_telegram_url
from db.family_models import FamilyMember
from db.models import User

TOKEN = "R" * 43


class TelegramFamilyTests(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.settings = SimpleNamespace(DEFAULT_LANGUAGE="en")
        self.user = User(user_id=20, telegram_id=999, is_banned=False)
        self.owner = User(user_id=10, telegram_id=998, first_name="<b>Alex</b>")
        self.member = FamilyMember(id=8, owner_id=10, name="Mom", devices=2, token=TOKEN)
        self.message = SimpleNamespace(
            chat=SimpleNamespace(type="private", id=999), answer=AsyncMock()
        )
        self.callback = SimpleNamespace(
            data=f"family:accept:{TOKEN}",
            message=self.message,
            answer=AsyncMock(),
            from_user=SimpleNamespace(id=999),
        )
        self.session = AsyncMock()
        self.state = AsyncMock()
        self.i18n_data = {
            "current_language": "en",
            "i18n_instance": SimpleNamespace(
                gettext=lambda _language, key, **kw: key + (f" {kw}" if kw else "")
            ),
        }

    async def _invite(self, **patches: Any) -> None:
        defaults: dict[str, Any] = {
            "invitation": AsyncMock(return_value=self.member),
            "acceptance_conflict": AsyncMock(return_value=("", None)),
            "owner_conflict": AsyncMock(return_value=""),
            "owner_plan": AsyncMock(return_value=FamilyPlan(None, None, seats=2, capacity=5)),
        }
        with (
            patch.multiple(family.family_access, **{**defaults, **patches}),
            patch.object(family.user_dal, "get_user_by_id", AsyncMock(return_value=self.owner)),
        ):
            await family.show_family_invitation(
                self.message,
                token=TOKEN,
                user=self.user,
                settings=self.settings,
                i18n_data=self.i18n_data,
                subscription_service=AsyncMock(),
                session=self.session,
            )

    async def _accept(self, accept: AsyncMock, *, subscribed: bool = True) -> AsyncMock:
        menu = AsyncMock()
        with (
            patch.object(family.family_access, "accept", accept),
            patch.object(
                family.user_dal, "get_user_by_telegram_id", AsyncMock(return_value=self.user)
            ),
            patch.object(
                family, "ensure_required_channel_subscription", AsyncMock(return_value=subscribed)
            ),
            patch.object(family, "callback_message", lambda callback: callback.message),
            patch.object(family, "invalidate_webapp_user_caches", AsyncMock()),
            patch("bot.handlers.user.start_menus.send_main_menu", menu),
        ):
            await family.accept_family_callback(
                self.callback,
                self.state,
                self.settings,
                self.i18n_data,
                AsyncMock(),
                self.session,
            )
        return menu

    async def test_invitation_names_the_owner_and_offers_one_button(self) -> None:
        await self._invite()
        text = self.message.answer.await_args.args[0]
        self.assertIn("&lt;b&gt;Alex&lt;/b&gt;", text)
        self.assertIn("family_invitation_devices_many", text)
        button = self.message.answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        self.assertEqual(button.callback_data, f"family:accept:{TOKEN}")
        # Telegram cuts longer button data.
        self.assertLessEqual(len(button.callback_data), 64)

    async def test_invitation_tells_how_many_devices_the_person_gets(self) -> None:
        for capacity, devices, form in (
            (5, 1, "one"),
            (0, 3, "many"),
            (0, 0, "unlimited"),
            # Invited without a limit before the owner moved to a tariff that has one.
            (5, 0, "one"),
        ):
            with self.subTest(capacity=capacity, devices=devices):
                self.message.answer.reset_mock()
                self.member.devices = devices
                plan = FamilyPlan(None, None, seats=2, capacity=capacity)
                await self._invite(owner_plan=AsyncMock(return_value=plan))
                text = self.message.answer.await_args.args[0]
                self.assertIn(f"family_invitation_devices_{form} ", text)

    def test_invitation_without_a_limit_has_a_text_without_a_number(self) -> None:
        for language in ("ru", "en"):
            texts = json.loads(Path(f"locales/{language}.json").read_text(encoding="utf-8"))
            for form in ("one", "few", "many", "unlimited"):
                with self.subTest(language=language, form=form):
                    text = texts[f"family_invitation_devices_{form}"]
                    self.assertEqual("{count}" in text, form != "unlimited")

    async def test_dead_link_and_own_subscription_are_explained(self) -> None:
        await self._invite(
            invitation=AsyncMock(side_effect=FamilyAccessError("family_link_expired", 410))
        )
        self.message.answer.assert_awaited_once_with("wa_family_link_expired")
        self.message.answer.reset_mock()
        # These two go on from a heading, which the chat does not have.
        await self._invite(invitation=AsyncMock(side_effect=FamilyAccessError("family_own_link")))
        self.message.answer.assert_awaited_once_with("wa_arrival_own_link. wa_family_own_link")
        self.message.answer.reset_mock()
        await self._invite(
            acceptance_conflict=AsyncMock(return_value=("family_own_subscription", None))
        )
        self.message.answer.assert_awaited_once_with("wa_family_own_subscription")
        self.message.answer.reset_mock()
        await self._invite(owner_conflict=AsyncMock(return_value="family_owner_no_room"))
        self.message.answer.assert_awaited_once_with("wa_family_owner_no_room")

    async def test_acceptance_commits_and_returns_to_the_menu(self) -> None:
        menu = await self._accept(AsyncMock(return_value=self.member))
        self.session.commit.assert_awaited_once()
        self.message.answer.assert_awaited_once_with("family_accepted")
        menu.assert_awaited_once()

    async def test_refusal_and_failure_change_nothing(self) -> None:
        for error, text in (
            (FamilyAccessError("family_link_used", 404), "wa_family_link_used"),
            (FamilyAccessError("family_owner_no_room"), "wa_family_owner_no_room"),
            (
                FamilyAccessError("family_already_open"),
                "wa_arrival_already_open. wa_family_already_open",
            ),
            (FamilyAccessError("access_denied", 403), "user_is_banned"),
            (RuntimeError(TOKEN), "wa_family_panel_unavailable"),
        ):
            self.message.answer.reset_mock()
            self.session.reset_mock()
            menu = await self._accept(AsyncMock(side_effect=error))
            self.session.commit.assert_not_awaited()
            self.session.rollback.assert_awaited_once()
            self.message.answer.assert_awaited_once_with(text)
            menu.assert_not_awaited()

    async def test_required_channel_comes_first_and_the_link_is_remembered(self) -> None:
        accept = AsyncMock(return_value=self.member)
        await self._accept(accept, subscribed=False)
        accept.assert_not_awaited()
        self.state.update_data.assert_awaited_once_with(pending_family_token=TOKEN)

    async def test_group_chats_and_strangers_are_ignored(self) -> None:
        accept = AsyncMock()
        self.callback.data = "family:accept:short"
        await self._accept(accept)
        self.callback.data = f"family:accept:{TOKEN}"
        self.message.chat.type = "group"
        await self._accept(accept)
        accept.assert_not_awaited()

    def test_link_opens_the_bot_with_the_token(self) -> None:
        self.assertEqual(
            family_telegram_url("shop_bot", TOKEN), f"https://t.me/shop_bot?start=family_{TOKEN}"
        )

    async def test_add_ons_answer_that_the_plan_is_not_theirs(self) -> None:
        for provider, shared in (("family", True), ("platega", False), (None, False)):
            active = SimpleNamespace(provider=provider) if provider else None
            with (
                patch.object(
                    core_topup.user_dal,
                    "get_user_by_telegram_id",
                    AsyncMock(return_value=self.user),
                ),
                patch.object(
                    core_topup.subscription_dal,
                    "get_active_subscription_by_user_id",
                    AsyncMock(return_value=active),
                ),
            ):
                self.assertIs(
                    await core_topup.UsesSharedAccess()(self.callback, self.session), shared
                )
        await core_topup.shared_access_callback(self.callback, self.i18n_data, self.settings)
        self.callback.answer.assert_awaited_once_with("wa_shared_access", show_alert=True)

    def test_add_ons_are_refused_before_their_own_handlers(self) -> None:
        handlers = [item.callback for item in core_topup.router.callback_query.handlers]
        own = [handler for handler in handlers if handler.__module__ == core_topup.__name__]
        self.assertIs(own[0], core_topup.shared_access_callback)

    async def _open_page(self, mini_app_url: str | None) -> bool:
        opened: bool = await start_pages.open_start_page(
            "family",
            self.message,
            self.state,
            SimpleNamespace(DEFAULT_LANGUAGE="en", SUBSCRIPTION_MINI_APP_URL=mini_app_url),
            self.i18n_data,
            AsyncMock(),
            AsyncMock(),
            self.session,
        )
        return opened

    async def test_start_link_offers_the_section_of_the_mini_app(self) -> None:
        with patch.object(start_pages, "message_bot"):
            self.assertTrue(await self._open_page("https://app.example.com/?lang=en"))
            [[button]] = self.message.answer.await_args.kwargs["reply_markup"].inline_keyboard
            self.assertEqual(
                button.web_app.url, "https://app.example.com/?lang=en&startapp=page_family"
            )
            self.message.answer.reset_mock()
            # Without the Mini App there is nothing to open, so the bot shows its menu.
            self.assertFalse(await self._open_page(None))
            self.message.answer.assert_not_awaited()


class FamilyNoticeTests(IsolatedAsyncioTestCase):
    """What each side reads in Telegram and where the button leads."""

    async def _sent(
        self, notice: str, payload: dict[str, Any], *, language: str = "en", capacity: int = 5
    ) -> list[tuple[int, str, str]]:
        people = {
            10: User(user_id=10, telegram_id=998, first_name="Alex", language_code=language),
            20: User(user_id=20, telegram_id=999, language_code=language),
        }
        session = AsyncMock()
        session.get.return_value = FamilyMember(id=8, owner_id=10, name="<Mom>", devices=2)

        @asynccontextmanager
        async def factory() -> AsyncIterator[AsyncMock]:
            yield session

        bot = AsyncMock()
        ctx = SimpleNamespace(
            session_factory=factory,
            i18n=JsonI18n("locales", default="en"),
            bot=bot,
            subscription_service=AsyncMock(),
            settings=SimpleNamespace(
                DEFAULT_LANGUAGE="en", SUBSCRIPTION_MINI_APP_URL="https://app.example.com/"
            ),
        )
        with (
            patch.object(
                family_notifications.user_dal,
                "get_user_by_id",
                AsyncMock(side_effect=lambda _session, user_id: people[user_id]),
            ),
            patch.object(
                family_notifications,
                "owner_plan",
                AsyncMock(return_value=FamilyPlan(None, None, seats=2, capacity=capacity)),
            ),
            patch.object(
                family_notifications,
                "user_notification_delivery_plan",
                lambda *_args: SimpleNamespace(telegram=True, email=False),
            ),
            patch.object(family_notifications, "log_user_message_delivery", AsyncMock()),
        ):
            await getattr(family_notifications.FamilyNotifications(ctx), notice)("", payload)
        return [
            (
                call.args[0],
                call.args[1],
                call.kwargs["reply_markup"].inline_keyboard[0][0].web_app.url,
            )
            for call in bot.send_message.await_args_list
        ]

    async def test_the_owner_is_led_to_the_list_of_people(self) -> None:
        section = "https://app.example.com/family"
        ended = {"membership_id": 8, "owner_id": 10, "member_id": 20, "reason": "left"}
        choice = {"owner_id": 10, "choose_until": "2026-02-10T12:00:00+00:00"}
        for notice, payload in (
            ("on_member_joined", {"membership_id": 8, "owner_id": 10}),
            ("on_access_ended", ended),
            ("on_choice_required", choice),
        ):
            with self.subTest(notice=notice):
                [(chat, _text, url)] = await self._sent(notice, payload)
                self.assertEqual((chat, url), (998, section))
        [(_chat, text, _url)] = await self._sent("on_choice_required", choice, language="ru")
        self.assertIn("10.02.2026", text)
        self.assertNotIn("{", text)

    async def test_the_person_who_lost_access_is_led_home(self) -> None:
        sent = await self._sent(
            "on_access_ended",
            {"membership_id": 8, "owner_id": 10, "member_id": 20, "reason": "closed_by_admin"},
        )
        self.assertEqual(
            [(chat, url) for chat, _text, url in sent],
            [(999, "https://app.example.com/home"), (998, "https://app.example.com/family")],
        )
        self.assertNotIn("Alex", sent[0][1])

    async def test_devices_come_back_only_when_they_were_taken(self) -> None:
        for reason in ("left", "own_subscription", "closed_by_admin"):
            payload = {"membership_id": 8, "owner_id": 10, "member_id": 20, "reason": reason}
            for language, returned in (
                ("en", "The devices are yours again."),
                ("ru", "Устройства вернулись вам."),
            ):
                for capacity in (5, 0):
                    with self.subTest(reason=reason, language=language, capacity=capacity):
                        sent = await self._sent(
                            "on_access_ended", payload, language=language, capacity=capacity
                        )
                        text = next(text for chat, text, _url in sent if chat == 998)
                        self.assertIn("&lt;Mom&gt;", text)
                        self.assertEqual(returned in text, bool(capacity))
