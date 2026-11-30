import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from bot.services.renewal_forecast import _schedule, build_forecast
from db.balance_models import UserBalanceLedgerEntry
from db.models import (
    Payment,
    PlategaSubscription,
    RollyPaySubscription,
    Subscription,
    User,
    UserPaymentMethod,
    WataSubscription,
)
from db.provider_mandate_models import ProviderMandate


@asynccontextmanager
async def database(*extra_models):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    tables = [m.__table__ for m in (User, Subscription, Payment, *extra_models)]
    try:
        async with engine.begin() as conn:
            await conn.run_sync(lambda c: User.metadata.create_all(c, tables=tables))
        async with AsyncSession(engine) as session:
            yield session
    finally:
        await engine.dispose()


def subscription(uid, provider, now):
    return Subscription(
        subscription_id=uid,
        user_id=uid,
        provider=provider,
        panel_user_uuid=str(uid),
        tariff_key="test",
        start_date=now - timedelta(days=20),
        end_date=now + timedelta(days=1),
        duration_months=1,
        is_active=True,
        auto_renew_enabled=True,
    )


def payment(uid, provider, now, **fields):
    return Payment(
        **{
            "payment_id": uid,
            "user_id": uid,
            "provider": provider,
            "currency": "RUB",
            "amount": 10,
            "tariff_key": "test",
            "status": "succeeded",
            "sale_mode": "subscription@test",
            "subscription_duration_months": 1,
            "fulfilled_at": now - timedelta(days=10),
        }
        | fields
    )


@pytest.mark.parametrize(
    "provider",
    [
        "cispay_subscription_card",
        "cispay_subscription_sbp",
        "cryptomus_subscription",
        "rollypay_subscription",
        "platega",
        "wata",
    ],
)
def test_managed_schedules_use_persisted_provider_keys_dates_amounts_and_limits(provider):
    async def scenario():
        now = datetime(2028, 2, 1, tzinfo=UTC)
        previous = now - timedelta(days=1)
        next_charge = datetime(2028, 2, 29, tzinfo=UTC)
        sub = subscription(10, provider, now)
        common = {
            "user_id": 10,
            "amount": 11.22,
            "currency": "RUB",
            "months": 1,
            "tariff_key": "test",
            "charges_count": 2,
            "last_charge_at": previous,
        }
        if provider == "rollypay_subscription":
            mandate = RollyPaySubscription(
                **common,
                anchor_payment_id=10,
                rollypay_subscription_id="r1",
                billing_status="enabled",
                plan_id="sample",
                plan_code="s",
                plan_version=1,
                interval="month",
                max_cycles=3,
                next_charge_at=next_charge,
            )
        elif provider == "wata":
            mandate = WataSubscription(
                **common,
                anchor_payment_id=10,
                wata_subscription_id="w1",
                status="active",
                period=1,
                interval="Month",
                max_periods=4,
            )
        elif provider == "platega":
            mandate = PlategaSubscription(
                **common,
                platega_subscription_id="p1",
                status="active",
                interval_code=3,
                next_charge_at=next_charge,
            )
        else:
            mandate = ProviderMandate(
                user_id=10,
                provider=provider,
                provider_customer_id="demo",
                remote_id="abc",
                status="active",
                anchor_payment_id=10,
                period_days=29,
                last_charge_at=previous,
            )
        async with database(type(mandate)) as session:
            session.add_all([User(user_id=10), sub, payment(10, provider, now), mandate])
            await session.commit()
            sub = await session.get(Subscription, 10)
            service = SimpleNamespace(quote_subscription_renewal=AsyncMock())
            schedule = await _schedule(session, service, sub, "RUB", 2)
            stop = datetime(2028, 4, 1, tzinfo=UTC)
            events = list(schedule.events(now, stop))
            if isinstance(mandate, ProviderMandate):
                assert events == [
                    (next_charge, "automatic", 1000),
                    (next_charge + timedelta(days=29), "automatic", 1000),
                ]
            else:
                expected = [(next_charge, "automatic", 1122)]
                if provider != "rollypay_subscription":
                    expected.append((datetime(2028, 3, 31, tzinfo=UTC), "automatic", 1122))
                assert events == expected
            # Consent alone cannot establish the amount and date of an upstream charge.
            await session.delete(mandate)
            await session.flush()
            assert await _schedule(session, service, sub, "RUB", 2) is None
            service.quote_subscription_renewal.assert_not_awaited()

    asyncio.run(scenario())


def test_forecast_requires_a_usable_default_method_and_excludes_outgoing_gifts():
    async def scenario():
        now = datetime(2026, 12, 28, 12, tzinfo=UTC)
        providers = {
            1: "user_balance",
            2: "yookassa",
            3: "yookassa",
            4: "admin",
            5: "manual",
            6: "manual",
            7: "partner_balance",
            8: "trial",
        }
        async with database(UserPaymentMethod, UserBalanceLedgerEntry) as session:
            for uid, provider in providers.items():
                session.add_all(
                    [
                        User(user_id=uid),
                        subscription(uid, provider, now),
                        payment(
                            uid,
                            provider,
                            now,
                            currency="USD" if uid == 5 else "RUB",
                            sale_mode="subscription@test|gift|days=30"
                            if uid == 4
                            else "subscription@test",
                            funding_source={
                                1: "internal_user_balance",
                                7: "internal_partner_balance",
                            }.get(uid, "external"),
                        ),
                    ]
                )
            for uid in (2, 3):
                session.add(
                    UserPaymentMethod(
                        user_id=uid,
                        provider="yookassa",
                        provider_payment_method_id=f"test-{uid}",
                        is_default=uid == 2,
                    )
                )
            session.add(
                UserBalanceLedgerEntry(
                    user_id=1,
                    currency="RUB",
                    currency_scale=2,
                    amount_minor=2600,
                    kind="admin_adjustment",
                    state="posted",
                    reference_type="admin",
                    reference_id="fixture",
                    idempotency_key="fixture",
                )
            )
            await session.commit()

            async def quote(_session, sub):
                if sub.user_id == 6:
                    return None
                return SimpleNamespace(
                    currency="RUB", amount=25.50, months=1, sale_mode="subscription"
                )

            wallet = SimpleNamespace(enabled=True, currency="RUB")
            service = SimpleNamespace(
                settings=SimpleNamespace(balance_settings=wallet),
                quote_subscription_renewal=quote,
                recurring_provider_services={"yookassa": SimpleNamespace(recurring_active=True)},
            )
            forecast = await build_forecast(session, service, "RUB", now)
            assert forecast["unknown"] == 1 and forecast["other_currency"] == 1
            assert forecast["months"] == [
                {
                    "month": "2026-12-01",
                    "automatic": "25.50",
                    "manual": "25.50",
                    "external": "51.00",
                    "balance": "25.50",
                },
                {
                    "month": "2027-01-01",
                    "automatic": "25.50",
                    "manual": "51.00",
                    "external": "76.50",
                    "balance": "0.00",
                },
            ]
            session.add(
                UserPaymentMethod(
                    user_id=2,
                    provider="yookassa",
                    provider_payment_method_id="duplicate",
                    is_default=True,
                )
            )
            await session.flush()
            ambiguous = await build_forecast(session, service, "RUB", now)
            assert ambiguous["unknown"] == 2
            assert all(m["automatic"] == "0.00" for m in ambiguous["months"])
            wallet.currency = "USD"
            service.recurring_provider_services["yookassa"].recurring_active = False
            months = (await build_forecast(session, service, "RUB", now))["months"]
            assert all(
                m["balance"] == m["automatic"] == "0.00" and m["manual"] == "76.50" for m in months
            )

    asyncio.run(scenario())
