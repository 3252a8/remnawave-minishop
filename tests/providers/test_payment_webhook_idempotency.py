import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from bot.payment_providers import severpay
from bot.payment_providers.base import ProviderWebhookPayload
from bot.payment_providers.cryptopay import service as cryptopay_service
from bot.payment_providers.severpay import service as severpay_service
from bot.payment_providers.stars import service as stars_service


class _FakeSession:
    def __call__(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def commit(self):
        pass

    async def rollback(self):
        pass


class _FakeJsonRequest:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def test_cryptopay_duplicate_success_webhook_does_not_finalize_again(monkeypatch):
    session = _FakeSession()
    payment = SimpleNamespace(payment_id=77, provider="cryptopay", status="succeeded")
    update = SimpleNamespace(
        payload=SimpleNamespace(
            payload=json.dumps(
                {
                    "user_id": "42",
                    "subscription_months": "0",
                    "payment_db_id": "77",
                    "sale_mode": "hwid_devices@standard",
                }
            ),
            invoice_id=9001,
            amount=100,
            asset="USDT",
        )
    )
    app = {
        "async_session_factory": session,
        "bot": SimpleNamespace(),
        "settings": SimpleNamespace(traffic_sale_mode=False, DEFAULT_CURRENCY_SYMBOL="RUB"),
        "i18n": SimpleNamespace(),
        "subscription_service": SimpleNamespace(),
        "referral_service": SimpleNamespace(),
    }

    monkeypatch.setattr(
        cryptopay_service.payment_dal,
        "get_payment_by_db_id",
        AsyncMock(return_value=payment),
    )
    monkeypatch.setattr(
        cryptopay_service.payment_dal,
        "update_provider_payment_and_status",
        AsyncMock(side_effect=AssertionError("duplicate webhook must not update payment")),
    )
    monkeypatch.setattr(
        cryptopay_service,
        "finalize_successful_payment",
        AsyncMock(side_effect=AssertionError("duplicate webhook must not finalize")),
    )

    service = SimpleNamespace(settings=SimpleNamespace(traffic_sale_mode=False))
    asyncio.run(cryptopay_service.CryptoPayService._invoice_paid_handler(service, update, app))


def test_cryptopay_webhook_rejects_invalid_invoice_amount_or_fiat(monkeypatch):
    session = _FakeSession()
    settings = SimpleNamespace(traffic_sale_mode=False, DEFAULT_CURRENCY_SYMBOL="RUB")

    for amount, fiat in (
        (None, "RUB"),
        ("not-a-number", "RUB"),
        ("1.00", "RUB"),
        ("150.00", "USD"),
    ):
        payment = SimpleNamespace(
            payment_id=77,
            user_id=42,
            provider="cryptopay",
            status="pending_cryptopay",
            amount=150.0,
            currency="RUB",
        )
        update = SimpleNamespace(
            payload=SimpleNamespace(
                payload=json.dumps(
                    {
                        "user_id": "42",
                        "subscription_months": "1",
                        "payment_db_id": "77",
                        "sale_mode": "subscription",
                    }
                ),
                invoice_id=9001,
                amount=amount,
                asset=None,
                fiat=fiat,
            )
        )
        app = {
            "async_session_factory": session,
            "bot": SimpleNamespace(),
            "settings": settings,
            "i18n": None,
            "subscription_service": SimpleNamespace(),
            "referral_service": SimpleNamespace(),
        }
        claim_mock = AsyncMock(side_effect=AssertionError("invalid invoice must not claim"))
        finalize_mock = AsyncMock(side_effect=AssertionError("invalid invoice must not finalize"))
        monkeypatch.setattr(
            cryptopay_service.payment_dal,
            "get_payment_by_db_id",
            AsyncMock(return_value=payment),
        )
        monkeypatch.setattr(
            cryptopay_service.payment_dal,
            "claim_payment_finalization",
            claim_mock,
        )
        monkeypatch.setattr(cryptopay_service, "finalize_successful_payment", finalize_mock)

        service = SimpleNamespace(
            settings=settings,
            config=SimpleNamespace(CURRENCY_TYPE="fiat"),
        )
        asyncio.run(cryptopay_service.CryptoPayService._invoice_paid_handler(service, update, app))

        claim_mock.assert_not_awaited()
        finalize_mock.assert_not_awaited()


def test_cryptopay_webhook_validates_currency_type_before_finalization(monkeypatch):
    session = _FakeSession()
    settings = SimpleNamespace(traffic_sale_mode=False, DEFAULT_CURRENCY_SYMBOL="RUB")

    for currency_type, payment_currency, payment_amount, invoice_amount, asset, fiat in (
        ("fiat", "RUB", 150.123, "150.1230", None, "RUB"),
        ("crypto", "BTC", 0.0001, "0.00010000", "BTC", None),
    ):
        payment = SimpleNamespace(
            payment_id=77,
            user_id=42,
            provider="cryptopay",
            status="pending_cryptopay",
            amount=payment_amount,
            currency=payment_currency,
        )
        update = SimpleNamespace(
            payload=SimpleNamespace(
                payload=json.dumps(
                    {
                        "user_id": "42",
                        "subscription_months": "1",
                        "payment_db_id": "77",
                        "sale_mode": "subscription",
                    }
                ),
                invoice_id=9001,
                amount=invoice_amount,
                asset=asset,
                fiat=fiat,
            )
        )
        app = {
            "async_session_factory": session,
            "bot": SimpleNamespace(),
            "settings": settings,
            "i18n": None,
            "subscription_service": SimpleNamespace(),
            "referral_service": SimpleNamespace(),
        }
        claim_mock = AsyncMock(return_value=payment)
        finalize_mock = AsyncMock(return_value=SimpleNamespace())
        monkeypatch.setattr(
            cryptopay_service.payment_dal,
            "get_payment_by_db_id",
            AsyncMock(return_value=payment),
        )
        monkeypatch.setattr(
            cryptopay_service.payment_dal,
            "claim_payment_finalization",
            claim_mock,
        )
        monkeypatch.setattr(cryptopay_service, "finalize_successful_payment", finalize_mock)

        service = SimpleNamespace(
            settings=settings,
            config=SimpleNamespace(CURRENCY_TYPE=currency_type),
        )
        asyncio.run(cryptopay_service.CryptoPayService._invoice_paid_handler(service, update, app))

        claim_mock.assert_awaited_once_with(session, 77, provider_payment_id="9001")
        request = finalize_mock.await_args.args[0]
        assert request.amount == payment_amount
        assert request.currency == payment_currency


def test_cryptopay_webhook_uses_stored_order_units_instead_of_invoice_payload(monkeypatch):
    session = _FakeSession()
    settings = SimpleNamespace(traffic_sale_mode=False, DEFAULT_CURRENCY_SYMBOL="RUB")
    payment = SimpleNamespace(
        payment_id=77,
        user_id=42,
        provider="cryptopay",
        status="pending_cryptopay",
        amount=150.0,
        currency="RUB",
        sale_mode="hwid_devices@standard",
        subscription_duration_months=None,
        purchased_hwid_devices=1,
        purchased_gb=None,
    )
    update = SimpleNamespace(
        payload=SimpleNamespace(
            payload=json.dumps(
                {
                    "user_id": "42",
                    "subscription_months": "99",
                    "payment_db_id": "77",
                    "sale_mode": "subscription",
                }
            ),
            invoice_id=9001,
            amount="150.00",
            asset=None,
            fiat="RUB",
        )
    )
    app = {
        "async_session_factory": session,
        "bot": SimpleNamespace(),
        "settings": settings,
        "i18n": None,
        "subscription_service": SimpleNamespace(),
        "referral_service": SimpleNamespace(),
    }
    claim_mock = AsyncMock(return_value=payment)
    finalize_mock = AsyncMock(return_value=SimpleNamespace())
    monkeypatch.setattr(
        cryptopay_service.payment_dal,
        "get_payment_by_db_id",
        AsyncMock(return_value=payment),
    )
    monkeypatch.setattr(
        cryptopay_service.payment_dal,
        "claim_payment_finalization",
        claim_mock,
    )
    monkeypatch.setattr(cryptopay_service, "finalize_successful_payment", finalize_mock)

    service = SimpleNamespace(
        settings=settings,
        config=SimpleNamespace(CURRENCY_TYPE="fiat"),
    )
    asyncio.run(cryptopay_service.CryptoPayService._invoice_paid_handler(service, update, app))

    claim_mock.assert_awaited_once_with(session, 77, provider_payment_id="9001")
    request = finalize_mock.await_args.args[0]
    assert request.user_id == 42
    assert request.sale_mode == "hwid_devices@standard"
    assert request.months == 1
    assert request.traffic_amount == 1.0


@pytest.mark.parametrize(
    ("meta_user_id", "provider", "provider_payment_id"),
    [("7", "cryptopay", None), ("42", "yookassa", "9001"), ("42", "cryptopay", "8888")],
)
def test_cryptopay_webhook_rejects_invoice_for_different_user(
    monkeypatch, meta_user_id, provider, provider_payment_id
):
    session = _FakeSession()
    settings = SimpleNamespace(traffic_sale_mode=False, DEFAULT_CURRENCY_SYMBOL="RUB")
    payment = SimpleNamespace(
        payment_id=77,
        user_id=42,
        provider=provider,
        provider_payment_id=provider_payment_id,
        status="pending_cryptopay",
        amount=150.0,
        currency="RUB",
    )
    update = SimpleNamespace(
        payload=SimpleNamespace(
            payload=json.dumps(
                {
                    "user_id": meta_user_id,
                    "subscription_months": "1",
                    "payment_db_id": "77",
                    "sale_mode": "subscription",
                }
            ),
            invoice_id=9001,
            amount="150.00",
            asset=None,
            fiat="RUB",
        )
    )
    app = {
        "async_session_factory": session,
        "bot": SimpleNamespace(),
        "settings": settings,
        "i18n": None,
        "subscription_service": SimpleNamespace(),
        "referral_service": SimpleNamespace(),
    }
    claim_mock = AsyncMock(side_effect=AssertionError("wrong owner must not be claimed"))
    finalize_mock = AsyncMock(side_effect=AssertionError("wrong owner must not finalize"))
    monkeypatch.setattr(
        cryptopay_service.payment_dal,
        "get_payment_by_db_id",
        AsyncMock(return_value=payment),
    )
    monkeypatch.setattr(
        cryptopay_service.payment_dal,
        "claim_payment_finalization",
        claim_mock,
    )
    monkeypatch.setattr(cryptopay_service, "finalize_successful_payment", finalize_mock)

    service = SimpleNamespace(
        settings=settings,
        config=SimpleNamespace(CURRENCY_TYPE="fiat"),
    )
    asyncio.run(cryptopay_service.CryptoPayService._invoice_paid_handler(service, update, app))

    claim_mock.assert_not_awaited()
    finalize_mock.assert_not_awaited()


def test_cryptopay_webhook_returns_500_on_claim_db_error(monkeypatch):
    session = _FakeSession()
    session.rollback = AsyncMock()
    settings = SimpleNamespace(traffic_sale_mode=False, DEFAULT_CURRENCY_SYMBOL="RUB")
    payment = SimpleNamespace(
        payment_id=77,
        user_id=42,
        provider="cryptopay",
        status="pending_cryptopay",
        amount=500.0,
        currency="RUB",
    )
    meta = json.dumps({"user_id": "42", "payment_db_id": "77", "sale_mode": "subscription"})
    invoice_data = {
        "invoice_id": 9001,
        "status": "paid",
        "currency_type": "fiat",
        "fiat": "RUB",
        "paid_asset": "USDT",
        "amount": "500",
        "payload": meta,
    }
    raw_body = json.dumps(
        {"update_id": 1, "update_type": "invoice_paid", "request_date": "", "payload": invoice_data}
    ).encode()
    app = {
        "async_session_factory": session,
        "bot": SimpleNamespace(),
        "settings": settings,
        "i18n": None,
        "subscription_service": SimpleNamespace(),
        "referral_service": SimpleNamespace(),
    }
    finalize_mock = AsyncMock(side_effect=AssertionError("db failure must not finalize"))
    dal = cryptopay_service.payment_dal
    monkeypatch.setattr(dal, "get_payment_by_db_id", AsyncMock(return_value=payment))
    monkeypatch.setattr(
        dal, "claim_payment_finalization", AsyncMock(side_effect=RuntimeError("db down"))
    )
    monkeypatch.setattr(cryptopay_service, "finalize_successful_payment", finalize_mock)

    service = cryptopay_service.CryptoPayService.__new__(cryptopay_service.CryptoPayService)
    service.config = cryptopay_service.CryptoPayConfig(TOKEN="secret", CURRENCY_TYPE="fiat")
    service.settings = settings
    response = asyncio.run(
        service.handle_verified_webhook(
            SimpleNamespace(app=app), ProviderWebhookPayload(raw_body=raw_body)
        )
    )

    assert response.status == 500
    session.rollback.assert_awaited_once()
    finalize_mock.assert_not_awaited()

    claim = AsyncMock(return_value=payment)
    monkeypatch.setattr(dal, "claim_payment_finalization", claim)
    payment.subscription_duration_months = 1
    payment.sale_mode = "subscription"

    async def reject_order(_request):
        payment.status = "activation_failed"

    finalize_mock.side_effect = reject_order
    for _ in range(2):
        response = asyncio.run(
            service.handle_verified_webhook(
                SimpleNamespace(app=app), ProviderWebhookPayload(raw_body=raw_body)
            )
        )
        assert response.status == 200
    claim.assert_awaited_once()
    finalize_mock.assert_awaited_once()


def test_severpay_duplicate_success_webhook_does_not_finalize_again(monkeypatch):
    session = _FakeSession()
    payment = SimpleNamespace(
        payment_id=88,
        user_id=42,
        status="succeeded",
        sale_mode="hwid_devices@standard",
        purchased_hwid_devices=3,
        purchased_gb=None,
        subscription_duration_months=None,
        amount=150.0,
        currency="RUB",
        user=None,
    )

    async def lookup_payment(
        _session, *, providers=None, order_id_raw=None, provider_payment_id=None
    ):
        assert _session is session
        assert providers == "severpay"
        assert order_id_raw == "88"
        assert provider_payment_id == "sev-1"
        return payment

    monkeypatch.setattr(severpay_service, "lookup_payment_by_order_or_provider_id", lookup_payment)
    monkeypatch.setattr(
        severpay_service.payment_dal,
        "update_provider_payment_and_status",
        AsyncMock(side_effect=AssertionError("duplicate webhook must not update payment")),
    )
    monkeypatch.setattr(
        severpay_service,
        "finalize_successful_payment",
        AsyncMock(side_effect=AssertionError("duplicate webhook must not finalize")),
    )

    service = SimpleNamespace(
        configured=True,
        _validate_signature=lambda _payload: True,
        async_session_factory=session,
        settings=SimpleNamespace(traffic_sale_mode=False),
        bot=SimpleNamespace(),
        i18n=SimpleNamespace(),
        subscription_service=SimpleNamespace(),
        referral_service=SimpleNamespace(),
    )
    response = asyncio.run(
        severpay.SeverPayService.webhook_route(
            service,
            _FakeJsonRequest(
                {
                    "type": "payin",
                    "data": {
                        "id": "sev-1",
                        "order_id": "88",
                        "status": "success",
                    },
                }
            ),
        )
    )

    assert response.status == 200


def test_stars_duplicate_success_message_does_not_finalize_again(monkeypatch):
    session = _FakeSession()
    payment = SimpleNamespace(payment_id=99, status="succeeded")
    message = SimpleNamespace(
        successful_payment=SimpleNamespace(provider_payment_charge_id="stars-charge-1"),
        from_user=SimpleNamespace(id=42),
    )

    monkeypatch.setattr(
        stars_service.payment_dal,
        "get_payment_by_db_id",
        AsyncMock(return_value=payment),
    )
    monkeypatch.setattr(
        stars_service.payment_dal,
        "update_provider_payment_and_status",
        AsyncMock(side_effect=AssertionError("duplicate stars payment must not update")),
    )
    monkeypatch.setattr(
        stars_service,
        "finalize_successful_payment",
        AsyncMock(side_effect=AssertionError("duplicate stars payment must not finalize")),
    )

    service = SimpleNamespace()
    asyncio.run(
        stars_service.StarsService.process_successful_payment(
            service,
            session=session,
            message=message,
            payment_db_id=99,
            months=3,
            stars_amount=150,
            i18n_data={},
            sale_mode="hwid_devices@standard",
        )
    )
