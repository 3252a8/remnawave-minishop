import asyncio
import os
from datetime import UTC, datetime, time
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from db.audience_snapshot import AudienceSnapshot
from db.base import Base
from db.dal.audience_snapshot_dal import audience_history
from db.migrator.chain_0144_audience_history import backfill_audience_history
from db.migrator.chain_0156_audience_tariffs import backfill_audience_tariffs
from db.migrator.chain_0161_audience_ended_purchases import recount_estimated_audience
from db.models import Payment, Subscription, User


def at(day: int) -> datetime:
    return datetime(2025, 10, day, 12, tzinfo=UTC)


@pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)
def test_estimated_days_end_with_the_subscription_not_the_purchase():
    async def exercise() -> None:
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "ended_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                async with AsyncSession(conn, expire_on_commit=False) as session:
                    session.add_all(User(user_id=uid) for uid in (1, 2))
                    await session.flush()
                    session.add_all(
                        [
                            # Paid through the 20th.
                            Subscription(
                                subscription_id=1,
                                user_id=1,
                                panel_user_uuid="1",
                                start_date=at(1),
                                end_date=at(20),
                                provider="test",
                                is_active=True,
                                duration_months=1,
                                tariff_key="basic",
                            ),
                            # A year was bought without a snapshot; access ended on the 6th.
                            Subscription(
                                subscription_id=2,
                                user_id=2,
                                panel_user_uuid="2",
                                start_date=at(2),
                                end_date=at(6),
                                provider="tribute",
                                is_active=False,
                                status_from_panel="EXPIRED",
                                duration_months=12,
                                tariff_key="plus",
                            ),
                        ]
                    )
                    session.add(
                        Payment(
                            payment_id=2,
                            user_id=2,
                            status="succeeded",
                            provider="tribute",
                            currency="RUB",
                            amount=10,
                            sale_mode="subscription@plus",
                            subscription_duration_months=12,
                            created_at=at(2),
                            fulfilled_at=at(2),
                        )
                    )
                    # The worker observed the 9th; the days before it were rebuilt.
                    session.add(
                        AudienceSnapshot(
                            day=at(9).date(),
                            observed_at=at(9),
                            total=1,
                            paid=1,
                            trial=0,
                            free=0,
                        )
                    )
                    await session.flush()
                    await conn.run_sync(backfill_audience_history, at(10))
                    await conn.run_sync(backfill_audience_tariffs, at(10))

                    async def history() -> dict[str, tuple[int, object]]:
                        session.expire_all()
                        return {
                            str(row["date"])[-2:]: (row["total"], row["tariffs"])
                            for row in await audience_history(session)
                            if str(row["date"])[-2:] in {"03", "07", "09"}
                        }

                    # The rebuilt days keep the year the purchase claimed.
                    assert await history() == {
                        "03": (2, {"basic": 1, "plus": 1}),
                        "07": (2, {"basic": 1, "plus": 1}),
                        "09": (1, {"basic": 1, "plus": 1}),
                    }
                    for _ in range(2):
                        await conn.run_sync(recount_estimated_audience, at(10))
                    assert await history() == {
                        "03": (2, {"basic": 1, "plus": 1}),
                        "07": (1, {"basic": 1}),
                        # Observed totals stay as recorded; only their tariff estimate changes.
                        "09": (1, {"basic": 1}),
                    }
                    rebuilt = await session.scalar(
                        text("SELECT observed_at FROM admin_audience_snapshots WHERE day = :d"),
                        {"d": at(7).date()},
                    )
                    assert rebuilt == datetime.combine(at(7).date(), time.max, UTC)
        finally:
            await engine.dispose()

    asyncio.run(exercise())
