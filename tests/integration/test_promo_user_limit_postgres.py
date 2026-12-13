"""Disposable PostgreSQL only: concurrent redemptions and additive rollback."""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from db.dal import promo_code_dal
from db.migrator.chain_0155_promo_per_user_limit import _upgrade
from db.models import Payment, PromoCode, PromoCodeActivation, User

URL = os.environ.get("CORE_PERFORMANCE_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="Disposable PostgreSQL URL is required")


def test_concurrent_redemptions_enforce_customer_budget_and_replay_once() -> None:
    async def run() -> None:
        schema = "promo_limit_" + uuid.uuid4().hex
        admin = create_async_engine(URL)
        async with admin.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = create_async_engine(URL, connect_args={"server_settings": {"search_path": schema}})
        try:
            async with engine.begin() as connection:
                await connection.run_sync(User.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory.begin() as session:
                session.add(User(user_id=101))
                promo = PromoCode(
                    code="SYNTHETIC_CONCURRENT",
                    bonus_days=0,
                    discount_percent=20,
                    max_activations=100,
                    max_uses_per_user=2,
                )
                session.add(promo)
                await session.flush()
                code_id = int(promo.promo_code_id)
                for payment_id in range(1, 9):
                    session.add(
                        Payment(
                            payment_id=payment_id,
                            user_id=101,
                            amount=100,
                            currency="RUB",
                            provider="synthetic",
                            status="succeeded",
                        )
                    )

            async def redeem(payment_id: int) -> int | None:
                async with factory.begin() as session:
                    # Same lock order as checkout/payment processing.
                    assert await promo_code_dal.get_promo_code_by_id(
                        session, code_id, for_update=True
                    )
                    row = await promo_code_dal.consume_promo_activation(
                        session, code_id, 101, payment_id
                    )
                    return int(row.activation_id) if row is not None else None

            results = await asyncio.gather(*(redeem(payment_id) for payment_id in range(1, 9)))
            assert sum(value is not None for value in results) == 2
            payment_id = next(i + 1 for i, value in enumerate(results) if value is not None)
            replay = await asyncio.gather(*(redeem(payment_id) for _ in range(5)))
            assert len(set(replay)) == 1 and replay[0] is not None
            async with factory() as session:
                assert (
                    await session.scalar(select(func.count(PromoCodeActivation.activation_id))) == 2
                )
                assert await session.scalar(select(PromoCode.current_activations)) == 2
        finally:
            await engine.dispose()
            async with admin.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await admin.dispose()

    asyncio.run(run())


def test_upgrade_is_repeatable_and_application_rollback_keeps_history() -> None:
    async def run() -> None:
        schema = "promo_migration_" + uuid.uuid4().hex
        admin = create_async_engine(URL)
        async with admin.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = create_async_engine(URL, connect_args={"server_settings": {"search_path": schema}})
        try:
            async with engine.begin() as connection:
                for sql in [
                    "CREATE TABLE promo_codes (promo_code_id INTEGER PRIMARY KEY, code TEXT)",
                    "CREATE TABLE payments (payment_id INTEGER PRIMARY KEY)",
                    (
                        "CREATE TABLE promo_code_activations (activation_id INTEGER PRIMARY KEY, "
                        "promo_code_id INTEGER, user_id BIGINT, payment_id INTEGER, "
                        "is_manual_override BOOLEAN DEFAULT FALSE, merged_from_user_id BIGINT, "
                        "effect_summary TEXT)"
                    ),
                    (
                        "CREATE UNIQUE INDEX uq_promo_user_activation_standard "
                        "ON promo_code_activations (promo_code_id,user_id) "
                        "WHERE is_manual_override=FALSE AND merged_from_user_id IS NULL"
                    ),
                    "INSERT INTO promo_codes VALUES (1,'SYNTHETIC_UPGRADE')",
                    "INSERT INTO payments VALUES (1)",
                    (
                        "INSERT INTO promo_code_activations "
                        "VALUES (1,1,101,1,FALSE,NULL,'old snapshot')"
                    ),
                ]:
                    await connection.execute(text(sql))
                await connection.run_sync(_upgrade)
                await connection.run_sync(_upgrade)
                assert (
                    await connection.scalar(text("SELECT max_uses_per_user FROM promo_codes")) == 1
                )
                await connection.execute(text("UPDATE promo_codes SET max_uses_per_user=NULL"))
                await connection.execute(
                    text(
                        "INSERT INTO promo_code_activations "
                        "VALUES (2,1,101,2,FALSE,NULL,'repeat snapshot',TRUE)"
                    )
                )
                # A pre-existing deployment may already contain the new fields and history.
                await connection.run_sync(_upgrade)
                assert (
                    await connection.scalar(text("SELECT max_uses_per_user FROM promo_codes"))
                    is None
                )
                # Application rollback never drops columns or restores an old dump.
                # Legacy reads still work; every original and new payment link survives.
                rows = (
                    await connection.execute(
                        text(
                            "SELECT activation_id,payment_id,effect_summary "
                            "FROM promo_code_activations ORDER BY activation_id"
                        )
                    )
                ).all()
                assert rows == [(1, 1, "old snapshot"), (2, 2, "repeat snapshot")]
                assert (
                    await connection.scalar(text("SELECT promo_max_uses_per_user FROM payments"))
                    == 1
                )
        finally:
            await engine.dispose()
            async with admin.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await admin.dispose()

    asyncio.run(run())
