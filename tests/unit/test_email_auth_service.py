import ssl
import unittest
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from sqlalchemy.dialects import postgresql

from bot.services.email_auth_service import EmailAuthService, EmailCodeRequestResult, is_valid_email
from bot.services.email_templates import EmailInlineImage
from bot.services.registration_invite_gate import RegistrationInviteCheck, RegistrationInviteStatus
from db.dal import security_dal


def _settings():
    return SimpleNamespace(
        SMTP_FROM_NAME="Mini Shop",
        SMTP_FROM_EMAIL="noreply@example.com",
        SMTP_USERNAME="smtp-user",
        SMTP_PASSWORD="smtp-password",
        WEBAPP_TITLE="Mini Shop",
        SUBSCRIPTION_MINI_APP_URL="https://app.example.com/",
        BOT_TOKEN="bot-token",
        public_app_url="https://app.example.com/",
        email_auth_secret="email-auth-secret",
        email_auth_configured=True,
        REGISTRATION_INVITE_ONLY_ENABLED=True,
        EMAIL_CODE_RESEND_SECONDS=60,
        EMAIL_CODE_TTL_SECONDS=300,
    )


def test_build_magic_link_includes_referral_param():
    service = EmailAuthService(_settings())

    link = service._build_magic_link(
        token="login-token",
        purpose="login",
        referral_param="uABC123",
    )

    assert link is not None
    query = parse_qs(urlsplit(link).query)
    assert query["login_token"] == ["login-token"]
    assert query["ref"] == ["uABC123"]


def test_build_magic_link_preserves_private_tariff_path():
    service = EmailAuthService(_settings())

    link = service._build_magic_link(
        token="login-token",
        purpose="login",
        tariff_access_code="AB" * 16,
    )

    assert link is not None
    parsed = urlsplit(link)
    assert parsed.path == f"/checkout/{'ab' * 16}"
    assert parse_qs(parsed.query)["login_token"] == ["login-token"]


def test_build_magic_link_ignores_invalid_private_tariff_code():
    service = EmailAuthService(_settings())

    link = service._build_magic_link(
        token="login-token",
        purpose="login",
        tariff_access_code="not-a-private-code",
    )

    assert link is not None
    assert urlsplit(link).path == "/"


def test_build_email_message_attaches_inline_images_to_html_part():
    service = EmailAuthService(_settings())

    message = service._build_email_message(
        email="user@example.com",
        subject="Login code",
        body="Your code: 123456",
        html_body='<img src="cid:webapp-logo@remnawave-minishop" alt="">',
        inline_images=(
            EmailInlineImage(
                content_id="webapp-logo@remnawave-minishop",
                content_type="image/png",
                data=b"\x89PNG\r\n\x1a\nlogo",
            ),
        ),
    )

    related_part = message.get_body(("related",))
    assert related_part is not None
    html_part = related_part.get_body(("html",))
    assert html_part is not None
    related_images = list(related_part.iter_attachments())

    assert len(related_images) == 1
    assert related_images[0].get_content_type() == "image/png"
    assert related_images[0]["Content-ID"] == "<webapp-logo@remnawave-minishop>"
    assert related_images[0].get_content_disposition() == "inline"
    assert related_images[0].get_filename() == "webapp-logo-remnawave-minishop.png"


def test_build_email_message_adds_rfc_delivery_headers():
    service = EmailAuthService(_settings())

    message = service._build_email_message(
        email="user@example.com",
        subject="Login code",
        body="Your code: 123456",
    )

    assert message["Message-ID"]
    assert message["Message-ID"].startswith("<")
    assert message["Message-ID"].endswith("@example.com>")
    assert parsedate_to_datetime(message["Date"]) is not None


def test_code_hash_is_bound_to_recipient_email():
    service = EmailAuthService(_settings())

    yandex_hash = service._hash_code("user@yandex.ru", "login", "123456")
    gmail_hash = service._hash_code("user@gmail.com", "login", "123456")

    assert yandex_hash != gmail_hash


def test_email_validation_rejects_unsafe_or_malformed_values_without_regex_backtracking():
    assert is_valid_email("User@Example.COM")
    assert not is_valid_email("missing-domain@example")
    assert not is_valid_email("missing-local@.example.com")
    assert not is_valid_email("two@@example.com")
    assert not is_valid_email(f"{'a' * 65}@example.com")
    assert not is_valid_email(f"{'a' * 240}@example.com")


def test_smtp_send_uses_explicit_envelope_recipient():
    service = EmailAuthService(_settings())
    message = service._build_email_message(
        email="user@yandex.ru",
        subject="Login code",
        body="Your code: 123456",
    )
    smtp = MagicMock()
    smtp_context = MagicMock()
    smtp_context.__enter__.return_value = smtp

    with patch(
        "bot.services.email_auth_service.GuardedSMTP",
        return_value=smtp_context,
    ):
        service._send_message_via_smtp(
            message=message,
            recipient_email="user@yandex.ru",
            smtp_host="smtp.example.com",
            smtp_port=587,
            timeout=10,
            context=ssl.create_default_context(),
            use_ssl=False,
            starttls=False,
        )

    smtp.send_message.assert_called_once_with(
        message,
        from_addr="noreply@example.com",
        to_addrs=["user@yandex.ru"],
    )


class EmailAuthConsumptionLockTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def _empty_result():
        return SimpleNamespace(scalar_one_or_none=lambda: None)

    async def test_code_verification_locks_candidate_until_consumed(self):
        service = EmailAuthService(_settings())
        session = SimpleNamespace(execute=AsyncMock(return_value=self._empty_result()))

        with patch.object(
            security_dal,
            "check_throttle",
            AsyncMock(return_value=security_dal.ThrottleDecision(locked=False)),
        ):
            result = await service.verify_code(
                session,
                email="user@example.com",
                purpose="login",
                code="123456",
            )

        self.assertFalse(result.ok)
        statement = session.execute.await_args.args[0]
        rendered = str(statement.compile(dialect=postgresql.dialect()))
        self.assertIn("FOR UPDATE", rendered)

    async def test_magic_link_verification_locks_candidate_until_consumed(self):
        service = EmailAuthService(_settings())
        session = SimpleNamespace(execute=AsyncMock(return_value=self._empty_result()))

        result = await service.verify_magic_token(
            session,
            token="magic-token",
            purpose="login",
        )

        self.assertFalse(result.ok)
        statement = session.execute.await_args.args[0]
        rendered = str(statement.compile(dialect=postgresql.dialect()))
        self.assertIn("FOR UPDATE", rendered)


class EmailLoginRequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_login_delivery_requires_an_account_or_invite(self):
        for existing, valid_invite, blocked_by_cooldown in (
            (False, False, False),
            (False, True, False),
            (True, False, False),
            (True, False, True),
        ):
            with self.subTest(
                existing=existing, valid_invite=valid_invite, cooldown=blocked_by_cooldown
            ):
                service = EmailAuthService(_settings())
                session = AsyncMock()
                session.add = MagicMock()
                send = AsyncMock()
                user = SimpleNamespace(user_id=42) if existing else None
                latest = (
                    SimpleNamespace(
                        created_at=datetime.now(UTC) - timedelta(seconds=1), consumed_at=None
                    )
                    if blocked_by_cooldown
                    else None
                )
                invite_status = (
                    RegistrationInviteStatus.VALID
                    if valid_invite
                    else RegistrationInviteStatus.MISSING
                )
                invite = AsyncMock(return_value=RegistrationInviteCheck(True, invite_status))
                with (
                    patch.object(service, "_get_latest_code", AsyncMock(return_value=latest)),
                    patch.object(service, "_send_code_email", send),
                    patch.object(
                        security_dal,
                        "check_throttle",
                        AsyncMock(return_value=security_dal.ThrottleDecision(locked=False)),
                    ),
                    patch(
                        "bot.services.email_auth_service.user_dal.get_user_by_email",
                        AsyncMock(return_value=None),
                    ),
                    patch(
                        "bot.services.email_auth_service.user_email_dal."
                        "get_user_by_verified_email_address",
                        AsyncMock(return_value=user),
                    ),
                    patch("bot.services.email_auth_service.evaluate_registration_invite", invite),
                    patch("bot.services.email_auth_service.log_user_message_delivery", AsyncMock()),
                ):
                    result = await service.request_code(
                        session,
                        email="USER@example.com",
                        purpose="login",
                        language_code="en",
                        referral_param="ABC123" if valid_invite else None,
                    )

                self.assertEqual(result, EmailCodeRequestResult(ok=True))
                if (existing or valid_invite) and not blocked_by_cooldown:
                    send.assert_awaited_once()
                    session.add.assert_called_once()
                    self.assertEqual(send.await_args.kwargs["email"], "user@example.com")
                    self.assertIsNotNone(send.await_args.kwargs["magic_link"])
                else:
                    send.assert_not_awaited()
                    session.add.assert_not_called()
                self.assertEqual(invite.await_count, int(not existing))
                if not existing:
                    self.assertEqual(invite.await_args.kwargs["stage"], "preflight")
