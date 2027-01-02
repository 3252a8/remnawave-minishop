from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.payment_providers.base import WebAppPaymentContext
from bot.payment_providers.cryptopay import service as cryptopay
from bot.payment_providers.cryptopay.client import CryptoPayApiError, CryptoPayInvoice
from db.balance_models import UserBalanceLedgerEntry
from db.base import Base
from db.dal import payment_dal, user_balance_dal
from db.models import PromoCode, User


def _service(create_invoice: AsyncMock) -> cryptopay.CryptoPayService:
    svc = cryptopay.CryptoPayService.__new__(cryptopay.CryptoPayService)
    svc.settings = SimpleNamespace(PAYMENT_REQUEST_TIMEOUT_SECONDS=20.0)
    svc.config = cryptopay.CryptoPayConfig(
        ENABLED=True, TOKEN="secret", NETWORK="testnet", CURRENCY_TYPE="fiat", ASSET="RUB"
    )
    svc._client = SimpleNamespace(create_invoice=create_invoice)
    svc._client_token, svc._client_network = "secret", "testnet"
    svc._invoice_lookup_authorization_blocked = False
    return svc


def _ctx(
    session: AsyncSession, svc: cryptopay.CryptoPayService, user_id: int, promo_id: int
) -> WebAppPaymentContext:
    return WebAppPaymentContext(
        request=SimpleNamespace(app={"cryptopay_service": svc}),
        session=session,
        user_id=user_id,
        method="cryptopay",
        months=1,
        price=200.0,
        stars_price=None,
        description="Standard 30d",
        sale_mode="subscription@standard",
        currency="RUB",
        duration_days=30,
        hwid_device_count=2,
        hwid_pricing_period_days=30,
        promo_code_id=promo_id,
        promo_bonus_days=5,
        promo_discount_percent=20,
        checkout_total_amount=300.0,
        user_balance_user_id=user_id,
        user_balance_amount_minor=10_000,
        user_balance_currency_scale=2,
        tariff_change_quote_snapshot='{"from":"basic","to":"standard"}',
        checkout_bundle_snapshot='{"addons":["hwid"]}',
        checkout_bundle_hash="bundle-hash-1",
    )


def test_webapp_payment_flow_and_create_invoice_status(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            async with async_sessionmaker(engine, expire_on_commit=False)() as session:
                promo = PromoCode(
                    code="CRYPTO20", bonus_days=5, discount_percent=20, max_activations=10
                )
                seeds = [
                    UserBalanceLedgerEntry(
                        user_id=uid,
                        currency="RUB",
                        currency_scale=2,
                        amount_minor=10_000,
                        kind="admin_adjustment",
                        state="posted",
                        reference_type="admin",
                        reference_id="1",
                        idempotency_key=f"seed-{uid}",
                    )
                    for uid in (42, 43)
                ]
                session.add_all([User(user_id=42), User(user_id=43), promo, *seeds])
                await session.commit()

                inv = CryptoPayInvoice(
                    invoice_id=555,
                    status="active",
                    amount="200",
                    fiat="RUB",
                    bot_invoice_url="https://t.me/bot",
                    web_app_invoice_url="https://cryptopay.example/web",
                )
                resp = await cryptopay.create_webapp_payment(
                    _ctx(session, _service(AsyncMock(return_value=inv)), 42, promo.promo_code_id)
                )
                body = json.loads(resp.text or "{}")
                assert resp.status == 200 and body["payment_url"] == "https://cryptopay.example/web"
                assert isinstance(body["payment_id"], int)
                p = await payment_dal.get_payment_by_db_id(session, body["payment_id"], fresh=True)
                assert p is not None and (p.status, p.provider, p.provider_payment_id) == (
                    "pending_cryptopay",
                    "cryptopay",
                    "555",
                )
                assert (
                    p.promo_code_id,
                    p.subscription_duration_days,
                    p.hwid_pricing_period_days,
                    p.checkout_bundle_snapshot,
                    p.checkout_bundle_hash,
                    p.tariff_change_quote_snapshot,
                    p.user_balance_amount_minor,
                ) == (
                    promo.promo_code_id,
                    30,
                    30,
                    '{"addons":["hwid"]}',
                    "bundle-hash-1",
                    '{"from":"basic","to":"standard"}',
                    10_000,
                )
                assert await user_balance_dal.balance_minor(session, 42, "RUB") == 0
                await payment_dal.update_payment_status_by_db_id(session, p.payment_id, "expired")
                assert await user_balance_dal.balance_minor(session, 42, "RUB") == 10_000
                await payment_dal.update_payment_status_by_db_id(session, p.payment_id, "succeeded")
                assert await user_balance_dal.balance_minor(session, 42, "RUB") == 0

                err = CryptoPayApiError("down", status_code=503, error_name="SERVICE_UNAVAILABLE")
                err_resp = await cryptopay.create_webapp_payment(
                    _ctx(session, _service(AsyncMock(side_effect=err)), 43, promo.promo_code_id)
                )
                assert err_resp.status == 502
                assert await user_balance_dal.balance_minor(session, 43, "RUB") == 10_000
        finally:
            await engine.dispose()

    asyncio.run(run())
    inv = CryptoPayInvoice(
        invoice_id=777, status="active", amount="150", fiat="RUB", bot_invoice_url="https://t.me/i"
    )
    upd = AsyncMock()
    monkeypatch.setattr(
        cryptopay.payment_dal,
        "create_payment_record",
        AsyncMock(return_value=SimpleNamespace(payment_id=9)),
    )
    monkeypatch.setattr(cryptopay.payment_dal, "update_provider_payment_and_status", upd)
    svc = _service(AsyncMock(return_value=inv))
    assert asyncio.run(svc.create_invoice(AsyncMock(), 42, 1, 150.0, "Sub", currency="RUB"))
    assert upd.await_args is not None and upd.await_args.args[3] == "pending_cryptopay"
