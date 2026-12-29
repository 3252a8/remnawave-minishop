import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from bot.services.renewal_forecast import build_forecast, read_forecast, save_forecast
from db.base import Base
from db.dal.audience_snapshot_dal import audience_history, record_audience
from db.migrator.chain_0144_audience_history import backfill_audience_history
from db.migrator.chain_0170_renewal_forecast_months import CHAIN_0170_RENEWAL_FORECAST_MONTHS
from db.models import Payment, Subscription, User
from db.renewal_forecast import RenewalForecast, RenewalForecastMonth


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_backfill_uses_core_purchase_history_and_preserves_observed_days():
    def at(day: int) -> datetime:
        return datetime(2025, 10, day, 12, tzinfo=UTC)

    def fulfillment(provider: str, end: int) -> str:
        return json.dumps(
            {
                "version": 1,
                "users": [
                    {
                        "user_id": 2,
                        "subscriptions": [
                            {
                                "subscription_id": 2,
                                "start_date": at(5).isoformat(),
                                "end_date": at(end).isoformat(),
                                "provider": provider,
                                "is_active": True,
                            }
                        ],
                    }
                ],
            }
        )

    async def exercise() -> None:
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "audience_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                async with AsyncSession(conn, expire_on_commit=False) as session:
                    session.add_all(
                        User(user_id=user_id, is_banned=user_id == 3) for user_id in range(1, 5)
                    )
                    await session.flush()
                    session.add(
                        Subscription(
                            subscription_id=2,
                            user_id=2,
                            panel_user_uuid="test",
                            start_date=at(5),
                            end_date=at(18),
                            provider="test",
                            is_active=False,
                            duration_months=1,
                            status_from_panel="EXPIRED",
                        )
                    )
                    for user_id, payment_id, mode in [
                        (1, 1, None),
                        (3, 3, None),
                        (4, 4, "topup@standard"),
                        (4, 5, "subscription@standard|gift"),
                    ]:
                        session.add(
                            Payment(
                                payment_id=payment_id,
                                user_id=user_id,
                                status="succeeded",
                                provider="test",
                                currency="RUB",
                                amount=10,
                                sale_mode=mode,
                                subscription_duration_days=5,
                                created_at=at(1),
                                updated_at=at(4),
                            )
                        )
                    session.add(
                        Payment(
                            payment_id=2,
                            user_id=2,
                            status="succeeded",
                            provider="test",
                            currency="RUB",
                            amount=10,
                            sale_mode="subscription@standard",
                            subscription_duration_days=12,
                            created_at=at(7),
                            fulfilled_at=at(7),
                            fulfillment_before_snapshot=fulfillment("trial", 11),
                            fulfillment_after_snapshot=fulfillment("test", 19),
                        )
                    )
                    await session.flush()
                    await session.execute(
                        text("""
                            INSERT INTO message_logs (user_id, event_type, content, timestamp)
                            VALUES (1, 'payment_succeeded', 'amount=10 payment_id=1 provider=test',
                                    :paid_at)
                            """),
                        {"paid_at": at(2)},
                    )
                    await record_audience(session, at(8))
                    for _ in range(2):
                        await conn.run_sync(backfill_audience_history, at(20))
                    history = {
                        row["date"]: (row["total"], row["paid"], row["trial"], row["free"])
                        for row in await audience_history(session)
                    }
                    assert list(history) == [f"2025-10-{day:02}" for day in range(2, 20)]
                    assert history["2025-10-02"] == (1, 1, 0, 0)
                    assert history["2025-10-05"] == (2, 1, 1, 0)
                    assert history["2025-10-07"] == (1, 1, 0, 0)
                    assert history["2025-10-08"] == (0, 0, 0, 0)
                    assert history["2025-10-09"] == (1, 1, 0, 0)
                    assert history["2025-10-18"] == (0, 0, 0, 0)
        finally:
            await engine.dispose()

    asyncio.run(exercise())


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_observed_counts_and_calendar_payments_from_paid_access():
    async def exercise():
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        now = datetime(2026, 12, 28, 12, tzinfo=UTC)
        try:
            async with engine.connect() as conn:
                schema = "stats_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                async with AsyncSession(conn, expire_on_commit=False) as session:
                    for uid, provider in [(1, "test"), (2, "trial"), (3, "test"), (4, "test")]:
                        session.add(User(user_id=uid, is_banned=uid == 3))
                        await session.flush()
                        session.add(
                            Subscription(
                                subscription_id=uid,
                                user_id=uid,
                                panel_user_uuid=str(uid),
                                start_date=now - timedelta(days=25),
                                end_date=now + timedelta(days=2),
                                is_active=True,
                                provider=provider,
                                duration_months=1,
                                auto_renew_enabled=False,
                            )
                        )
                        if uid != 2:
                            session.add(
                                Payment(
                                    user_id=uid,
                                    status="succeeded",
                                    provider="test",
                                    currency="USD" if uid == 4 else "RUB",
                                    amount=10,
                                    sale_mode="subscription",
                                    subscription_duration_months=1,
                                    created_at=now - timedelta(days=20),
                                    fulfilled_at=now - timedelta(days=20),
                                )
                            )
                    await session.flush()
                    await record_audience(session, now)
                    history = await audience_history(session)
                    assert len(history) == 1 and (
                        history[0]["total"],
                        history[0]["paid"],
                        history[0]["trial"],
                    ) == (3, 2, 1)
                    first = await session.get(Subscription, 1)
                    first.is_active = False
                    await session.flush()
                    await record_audience(session, now - timedelta(minutes=1))
                    assert await audience_history(session) == history
                    first.is_active = True
                    await session.flush()
                    service = SimpleNamespace(
                        settings=SimpleNamespace(),
                        quote_subscription_renewal=AsyncMock(
                            return_value=SimpleNamespace(
                                currency="RUB", amount=25.50, months=1, sale_mode="subscription"
                            )
                        ),
                    )
                    forecast = await build_forecast(session, service, "RUB", now)
                    assert [m["external"] for m in forecast["months"]] == ["25.50", "25.50"]
                    assert [m["month"] for m in forecast["months"]] == ["2026-12-01", "2027-01-01"]
                    assert forecast["rolling"] == [
                        {"days": 30, "external": "25.50"},
                        {"days": 90, "external": "76.50"},
                    ]
                    assert forecast["unknown"] == 0 and forecast["other_currency"] == 1
                    service.quote_subscription_renewal.assert_awaited_once()
        finally:
            await engine.dispose()

    asyncio.run(exercise())


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_the_forecast_of_a_month_stops_changing_once_the_month_begins():
    def summary(first: str, second: str, expected: str) -> dict:
        return {
            "history": [],
            "months": [{"month": first, "total": "1.00"}, {"month": second, "total": expected}],
        }

    async def exercise():
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "forecast_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(RenewalForecast.__table__.create)
                for _ in range(2):
                    for migration in CHAIN_0170_RENEWAL_FORECAST_MONTHS:
                        await conn.run_sync(migration.upgrade)
                async with AsyncSession(conn) as session:
                    midnight = datetime(2027, 1, 1, tzinfo=UTC)
                    last = midnight - timedelta(minutes=5)
                    december = ("2026-12-01", "2027-01-01")
                    latest = summary("2027-01-01", "2027-02-01", "400.00")
                    for at, value in [
                        (midnight - timedelta(days=9), summary(*december, "250.00")),
                        (last, summary(*december, "300.00")),
                        # A slower replica finishes later with an older calculation.
                        (last - timedelta(minutes=1), summary(*december, "299.00")),
                        (midnight + timedelta(minutes=10), latest),
                    ]:
                        await save_forecast(session, "RUB", at, value)
                    saved = await session.execute(
                        select(
                            RenewalForecastMonth.month,
                            RenewalForecastMonth.observed_at,
                            RenewalForecastMonth.expected,
                        ).order_by(RenewalForecastMonth.month)
                    )
                    assert [(m.isoformat(), at, value) for m, at, value in saved] == [
                        ("2027-01-01", last, "300.00"),
                        ("2027-02-01", midnight + timedelta(minutes=10), "400.00"),
                    ]
                    now = midnight + timedelta(minutes=20)
                    assert await read_forecast(session, "RUB", now) == latest
        finally:
            await engine.dispose()

    asyncio.run(exercise())
