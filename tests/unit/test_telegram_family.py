"""The bot's side of shared access: the invitation by its link and the button that accepts it."""

from types import SimpleNamespace
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from bot.handlers.user import family
from bot.handlers.user.subscription import core_topup
from bot.services.family_access import FamilyAccessError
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

    async def test_dead_link_and_own_subscription_are_explained(self) -> None:
        await self._invite(
            invitation=AsyncMock(side_effect=FamilyAccessError("family_link_expired", 410))
        )
        self.message.answer.assert_awaited_once_with("wa_family_link_expired")
        self.message.answer.reset_mock()
        await self._invite(
            acceptance_conflict=AsyncMock(return_value=("family_own_subscription", None))
        )
        self.message.answer.assert_awaited_once_with("wa_family_own_subscription")

    async def test_acceptance_commits_and_returns_to_the_menu(self) -> None:
        menu = await self._accept(AsyncMock(return_value=self.member))
        self.session.commit.assert_awaited_once()
        self.message.answer.assert_awaited_once_with("family_accepted")
        menu.assert_awaited_once()

    async def test_refusal_and_failure_change_nothing(self) -> None:
        for error, text in (
            (FamilyAccessError("family_link_used", 404), "wa_family_link_used"),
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
