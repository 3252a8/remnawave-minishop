from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from bot.app.web.webapp.referral_welcome_state import resolve_referral_welcome_state
from config.settings import Settings
from db.models import User
from tests.support.settings_stub import settings_stub


def _user(**overrides: object) -> User:
    values: dict[str, object] = {
        "user_id": 42,
        "referred_by_id": None,
        "telegram_id": None,
        "email": "client@example.com",
        "referral_welcome_bonus_claimed_at": None,
    }
    values.update(overrides)
    return cast(User, SimpleNamespace(**values))


def _settings() -> Settings:
    return cast(
        Settings,
        settings_stub(
            REFERRAL_PROGRAM_ENABLED=False,
            REFERRAL_WELCOME_BONUS_DAYS=3,
            REFERRAL_WELCOME_BONUS_WITHOUT_TELEGRAM_ENABLED=False,
        ),
    )


class ReferralWelcomeStateTests(IsolatedAsyncioTestCase):
    async def test_partner_client_sees_pending_welcome_when_referrals_are_disabled(self) -> None:
        session = AsyncMock()
        session.execute.return_value = Mock()
        session.execute.return_value.scalar_one_or_none.return_value = None
        result = await resolve_referral_welcome_state(
            session,
            _settings(),
            _user(),
            ordinary_referral_enabled_for_user=False,
            partner_client_eligible=True,
            has_subscription=False,
        )
        self.assertEqual(result, (3, "telegram_required"))

    async def test_disabled_referrals_hide_stale_ordinary_welcome_bonus(self) -> None:
        result = await resolve_referral_welcome_state(
            AsyncMock(),
            _settings(),
            _user(referred_by_id=7),
            ordinary_referral_enabled_for_user=False,
            partner_client_eligible=False,
            has_subscription=False,
        )
        self.assertEqual(result, (0, None))

    async def test_claimed_partner_welcome_bonus_is_not_offered_again(self) -> None:
        result = await resolve_referral_welcome_state(
            AsyncMock(),
            _settings(),
            _user(referral_welcome_bonus_claimed_at=datetime(2026, 1, 1, tzinfo=UTC)),
            ordinary_referral_enabled_for_user=False,
            partner_client_eligible=True,
            has_subscription=False,
        )
        self.assertEqual(result, (3, None))

    async def test_previous_subscription_rules_out_the_telegram_prompt(self) -> None:
        for known in (True, False):
            with self.subTest(on_current_panel=known):
                session = AsyncMock()
                session.execute.return_value = Mock()
                session.execute.return_value.scalar_one_or_none.return_value = 7
                result = await resolve_referral_welcome_state(
                    session,
                    _settings(),
                    _user(referred_by_id=7),
                    ordinary_referral_enabled_for_user=True,
                    partner_client_eligible=False,
                    has_subscription=known,
                )
                self.assertEqual(result, (3, None))
                self.assertEqual(session.execute.await_count, 0 if known else 1)
