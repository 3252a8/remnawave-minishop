from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from bot.middlewares.i18n import JsonI18n
from bot.payment_providers.shared.success import SuccessMessage, build_success_message
from bot.services.email_templates import render_payment_success

LOCALES_PATH = str(Path(__file__).resolve().parents[2] / "locales")
SAMPLE_TX_ID = "dff9989138c117398e042b3938a6ce94c632e0eec12f042a8d67f947c8b49071"


def _translation_key(key: str, **_params: object) -> str:
    return key


def test_tariff_upgrade_uses_operation_copy_before_subscription_period_or_accruals() -> None:
    message = build_success_message(
        SuccessMessage(
            translator=_translation_key,
            sale_mode="tariff_upgrade@standard",
            months=0,
            duration_days=0,
            base_end_date=None,
            final_end_date=datetime(2026, 1, 10, tzinfo=UTC),
            applied_referee_bonus_days=3,
        )
    )
    assert message == "payment_successful_tariff_upgrade_full"


def test_partner_client_payment_bonus_uses_dedicated_success_copy() -> None:
    end_date = datetime(2026, 1, 10, tzinfo=UTC)

    message = build_success_message(
        SuccessMessage(
            translator=_translation_key,
            sale_mode="subscription",
            months=1,
            base_end_date=datetime(2026, 1, 7, tzinfo=UTC),
            final_end_date=end_date,
            applied_referee_bonus_days=3,
            referee_bonus_source="partner",
        )
    )

    assert message == "payment_successful_with_partner_client_bonus_full"


def test_ordinary_referral_payment_bonus_keeps_inviter_copy() -> None:
    end_date = datetime(2026, 1, 10, tzinfo=UTC)

    message = build_success_message(
        SuccessMessage(
            translator=_translation_key,
            sale_mode="subscription",
            months=1,
            base_end_date=datetime(2026, 1, 7, tzinfo=UTC),
            final_end_date=end_date,
            applied_referee_bonus_days=3,
            inviter_name="Alex",
        )
    )

    assert message == "payment_successful_with_referral_bonus_full"


def test_paid_trial_uses_trial_success_copy() -> None:
    message = build_success_message(
        SuccessMessage(
            translator=_translation_key,
            sale_mode="trial",
            months=5,
            base_end_date=None,
            final_end_date=datetime(2026, 1, 10, tzinfo=UTC),
        )
    )

    assert message == "payment_successful_trial_full"


@pytest.mark.parametrize("lang", ["ru", "en"])
@pytest.mark.parametrize(
    ("sale_mode", "months", "duration_days"),
    [
        ("subscription", 1, None),
        ("subscription", 0, 30),
        ("traffic", 25, None),
        ("hwid_devices", 2, None),
        ("trial", 5, None),
        ("tariff_upgrade@standard", 0, None),
    ],
)
def test_build_success_message_includes_hashed_transaction_id(
    lang: str, sale_mode: str, months: int, duration_days: int | None
) -> None:
    i18n = JsonI18n(LOCALES_PATH, default=lang)
    message = build_success_message(
        SuccessMessage(
            translator=lambda key, **kwargs: i18n.gettext(lang, key, **kwargs),
            sale_mode=sale_mode,
            months=months,
            duration_days=duration_days,
            base_end_date=datetime(2026, 1, 7, tzinfo=UTC),
            final_end_date=datetime(2026, 1, 10, tzinfo=UTC),
            transaction_id=SAMPLE_TX_ID,
        )
    )

    assert f"<code>{SAMPLE_TX_ID}</code>" in message
    expected_label = "ID транзакции:" if lang == "ru" else "Transaction ID:"
    assert expected_label in message


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_payment_success_email_includes_hashed_transaction_id(lang: str) -> None:
    i18n = JsonI18n(LOCALES_PATH, default=lang)
    settings = SimpleNamespace(
        DEFAULT_LANGUAGE=lang,
        WEBAPP_FAVICON_USE_CUSTOM=False,
        WEBAPP_FAVICON_URL="",
        WEBAPP_LOGO_URL="",
        WEBAPP_PRIMARY_COLOR="#00fe7a",
        WEBAPP_TITLE="Mini Shop",
        webapp_themes_catalog=None,
    )
    content = render_payment_success(
        settings,
        language_code=lang,
        sale_mode="subscription",
        months=1,
        traffic_gb=None,
        amount=390,
        currency="RUB",
        end_date_text="2026-06-21",
        dashboard_url="https://app.example.test",
        provider_label="Stripe",
        i18n=i18n,
        transaction_id=SAMPLE_TX_ID,
    )

    expected_label = "ID транзакции" if lang == "ru" else "Transaction ID"
    assert expected_label in content.html
    assert SAMPLE_TX_ID in content.html
    assert f"{expected_label}: {SAMPLE_TX_ID}" in content.text
