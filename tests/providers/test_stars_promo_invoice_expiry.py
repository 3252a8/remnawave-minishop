import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.middlewares.i18n import JsonI18n
from bot.payment_providers.stars import service as stars
from bot.services.payment_reconciliation_worker import PaymentReconciliationWorker
from db.dal import promo_code_dal
from db.models import Payment, PromoCode, User

TABLES = [
    table
    for name, table in User.metadata.tables.items()
    # Changing a payment's status also reads advertising and balance records.
    if name in {"users", "promo_codes", "payments", "partner_ledger_entries"}
    or name.startswith("ad_")
]
TTL = stars.PROMO_INVOICE_TTL_SECONDS


def _ago(seconds: int) -> datetime:
    """A moment counted from the running test, not from when the suite was collected."""
    return datetime.now(UTC) - timedelta(seconds=seconds)


def _payment(payment_id: int, **values: Any) -> dict[str, Any]:
    return {
        "payment_id": payment_id,
        "user_id": 42,
        "provider": "telegram_stars",
        "amount": 148,
        "currency": "XTR",
        "status": "pending_stars",
        "sale_mode": "subscription@standard|d30",
        "promo_code_id": 5,
        "created_at": _ago(TTL * 2),
        "updated_at": None,
        **values,
    }


def _run(
    payments: list[dict[str, Any]],
    check: Callable[[async_sessionmaker[AsyncSession]], Awaitable[None]],
) -> None:
    async def scenario() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        try:
            async with engine.begin() as connection:
                await connection.run_sync(
                    lambda sync: User.metadata.create_all(sync, tables=TABLES)
                )
                await connection.execute(
                    insert(User).values(user_id=42, telegram_notifications_status="unknown")
                )
                await connection.execute(
                    insert(PromoCode).values(
                        promo_code_id=5,
                        code="START30",
                        bonus_days=0,
                        discount_percent=30,
                        applies_to="subscription",
                        origin="test",
                        max_activations=40,
                        current_activations=0,
                        is_active=True,
                    )
                )
                for payment in payments:
                    await connection.execute(insert(Payment).values(**payment))
            await check(async_sessionmaker(engine, expire_on_commit=False))
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def _service() -> stars.StarsService:
    stub: Any = SimpleNamespace()
    return stars.StarsService(stub, stub, stub, stub, stub)


async def _statuses(sessions: async_sessionmaker[AsyncSession], *ids: int) -> list[str]:
    async with sessions() as session:
        return [str((await session.get_one(Payment, item)).status) for item in ids]


async def _pre_checkout(session: AsyncSession, payload: str) -> AsyncMock:
    answer = AsyncMock()
    query: Any = SimpleNamespace(invoice_payload=payload, answer=answer)
    settings: Any = SimpleNamespace(DEFAULT_LANGUAGE="ru")
    await stars.handle_pre_checkout_query(
        query,
        settings,
        {"i18n_instance": JsonI18n("locales"), "current_language": "en"},
        session,
    )
    return answer


def test_abandoned_invoice_releases_its_activation_code() -> None:
    async def check(sessions: async_sessionmaker[AsyncSession]) -> None:
        async with sessions() as session:
            assert await promo_code_dal.user_has_pending_payment_with_promo(session, 42, 5)
            assert await _service().expire_stale_promo_invoices(session) == 1
        async with sessions() as session:
            assert not await promo_code_dal.user_has_pending_payment_with_promo(session, 42, 5)
            assert await promo_code_dal.count_pending_payments_with_promo(session, 5) == 0
            payment = await session.get_one(Payment, 1)
            assert payment.status == "canceled"
            assert payment.failure_kind == "checkout_expired"
            # The customer closed the invoice themselves: no "payment failed" message.
            assert payment.failure_notified_at is not None

    _run([_payment(1)], check)


def test_only_stale_stars_invoices_with_a_code_expire() -> None:
    async def check(sessions: async_sessionmaker[AsyncSession]) -> None:
        async with sessions() as session:
            assert await _service().expire_stale_promo_invoices(session) == 0
        assert await _statuses(sessions, 1, 2, 3, 4, 5) == [
            "pending_stars",
            "pending_stars",
            "pending_stars",
            "pending_platega",
            "succeeded",
        ]

    _run(
        [
            _payment(1, created_at=_ago(TTL // 2)),
            _payment(2, promo_code_id=None),
            _payment(3, updated_at=_ago(0)),  # confirmed by the customer a moment ago
            _payment(4, provider="platega", status="pending_platega"),
            _payment(5, status="succeeded"),
        ],
        check,
    )


def test_expired_invoice_cannot_be_paid() -> None:
    async def check(sessions: async_sessionmaker[AsyncSession]) -> None:
        async with sessions() as session:
            await _service().expire_stale_promo_invoices(session)
            answer = await _pre_checkout(session, "1:30:subscription@standard|d30")
        answer.assert_awaited_once_with(
            ok=False, error_message="This invoice has expired. Please start checkout again."
        )

    _run([_payment(1)], check)


def test_confirmed_invoice_keeps_the_code_until_it_is_charged() -> None:
    async def check(sessions: async_sessionmaker[AsyncSession]) -> None:
        async with sessions() as session:
            answer = await _pre_checkout(session, "1:30:subscription@standard|d30")
        answer.assert_awaited_once_with(ok=True)
        async with sessions() as session:
            assert await _service().expire_stale_promo_invoices(session) == 0
        assert await _statuses(sessions, 1) == ["pending_stars"]

    _run([_payment(1)], check)


def test_one_broken_payment_does_not_hold_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    update = stars.payment_dal.update_payment_status_by_db_id

    async def flaky_update(
        session: AsyncSession, payment_id: int, *args: Any, **kwargs: Any
    ) -> Any:
        if payment_id == 1:
            raise RuntimeError("broken payment")
        return await update(session, payment_id, *args, **kwargs)

    monkeypatch.setattr(stars.payment_dal, "update_payment_status_by_db_id", flaky_update)

    async def check(sessions: async_sessionmaker[AsyncSession]) -> None:
        async with sessions() as session:
            assert await _service().expire_stale_promo_invoices(session) == 1
        assert await _statuses(sessions, 1, 2) == ["pending_stars", "canceled"]

    _run([_payment(1), _payment(2)], check)


@pytest.mark.parametrize("payload", ["donation:15", "", "404:1:subscription", "2:1:subscription"])
def test_other_invoices_stay_payable(payload: str) -> None:
    async def check(sessions: async_sessionmaker[AsyncSession]) -> None:
        async with sessions() as session:
            answer = await _pre_checkout(session, payload)
        answer.assert_awaited_once_with(ok=True)

    _run([_payment(2, provider="platega", status="canceled")], check)


@pytest.mark.parametrize("failure_point", ["read", "commit"])
def test_failed_check_declines_payment(monkeypatch: pytest.MonkeyPatch, failure_point: str) -> None:
    session = AsyncMock()
    lookup = AsyncMock(return_value=None)
    monkeypatch.setattr(stars.payment_dal, "get_payment_by_db_id_for_update", lookup)
    failing_call = lookup if failure_point == "read" else session.commit
    failing_call.side_effect = TimeoutError("database is unavailable")

    answer = asyncio.run(_pre_checkout(session, "1:30:subscription"))

    answer.assert_awaited_once_with(
        ok=False, error_message="Payment service error. Please try again later."
    )
    session.rollback.assert_awaited_once()


def test_reconciliation_worker_expires_stars_invoices() -> None:
    async def check(sessions: async_sessionmaker[AsyncSession]) -> None:
        settings: Any = SimpleNamespace()
        i18n: Any = SimpleNamespace()
        worker = PaymentReconciliationWorker(
            settings, sessions, {"stars_service": _service()}, None, i18n
        )
        await worker.tick()
        assert await _statuses(sessions, 1) == ["canceled"]

    _run([_payment(1)], check)
