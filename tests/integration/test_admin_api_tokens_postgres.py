"""Administrator API token persistence on disposable PostgreSQL."""

import asyncio
import os
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.services.admin_api_tokens import issue_token
from db.auth_models import AdminApiToken
from db.dal import admin_api_token_dal
from db.dal.user_delete_dal import delete_user_and_relations
from db.migrator.chain_0159_admin_api_tokens import CHAIN_0159_ADMIN_API_TOKENS
from db.models import Base, User

DATABASE_URL = os.environ.get("CORE_PERFORMANCE_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="Disposable PostgreSQL URL is required")


def run_in_schema(scenario: Callable[[Any], Awaitable[None]], *, create_all: bool = True) -> None:
    async def run() -> None:
        schema = "admin_api_tokens_test_" + uuid.uuid4().hex
        admin = create_async_engine(DATABASE_URL)
        async with admin.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = create_async_engine(
            DATABASE_URL, connect_args={"server_settings": {"search_path": schema}}
        )
        try:
            if create_all:
                async with engine.begin() as connection:
                    await connection.run_sync(Base.metadata.create_all)
            await scenario(engine)
        finally:
            await engine.dispose()
            async with admin.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await admin.dispose()

    asyncio.run(run())


def test_migration_creates_the_table_the_model_describes_and_is_idempotent() -> None:
    async def scenario(engine: Any) -> None:
        async with engine.begin() as connection:
            await connection.execute(text("CREATE TABLE users (user_id BIGINT PRIMARY KEY)"))
            for _ in range(2):
                await connection.run_sync(CHAIN_0159_ADMIN_API_TOKENS[0].upgrade)

            def describe(sync_connection: Any) -> dict[str, bool]:
                inspector = inspect(sync_connection)
                return {
                    column["name"]: bool(column["nullable"])
                    for column in inspector.get_columns("admin_api_tokens")
                }

            columns = await connection.run_sync(describe)
        expected = {
            column.name: bool(column.nullable) for column in AdminApiToken.__table__.columns
        }
        assert columns == expected

    run_in_schema(scenario, create_all=False)


def test_tokens_are_found_by_digest_listed_revoked_and_touched() -> None:
    async def scenario(engine: Any) -> None:
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        now = datetime.now(UTC)
        first = issue_token()
        second = issue_token()
        async with factory() as session:
            session.add_all(
                [User(user_id=1, email="owner@example.com"), User(user_id=2, username="admin")]
            )
            await session.flush()
            token = await admin_api_token_dal.create_token(
                session,
                owner_user_id=1,
                name="Claude Code",
                token_hash=first.token_hash,
                token_hint=first.hint,
                scopes=["*:read", "users:write"],
                expires_at=now + timedelta(days=30),
            )
            await admin_api_token_dal.create_token(
                session,
                owner_user_id=2,
                name="Cursor",
                token_hash=second.token_hash,
                token_hint=second.hint,
                scopes=["payments:read"],
                expires_at=None,
            )
            await session.commit()
            token_id = int(token.token_id)

        async with factory() as session:
            found = await admin_api_token_dal.get_token_by_hash(session, first.token_hash)
            assert found is not None and int(found.token_id) == token_id
            assert found.scopes == ["*:read", "users:write"]
            assert await admin_api_token_dal.get_token_by_hash(session, "0" * 64) is None

            everyone = await admin_api_token_dal.list_tokens(session, owner_user_id=None)
            assert [str(row[0].name) for row in everyone] == ["Cursor", "Claude Code"]
            mine = await admin_api_token_dal.list_tokens(session, owner_user_id=1)
            assert [(str(row[0].name), row[1].email) for row in mine] == [
                ("Claude Code", "owner@example.com")
            ]

            await admin_api_token_dal.touch_last_used(
                session, token_id, now=now, stale_before=now - timedelta(minutes=1), ip="1.2.3.4"
            )
            later = now + timedelta(seconds=10)
            await admin_api_token_dal.touch_last_used(
                session,
                token_id,
                now=later,
                stale_before=later - timedelta(minutes=1),
                ip="5.6.7.8",
            )
            await session.commit()

        async with factory() as session:
            touched = await admin_api_token_dal.get_token(session, token_id)
            assert touched is not None
            assert touched.last_used_ip == "1.2.3.4"
            assert await admin_api_token_dal.revoke_token(
                session, touched, actor_user_id=2, now=now
            )
            assert not await admin_api_token_dal.revoke_token(
                session, touched, actor_user_id=2, now=now
            )
            await session.commit()

        async with factory() as session:
            revoked = await admin_api_token_dal.get_token(session, token_id)
            assert revoked is not None and revoked.revoked_by == 2

    run_in_schema(scenario)


def test_deleting_an_account_removes_its_tokens_and_clears_revocation_references() -> None:
    async def scenario(engine: Any) -> None:
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        now = datetime.now(UTC)
        async with factory() as session:
            session.add_all([User(user_id=1), User(user_id=2)])
            await session.flush()
            for owner, revoker in ((1, None), (2, 1)):
                issued = issue_token()
                token = await admin_api_token_dal.create_token(
                    session,
                    owner_user_id=owner,
                    name=f"token-{owner}",
                    token_hash=issued.token_hash,
                    token_hint=issued.hint,
                    scopes=["*"],
                    expires_at=None,
                )
                if revoker is not None:
                    await admin_api_token_dal.revoke_token(
                        session, token, actor_user_id=revoker, now=now
                    )
            await session.commit()

        async with factory() as session:
            assert await delete_user_and_relations(session, 1)
            await session.commit()

        async with factory() as session:
            remaining = (await session.scalars(select(AdminApiToken))).all()
            assert [(int(token.owner_user_id), token.revoked_by) for token in remaining] == [
                (2, None)
            ]

    run_in_schema(scenario)


def test_delete_with_subscription_anchors_and_retained_purchase_history() -> None:
    from db.models import (
        AutoRenewCycle,
        Payment,
        PlategaSubscription,
        PromoCode,
        RollyPaySubscription,
        Subscription,
        TributeEntitlement,
        TributeProductPurchase,
        WataSubscription,
    )
    from db.provider_mandate_models import ProviderMandate

    async def scenario(engine: Any) -> None:
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        now = datetime.now(UTC)
        async with factory() as session:
            session.add(User(user_id=1))
            await session.flush()
            session.add_all(
                [
                    Subscription(
                        subscription_id=1, user_id=1, panel_user_uuid="test-1", end_date=now
                    ),
                    Payment(payment_id=1, user_id=1, amount=10, currency="RUB", status="succeeded"),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    AutoRenewCycle(
                        user_id=1,
                        subscription_id=1,
                        provider="yookassa",
                        cycle_anchor=now.date(),
                        renewal_cycle_end=now,
                        base_idempotence_key="test",
                        payment_method_provider_id="test",
                        request_snapshot="{}",
                    ),
                    WataSubscription(
                        wata_subscription_id="w",
                        anchor_payment_id=1,
                        user_id=1,
                        interval="month",
                        period=1,
                        max_periods=3,
                        amount=10,
                        currency="RUB",
                        months=1,
                    ),
                    RollyPaySubscription(
                        rollypay_subscription_id="r",
                        anchor_payment_id=1,
                        user_id=1,
                        plan_id="p",
                        plan_code="c",
                        plan_version=1,
                        interval="month",
                        amount=10,
                        months=1,
                    ),
                    PlategaSubscription(
                        platega_subscription_id="p",
                        user_id=1,
                        amount=10,
                        currency="RUB",
                        interval_code=1,
                        months=1,
                    ),
                    ProviderMandate(
                        provider="cryptomus_subscription",
                        remote_id="t",
                        anchor_payment_id=1,
                        user_id=1,
                        provider_customer_id="u",
                        period_days=30,
                    ),
                    TributeEntitlement(
                        tribute_subscription_id=1,
                        tribute_period_id=1,
                        trb_user_id="1",
                        telegram_user_id=1,
                        user_id=1,
                        active_until=now,
                        last_event_name="test",
                        last_event_created_at=now,
                        last_event_fingerprint="e",
                    ),
                    TributeProductPurchase(
                        user_id=1,
                        payment_id=1,
                        tribute_purchase_id=1,
                        tribute_transaction_id=1,
                        tribute_product_id=1,
                        amount=1000,
                        currency="RUB",
                    ),
                    PromoCode(
                        user_id=1, code="PERSONAL", bonus_days=1, max_activations=1, is_active=True
                    ),
                ]
            )
            await session.commit()
        async with factory() as session:
            assert await delete_user_and_relations(session, 1)
            await session.commit()
        async with factory() as session:
            for model in (
                User,
                Payment,
                Subscription,
                AutoRenewCycle,
                WataSubscription,
                RollyPaySubscription,
                PlategaSubscription,
                ProviderMandate,
            ):
                assert await session.scalar(select(model)) is None
            code = (await session.scalars(select(PromoCode))).one()
            assert code.user_id is None and not code.is_active
            purchase = (await session.scalars(select(TributeProductPurchase))).one()
            assert purchase.user_id is None and purchase.payment_id is None
            assert (await session.scalars(select(TributeEntitlement))).one().user_id is None

    run_in_schema(scenario)
