import asyncio
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from bot.services.renewal_forecast import build_forecast
from db.base import Base
from db.dal.audience_snapshot_dal import audience_history, record_audience
from db.models import Payment, Subscription, User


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
