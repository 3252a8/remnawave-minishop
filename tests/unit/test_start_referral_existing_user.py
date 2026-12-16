from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from bot.handlers.user.start import start_command_handler
from config.settings_models import ReferralSettings

USER_ID = 20
LINK_OWNER_ID = 7


def _referral_settings(*, enabled: bool = True) -> ReferralSettings:
    return ReferralSettings(
        enabled=enabled,
        bonus_days_inviter_1_month=7,
        bonus_days_inviter_3_months=7,
        bonus_days_inviter_6_months=7,
        bonus_days_inviter_12_months=7,
        bonus_days_referee_1_month=3,
        bonus_days_referee_3_months=3,
        bonus_days_referee_6_months=3,
        bonus_days_referee_12_months=3,
        one_bonus_per_referee=False,
        welcome_bonus_days=0,
        welcome_bonus_without_telegram_enabled=True,
        legacy_refs_enabled=True,
    )


class StartReferralExistingUserTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        guard = patch("bot.services.advertising.capture.capture_contact", AsyncMock())
        guard.start()
        self.addCleanup(guard.stop)

    async def _start(
        self,
        *,
        referred_by_id: int | None = None,
        link_owner_id: int | None = LINK_OWNER_ID,
        active: bool = False,
        check_error: Exception | None = None,
        program_enabled: bool = True,
        chat_type: str = "private",
    ) -> tuple[list[str], AsyncMock, AsyncMock]:
        from db.models import User

        user = User(
            user_id=USER_ID,
            telegram_id=42,
            language_code="en",
            username="alice",
            first_name="Alice",
            last_name="Example",
            referred_by_id=referred_by_id,
        )
        link_owner = (
            None
            if link_owner_id is None
            else SimpleNamespace(user_id=link_owner_id, is_banned=False)
        )
        message = SimpleNamespace(
            text="/start ref_uCODE",
            from_user=SimpleNamespace(
                id=42,
                username="alice",
                first_name="Alice",
                last_name="Example",
                full_name="Alice Example",
            ),
            bot=AsyncMock(id=123),
            chat=SimpleNamespace(id=42, type=chat_type),
            message_id=1,
            date=datetime.now(UTC),
            answer=AsyncMock(),
        )
        ref_match = Mock()
        ref_match.group.return_value = "uCODE"
        settings = SimpleNamespace(
            DEFAULT_LANGUAGE="en",
            ADMIN_IDS=[],
            BOOTSTRAP_OWNER_TELEGRAM_ID=None,
            BOOTSTRAP_OWNER_EMAIL=None,
            DISABLE_WELCOME_MESSAGE=False,
            REGISTRATION_INVITE_ONLY_ENABLED=False,
            LEGACY_REFS=True,
            INVITE_LINK_PREFIX="",
            compatibility_settings=SimpleNamespace(remnashop_referral_code_compat_enabled=False),
            referral_settings=_referral_settings(enabled=program_enabled),
            tariffs_config=None,
        )
        subscription_service = SimpleNamespace(
            has_active_subscription=AsyncMock(return_value=active, side_effect=check_error)
        )
        i18n = SimpleNamespace(gettext=lambda lang, key, **kwargs: key)
        update_user = AsyncMock()
        with (
            patch(
                "bot.handlers.user.start_flow.user_dal.get_user_by_telegram_id",
                AsyncMock(return_value=user),
            ),
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=link_owner),
            ),
            patch("bot.handlers.user.start_flow.user_dal.update_user", update_user),
            patch(
                "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                AsyncMock(return_value=True),
            ),
            patch("bot.handlers.user.start_flow.send_main_menu", AsyncMock()) as menu,
        ):
            await start_command_handler(
                message=message,
                state=SimpleNamespace(clear=AsyncMock()),
                settings=settings,
                i18n_data={"current_language": "en", "i18n_instance": i18n},
                subscription_service=subscription_service,
                referral_service=AsyncMock(),
                session=AsyncMock(),
                ref_match=ref_match,
            )
        answers = [call.args[0] for call in message.answer.await_args_list]
        return answers, update_user, menu

    def _payload(self, update_user: AsyncMock) -> dict[str, Any]:
        if not update_user.await_args:
            return {}
        payload: dict[str, Any] = update_user.await_args.args[2]
        return payload

    async def test_registered_user_learns_why_the_link_did_not_apply(self) -> None:
        for referred_by_id, active, key in (
            (None, True, "start_referral_active_subscription"),
            (8, False, "start_referral_other_inviter"),
        ):
            with self.subTest(referred_by_id=referred_by_id, active=active):
                answers, update_user, menu = await self._start(
                    referred_by_id=referred_by_id, active=active
                )
                self.assertEqual(answers, ["welcome", key])
                self.assertNotIn("referred_by_id", self._payload(update_user))
                menu.assert_awaited_once()

    async def test_failed_check_keeps_invitation_unassigned(self) -> None:
        answers, update_user, menu = await self._start(check_error=TimeoutError())
        self.assertEqual(answers, ["welcome", "start_referral_check_failed"])
        self.assertNotIn("referred_by_id", self._payload(update_user))
        menu.assert_awaited_once()

    async def test_repeated_link_of_the_same_inviter_is_already_counted(self) -> None:
        answers, update_user, menu = await self._start(referred_by_id=LINK_OWNER_ID)

        self.assertEqual(answers, ["welcome", "start_referral_already_counted"])
        self.assertNotIn("referred_by_id", self._payload(update_user))
        menu.assert_awaited_once()

    async def test_own_link_is_named_as_such(self) -> None:
        answers, _, menu = await self._start(link_owner_id=USER_ID)

        self.assertEqual(answers, ["welcome", "start_referral_own_link"])
        menu.assert_awaited_once()

    async def test_link_attributed_to_an_inactive_user_stays_silent(self) -> None:
        answers, update_user, menu = await self._start(active=False)

        self.assertEqual(answers, ["welcome"])
        self.assertEqual(self._payload(update_user).get("referred_by_id"), LINK_OWNER_ID)
        menu.assert_awaited_once()

    async def test_unknown_code_disabled_program_and_groups_stay_silent(self) -> None:
        cases = {
            "unknown code": self._start(link_owner_id=None),
            "program disabled": self._start(program_enabled=False, active=True),
            "group chat": self._start(chat_type="group", active=True),
        }
        for case, start in cases.items():
            with self.subTest(case=case):
                answers, _, menu = await start
                self.assertEqual(answers, ["welcome"])
                menu.assert_awaited_once()
