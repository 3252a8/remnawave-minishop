from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from aiogram.filters import CommandObject, CommandStart

from bot.handlers.user.start import start_command_handler
from bot.services.registration_invite_gate import RegistrationInviteCheck, RegistrationInviteStatus
from config.settings_models import ReferralSettings


class StartReferralWelcomeBonusTests(IsolatedAsyncioTestCase):
    async def test_public_referral_page_opens_for_new_and_returning_users(self):
        from db.models import User

        for returning, channel_verified in ((True, True), (False, True), (True, False)):
            with self.subTest(returning=returning, channel_verified=channel_verified):
                message = self._message()
                message.text = "/start page_ref"
                message.chat.type = "private"
                user = User(
                    user_id=20,
                    telegram_id=42,
                    language_code="en",
                    username="alice",
                    first_name="Alice",
                    last_name="Example",
                )
                state = AsyncMock()
                session = AsyncMock()
                i18n = SimpleNamespace(gettext=lambda lang, key, **kwargs: key)
                with (
                    patch(
                        "bot.handlers.user.start_flow.user_dal.get_user_by_telegram_id",
                        AsyncMock(return_value=user if returning else None),
                    ),
                    patch(
                        "bot.handlers.user.start_flow.user_dal.create_user",
                        AsyncMock(return_value=(user, True)),
                    ),
                    patch(
                        "bot.services.partner_program_service.PartnerProgramService.auto_enroll_user",
                        AsyncMock(),
                    ),
                    patch(
                        "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                        AsyncMock(return_value=channel_verified),
                    ),
                    patch(
                        "bot.handlers.user.referral.referral_command_handler", AsyncMock()
                    ) as open_referral,
                    patch("bot.handlers.user.start_flow.send_main_menu", AsyncMock()) as menu,
                ):
                    await start_command_handler(
                        message,
                        state,
                        self._settings(),
                        {"i18n_instance": i18n},
                        AsyncMock(),
                        AsyncMock(),
                        session,
                    )
                menu.assert_not_awaited()
                if channel_verified:
                    open_referral.assert_awaited_once()
                    self.assertIs(open_referral.await_args.args[0], message)
                else:
                    open_referral.assert_not_awaited()
                    state.update_data.assert_awaited_once_with(pending_start_page="ref")

    async def test_configured_invitation_reaches_gate_without_advertising_attribution(self):
        for payload, expected in (
            ("join_r_ABC123XYZ", "uABC123XYZ"),
            ("join_p_PARTNER123", "p_PARTNER123"),
        ):
            with self.subTest(payload=payload):
                message = self._message()
                message.text = f"/start {payload}"
                gate = AsyncMock(
                    return_value=RegistrationInviteCheck(
                        enabled=True, status=RegistrationInviteStatus.INVALID
                    )
                )
                with (
                    patch(
                        "bot.handlers.user.start_flow.user_dal.get_user_by_telegram_id",
                        AsyncMock(return_value=None),
                    ),
                    patch("bot.handlers.user.start_flow.evaluate_registration_invite", gate),
                ):
                    await start_command_handler(
                        message=message,
                        state=SimpleNamespace(clear=AsyncMock()),
                        settings=self._settings(INVITE_LINK_PREFIX="join"),
                        i18n_data={},
                        subscription_service=SimpleNamespace(),
                        referral_service=AsyncMock(),
                        session=AsyncMock(),
                        ad_param_match=Mock(),
                    )
                self.assertEqual(gate.await_args.args[1], expected)
                self.capture.assert_not_awaited()
                message.answer.assert_awaited_once_with("registration_invite_required")

    async def asyncSetUp(self):
        self.capture = AsyncMock(return_value=None)
        guard = patch("bot.services.advertising.capture.capture_contact", self.capture)
        guard.start()
        self.addCleanup(guard.stop)

    def _settings(self, **overrides):
        values = {
            "DEFAULT_LANGUAGE": "en",
            "ADMIN_IDS": [],
            "BOOTSTRAP_OWNER_TELEGRAM_ID": None,
            "BOOTSTRAP_OWNER_EMAIL": None,
            "DISABLE_WELCOME_MESSAGE": False,
            "REGISTRATION_INVITE_ONLY_ENABLED": False,
            "LEGACY_REFS": True,
            "REFERRAL_WELCOME_BONUS_ADDS_TO_TRIAL": False,
            "compatibility_settings": SimpleNamespace(remnashop_referral_code_compat_enabled=False),
            "referral_settings": ReferralSettings(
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
            ),
            "tariffs_config": None,
        }
        values.update(overrides)
        return SimpleNamespace(**values)

    def _message(self):
        return SimpleNamespace(
            from_user=SimpleNamespace(
                id=42,
                username="alice",
                first_name="Alice",
                last_name="Example",
                full_name="Alice Example",
            ),
            bot=AsyncMock(id=123),
            chat=SimpleNamespace(id=42),
            message_id=1,
            date=datetime.now(UTC),
            answer=AsyncMock(),
        )

    async def test_start_invite_only_without_ref_does_not_create_user(self):
        settings = self._settings(REGISTRATION_INVITE_ONLY_ENABLED=True)
        i18n = SimpleNamespace(gettext=lambda lang, key, **kw: key)
        session = AsyncMock()
        state = SimpleNamespace(clear=AsyncMock())
        message = self._message()
        create_user = AsyncMock()

        with (
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_telegram_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_id",
                AsyncMock(return_value=None),
            ),
            patch("bot.handlers.user.start.user_dal.create_user", create_user),
            patch(
                "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                AsyncMock(return_value=True),
            ) as ensure_channel,
        ):
            await start_command_handler(
                message=message,
                state=state,
                settings=settings,
                i18n_data={"current_language": "en", "i18n_instance": i18n},
                subscription_service=SimpleNamespace(),
                referral_service=AsyncMock(),
                session=session,
            )

        create_user.assert_not_awaited()
        ensure_channel.assert_not_awaited()
        message.answer.assert_awaited_once_with("registration_invite_required")

    async def test_start_invite_only_with_invalid_ref_does_not_create_user(self):
        settings = self._settings(REGISTRATION_INVITE_ONLY_ENABLED=True)
        i18n = SimpleNamespace(gettext=lambda lang, key, **kw: key)
        session = AsyncMock()
        state = SimpleNamespace(clear=AsyncMock())
        message = self._message()
        create_user = AsyncMock()
        ref_match = Mock()
        ref_match.group.return_value = "ABC123"

        with (
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_telegram_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=None),
            ),
            patch("bot.handlers.user.start.user_dal.create_user", create_user),
            patch(
                "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                AsyncMock(return_value=True),
            ) as ensure_channel,
        ):
            await start_command_handler(
                message=message,
                state=state,
                settings=settings,
                i18n_data={"current_language": "en", "i18n_instance": i18n},
                subscription_service=SimpleNamespace(),
                referral_service=AsyncMock(),
                session=session,
                ref_match=ref_match,
            )

        create_user.assert_not_awaited()
        ensure_channel.assert_not_awaited()
        message.answer.assert_awaited_once_with("registration_invite_required")

    async def test_start_invite_only_with_self_ref_does_not_create_user(self):
        settings = self._settings(REGISTRATION_INVITE_ONLY_ENABLED=True)
        i18n = SimpleNamespace(gettext=lambda lang, key, **kw: key)
        session = AsyncMock()
        state = SimpleNamespace(clear=AsyncMock())
        message = self._message()
        create_user = AsyncMock()
        ref_match = Mock()
        ref_match.group.return_value = "42"

        with (
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_telegram_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_id",
                AsyncMock(side_effect=[None, SimpleNamespace(user_id=42)]),
            ),
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=None),
            ),
            patch("bot.handlers.user.start.user_dal.create_user", create_user),
            patch(
                "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                AsyncMock(return_value=True),
            ) as ensure_channel,
        ):
            await start_command_handler(
                message=message,
                state=state,
                settings=settings,
                i18n_data={"current_language": "en", "i18n_instance": i18n},
                subscription_service=SimpleNamespace(),
                referral_service=AsyncMock(),
                session=session,
                ref_match=ref_match,
            )

        create_user.assert_not_awaited()
        ensure_channel.assert_not_awaited()
        message.answer.assert_awaited_once_with("registration_invite_required")

    async def test_start_invite_only_ticket_link_does_not_open_webapp(self):
        settings = self._settings(
            REGISTRATION_INVITE_ONLY_ENABLED=True,
            SUBSCRIPTION_MINI_APP_URL="https://app.example.com",
        )
        i18n = SimpleNamespace(gettext=lambda lang, key, **kw: key)
        session = AsyncMock()
        state = SimpleNamespace(clear=AsyncMock())
        message = self._message()
        create_user = AsyncMock()
        ticket_match = Mock()
        ticket_match.group.return_value = "17"

        with (
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_telegram_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_id",
                AsyncMock(return_value=None),
            ),
            patch("bot.handlers.user.start.user_dal.create_user", create_user),
            patch(
                "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                AsyncMock(return_value=True),
            ) as ensure_channel,
        ):
            await start_command_handler(
                message=message,
                state=state,
                settings=settings,
                i18n_data={"current_language": "en", "i18n_instance": i18n},
                subscription_service=SimpleNamespace(),
                referral_service=AsyncMock(),
                session=session,
                ticket_match=ticket_match,
            )

        create_user.assert_not_awaited()
        ensure_channel.assert_not_awaited()
        message.answer.assert_awaited_once_with("registration_invite_required")

    async def test_start_referral_welcome_bonus_passes_configured_tariff(self):
        end_date = datetime(2026, 1, 9, tzinfo=UTC)
        settings = self._settings(
            REFERRAL_WELCOME_BONUS_DAYS=3,
            referral_settings=ReferralSettings(
                bonus_days_inviter_1_month=7,
                bonus_days_inviter_3_months=7,
                bonus_days_inviter_6_months=7,
                bonus_days_inviter_12_months=7,
                bonus_days_referee_1_month=3,
                bonus_days_referee_3_months=3,
                bonus_days_referee_6_months=3,
                bonus_days_referee_12_months=3,
                one_bonus_per_referee=False,
                welcome_bonus_days=3,
                welcome_bonus_without_telegram_enabled=True,
                legacy_refs_enabled=True,
            ),
            tariffs_config=SimpleNamespace(
                default_tariff="standard",
                referral_welcome_bonus_tariff="starter",
            ),
        )
        i18n = SimpleNamespace(gettext=lambda lang, key, **kw: key)
        subscription_service = SimpleNamespace(
            extend_active_subscription_days=AsyncMock(return_value=end_date)
        )
        session = AsyncMock()
        message = self._message()
        state = SimpleNamespace(clear=AsyncMock())
        ref_match = Mock()
        ref_match.group.return_value = "ABC123"
        created_user = SimpleNamespace(
            user_id=42,
            referred_by_id=7,
            referral_welcome_bonus_claimed_at=None,
        )
        referrer = SimpleNamespace(user_id=7)

        with (
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=referrer),
            ),
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_telegram_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.handlers.user.start.user_dal.create_user",
                AsyncMock(return_value=(created_user, True)),
            ),
            patch(
                "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                AsyncMock(return_value=True),
            ),
            patch(
                "bot.handlers.user.start_flow.user_dal.lock_user_by_id",
                AsyncMock(return_value=created_user),
            ),
            patch(
                "bot.handlers.user.start_flow.subscription_dal.has_any_subscription_for_user",
                AsyncMock(return_value=False),
            ),
            patch(
                "bot.handlers.user.start_flow.send_main_menu",
                AsyncMock(),
            ),
        ):
            await start_command_handler(
                message=message,
                state=state,
                settings=settings,
                i18n_data={"current_language": "en", "i18n_instance": i18n},
                subscription_service=subscription_service,
                referral_service=AsyncMock(),
                session=session,
                ref_match=ref_match,
            )

        subscription_service.extend_active_subscription_days.assert_awaited_once_with(
            session,
            42,
            3,
            reason="referral_welcome_bonus",
            tariff_key="starter",
        )

    async def test_start_referral_welcome_bonus_waits_for_the_trial_when_added_to_it(self):
        end_date = datetime(2026, 1, 9, tzinfo=UTC)
        settings = self._settings(
            REFERRAL_WELCOME_BONUS_DAYS=3,
            REFERRAL_WELCOME_BONUS_ADDS_TO_TRIAL=True,
            TRIAL_ENABLED=True,
            TRIAL_DURATION_DAYS=7,
            TRIAL_TRAFFIC_LIMIT_GB=5,
            TRIAL_PREMIUM_TRAFFIC_LIMIT_GB=0,
            TRIAL_HWID_DEVICE_LIMIT=None,
            TRIAL_PAYMENT_ENABLED=False,
            referral_settings=ReferralSettings(
                bonus_days_inviter_1_month=7,
                bonus_days_inviter_3_months=7,
                bonus_days_inviter_6_months=7,
                bonus_days_inviter_12_months=7,
                bonus_days_referee_1_month=3,
                bonus_days_referee_3_months=3,
                bonus_days_referee_6_months=3,
                bonus_days_referee_12_months=3,
                one_bonus_per_referee=False,
                welcome_bonus_days=3,
                welcome_bonus_without_telegram_enabled=True,
                legacy_refs_enabled=True,
            ),
            tariffs_config=SimpleNamespace(
                default_tariff="standard",
                referral_welcome_bonus_tariff="starter",
            ),
        )
        i18n = SimpleNamespace(gettext=lambda lang, key, **kw: key)
        subscription_service = SimpleNamespace(
            extend_active_subscription_days=AsyncMock(return_value=end_date)
        )
        session = AsyncMock()
        message = self._message()
        state = SimpleNamespace(clear=AsyncMock())
        ref_match = Mock()
        ref_match.group.return_value = "ABC123"
        created_user = SimpleNamespace(
            user_id=42,
            referred_by_id=7,
            referral_welcome_bonus_claimed_at=None,
        )
        referrer = SimpleNamespace(user_id=7)

        with (
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=referrer),
            ),
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_telegram_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.handlers.user.start.user_dal.get_user_by_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.handlers.user.start.user_dal.create_user",
                AsyncMock(return_value=(created_user, True)),
            ),
            patch(
                "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                AsyncMock(return_value=True),
            ),
            patch(
                "bot.handlers.user.start_flow.user_dal.lock_user_by_id",
                AsyncMock(return_value=created_user),
            ),
            patch(
                "bot.handlers.user.start_flow.subscription_dal.has_any_subscription_for_user",
                AsyncMock(return_value=False),
            ),
            patch(
                "bot.handlers.user.start_flow.send_main_menu",
                AsyncMock(),
            ),
        ):
            await start_command_handler(
                message=message,
                state=state,
                settings=settings,
                i18n_data={"current_language": "en", "i18n_instance": i18n},
                subscription_service=subscription_service,
                referral_service=AsyncMock(),
                session=session,
                ref_match=ref_match,
            )

        subscription_service.extend_active_subscription_days.assert_not_awaited()
        self.assertIsNone(created_user.referral_welcome_bonus_claimed_at)
        sent = [call.args[0] for call in message.answer.await_args_list if call.args]
        self.assertIn("referral_welcome_bonus_added_to_trial", sent)

    async def test_gift_start_registers_without_referral_and_redacts_behavior_event(self):
        from bot.handlers.user import gifts
        from db.gift_models import SubscriptionGift
        from db.models import Payment, User

        token = "R" * 43
        message = self._message()
        message.text = f"/start gift_{token}"
        message.chat.type = "private"
        state = AsyncMock()
        session = AsyncMock()
        user = User(user_id=20, telegram_id=42, is_banned=False, language_code="en")
        gift = SubscriptionGift(payment_id=77, purchaser_id=10, token=token, status="ready")
        with (
            patch(
                "bot.handlers.user.start_flow.user_dal.get_user_by_telegram_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.handlers.user.start_flow.user_dal.create_user",
                AsyncMock(return_value=(user, True)),
            ) as create,
            patch(
                "bot.services.registration_invite_gate.gift_dal.by_token",
                AsyncMock(return_value=gift),
            ),
            patch(
                "bot.services.registration_invite_gate.payment_dal.get_payment_by_db_id",
                AsyncMock(return_value=Payment(status="succeeded")),
            ),
            patch(
                "bot.services.partner_program_service.PartnerProgramService.auto_enroll_user",
                AsyncMock(),
            ),
            patch(
                "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                AsyncMock(return_value=True),
            ),
            patch("bot.handlers.user.start_flow.emit_bot_started", AsyncMock()) as emit,
            patch.object(gifts, "show_gift_preview", AsyncMock()) as preview,
        ):
            await start_command_handler(
                message,
                state,
                self._settings(REGISTRATION_INVITE_ONLY_ENABLED=True),
                {"current_language": "en"},
                AsyncMock(),
                AsyncMock(),
                session,
            )
        self.assertIsNone(create.await_args.args[1]["referred_by_id"])
        self.assertEqual(preview.await_args.kwargs["token"], token)
        self.assertIsNone(emit.await_args.kwargs["start_param"])
        self.assertEqual(self.capture.await_args.kwargs["code"], "")
        state.update_data.assert_awaited_once_with(pending_gift_token=token)

    async def _start_with_argument(self, argument: str) -> tuple[AsyncMock, AsyncMock]:
        from bot.handlers.user import family, start_flow
        from db.models import User

        message = self._message()
        message.text = f"/start {argument}"
        message.chat.type = "private"
        matches: dict[str, Any] = {}
        for handler in start_flow.router.message.handlers:
            for item in handler.filters or []:
                command = item.callback
                if isinstance(command, CommandStart) and command.magic is not None:
                    matches |= command.magic.resolve(CommandObject(args=argument)) or {}
        user = User(user_id=20, telegram_id=42, is_banned=False, language_code="en")
        with (
            patch(
                "bot.handlers.user.start_flow.user_dal.get_user_by_telegram_id",
                AsyncMock(return_value=user),
            ),
            patch("bot.handlers.user.start_flow.user_dal.update_user", AsyncMock()),
            patch(
                "bot.handlers.user.start_flow.ensure_required_channel_subscription",
                AsyncMock(return_value=True),
            ),
            patch("bot.handlers.user.start_flow.emit_bot_started", AsyncMock()),
            patch("bot.handlers.user.start_flow.send_main_menu", AsyncMock()) as menu,
            patch.object(family, "show_family_invitation", AsyncMock()) as invitation,
        ):
            await start_command_handler(
                message,
                AsyncMock(),
                self._settings(),
                {"current_language": "en"},
                AsyncMock(),
                AsyncMock(),
                AsyncMock(),
                **matches,
            )
        return invitation, menu

    async def test_only_a_whole_token_is_an_invitation_to_shared_access(self) -> None:
        token = "R" * 43
        for argument in ("family", "family_sale", f"family_{token}x"):
            with self.subTest(argument=argument):
                invitation, menu = await self._start_with_argument(argument)
                invitation.assert_not_awaited()
                menu.assert_awaited_once()
                # A code of the shop counts as before, however long it is.
                self.assertEqual(self.capture.await_args.kwargs["code"], argument)
        invitation, menu = await self._start_with_argument(f"family_{token}")
        self.assertEqual(invitation.await_args_list[0].kwargs["token"], token)
        menu.assert_not_awaited()
        self.assertEqual(self.capture.await_args.kwargs["code"], "")

    async def test_the_link_to_shared_access_opens_the_section(self) -> None:
        for argument in ("page_family", "page_Family"):
            with (
                self.subTest(argument=argument),
                patch(
                    "bot.handlers.user.start_flow.open_start_page", AsyncMock(return_value=True)
                ) as opened,
            ):
                invitation, menu = await self._start_with_argument(argument)
                self.assertEqual(opened.await_args_list[0].args[0], "family")
                invitation.assert_not_awaited()
                menu.assert_not_awaited()
                self.assertEqual(self.capture.await_args.kwargs["code"], "")

    async def test_gift_start_rejects_bad_token_and_group_without_registering(self):
        for chat_type, argument in (("private", "gift_bad"), ("group", "gift_" + "R" * 43)):
            message = self._message()
            message.text = f"/start {argument}"
            message.chat.type = chat_type
            with patch("bot.handlers.user.start_flow.user_dal.create_user", AsyncMock()) as create:
                await start_command_handler(
                    message,
                    AsyncMock(),
                    self._settings(),
                    {},
                    AsyncMock(),
                    AsyncMock(),
                    AsyncMock(),
                )
            create.assert_not_awaited()
