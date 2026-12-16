import asyncio
import os
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from bot.services.offline_payments import OfflinePaymentError, paid_at_for, record_offline_payment
from bot.services.payment_fulfillment import payment_action_state
from db.base import Base
from db.dal.payment_reporting_dal import get_active_subscription_mrr
from db.dal.user_broadcast_dal import active_subscription_counts
from db.models import Payment, Subscription, User

NOW = datetime(2026, 12, 16, 9, tzinfo=UTC)


def subscription(user_id: int, provider: str | None, start: int = -10, end: int = 170):
    return Subscription(
        subscription_id=user_id,
        user_id=user_id,
        panel_user_uuid=str(user_id),
        start_date=NOW + timedelta(days=start),
        end_date=NOW + timedelta(days=end),
        provider=provider,
        is_active=True,
        duration_months=6,
        tariff_key="basic",
    )


class FakeSubscriptionService:
    """Extends the active subscription in the database the way the panel call would."""

    def __init__(self) -> None:
        self.calls: list[tuple[int, int, str, dict[str, Any]]] = []

    async def extend_active_subscription_days(
        self, session: AsyncSession, user_id: int, days: int, reason: str, **kwargs: Any
    ) -> datetime | None:
        self.calls.append((user_id, days, reason, kwargs))
        sub = await session.scalar(
            select(Subscription).where(Subscription.user_id == user_id, Subscription.is_active)
        )
        if sub is None:
            return None
        new_end: datetime = max(sub.end_date, NOW) + timedelta(days=days)
        sub.end_date = new_end
        await session.flush()
        return new_end


def run(scenario):
    async def exercise() -> None:
        engine = create_async_engine(os.environ["CORE_PERFORMANCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                schema = "offline_" + uuid4().hex
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                await conn.run_sync(Base.metadata.create_all)
                async with AsyncSession(conn, expire_on_commit=False) as session:
                    await scenario(session)
        finally:
            await engine.dispose()

    asyncio.run(exercise())


needs_postgres = pytest.mark.skipif(
    not os.getenv("CORE_PERFORMANCE_TEST_DATABASE_URL"), reason="PostgreSQL required"
)


@needs_postgres
def test_unpaid_grants_count_as_free_until_a_payment_is_recorded():
    async def scenario(session: AsyncSession) -> None:
        session.add_all(User(user_id=uid) for uid in range(1, 7))
        await session.flush()
        session.add_all(
            [
                subscription(1, "platega"),
                subscription(2, "admin"),
                subscription(3, "promo"),
                subscription(4, "referral"),
                subscription(5, "gift"),
                subscription(6, None),
            ]
        )
        await session.flush()
        assert await active_subscription_counts(session, NOW) == (6, 2, 0, 4)

        service = FakeSubscriptionService()
        marked = await record_offline_payment(
            session,
            subscription_service=service,
            actor_id=1,
            user_id=2,
            amount=1500,
            currency="RUB",
            method="card",
            paid_at=paid_at_for((NOW - timedelta(days=10)).date(), NOW),
            note="transfer",
            period_days=None,
            tariff_key=None,
            idempotency_key="k1",
        )
        assert service.calls == []
        assert marked.days == 180 and not marked.extended
        payment = marked.payment
        assert (payment.provider, payment.provider_method, payment.funding_source) == (
            "offline",
            "card",
            "external",
        )
        assert payment.referral_accrual_processed is True
        assert payment.sale_mode == "subscription@basic|d180"
        assert payment.fulfilled_at == datetime(2026, 12, 6, 12, tzinfo=UTC)
        assert await active_subscription_counts(session, NOW) == (6, 3, 0, 3)
        # The snapshots keep the grant, so a mistaken record can be reversed.
        assert (await payment_action_state(session, payment))["can_reverse"] is True
        assert '"provider": "admin"' in str(payment.fulfillment_before_snapshot)
        assert '"provider": "offline"' in str(payment.fulfillment_after_snapshot)
        assert await get_active_subscription_mrr(session, currency="RUB", now=NOW) == 250

        # A repeated request returns the same payment.
        again = await record_offline_payment(
            session,
            subscription_service=service,
            actor_id=1,
            user_id=2,
            amount=1500,
            currency="RUB",
            method="card",
            paid_at=NOW,
            note="",
            period_days=None,
            tariff_key=None,
            idempotency_key="k1",
        )
        assert again.payment.payment_id == payment.payment_id
        with pytest.raises(OfflinePaymentError) as paid:
            await record_offline_payment(
                session,
                subscription_service=service,
                actor_id=1,
                user_id=1,
                amount=10,
                currency="RUB",
                method="cash",
                paid_at=NOW,
                note="",
                period_days=None,
                tariff_key=None,
                idempotency_key="k2",
            )
        assert paid.value.code == "subscription_already_paid"

    run(scenario)


@needs_postgres
def test_payment_extends_the_subscription_without_referral_bonuses():
    async def scenario(session: AsyncSession) -> None:
        session.add_all(User(user_id=uid) for uid in (1, 2))
        await session.flush()
        session.add(User(user_id=3, referred_by_id=1))
        await session.flush()
        session.add(subscription(3, "admin", start=-5, end=5))
        await session.flush()
        service = FakeSubscriptionService()
        with pytest.raises(OfflinePaymentError) as switched:
            await record_offline_payment(
                session,
                subscription_service=service,
                actor_id=2,
                user_id=3,
                amount=900,
                currency="RUB",
                method="cash",
                paid_at=NOW,
                note="",
                period_days=30,
                tariff_key="pro",
                idempotency_key="k3",
            )
        assert switched.value.code == "tariff_change_not_supported"

        recorded = await record_offline_payment(
            session,
            subscription_service=service,
            actor_id=2,
            user_id=3,
            amount=900,
            currency="RUB",
            method="cash",
            paid_at=NOW,
            note="",
            period_days=30,
            tariff_key=None,
            idempotency_key="k4",
        )
        assert service.calls == [(3, 30, "admin_offline_payment", {"tariff_key": "basic"})]
        assert recorded.extended
        assert recorded.subscription is not None
        assert recorded.subscription.provider == "offline"
        assert recorded.subscription.end_date == NOW + timedelta(days=35)
        payment = await session.scalar(select(Payment).where(Payment.idempotence_key == "k4"))
        assert payment is not None
        assert payment.referral_accrual_processed is True
        assert payment.fulfilled_by_admin_id == 2

    run(scenario)
