from __future__ import annotations

from types import SimpleNamespace

from bot.payment_providers.yookassa.webhook import cancellation_details_dict


def test_webhook_keeps_the_cancellation_reason_for_auto_renew() -> None:
    payment = SimpleNamespace(
        cancellation_details=SimpleNamespace(party="payment_network", reason="insufficient_funds")
    )

    assert cancellation_details_dict(payment) == {
        "party": "payment_network",
        "reason": "insufficient_funds",
    }


def test_webhook_without_cancellation_details_sends_none() -> None:
    assert cancellation_details_dict(SimpleNamespace(cancellation_details=None)) is None
    assert cancellation_details_dict(SimpleNamespace()) is None
