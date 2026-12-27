"""Tests for HMAC-SHA-256 payment transaction IDs and backfill migration."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import (
    Column,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    inspect,
    select,
    text,
)
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.payment_providers.shared.common import detached_payment_snapshot
from bot.payment_providers.shared.gift_success import finalize_gift_payment
from bot.payment_providers.shared.success import PaymentSuccessRequest, finalize_successful_payment
from bot.payment_providers.yookassa.success import process_successful_payment
from db.balance_models import UserBalanceLedgerEntry
from db.base import Base
from db.dal import payment_dal
from db.dal.payment_identity_dal import assign_payment_transaction_id
from db.migrator.chain_0166_payment_transaction_id import CHAIN_0166_PAYMENT_TRANSACTION_ID
from db.models import Payment, User
from db.payment_identity import (
    compute_payment_transaction_id,
    is_transaction_id_query,
    payment_transaction_id,
    payment_transaction_short,
)
from tests.support.settings_stub import settings_stub

EXPECTED_SAMPLE_HASH = "dff9989138c117398e042b3938a6ce94c632e0eec12f042a8d67f947c8b49071"
SAMPLE_MINISHOP_ID = "ms_a2d5cc84cceb40d28ea7ca82e7720767"


def test_compute_payment_transaction_id_matches_issue_vector() -> None:
    digest = compute_payment_transaction_id(42, SAMPLE_MINISHOP_ID)
    assert digest == EXPECTED_SAMPLE_HASH
    assert len(digest) == 64


def test_compute_payment_transaction_id_rejects_empty_minishop_id() -> None:
    with pytest.raises(ValueError, match="minishop_id"):
        compute_payment_transaction_id(42, "   ")


def test_payment_transaction_id_prefers_stored_hash_after_account_merge() -> None:
    payment = SimpleNamespace(
        payment_id=42,
        transaction_id=EXPECTED_SAMPLE_HASH,
        user=SimpleNamespace(minishop_id="ms_ffffffffffffffffffffffffffffffff"),
    )
    assert payment_transaction_id(payment) == EXPECTED_SAMPLE_HASH


def test_payment_transaction_id_derives_from_loaded_user_when_not_stored() -> None:
    payment = SimpleNamespace(
        payment_id=42,
        transaction_id=None,
        user=SimpleNamespace(minishop_id=SAMPLE_MINISHOP_ID),
    )
    assert payment_transaction_id(payment) == EXPECTED_SAMPLE_HASH


def test_payment_transaction_id_returns_none_without_minishop_id() -> None:
    payment = SimpleNamespace(payment_id=42, transaction_id=None, user=None)
    assert payment_transaction_id(payment) is None


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (EXPECTED_SAMPLE_HASH, True),
        (EXPECTED_SAMPLE_HASH.upper(), True),
        (EXPECTED_SAMPLE_HASH[:8], True),
        (EXPECTED_SAMPLE_HASH[:7], False),
        (EXPECTED_SAMPLE_HASH + "a", False),
        ("zzzzzzzz", False),
        ("ms_a2d5cc84", False),
        ("", False),
    ],
)
def test_is_transaction_id_query(query: str, expected: bool) -> None:
    assert is_transaction_id_query(query) is expected


def test_payment_transaction_short_truncates_long_hashes() -> None:
    assert payment_transaction_short(EXPECTED_SAMPLE_HASH) == "dff9989138c1..."
    assert payment_transaction_short("abcd1234", length=12) == "abcd1234"


def test_migration_0166_adds_column_backfills_and_is_idempotent() -> None:
    metadata = MetaData()
    users = Table(
        "users",
        metadata,
        Column("user_id", Integer, primary_key=True),
        Column("minishop_id", String(35), nullable=False),
    )
    payments = Table(
        "payments",
        metadata,
        Column("payment_id", Integer, primary_key=True),
        Column("user_id", Integer, nullable=False),
    )
    engine = create_engine("sqlite://")
    metadata.create_all(engine)
    try:
        with engine.begin() as connection:
            connection.execute(
                users.insert(),
                [
                    {"user_id": 100, "minishop_id": SAMPLE_MINISHOP_ID},
                    {"user_id": 101, "minishop_id": "ms_11111111111111111111111111111111"},
                ],
            )
            connection.execute(
                payments.insert(),
                [
                    {"payment_id": 0, "user_id": 100},
                    {"payment_id": 42, "user_id": 100},
                    {"payment_id": 43, "user_id": 101},
                    *({"payment_id": i, "user_id": 101} for i in range(44, 1045)),
                ],
            )
            CHAIN_0166_PAYMENT_TRANSACTION_ID[0].upgrade(connection)
            # A user merge between runs must not change an issued identifier.
            connection.execute(text("UPDATE payments SET user_id = 101 WHERE payment_id = 42"))
            CHAIN_0166_PAYMENT_TRANSACTION_ID[0].upgrade(connection)

            rows = {
                int(payment_id): str(tx_id)
                for payment_id, tx_id in connection.execute(
                    text("SELECT payment_id, transaction_id FROM payments ORDER BY payment_id")
                ).all()
            }
        assert rows[0] == compute_payment_transaction_id(0, SAMPLE_MINISHOP_ID)
        assert rows[42] == EXPECTED_SAMPLE_HASH
        assert rows[1044] == compute_payment_transaction_id(
            1044, "ms_11111111111111111111111111111111"
        )
        assert rows[43] == compute_payment_transaction_id(43, "ms_11111111111111111111111111111111")
    finally:
        engine.dispose()


def test_payment_model_transaction_id_is_nullable() -> None:
    assert Payment.__table__.columns["transaction_id"].nullable is True


def test_assign_payment_transaction_id_persists_hash_on_created_payment() -> None:
    async def _run() -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        async with engine.begin() as conn:
            await conn.run_sync(
                lambda sync_conn: Base.metadata.create_all(
                    sync_conn,
                    tables=[User.__table__, Payment.__table__],
                )
            )
        factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with factory() as session:
                user = User(user_id=7, language_code="en")
                session.add(user)
                await session.flush()
                await session.refresh(user)
                assert user.minishop_id is not None

                payment = Payment(
                    payment_id=42,
                    user_id=7,
                    amount=100.0,
                    currency="RUB",
                    status="pending",
                    provider="stripe",
                )
                session.add(payment)
                await session.flush()
                assigned = await assign_payment_transaction_id(session, payment)
                await session.commit()
                assert "updated_at" not in inspect(payment).expired_attributes
                snapshot = detached_payment_snapshot(payment)
                assert snapshot.updated_at is not None
                assert snapshot.transaction_id == assigned

                expected = compute_payment_transaction_id(42, str(user.minishop_id))
                assert assigned == expected
                stored = await session.scalar(
                    select(Payment.transaction_id).where(Payment.payment_id == 42)
                )
                assert stored == expected
                assert payment_dal.get_payment_by_db_id is not None
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_finalize_gift_payment_persists_null_transaction_id_with_autoflush_disabled() -> None:
    async def _run() -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        try:
            async with factory() as seed_session:
                user = User(user_id=7, language_code="en")
                seed_session.add(user)
                await seed_session.flush()
                await seed_session.refresh(user)
                assert user.minishop_id is not None
                expected = compute_payment_transaction_id(42, str(user.minishop_id))

                seed_session.add(
                    Payment(
                        payment_id=42,
                        user_id=7,
                        amount=100.0,
                        currency="RUB",
                        status="pending",
                        provider="stripe",
                        sale_mode="subscription|gift",
                        tariff_key="pro",
                        subscription_duration_months=1,
                        subscription_duration_days=30,
                        subscription_terms_snapshot=json.dumps(
                            {
                                "version": 1,
                                "duration_days": 30,
                                "tariff": None,
                                "inviter_days": 0,
                                "referee_days": 0,
                            }
                        ),
                        transaction_id=None,
                    )
                )
                await seed_session.commit()

            emit_model = AsyncMock()
            async with factory() as session:
                user_row = await session.get(User, 7)
                payment_row = await session.get(Payment, 42)
                assert user_row is not None
                assert payment_row is not None
                assert payment_row.transaction_id is None

                req = PaymentSuccessRequest(
                    bot=None,
                    settings=settings_stub(DEFAULT_LANGUAGE="en", SUBSCRIPTION_MINI_APP_URL=""),
                    i18n=SimpleNamespace(gettext=lambda _lang, key, **_kwargs: key),
                    session=session,
                    subscription_service=SimpleNamespace(),
                    referral_service=SimpleNamespace(),
                    payment=payment_row,
                    user_id=7,
                    amount=100.0,
                    currency="RUB",
                    sale_mode="subscription|gift",
                    months=1,
                    traffic_amount=None,
                    provider_subscription="stripe",
                    provider_notification="stripe",
                    db_user=user_row,
                    skip_user_notification=True,
                )
                with patch(
                    "bot.payment_providers.shared.gift_success.events.emit_model",
                    emit_model,
                ):
                    outcome = await finalize_gift_payment(req)

            assert outcome is not None
            emit_model.assert_awaited_once()
            assert emit_model.await_args is not None
            emitted_payload = emit_model.await_args.args[0]
            assert emitted_payload.transaction_id == expected

            async with factory() as verify_session:
                stored_payment = await verify_session.get(Payment, 42)
                assert stored_payment is not None
                assert stored_payment.status == "succeeded"
                assert stored_payment.transaction_id == expected
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_finalize_successful_payment_persists_null_transaction_id_with_autoflush_disabled() -> None:
    async def _run() -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        try:
            async with factory() as seed_session:
                user = User(user_id=8, language_code="en")
                seed_session.add(user)
                await seed_session.flush()
                await seed_session.refresh(user)
                assert user.minishop_id is not None
                expected = compute_payment_transaction_id(43, str(user.minishop_id))

                seed_session.add(
                    Payment(
                        payment_id=43,
                        user_id=8,
                        amount=100.0,
                        currency="RUB",
                        status="pending",
                        provider="stripe",
                        sale_mode="balance_topup",
                        transaction_id=None,
                    )
                )
                seed_session.add(
                    UserBalanceLedgerEntry(
                        user_id=8,
                        currency="RUB",
                        currency_scale=2,
                        amount_minor=10000,
                        kind="payment_topup",
                        state="posted",
                        reference_type="payment",
                        reference_id="43",
                        idempotency_key="user-balance-payment-topup:43",
                    )
                )
                await seed_session.commit()

            emit_model = AsyncMock()
            async with factory() as session:
                payment_row = await session.get(Payment, 43)
                assert payment_row is not None
                assert payment_row.transaction_id is None

                req = PaymentSuccessRequest(
                    bot=None,
                    settings=settings_stub(DEFAULT_LANGUAGE="en", USER_BALANCE_ENABLED=True),
                    i18n=SimpleNamespace(gettext=lambda _lang, key, **_kwargs: key),
                    session=session,
                    subscription_service=SimpleNamespace(),
                    referral_service=SimpleNamespace(),
                    payment=payment_row,
                    user_id=8,
                    amount=100.0,
                    currency="RUB",
                    sale_mode="balance_topup",
                    months=1,
                    traffic_amount=None,
                    provider_subscription="stripe",
                    provider_notification="stripe",
                    skip_user_notification=True,
                )
                with (
                    patch(
                        "bot.payment_providers.shared.success.events.emit_model",
                        emit_model,
                    ),
                    patch(
                        "bot.payment_providers.shared.success.send_success_message_to_user",
                        AsyncMock(),
                    ),
                ):
                    outcome = await finalize_successful_payment(req)

            assert outcome is not None
            emit_model.assert_awaited_once()
            assert emit_model.await_args is not None
            emitted_payload = emit_model.await_args.args[0]
            assert emitted_payload.transaction_id == expected

            async with factory() as verify_session:
                stored_payment = await verify_session.get(Payment, 43)
                assert stored_payment is not None
                assert stored_payment.status == "succeeded"
                assert stored_payment.transaction_id == expected
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_yookassa_success_persists_transaction_id_after_savepoint_rollback() -> None:
    async def _run() -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        info: dict[str, Any] = {"id": "yk-44", "status": "succeeded", "paid": True}
        info["amount"] = {"value": "100.00", "currency": "RUB"}
        info["metadata"] = {"user_id": "9", "subscription_months": "1", "payment_db_id": "44"}
        info["description"] = "Sub"
        end = {"end_date": datetime(2027, 1, 1, tzinfo=UTC), "is_active": True}
        sub: Any = SimpleNamespace(activate_subscription=AsyncMock(return_value=end))
        boom = AsyncMock(side_effect=RuntimeError("referral failed"))
        ref: Any = SimpleNamespace(apply_referral_bonuses_for_payment=boom)
        cfg: Any = settings_stub(DEFAULT_LANGUAGE="en", yookassa_autopayments_active=False)
        cfg.SUBSCRIPTION_GUIDES_BOT_MENU_ENABLED = False
        i18n: Any = SimpleNamespace(gettext=lambda _lang, key, **_kw: key)
        ns: Any = SimpleNamespace()
        tax: Any = SimpleNamespace(configured=True)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as s:
                user = User(user_id=9, language_code="en")
                p = Payment(payment_id=44, user_id=9, amount=100, currency="RUB", status="pending")
                p.sale_mode, p.subscription_duration_months = "subscription", 1
                s.add_all([user, p])
                await s.commit()
                await s.refresh(user)
            expected = compute_payment_transaction_id(44, str(user.minishop_id))
            async with factory() as s:
                res = await process_successful_payment(s, None, info, i18n, cfg, ns, sub, ref, tax)
                await s.commit()
            assert res is not None and res["transaction_id"] == expected
            async with factory() as verify:
                stored = await verify.get(Payment, 44)
                assert stored is not None and stored.transaction_id == expected
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_assign_payment_transaction_id_persists_across_savepoint_rollback() -> None:
    async def _run() -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        tables = [User.__table__, Payment.__table__]
        try:
            async with engine.begin() as conn:
                await conn.run_sync(lambda sc: Base.metadata.create_all(sc, tables=tables))
            async with factory() as seed:
                user = User(user_id=10, language_code="en")
                p = Payment(payment_id=45, user_id=10, amount=100, currency="RUB", status="pending")
                seed.add_all([user, p])
                await seed.commit()
                await seed.refresh(user)
            expected = compute_payment_transaction_id(45, str(user.minishop_id))
            async with factory() as session:
                db_user = await session.get(User, 10)
                db_payment = await session.get(Payment, 45)
                assert db_user is not None and db_payment is not None
                assigned = await assign_payment_transaction_id(session, db_payment, user=db_user)
                assert assigned == expected and db_payment not in session.dirty
                flushed = await session.scalar(
                    select(Payment.transaction_id).where(Payment.payment_id == 45)
                )
                assert flushed == expected
                savepoint = await session.begin_nested()
                await savepoint.rollback()
                assert "transaction_id" not in inspect(db_payment).expired_attributes
                assert db_payment.transaction_id == expected
                await session.commit()
            async with factory() as verify:
                stored = await verify.get(Payment, 45)
                assert stored is not None and stored.transaction_id == expected
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_platega_sbp_returns_link_after_storing_checkout_identity() -> None:
    from bot.payment_providers.base import WebAppPaymentContext
    from bot.payment_providers.platega.service import create_sbp_webapp_payment

    async def run() -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(
                    lambda sync: Base.metadata.create_all(
                        sync, tables=[User.__table__, Payment.__table__]
                    )
                )
            async with async_sessionmaker(engine, expire_on_commit=False)() as session:
                session.add(User(user_id=7, language_code="ru"))
                await session.commit()
                service = SimpleNamespace(
                    configured=True,
                    config=SimpleNamespace(SBP_ENABLED=True, sbp_method_resolved=2),
                    create_transaction=AsyncMock(
                        return_value=(
                            True,
                            {"transactionId": "invoice-7", "redirect": "https://pay.example/7"},
                        )
                    ),
                )
                ctx = WebAppPaymentContext(
                    request=SimpleNamespace(
                        app={
                            "settings": SimpleNamespace(DEFAULT_CURRENCY="RUB"),
                            "platega_service": service,
                        }
                    ),
                    session=session,
                    user_id=7,
                    method="platega_sbp",
                    months=0,
                    price=40,
                    stars_price=None,
                    description="Traffic",
                    sale_mode="premium_topup@demo",
                    traffic_gb=10,
                )
                with patch(
                    "bot.services.advertising.capture.record_payment_created",
                    new_callable=AsyncMock,
                ):
                    response = await create_sbp_webapp_payment(ctx)
                service.create_transaction.assert_awaited_once()
                assert response.status == 200
                assert "https://pay.example/7" in (response.text or "")
                session.expire_all()
                payment = (await session.scalars(select(Payment))).one()
                assert payment.transaction_id and payment.provider_payment_id == "invoice-7"
                assert payment.updated_at is not None
        finally:
            await engine.dispose()

    asyncio.run(run())
