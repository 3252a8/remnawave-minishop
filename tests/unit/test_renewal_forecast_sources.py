import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from bot.services.renewal_forecast import _schedule, build_forecast, past_results, read_forecast
from db.balance_models import UserBalanceLedgerEntry
from db.dal import tribute_dal
from db.models import (
    AppSettingOverride,
    Payment,
    PlategaSubscription,
    RollyPaySubscription,
    Subscription,
    TributeEntitlement,
    TributeShopWebhookEvent,
    User,
    UserPaymentMethod,
    WataSubscription,
)
from db.provider_mandate_models import ProviderMandate
from db.renewal_forecast import RenewalForecast, RenewalForecastMonth


@asynccontextmanager
async def database(*extra_models):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    tables = [m.__table__ for m in (User, Subscription, Payment, AppSettingOverride, *extra_models)]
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
                    "received": "0.00",
                    "total": "51.00",
                    "fees": "0.00",
                },
                {
                    "month": "2027-01-01",
                    "automatic": "25.50",
                    "manual": "51.00",
                    "external": "76.50",
                    "balance": "0.00",
                    "received": "0.00",
                    "total": "76.50",
                    "fees": "0.00",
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


def tribute_entitlement(now, **fields):
    return TributeEntitlement(
        **{
            "tribute_subscription_id": 7,
            "tribute_period_id": 1,
            "trb_user_id": "t10",
            "telegram_user_id": 10,
            "user_id": 10,
            "tariff_key": "test",
            "duration_months": 1,
            "status": "active",
            "active_until": now + timedelta(days=5),
            "last_event_name": "renewed_subscription",
            "last_event_created_at": now - timedelta(days=25),
            "last_event_fingerprint": "paid",
        }
        | fields
    )


def test_tribute_creator_charges_follow_the_provider_date_and_price():
    async def scenario():
        now = datetime(2026, 12, 13, tzinfo=UTC)
        sub = subscription(10, "tribute", now)
        # Bonus days moved the local end; Tribute still charges on its own date.
        sub.end_date = now + timedelta(days=60)
        async with database(TributeEntitlement, TributeShopWebhookEvent) as session:
            entitlement = tribute_entitlement(now)
            session.add_all(
                [
                    User(user_id=10),
                    sub,
                    payment(10, "tribute", now, amount=200, provider_payment_id="paid"),
                    entitlement,
                ]
            )
            await session.commit()
            sub = await session.get(Subscription, 10)
            service = SimpleNamespace(quote_subscription_renewal=AsyncMock())
            schedule = await _schedule(session, service, sub, "RUB", 2)
            assert list(schedule.events(now, datetime(2027, 2, 1, tzinfo=UTC))) == [
                (datetime(2026, 12, 18, tzinfo=UTC), "automatic", 20000),
                (datetime(2027, 1, 18, tzinfo=UTC), "automatic", 20000),
            ]
            service.quote_subscription_renewal.assert_not_awaited()
            assert await _schedule(session, service, sub, "USD", 2) is None

            second = tribute_entitlement(now, tribute_subscription_id=8)
            session.add(second)
            await session.flush()
            assert await _schedule(session, service, sub, "RUB", 2) is None
            await session.delete(second)

            entitlement.last_event_fingerprint = "unpaid"
            await session.flush()
            assert await _schedule(session, service, sub, "RUB", 2) is None

    asyncio.run(scenario())


def test_tribute_shop_charges_use_the_last_charge_and_the_regular_price():
    async def scenario():
        now = datetime(2026, 12, 13, tzinfo=UTC)

        def event(name, at, order="order", **fields):
            return TributeShopWebhookEvent(
                fingerprint=order + name + at.isoformat(),
                event_name=name,
                order_uuid=order,
                event_created_at=at,
                event_sent_at=at,
                status="processed",
                **fields,
            )

        async with database(TributeEntitlement, TributeShopWebhookEvent) as session:
            session.add_all(
                [
                    User(user_id=10),
                    subscription(10, "tribute", now),
                    payment(
                        10,
                        "tribute",
                        now,
                        amount=250,
                        checkout_base_amount=200,
                        provider_payment_id="order",
                    ),
                    event("shop_order", datetime(2026, 10, 20, tzinfo=UTC)),
                    event("shop_order_charge_success", datetime(2026, 11, 20, tzinfo=UTC)),
                ]
            )
            await session.commit()
            sub = await session.get(Subscription, 10)
            service = SimpleNamespace(quote_subscription_renewal=AsyncMock())
            schedule = await _schedule(session, service, sub, "RUB", 2)
            assert list(schedule.events(now, datetime(2027, 1, 1, tzinfo=UTC))) == [
                (datetime(2026, 12, 20, tzinfo=UTC), "automatic", 20000)
            ]
            session.add_all(
                [
                    payment(10, "tribute", now, payment_id=11, provider_payment_id="second"),
                    event("shop_order", datetime(2026, 11, 30, tzinfo=UTC), "second"),
                ]
            )
            await session.flush()
            assert await _schedule(session, service, sub, "RUB", 2) is None
            assert (
                await tribute_dal.get_other_active_shop_order_uuid(
                    session, user_id=10, exclude_order_uuid="second"
                )
                == "order"
            )
            session.add(event("shop_order_cancelled", now, "second"))
            await session.flush()
            assert await _schedule(session, service, sub, "RUB", 2) == schedule
            session.add(event("shop_order_cancelled", datetime(2026, 12, 1, tzinfo=UTC)))
            await session.flush()
            assert await _schedule(session, service, sub, "RUB", 2) is None

    asyncio.run(scenario())


def test_settled_renewals_stay_in_the_current_month():
    async def scenario():
        now = datetime(2026, 12, 13, 12, tzinfo=UTC)
        month = datetime(2026, 12, 1, tzinfo=UTC)
        async with database(RenewalForecast) as session:
            session.add_all(User(user_id=uid) for uid in range(1, 8))
            rows = iter(range(1, 100))

            def paid(uid, at, amount, **fields):
                fields = {"funding_source": "external", "fulfilled_at": at} | fields
                return payment(
                    uid, "test", now, payment_id=next(rows), amount=amount, created_at=at, **fields
                )

            before = month - timedelta(days=20)
            session.add_all(
                [
                    # The renewal counts, the purchase of the previous month does not.
                    paid(1, before, 100),
                    paid(1, month, 110.10),
                    # A first purchase is not a renewal; the early one after it is.
                    paid(2, month + timedelta(days=1), 70),
                    paid(2, month + timedelta(days=2), 80.20),
                    # An order without a fulfilment time keeps its own date after a later edit.
                    paid(3, before, 10),
                    paid(
                        3,
                        before + timedelta(days=1),
                        11,
                        fulfilled_at=None,
                        updated_at=now - timedelta(days=1),
                    ),
                    # Gifts, top-ups, balance, other currencies and failures stay out.
                    paid(4, before, 10),
                    paid(4, now, 12, sale_mode="subscription@test|gift|days=30"),
                    paid(4, now, 13, sale_mode="topup@test"),
                    paid(4, now, 14, funding_source="internal_user_balance"),
                    paid(4, now, 15, currency="USD"),
                    paid(4, now, 16, status="failed"),
                    # A gift bought for someone else does not make the first purchase a renewal.
                    paid(5, before, 17, sale_mode="subscription@test|gift|days=30"),
                    paid(5, now, 18),
                    # An earlier purchase from the balance does.
                    paid(6, before, 19, funding_source="internal_user_balance"),
                    paid(6, now, 20),
                    # Orders from before tariffs have no sale mode.
                    paid(7, before, 21, sale_mode=None),
                    paid(7, now, 22, sale_mode=None),
                ]
            )
            await session.commit()
            forecast = await build_forecast(session, SimpleNamespace(), "RUB", now)
            current, following = forecast["months"]
            assert (current["received"], current["external"], current["total"]) == (
                "232.30",
                "0.00",
                "232.30",
            )
            assert (following["received"], following["total"]) == ("0.00", "0.00")
            snapshot = RenewalForecast(
                currency="RUB", observed_at=now, summary={"months": [{"external": "250.00"}]}
            )
            session.add(snapshot)
            await session.flush()
            assert await read_forecast(session, "RUB", now) is None
            snapshot.summary = forecast
            await session.flush()
            assert await read_forecast(session, "RUB", now) == forecast

    asyncio.run(scenario())


def test_a_renewal_moves_between_expected_and_received_without_changing_the_total():
    async def scenario():
        now = datetime(2026, 12, 13, 12, tzinfo=UTC)
        async with database(UserPaymentMethod) as session:
            session.add_all(
                [
                    User(user_id=1),
                    subscription(1, "manual", now),
                    payment(1, "manual", now, amount=200, funding_source="external"),
                ]
            )
            await session.commit()
            service = SimpleNamespace(
                settings=SimpleNamespace(),
                quote_subscription_renewal=AsyncMock(
                    return_value=SimpleNamespace(
                        currency="RUB", amount=200, months=1, sale_mode="subscription"
                    )
                ),
                recurring_provider_services={},
            )

            async def current():
                month = (await build_forecast(session, service, "RUB", now))["months"][0]
                return month["received"], month["external"], month["total"]

            assert await current() == ("0.00", "200.00", "200.00")
            session.add(
                payment(
                    1,
                    "manual",
                    now,
                    payment_id=2,
                    amount=200,
                    funding_source="external",
                    fulfilled_at=now,
                )
            )
            (await session.get(Subscription, 1)).end_date = now + timedelta(days=31)
            await session.commit()
            assert await current() == ("200.00", "0.00", "200.00")

    asyncio.run(scenario())


def test_provider_fees_are_deducted_from_received_and_expected_payments(monkeypatch):
    async def rates(_session):
        return {"platega": {"": 10.0, "sbp": 7.5}, "manual": {"": 50.0}}

    monkeypatch.setattr("bot.services.renewal_forecast.load_reporting_fee_rates", rates)

    async def scenario():
        now = datetime(2026, 12, 13, 12, tzinfo=UTC)
        before = now - timedelta(days=19)
        async with database(UserBalanceLedgerEntry) as session:
            session.add_all(User(user_id=uid) for uid in range(1, 5))

            def paid(payment_id, uid, at, amount, provider="platega", **fields):
                return payment(
                    uid,
                    provider,
                    now,
                    payment_id=payment_id,
                    amount=amount,
                    fulfilled_at=at,
                    **{"funding_source": "external"} | fields,
                )

            ended = [subscription(uid, "manual", now) for uid in (1, 2)]
            for sub in ended:
                sub.is_active = False
            session.add_all(
                [
                    *ended,
                    # The recorded fee wins over the current rate.
                    paid(1, 1, before, 100),
                    paid(2, 1, now, 200, provider_method="sbp", provider_fee_amount=4),
                    # Without a record the method rate applies.
                    paid(3, 2, before, 100),
                    paid(4, 2, now, 200, provider_method="sbp"),
                    # An expected payment goes through the provider that was paid last.
                    subscription(3, "manual", now),
                    paid(5, 3, before, 300, provider_method="sbp"),
                    # A purchase from the balance has no fee.
                    subscription(4, "user_balance", now),
                    paid(6, 4, before, 300, "user_balance", funding_source="internal_user_balance"),
                    UserBalanceLedgerEntry(
                        user_id=4,
                        currency="RUB",
                        currency_scale=2,
                        amount_minor=30000,
                        kind="admin_adjustment",
                        state="posted",
                        reference_type="admin",
                        reference_id="fees",
                        idempotency_key="fees",
                    ),
                ]
            )
            await session.commit()
            service = SimpleNamespace(
                settings=SimpleNamespace(
                    balance_settings=SimpleNamespace(enabled=True, currency="RUB")
                ),
                quote_subscription_renewal=AsyncMock(
                    return_value=SimpleNamespace(
                        currency="RUB", amount=300, months=1, sale_mode="subscription"
                    )
                ),
                recurring_provider_services={},
            )
            forecast = await build_forecast(session, service, "RUB", now)
            current = forecast["months"][0]
            assert current == {
                "month": "2026-12-01",
                "automatic": "0.00",
                "manual": "277.50",
                "balance": "300.00",
                "external": "277.50",
                "received": "381.00",
                "total": "658.50",
                "fees": "41.50",
            }
            # The wallet covers one renewal; the next one is a purchase without a known fee.
            assert forecast["months"][1]["external"] == "577.50"
            assert forecast["rolling"][0] == {"days": 30, "external": "277.50"}

    asyncio.run(scenario())


def test_past_months_compare_the_saved_forecast_with_settled_renewals():
    async def scenario():
        now = datetime(2027, 1, 1, tzinfo=UTC)
        async with database(RenewalForecastMonth) as session:
            assert await past_results(session, "RUB", now) == []
            session.add_all(
                [
                    RenewalForecastMonth(
                        currency=currency, month=month, observed_at=now, expected=expected
                    )
                    for currency, month, expected in [
                        ("RUB", date(2026, 6, 1), "1.00"),  # Older than the six months shown.
                        ("RUB", date(2026, 11, 1), "150.00"),
                        ("RUB", date(2026, 12, 1), "200.00"),
                        ("RUB", date(2027, 1, 1), "300.00"),  # Has only just begun.
                        ("USD", date(2026, 12, 1), "5.00"),
                    ]
                ]
            )
            session.add(User(user_id=1))
            settled = [
                (1, datetime(2026, 10, 31, tzinfo=UTC), 50, None),
                (2, datetime(2026, 11, 30, 23, 59, 59, 999999, tzinfo=UTC), 100, 10),
                (3, datetime(2026, 12, 1, tzinfo=UTC), 120, None),
                (4, datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC), 70.5, 0.5),
                (5, now, 999, None),
            ]
            session.add_all(
                payment(
                    1,
                    "test",
                    now,
                    payment_id=payment_id,
                    amount=amount,
                    provider_fee_amount=fee,
                    funding_source="external",
                    created_at=at,
                    fulfilled_at=at,
                )
                for payment_id, at, amount, fee in settled
            )
            await session.commit()
            november = {"month": "2026-11-01", "expected": "150.00", "received": "90.00"}
            assert await past_results(session, "RUB", now) == [
                {"month": "2026-12-01", "expected": "200.00", "received": "190.00"},
                november,
            ]
            # A refund after the end of the month lowers what the month brought.
            refunded = await session.get(Payment, 3)
            assert refunded is not None
            refunded.status = "refunded"
            await session.flush()
            assert await past_results(session, "RUB", now) == [
                {"month": "2026-12-01", "expected": "200.00", "received": "70.00"},
                november,
            ]

    asyncio.run(scenario())
