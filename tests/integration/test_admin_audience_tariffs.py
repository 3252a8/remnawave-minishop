import asyncio
import json
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from db.audience_snapshot import AudienceSnapshot
from db.base import Base
from db.dal.audience_snapshot_dal import audience_history, record_audience
from db.migrator.chain_0156_audience_tariffs import _upgrade, backfill_audience_tariffs
from db.models import Payment, Subscription, TariffChange, User


def at(day: int) -> datetime:
    return datetime(2025, 10, day, 12, tzinfo=UTC)


def subscription(user_id: int, tariff: str | None, start: int, end: int, **fields: object):
    values: dict[str, object] = {
        "subscription_id": user_id,
        "user_id": user_id,
        "panel_user_uuid": str(user_id),
        "start_date": at(start),
        "end_date": at(end),
        "provider": "test",
        "is_active": True,
        "duration_months": 1,
        "tariff_key": tariff,
        **fields,
    }
    return Subscription(**values)


def snapshot(user_id: int, tariff: str, provider: str, start: int, end: int) -> str:
    return json.dumps(
        {
            "version": 1,
            "users": [
                {
                    "user_id": user_id,
                    "subscriptions": [
                        {
                            "subscription_id": user_id,
                            "start_date": at(start).isoformat(),
                            "end_date": at(end).isoformat(),
                            "provider": provider,
                            "is_active": True,
                            "tariff_key": tariff,
                        }
                    ],
                }
            ],
        }
    )


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_tariff_audience_is_estimated_once_and_then_observed():
    async def exercise() -> None:
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "tariffs_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                async with AsyncSession(conn, expire_on_commit=False) as session:
                    session.add_all(User(user_id=uid, is_banned=uid == 5) for uid in range(1, 7))
                    await session.flush()
                    session.add_all(
                        [
                            # Moved from basic to plus on the 6th.
                            subscription(1, "plus", 1, 28),
                            # A trial bound to basic, bought as pro on the 5th.
                            subscription(2, "pro", 3, 28),
                            # No purchase is kept: the current tariff is the best estimate.
                            subscription(3, "basic", 4, 28),
                            subscription(4, None, 2, 28, provider=None),
                            subscription(5, "basic", 1, 28),
                            subscription(6, "basic", 1, 28, provider="trial"),
                        ]
                    )
                    await session.flush()
                    session.add_all(
                        [
                            TariffChange(
                                subscription_id=1,
                                from_tariff_key="basic",
                                to_tariff_key="plus",
                                mode="switch",
                                created_at=at(6),
                            ),
                            Payment(
                                payment_id=2,
                                user_id=2,
                                status="succeeded",
                                provider="test",
                                currency="RUB",
                                amount=10,
                                sale_mode="subscription@pro",
                                subscription_duration_months=1,
                                created_at=at(5),
                                fulfilled_at=at(5),
                                fulfillment_before_snapshot=snapshot(2, "basic", "trial", 3, 8),
                                fulfillment_after_snapshot=snapshot(2, "pro", "test", 3, 28),
                            ),
                            # A gift names the recipient's tariff.
                            Payment(
                                payment_id=3,
                                user_id=3,
                                status="succeeded",
                                provider="test",
                                currency="RUB",
                                amount=10,
                                sale_mode="subscription@pro|gift",
                                created_at=at(7),
                                fulfilled_at=at(7),
                            ),
                        ]
                    )
                    session.add_all(
                        AudienceSnapshot(
                            day=at(day).date(),
                            observed_at=at(day),
                            total=0,
                            paid=0,
                            trial=0,
                            free=0,
                        )
                        for day in (2, 4, 5, 6, 9)
                    )
                    await session.flush()
                    for _ in range(2):
                        await conn.run_sync(backfill_audience_tariffs, at(9))
                    await session.execute(text("SELECT 1"))
                    session.expire_all()
                    history = {
                        str(row["date"])[-2:]: row for row in await audience_history(session)
                    }
                    assert {day: row["tariffs"] for day, row in history.items()} == {
                        "02": {"": 1, "basic": 1},
                        "04": {"": 1, "basic": 2},
                        "05": {"": 1, "basic": 2, "pro": 1},
                        "06": {"": 1, "basic": 1, "plus": 1, "pro": 1},
                        "09": None,
                    }
                    assert history["06"]["tariffs_restored"] is True

                    await record_audience(session, at(10))
                    await record_audience(session, at(9))
                    session.expire_all()
                    history = {
                        str(row["date"])[-2:]: row for row in await audience_history(session)
                    }
                    assert history["10"]["tariffs"] == {"": 1, "basic": 1, "plus": 1, "pro": 1}
                    assert history["10"]["tariffs_restored"] is False
                    observed = history["10"]
                    assert observed["total"] == observed["trial"] + sum(
                        observed["tariffs"].values()
                    )
        finally:
            await engine.dispose()

    asyncio.run(exercise())


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_migration_adds_columns_to_recorded_snapshots():
    async def exercise() -> None:
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "tariffs_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                for column in ("tariffs", "tariffs_restored"):
                    await conn.execute(
                        text(f"ALTER TABLE admin_audience_snapshots DROP COLUMN {column}")
                    )
                await conn.execute(
                    text("""
                        INSERT INTO admin_audience_snapshots
                            (day, observed_at, total, paid, trial, free)
                        VALUES ('2025-10-02', '2025-10-02 12:00+00', 3, 2, 1, 0)
                    """)
                )
                for _ in range(2):
                    await conn.run_sync(_upgrade)
                row = (
                    await conn.execute(
                        text("""
                            SELECT total, tariffs, tariffs_restored FROM admin_audience_snapshots
                        """)
                    )
                ).one()
                assert tuple(row) == (3, {}, True)
        finally:
            await engine.dispose()

    asyncio.run(exercise())
