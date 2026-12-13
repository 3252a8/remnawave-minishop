from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

from bot.handlers.admin import payments


def test_payment_card_quotes_the_payer_first_name() -> None:
    payment = SimpleNamespace(
        status="succeeded",
        user_id=7,
        user=SimpleNamespace(username=None, first_name="Anna <3"),
        created_at=datetime(2026, 12, 9, tzinfo=UTC),
        provider="yookassa",
        sale_mode="subscription",
        purchased_gb=None,
        subscription_duration_months=1,
        subscription_duration_days=None,
        period_semantics=None,
        tariff_key=None,
        amount=100,
        currency="RUB",
        description="Order",
    )
    i18n = SimpleNamespace(gettext=lambda _lang, key, **_kwargs: key)
    with patch.object(payments, "provider_label_map", return_value={}):
        text = payments.format_payment_text(
            cast(Any, payment), cast(Any, i18n), "en", cast(Any, SimpleNamespace())
        )

    assert "(Anna &lt;3)" in text
    assert "<3" not in text
