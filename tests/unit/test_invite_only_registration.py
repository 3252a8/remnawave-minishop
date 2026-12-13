import asyncio
import json
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web

from bot.app.web.webapp import auth_email, auth_oauth, auth_referral
from bot.services.registration_invite_gate import (
    RegistrationInviteRequiredError,
    RegistrationInviteStatus,
    evaluate_registration_invite,
    resolve_referrer_user_id,
)


class InviteOnlyRegistrationTests(unittest.IsolatedAsyncioTestCase):
    class _AsyncSessionFactory:
        def __init__(self):
            self.session = SimpleNamespace(
                commit=AsyncMock(),
                rollback=AsyncMock(),
                flush=AsyncMock(),
            )

        def __call__(self):
            return self

        async def __aenter__(self):
            return self.session

        async def __aexit__(self, exc_type, exc, tb):
            return None

    def _settings(
        self,
        *,
        invite_only: bool = True,
        referral_program_enabled: bool = True,
        partner_program_enabled: bool = False,
        partner_referral_program_disabled: bool = False,
    ):
        return SimpleNamespace(
            DEFAULT_LANGUAGE="en",
            TELEGRAM_ENABLED=True,
            TELEGRAM_LOGIN_ENABLED=True,
            REFERRAL_PROGRAM_ENABLED=referral_program_enabled,
            REGISTRATION_INVITE_ONLY_ENABLED=invite_only,
            EMAIL_CODE_RESEND_SECONDS=60,
            REDIS_URL=None,
            trusted_proxies=[],
            LEGACY_REFS=True,
            compatibility_settings=SimpleNamespace(remnashop_referral_code_compat_enabled=False),
            WEBAPP_SESSION_SECRET="session-secret",
            WEBAPP_SESSION_TTL_SECONDS=3600,
            WEBAPP_AUTH_MAX_AGE_SECONDS=3600,
            REFERRAL_WELCOME_BONUS_DAYS=0,
            REFERRAL_WELCOME_BONUS_WITHOUT_TELEGRAM_ENABLED=True,
            disposable_email_domains=[],
            DISPOSABLE_EMAIL_DOMAINS="",
            referral_settings=SimpleNamespace(
                enabled=referral_program_enabled,
                welcome_bonus_days=0,
            ),
            partner_settings=SimpleNamespace(
                enabled=partner_program_enabled,
                referral_program_disabled=partner_referral_program_disabled,
            ),
            tariffs_config=None,
        )

    def _request(self, settings, payload, query=None, **app_values):
        app = {
            "settings": settings,
            "async_session_factory": self._AsyncSessionFactory(),
            **app_values,
        }
        return SimpleNamespace(
            app=app, json=AsyncMock(return_value=payload), query=query or {}, cookies={}
        )

    async def test_gift_invite_is_read_only_and_does_not_require_referral_program(self):
        settings = self._settings(referral_program_enabled=False)
        gift = SimpleNamespace(payment_id=10, purchaser_id=7, recipient_id=None, status="ready")
        referral_lookup = AsyncMock()
        with (
            patch(
                "bot.services.registration_invite_gate.gift_dal.by_token",
                AsyncMock(return_value=gift),
            ),
            patch(
                "bot.services.registration_invite_gate.payment_dal.get_payment_by_db_id",
                AsyncMock(return_value=SimpleNamespace(status="succeeded")),
            ),
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                referral_lookup,
            ),
        ):
            check = await evaluate_registration_invite(
                self._AsyncSessionFactory().session,
                "gift_" + "G" * 43,
                settings=settings,
                current_user_id=None,
            )
            referrer = await resolve_referrer_user_id(
                self._AsyncSessionFactory().session,
                "gift_" + "G" * 43,
                settings=settings,
                current_user_id=None,
            )
        self.assertTrue(check.allowed)
        self.assertIsNone(check.referrer_user_id)
        self.assertIsNone(referrer)
        self.assertEqual(gift.status, "ready")
        self.assertIsNone(gift.recipient_id)
        referral_lookup.assert_not_awaited()

    async def test_unavailable_gifts_do_not_allow_invite_only_registration(self):
        settings = self._settings()
        for token, status, recipient_id, payment_status, current_user_id in (
            ("invalid", "ready", None, "succeeded", None),
            ("G" * 43, "missing", None, "succeeded", None),
            ("G" * 43, "revoked", None, "succeeded", None),
            ("G" * 43, "activated", 42, "succeeded", None),
            ("G" * 43, "activating", 42, "succeeded", None),
            ("G" * 43, "ready", None, "pending", None),
            ("G" * 43, "ready", None, "refunded", None),
            ("G" * 43, "ready", None, "succeeded", 7),
        ):
            with self.subTest(status=status, payment_status=payment_status, token=token):
                gift = (
                    None
                    if status == "missing"
                    else SimpleNamespace(
                        payment_id=10, purchaser_id=7, recipient_id=recipient_id, status=status
                    )
                )
                with (
                    patch(
                        "bot.services.registration_invite_gate.gift_dal.by_token",
                        AsyncMock(return_value=gift),
                    ),
                    patch(
                        "bot.services.registration_invite_gate.payment_dal.get_payment_by_db_id",
                        AsyncMock(return_value=SimpleNamespace(status=payment_status)),
                    ),
                ):
                    check = await evaluate_registration_invite(
                        self._AsyncSessionFactory().session,
                        "gift_" + token,
                        settings=settings,
                        current_user_id=current_user_id,
                    )
                self.assertTrue(check.requires_invite)

    async def test_email_verify_registers_gift_recipient_without_claiming_gift(self):
        settings = self._settings()
        gift = SimpleNamespace(payment_id=10, purchaser_id=7, recipient_id=None, status="ready")
        created_user = SimpleNamespace(
            user_id=100,
            email="new@example.com",
            email_verified_at=datetime.now(UTC),
            is_banned=False,
            telegram_id=None,
            referred_by_id=None,
            referral_welcome_bonus_claimed_at=None,
        )
        request = self._request(
            settings,
            {"email": "new@example.com", "code": "123456", "referral_code": "gift_" + "G" * 43},
            email_auth_service=SimpleNamespace(
                verify_code=AsyncMock(return_value=SimpleNamespace(ok=True, operation_key=None))
            ),
        )
        with (
            patch.object(auth_email.user_dal, "get_user_by_email", AsyncMock(return_value=None)),
            patch.object(
                auth_email.user_email_dal,
                "get_user_by_verified_email_address",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_email.user_email_dal, "ensure_primary_user_email_address", AsyncMock()
            ),
            patch(
                "bot.services.registration_invite_gate.gift_dal.by_token",
                AsyncMock(return_value=gift),
            ),
            patch(
                "bot.services.registration_invite_gate.payment_dal.get_payment_by_db_id",
                AsyncMock(return_value=SimpleNamespace(status="succeeded")),
            ),
            patch.object(
                auth_email.user_dal,
                "create_email_user",
                AsyncMock(return_value=(created_user, True)),
            ) as create_user,
            patch.object(
                auth_referral.user_dal, "lock_user_by_id", AsyncMock(return_value=created_user)
            ),
            patch.object(
                auth_referral.subscription_dal,
                "has_any_subscription_for_user",
                AsyncMock(return_value=False),
            ),
            patch.object(auth_email, "_invalidate_webapp_user_caches", AsyncMock()),
        ):
            response = await auth_email.email_auth_verify_route(request)
        self.assertEqual(response.status, 200)
        self.assertTrue(json.loads(response.text)["ok"])
        self.assertIsNone(create_user.await_args.kwargs["referred_by_id"])
        self.assertEqual(gift.status, "ready")
        self.assertIsNone(gift.recipient_id)

    async def test_webapp_telegram_auth_requires_invite_for_new_user(self):
        settings = self._settings(invite_only=True)
        request = self._request(settings, {"auth_data": {"id": 42}})
        create_user = AsyncMock()

        with (
            patch.object(
                auth_oauth,
                "_validate_telegram_auth_payload",
                AsyncMock(return_value={"id": 42, "language_code": "en"}),
            ),
            patch.object(
                auth_oauth,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_referral.user_dal,
                "get_user_by_telegram_id",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_referral.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=None),
            ),
            patch.object(auth_referral.user_dal, "create_user", create_user),
        ):
            response = await auth_oauth.auth_token_route(request)

        payload = json.loads(response.text)
        self.assertEqual(response.status, 403)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"], "registration_invite_required")
        create_user.assert_not_awaited()

    async def test_webapp_telegram_auth_creates_new_user_with_valid_invite(self):
        settings = self._settings(invite_only=True)
        request = self._request(settings, {"auth_data": {"id": 42}, "referral_code": "ABC123"})
        referrer = SimpleNamespace(user_id=7)
        created_user = SimpleNamespace(user_id=42, is_banned=False, referred_by_id=7)
        create_user = AsyncMock(return_value=(created_user, True))

        with (
            patch.object(
                auth_oauth,
                "_validate_telegram_auth_payload",
                AsyncMock(return_value={"id": 42, "language_code": "en"}),
            ),
            patch.object(
                auth_oauth,
                "_enforce_webapp_rate_limit",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_referral.user_dal,
                "get_user_by_telegram_id",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_referral.user_dal,
                "get_user_by_id",
                AsyncMock(return_value=None),
            ),
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=referrer),
            ),
            patch.object(auth_referral.user_dal, "create_user", create_user),
            patch.object(
                auth_referral.user_dal,
                "lock_user_by_id",
                AsyncMock(return_value=created_user),
            ),
            patch.object(
                auth_referral.subscription_dal,
                "has_any_subscription_for_user",
                AsyncMock(return_value=False),
            ),
            patch.object(auth_oauth, "_invalidate_webapp_user_caches", AsyncMock()),
            patch.object(
                auth_oauth,
                "_probe_telegram_notifications_for_user_id",
                AsyncMock(),
            ),
        ):
            response = await auth_oauth.auth_token_route(request)

        payload = json.loads(response.text)
        self.assertEqual(response.status, 200)
        self.assertTrue(payload["ok"])
        create_payload = create_user.await_args.args[1]
        self.assertEqual(create_payload["referred_by_id"], 7)

    async def test_partner_referral_gate_is_disabled_by_default(self):
        settings = self._settings(
            partner_program_enabled=True,
            partner_referral_program_disabled=False,
        )
        partner_lookup = AsyncMock()

        with (
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=SimpleNamespace(user_id=7)),
            ),
            patch(
                "bot.services.registration_invite_gate.partner_dal.get_profile_by_user_id",
                partner_lookup,
            ),
        ):
            invite = await evaluate_registration_invite(
                AsyncMock(),
                "ABC123",
                settings=settings,
                current_user_id=42,
            )

        self.assertEqual(invite.status, RegistrationInviteStatus.VALID)
        self.assertEqual(invite.referrer_user_id, 7)
        self.assertIsNone(invite.partner_code)
        partner_lookup.assert_not_awaited()

    async def test_disabled_referral_program_rejects_ordinary_invite_without_lookup(self):
        settings = self._settings(referral_program_enabled=False)
        referrer_lookup = AsyncMock()

        with patch(
            "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
            referrer_lookup,
        ):
            invite = await evaluate_registration_invite(
                AsyncMock(),
                "ABC123",
                settings=settings,
                current_user_id=42,
            )

        self.assertEqual(invite.status, RegistrationInviteStatus.INVALID)
        self.assertTrue(invite.requires_invite)
        referrer_lookup.assert_not_awaited()

    async def test_active_partner_referral_link_uses_partner_attribution(self):
        settings = self._settings(
            partner_program_enabled=True,
            partner_referral_program_disabled=True,
        )

        with (
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=SimpleNamespace(user_id=7)),
            ),
            patch(
                "bot.services.registration_invite_gate.partner_dal.get_profile_by_user_id",
                AsyncMock(
                    return_value=SimpleNamespace(
                        partner_id=11,
                        partner_code="partner-code",
                        status="active",
                        user_id=7,
                    )
                ),
            ),
        ):
            invite = await evaluate_registration_invite(
                AsyncMock(),
                "ABC123",
                settings=settings,
                current_user_id=42,
            )

        self.assertEqual(invite.status, RegistrationInviteStatus.VALID)
        self.assertIsNone(invite.referrer_user_id)
        self.assertEqual(invite.partner_id, 11)
        self.assertEqual(invite.partner_user_id, 7)
        self.assertEqual(invite.partner_code, "partner-code")

    async def test_paused_partner_referral_link_cannot_bypass_partner_status(self):
        settings = self._settings(
            partner_program_enabled=True,
            partner_referral_program_disabled=True,
        )

        with (
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=SimpleNamespace(user_id=7)),
            ),
            patch(
                "bot.services.registration_invite_gate.partner_dal.get_profile_by_user_id",
                AsyncMock(
                    return_value=SimpleNamespace(
                        partner_id=11,
                        partner_code="partner-code",
                        status="paused",
                        user_id=7,
                    )
                ),
            ),
        ):
            invite = await evaluate_registration_invite(
                AsyncMock(),
                "ABC123",
                settings=settings,
                current_user_id=42,
            )

        self.assertEqual(invite.status, RegistrationInviteStatus.INVALID)
        self.assertTrue(invite.requires_invite)
        self.assertIsNone(invite.referrer_user_id)
        self.assertIsNone(invite.partner_code)

    async def test_oauth_callback_redirects_invite_required(self):
        settings = self._settings(invite_only=True)
        request = self._request(
            settings,
            {},
            query={"code": "code", "state": "state"},
        )

        with (
            patch.object(
                auth_oauth,
                "_read_telegram_oauth_state_payload",
                return_value={"purpose": "login", "nonce": "nonce", "code_verifier": "verifier"},
            ),
            patch.object(
                auth_oauth,
                "_telegram_oauth_callback_url",
                return_value="https://app.example.com/auth/telegram/callback",
            ),
            patch.object(auth_oauth, "_resolve_telegram_oauth_client_id", return_value=42),
            patch.object(
                auth_oauth,
                "_telegram_oauth_redirect_url",
                side_effect=lambda path="/", status=None: (
                    f"https://app.example.com{path}?telegram_auth={status}"
                ),
            ),
            patch.object(
                auth_oauth,
                "_exchange_telegram_oauth_code",
                AsyncMock(return_value={"id_token": "id-token"}),
            ),
            patch.object(
                auth_oauth,
                "validate_telegram_oauth_id_token",
                AsyncMock(return_value={"id": 42, "language_code": "en"}),
            ),
            patch.object(
                auth_oauth,
                "_ensure_user_from_telegram",
                AsyncMock(
                    side_effect=RegistrationInviteRequiredError(RegistrationInviteStatus.MISSING)
                ),
            ),
            self.assertRaises(web.HTTPFound) as raised,
        ):
            await auth_oauth.telegram_oauth_callback_route(request)

        self.assertIn("telegram_auth=invite_required", raised.exception.location)

    async def test_email_request_passes_referral_to_magic_link(self):
        settings = self._settings(invite_only=True)
        email_service = SimpleNamespace(
            request_code=AsyncMock(
                return_value=SimpleNamespace(
                    ok=True,
                    operation_key=None,
                    code=None,
                    magic_link="https://app.example.com/?login_token=token&ref=ABC123",
                )
            ),
        )
        request = self._request(
            settings,
            {"email": "new@example.com", "language": "en", "referral_code": "ABC123"},
            email_auth_service=email_service,
        )
        request.headers = {"X-Tariff-Access-Code": "AB" * 16}
        request.remote = "192.0.2.1"
        request.app["webapp_rate_limit_buckets"] = {}
        request.app["webapp_rate_limit_lock"] = asyncio.Lock()

        response = await auth_email.email_auth_request_route(request)

        payload = json.loads(response.text)
        self.assertEqual(response.status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(
            email_service.request_code.await_args.kwargs["referral_param"],
            "ABC123",
        )
        self.assertEqual(
            email_service.request_code.await_args.kwargs["tariff_access_code"],
            "ab" * 16,
        )
        limited = await auth_email.email_auth_request_route(request)
        self.assertEqual(limited.status, 429)
        email_service.request_code.assert_awaited_once()

    async def test_email_delivery_failure_has_neutral_status_under_invite_only_registration(self):
        for invite_only, expected_status in [(True, 200), (False, 502)]:
            with self.subTest(invite_only=invite_only):
                request = self._request(
                    self._settings(invite_only=invite_only),
                    {"email": "new@example.com", "language": "en"},
                    email_auth_service=SimpleNamespace(
                        request_code=AsyncMock(side_effect=RuntimeError("SMTP unavailable"))
                    ),
                    webapp_rate_limit_buckets={},
                    webapp_rate_limit_lock=asyncio.Lock(),
                )
                request.headers = {}
                request.remote = "192.0.2.1"

                response = await auth_email.email_auth_request_route(request)

                self.assertEqual(response.status, expected_status)
                if invite_only:
                    self.assertEqual(json.loads(response.text), {"ok": True})

    async def test_banned_referrer_cannot_invite_by_id_or_code(self):
        banned = SimpleNamespace(user_id=42, is_banned=True)
        session = AsyncMock()
        with (
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_id",
                AsyncMock(return_value=banned),
            ),
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=banned),
            ),
        ):
            for value in ("42", "ABC123"):
                with self.subTest(value=value):
                    result = await evaluate_registration_invite(
                        session,
                        value,
                        settings=self._settings(),
                        current_user_id=None,
                        source="telegram_start",
                    )
                    self.assertTrue(result.requires_invite)
                    self.assertIsNone(result.referrer_user_id)

    async def test_email_verify_existing_user_without_ref_is_allowed(self):
        settings = self._settings(invite_only=True)
        email_service = SimpleNamespace(
            verify_code=AsyncMock(return_value=SimpleNamespace(ok=True, operation_key=None)),
        )
        user = SimpleNamespace(
            user_id=42,
            email_verified_at=datetime.now(UTC),
            is_banned=False,
            telegram_id=None,
            referred_by_id=None,
        )
        request = self._request(
            settings,
            {"email": "user@example.com", "code": "123456"},
            email_auth_service=email_service,
        )

        with (
            patch.object(
                auth_email.user_dal,
                "get_user_by_email",
                AsyncMock(return_value=user),
            ),
            patch.object(
                auth_email.user_email_dal,
                "ensure_primary_user_email_address",
                AsyncMock(),
            ),
            patch.object(auth_email.user_dal, "create_email_user", AsyncMock()) as create_user,
            patch.object(auth_email, "_invalidate_webapp_user_caches", AsyncMock()),
        ):
            response = await auth_email.email_auth_verify_route(request)

        payload = json.loads(response.text)
        self.assertEqual(response.status, 200)
        self.assertTrue(payload["ok"])
        create_user.assert_not_awaited()

    async def test_email_verify_requires_invite_for_new_user(self):
        settings = self._settings(invite_only=True)
        email_service = SimpleNamespace(
            verify_code=AsyncMock(return_value=SimpleNamespace(ok=True, operation_key=None)),
        )
        request = self._request(
            settings,
            {"email": "new@example.com", "code": "123456"},
            email_auth_service=email_service,
        )

        with (
            patch.object(
                auth_email.user_dal,
                "get_user_by_email",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_email.user_email_dal,
                "get_user_by_verified_email_address",
                AsyncMock(return_value=None),
            ),
            patch.object(auth_email.user_dal, "create_email_user", AsyncMock()) as create_user,
        ):
            response = await auth_email.email_auth_verify_route(request)

        payload = json.loads(response.text)
        self.assertEqual(response.status, 403)
        self.assertEqual(payload["error"], "registration_invite_required")
        create_user.assert_not_awaited()

    async def test_email_verify_creates_new_user_with_valid_invite(self):
        settings = self._settings(invite_only=True)
        email_service = SimpleNamespace(
            verify_code=AsyncMock(return_value=SimpleNamespace(ok=True, operation_key=None)),
        )
        created_user = SimpleNamespace(
            user_id=100,
            email="new@example.com",
            email_verified_at=datetime.now(UTC),
            is_banned=False,
            telegram_id=None,
            referred_by_id=7,
            referral_welcome_bonus_claimed_at=None,
        )
        request = self._request(
            settings,
            {"email": "new@example.com", "code": "123456", "referral_code": "ABC123"},
            email_auth_service=email_service,
        )

        with (
            patch.object(
                auth_email.user_dal,
                "get_user_by_email",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_email.user_email_dal,
                "get_user_by_verified_email_address",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_email.user_email_dal,
                "ensure_primary_user_email_address",
                AsyncMock(),
            ),
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=SimpleNamespace(user_id=7)),
            ),
            patch.object(
                auth_email.user_dal,
                "create_email_user",
                AsyncMock(return_value=(created_user, True)),
            ) as create_user,
            patch.object(
                auth_referral.user_dal,
                "lock_user_by_id",
                AsyncMock(return_value=created_user),
            ),
            patch.object(
                auth_referral.subscription_dal,
                "has_any_subscription_for_user",
                AsyncMock(return_value=False),
            ),
            patch.object(auth_email, "_invalidate_webapp_user_caches", AsyncMock()),
        ):
            response = await auth_email.email_auth_verify_route(request)

        payload = json.loads(response.text)
        self.assertEqual(response.status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(
            create_user.await_args.kwargs["referred_by_id"],
            7,
        )

    async def test_email_magic_requires_invite_for_new_user(self):
        settings = self._settings(invite_only=True)
        email_service = SimpleNamespace(
            verify_magic_token=AsyncMock(
                return_value=SimpleNamespace(ok=True, operation_key=None, email="new@example.com")
            ),
        )
        request = self._request(
            settings,
            {"token": "magic-token"},
            email_auth_service=email_service,
        )

        with (
            patch.object(
                auth_email.user_dal,
                "get_user_by_email",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_email.user_email_dal,
                "get_user_by_verified_email_address",
                AsyncMock(return_value=None),
            ),
            patch.object(auth_email.user_dal, "create_email_user", AsyncMock()) as create_user,
        ):
            response = await auth_email.email_auth_magic_route(request)

        payload = json.loads(response.text)
        self.assertEqual(response.status, 403)
        self.assertEqual(payload["error"], "registration_invite_required")
        create_user.assert_not_awaited()

    async def test_email_magic_creates_new_user_with_valid_invite(self):
        settings = self._settings(invite_only=True)
        email_service = SimpleNamespace(
            verify_magic_token=AsyncMock(
                return_value=SimpleNamespace(ok=True, operation_key=None, email="new@example.com")
            ),
        )
        created_user = SimpleNamespace(
            user_id=100,
            email="new@example.com",
            email_verified_at=datetime.now(UTC),
            is_banned=False,
            telegram_id=None,
            referred_by_id=7,
            referral_welcome_bonus_claimed_at=None,
        )
        request = self._request(
            settings,
            {"token": "magic-token", "referral_code": "ABC123"},
            email_auth_service=email_service,
        )

        with (
            patch.object(
                auth_email.user_dal,
                "get_user_by_email",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_email.user_email_dal,
                "get_user_by_verified_email_address",
                AsyncMock(return_value=None),
            ),
            patch.object(
                auth_email.user_email_dal,
                "ensure_primary_user_email_address",
                AsyncMock(),
            ),
            patch(
                "bot.services.registration_invite_gate.user_dal.get_user_by_referral_code",
                AsyncMock(return_value=SimpleNamespace(user_id=7)),
            ),
            patch.object(
                auth_email.user_dal,
                "create_email_user",
                AsyncMock(return_value=(created_user, True)),
            ) as create_user,
            patch.object(
                auth_referral.user_dal,
                "lock_user_by_id",
                AsyncMock(return_value=created_user),
            ),
            patch.object(
                auth_referral.subscription_dal,
                "has_any_subscription_for_user",
                AsyncMock(return_value=False),
            ),
            patch.object(auth_email, "_invalidate_webapp_user_caches", AsyncMock()),
        ):
            response = await auth_email.email_auth_magic_route(request)

        payload = json.loads(response.text)
        self.assertEqual(response.status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(
            create_user.await_args.kwargs["referred_by_id"],
            7,
        )
