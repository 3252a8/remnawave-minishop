from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

import main_worker
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from bot.services.wata_reconciliation_worker import WataReconciliationWorker
from db.base import Base
from db.dal import payment_dal, wata_reconciliation_dal
from db.models import Payment, User


class _SessionContext:
    def __init__(self, session: AsyncMock) -> None:
        self.session = session

    async def __aenter__(self) -> AsyncMock:
        return self.session

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _SessionFactory:
    def __init__(self) -> None:
        self.sessions: list[AsyncMock] = []

    def __call__(self) -> _SessionContext:
        session = AsyncMock()
        self.sessions.append(session)
        return _SessionContext(session)


def _payment(payment_id: int = 42, *, status: str = "pending_wata") -> SimpleNamespace:
    return SimpleNamespace(
        payment_id=payment_id,
        user_id=1001,
        provider="wata",
        provider_payment_id=f"link-{payment_id}",
        provider_payment_url=f"https://pay.example/{payment_id}",
        status=status,
        created_at=datetime.now(UTC) - timedelta(minutes=20),
    )


class WataReconciliationWorkerTests(IsolatedAsyncioTestCase):
    def _worker(self) -> tuple[WataReconciliationWorker, Any, _SessionFactory]:
        service = SimpleNamespace(
            configured=True,
            payment_link_expired_locally=AsyncMock(),
            refresh_payment_status=AsyncMock(return_value=_payment(status="canceled")),
        )
        session_factory = _SessionFactory()
        worker = WataReconciliationWorker(
            cast(Any, SimpleNamespace()),
            cast(Any, session_factory),
            cast(Any, service),
        )
        return worker, service, session_factory

    async def test_expired_candidate_is_reloaded_and_refreshed(self) -> None:
        worker, service, session_factory = self._worker()
        payment = _payment()
        service.payment_link_expired_locally = lambda *_args, **_kwargs: True

        with (
            patch.object(
                wata_reconciliation_dal,
                "list_candidates",
                AsyncMock(return_value=[payment]),
            ),
            patch.object(
                payment_dal,
                "get_payment_by_db_id",
                AsyncMock(return_value=payment),
            ) as get_payment,
            patch.object(
                wata_reconciliation_dal,
                "mark_reconciliation_checked",
                AsyncMock(),
            ) as mark_checked,
        ):
            await worker.tick()

        self.assertEqual(len(session_factory.sessions), 2)
        get_payment.assert_awaited_once_with(
            session_factory.sessions[1],
            42,
            fresh=True,
        )
        session_factory.sessions[1].rollback.assert_awaited_once()
        service.refresh_payment_status.assert_awaited_once()
        refresh_session, refresh_payment = service.refresh_payment_status.await_args.args
        self.assertIs(refresh_session, session_factory.sessions[1])
        self.assertEqual(refresh_payment.payment_id, 42)
        mark_checked.assert_not_awaited()

    async def test_unexpired_candidate_is_not_refreshed_and_rotates(self) -> None:
        worker, service, session_factory = self._worker()
        service.payment_link_expired_locally = lambda *_args, **_kwargs: False

        with (
            patch.object(
                wata_reconciliation_dal, "list_candidates", AsyncMock(return_value=[_payment()])
            ),
            patch.object(
                wata_reconciliation_dal, "mark_reconciliation_checked", AsyncMock()
            ) as mark_checked,
        ):
            await worker.tick()

        self.assertEqual(len(session_factory.sessions), 2)
        service.refresh_payment_status.assert_not_awaited()
        mark_checked.assert_awaited_once_with(session_factory.sessions[1], 42)
        session_factory.sessions[1].commit.assert_awaited_once()

    async def test_unresolved_and_failed_candidates_rotate_without_blocking_next(self) -> None:
        worker, service, _ = self._worker()
        rows = [_payment(41, status="succeeded_pending_finalization"), _payment(42), _payment(43)]
        service.payment_link_expired_locally = lambda *_args, **_kwargs: True
        service.refresh_payment_status = AsyncMock(
            side_effect=[rows[0], RuntimeError("api down"), _payment(43, status="canceled")]
        )
        with (
            patch.object(wata_reconciliation_dal, "list_candidates", AsyncMock(return_value=rows)),
            patch.object(payment_dal, "get_payment_by_db_id", AsyncMock(side_effect=rows)),
            patch.object(
                wata_reconciliation_dal, "mark_reconciliation_checked", AsyncMock()
            ) as mark_checked,
        ):
            await worker.tick()
        self.assertEqual(service.refresh_payment_status.await_count, 3)
        self.assertEqual([call.args[1] for call in mark_checked.await_args_list], [41, 42])

    async def test_run_enables_dynamically_after_starting_disabled(self) -> None:
        worker, service, _ = self._worker()
        service.configured, states = False, [False, True, False]
        mod = "bot.services.wata_reconciliation_worker"
        lock_cm = MagicMock(__aenter__=AsyncMock(return_value=True), __aexit__=AsyncMock())

        async def _wait(coro: Any, **_kwargs: Any) -> None:
            coro.close()
            if states:
                service.configured = states.pop(0)
                raise TimeoutError
            worker.stop()

        with (
            patch.object(worker, "tick", AsyncMock()) as tick,
            patch(f"{mod}.redis_lock", return_value=lock_cm) as lock,
            patch(f"{mod}.asyncio.wait_for", side_effect=_wait),
            self.assertLogs(mod, level="INFO") as logs,
        ):
            await worker.run()
        counts = [sum(w in m for m in logs.output) for w in ("disabled", "enabled")]
        self.assertEqual((tick.await_count, lock.call_count, *counts), (1, 1, 2, 1))


class WataReconciliationDalTests(IsolatedAsyncioTestCase):
    async def test_candidate_query_is_bounded_and_requires_a_provider_id(self) -> None:
        payment = _payment()
        result = SimpleNamespace(
            scalars=lambda: SimpleNamespace(all=lambda: [payment]),
        )
        session = AsyncMock()
        session.execute.return_value = result

        candidates = await wata_reconciliation_dal.list_candidates(
            session,
            limit=25,
            grace_seconds=60,
        )

        self.assertEqual(candidates, [payment])
        statement = session.execute.await_args.args[0]
        sql = str(
            statement.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).lower()
        self.assertIn("wata_crypto", sql)
        self.assertIn("pending_wata", sql)
        self.assertIn("payments.provider_payment_id is not null", sql)
        self.assertNotIn("payments.provider_payment_url is not null", sql)
        self.assertIn("payments.checkout_expires_at is null", sql)
        self.assertIn("payments.provider_checked_at is null", sql)
        self.assertIn(
            "order by payments.provider_checked_at asc nulls first, "
            "payments.created_at asc, payments.payment_id asc",
            sql,
        )
        self.assertIn("limit 25", sql)

    async def test_sqlite_queue_skips_unexpired_and_rotates_unresolved(self) -> None:
        engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False)
            now = datetime.now(UTC)
            old_updated = now - timedelta(minutes=15)
            rows = [
                (1, "pending_wata", 30, 10, None),
                (2, "succeeded_pending_finalization", 25, -5, old_updated),
                (3, "pending_wata", 20, -5, None),
                (4, "succeeded", 20, -5, old_updated),
            ]
            async with factory() as session:
                session.add(User(user_id=1001, first_name="Test"))
                session.add_all(
                    Payment(
                        payment_id=pid,
                        user_id=1001,
                        provider="wata",
                        provider_payment_id=f"l{pid}",
                        amount=100.0,
                        currency="RUB",
                        status=st,
                        created_at=now - timedelta(minutes=age),
                        checkout_expires_at=now + timedelta(minutes=exp),
                        updated_at=upd,
                    )
                    for pid, st, age, exp, upd in rows
                )
                await session.commit()
            async with factory() as session:
                first = await wata_reconciliation_dal.list_candidates(session, limit=1)
                self.assertEqual([p.payment_id for p in first], [2])
                await wata_reconciliation_dal.mark_reconciliation_checked(session, 2)
                await wata_reconciliation_dal.mark_reconciliation_checked(session, 4)
                await session.commit()
            async with factory() as session:
                second = await wata_reconciliation_dal.list_candidates(session, limit=1)
                self.assertEqual([p.payment_id for p in second], [3])
                stuck, done = await session.get(Payment, 2), await session.get(Payment, 4)
                assert stuck is not None and stuck.provider_checked_at is not None
                self.assertEqual(stuck.updated_at.replace(tzinfo=UTC), old_updated)
                assert done is not None and done.provider_checked_at is None
        finally:
            await engine.dispose()


def test_core_worker_registers_wata_reconciliation() -> None:
    assert "WataReconciliationWorker" in {task.name for task in main_worker._core_worker_tasks()}
