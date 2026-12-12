import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import ValidationError

from bot.services.trial_terms import TrialTerms, account_trial_terms, trial_terms
from config.settings import Settings
from config.settings_trial import TrialSettings
from db.models import User


def test_only_configured_linked_methods_compete_per_field() -> None:
    settings = Settings(
        TRIAL_DURATION_DAYS=10,
        TRIAL_TRAFFIC_LIMIT_GB=12,
        TRIAL_PREMIUM_TRAFFIC_LIMIT_GB=4,
        TRIAL_HWID_DEVICE_LIMIT=1,
        TRIAL_EMAIL_DURATION_DAYS=2,
        TRIAL_TELEGRAM_DURATION_DAYS=5,
        TRIAL_TELEGRAM_HWID_DEVICE_LIMIT=3,
        TRIAL_GOOGLE_TRAFFIC_LIMIT_GB=0,
        TRIAL_YANDEX_TRAFFIC_LIMIT_GB=1.5,
        TRIAL_DISCORD_PREMIUM_TRAFFIC_LIMIT_GB=0,
        TRIAL_PASSKEY_HWID_DEVICE_LIMIT=0,
    )
    assert trial_terms(settings, set()) == TrialTerms(10, 12, 4, 1)
    assert trial_terms(settings, {"email"}) == TrialTerms(2, 12, 4, 1)
    assert trial_terms(settings, {"email", "telegram", "yandex"}) == TrialTerms(5, 1.5, 4, 3)
    assert trial_terms(
        settings, {"telegram", "google", "yandex", "discord", "passkey"}
    ) == TrialTerms(5, 0, 0, 0)


def test_activation_reads_current_external_identities_and_passkeys() -> None:
    settings = Settings(
        TRIAL_EMAIL_DURATION_DAYS=2, TRIAL_GOOGLE_DURATION_DAYS=5, TRIAL_PASSKEY_HWID_DEVICE_LIMIT=2
    )
    user = User(user_id=42, email="trial@example.test")
    result = Mock()
    result.scalars.return_value.all.return_value = ["google", "passkey"]
    session = AsyncMock()
    session.execute.return_value = result
    assert asyncio.run(account_trial_terms(session, settings, user)) == trial_terms(
        settings, {"email", "google", "passkey"}
    )
    session.execute.assert_awaited_once()


def test_method_settings_distinguish_blank_unlimited_and_invalid_values() -> None:
    settings = TrialSettings.model_validate(
        {"TRIAL_EMAIL_HWID_DEVICE_LIMIT": "", "TRIAL_GOOGLE_TRAFFIC_LIMIT_GB": "0"}
    )
    assert settings.TRIAL_EMAIL_HWID_DEVICE_LIMIT is None
    assert settings.TRIAL_GOOGLE_TRAFFIC_LIMIT_GB == 0
    with pytest.raises(ValidationError):
        TrialSettings(TRIAL_EMAIL_DURATION_DAYS=0)
    with pytest.raises(ValidationError):
        TrialSettings(TRIAL_TELEGRAM_TRAFFIC_LIMIT_GB=-1)
