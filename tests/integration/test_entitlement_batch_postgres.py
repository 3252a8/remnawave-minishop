"""Exact entitlement boundaries and purchase interleaving on disposable PostgreSQL."""

import asyncio
import json
import os
import uuid
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import event, func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.handlers.admin.sync_admin_snapshot import capture_subscription_snapshot
from bot.infra.redis import close_redis
from bot.middlewares.i18n import JsonI18n
from bot.services.auto_renew_retry_worker import AutoRenewRetryWorker
from bot.services.balance_recurring import BalanceRecurringService
from bot.services.panel_api_service import PanelApiService
from bot.services.regular_topup_settlement import RegularTopupPeriod, settle_regular_topup
from bot.services.subscription_days_purchase import purchase_with_days
from bot.services.subscription_days_quotes import (
    AddonSelection,
    SubscriptionDaysError,
    attach_days_quotes,
)
from bot.services.subscription_service_impl.core import SubscriptionService
from bot.services.tariff_worker import TariffTrafficWorker
from bot.services.user_balance_service import UserBalanceService
from config.settings import Settings
from db.dal import (
    partner_dal,
    subscription_dal,
    tariff_dal,
    user_balance_dal,
    user_panel_squad_override_dal,
)
from db.dal.tariff_read_batch import clear_tariff_read_batch, prefetch_tariff_read_batch
from db.migrator.chain_0098_topup_period_lifetime import CHAIN_0098_TOPUP_PERIOD_LIFETIME
from db.migrator.chain_0099_regular_topup_accounting import CHAIN_0099_REGULAR_TOPUP_ACCOUNTING
from db.models import (
    Base,
    FlexibleTrafficLimit,
    HwidDevicePurchase,
    Payment,
    Subscription,
    TrafficTopup,
    User,
)
from db.partner_models import PartnerClient, PartnerCommission, PartnerProfile

DATABASE_URL = os.environ.get("CORE_PERFORMANCE_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="Disposable PostgreSQL URL is required")
NOW = datetime(2026, 9, 18, 12, tzinfo=UTC)


def run_scenario(scenario: Callable[[Any], Awaitable[None]]) -> None:
    async def run() -> None:
        schema = "performance_test_" + uuid.uuid4().hex
        admin = create_async_engine(DATABASE_URL)
        async with admin.begin() as conn:
            await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = create_async_engine(
            DATABASE_URL, connect_args={"server_settings": {"search_path": schema}}
        )
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            async with factory() as session:
                session.add(User(user_id=1))
                await session.flush()
                session.add_all(
                    [
                        Subscription(
                            subscription_id=i,
                            user_id=1,
                            panel_user_uuid=f"panel-{i}",
                            end_date=NOW + timedelta(days=30),
                            premium_topup_balance_bytes=100,
                        )
                        for i in (1, 2)
                    ]
                )
                await session.commit()
            await scenario(factory)
        finally:
            await engine.dispose()
            async with admin.begin() as conn:
                await conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await admin.dispose()

    asyncio.run(run())


def test_partner_reconciliation_skips_locked_and_already_decided_payments() -> None:
    async def scenario(factory: Any) -> None:
        async with factory() as setup:
            setup.add_all(
                [
                    User(user_id=2),
                    PartnerProfile(
                        partner_id=11, user_id=1, partner_code="test", display_label_snapshot="test"
                    ),
                ]
            )
            await setup.flush()
            setup.add(
                PartnerClient(
                    partner_client_id=12,
                    partner_id=11,
                    client_user_id=2,
                    public_client_id="client",
                    public_label_snapshot="test",
                    source="partner_web_link",
                )
            )
            for payment_id, user_id, status in (
                (1, 2, "succeeded"),
                (2, 2, "succeeded"),
                (3, 1, "succeeded"),
                (4, 2, "pending"),
            ):
                setup.add(
                    Payment(
                        payment_id=payment_id,
                        user_id=user_id,
                        status=status,
                        amount=1,
                        currency="RUB",
                    )
                )
            await setup.commit()

        async with factory() as first, factory() as second:

            async def ids(session: Any) -> list[int]:
                return [
                    int(row.payment_id)
                    for row in await partner_dal.list_successful_payments_without_decision(
                        session, limit=1
                    )
                ]

            assert await ids(first) == [1]
            assert await asyncio.wait_for(ids(second), timeout=5) == [2]
            second.add(
                PartnerCommission(
                    partner_id=11,
                    partner_client_id=12,
                    payment_id=2,
                    gross_amount_minor=100,
                    commission_amount_minor=30,
                    currency="RUB",
                    currency_scale=2,
                    commission_bps_snapshot=3000,
                    status="pending",
                    source_paid_at=NOW,
                    available_at=NOW,
                )
            )
            await second.commit()
            assert await ids(second) == []
            await first.rollback()
            assert await ids(second) == [1]

    run_scenario(scenario)


@pytest.mark.parametrize("same_quote", [True, False])
def test_day_purchases_serialize_without_double_debit(tmp_path: Path, same_quote: bool) -> None:
    tariff_path = tmp_path / "tariffs.json"
    tariff_path.write_text(
        json.dumps(
            {
                "default_tariff": "standard",
                "tariffs": [
                    {
                        "key": "standard",
                        "names": {"en": "Standard"},
                        "enabled": True,
                        "billing_model": "period",
                        "monthly_gb": 100,
                        "prices_rub": {"1": 300},
                        "enabled_periods": [1],
                        "topup_packages": {"rub": [{"gb": 5, "price": 31}]},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(
        TARIFFS_CONFIG_PATH=str(tariff_path),
        SUBSCRIPTION_DAYS_TRAFFIC_ENABLED=True,
        WEBAPP_SESSION_SECRET="test-only-days-concurrency",
    )
    service = SubscriptionService(settings, AsyncMock(spec=PanelApiService))
    service.sync_main_traffic_limit_to_panel = AsyncMock(return_value=True)

    async def activate(session: Any, **kwargs: Any) -> dict[str, bool]:
        sub = await session.get(Subscription, 1)
        sub.topup_balance_bytes = int(sub.topup_balance_bytes or 0) + 5 * 1024**3
        await tariff_dal.create_traffic_topup(
            session,
            subscription_id=1,
            payment_id=kwargs["payment_db_id"],
            purchased_bytes=5 * 1024**3,
            kind="topup",
        )
        return {"ok": True}

    service.activate_topup = AsyncMock(side_effect=activate)

    async def scenario(factory: Any) -> None:
        end = datetime.now(UTC) + timedelta(days=30)
        async with factory() as session:
            user = await session.get(User, 1)
            user.panel_user_uuid = "panel-1"
            sub = await session.get(Subscription, 1)
            sub.is_active = True
            sub.provider = "yookassa"
            sub.tariff_key = "standard"
            sub.end_date = end
            sub.duration_days = 30
            sub.effective_monthly_price_rub = 300
            other = await session.get(Subscription, 2)
            other.is_active = False
            session.add(
                Payment(
                    user_id=1,
                    provider="yookassa",
                    amount=300,
                    currency="RUB",
                    status="succeeded",
                    tariff_key="standard",
                    sale_mode="subscription@standard",
                    subscription_duration_days=30,
                )
            )
            await session.commit()
            plans: list[dict[str, Any]] = [
                {"sale_mode": "topup", "tariff_key": "standard", "traffic_gb": 5, "currency": "RUB"}
                for _ in range(2)
            ]
            await attach_days_quotes(session, service, sub, plans)
        tokens = [plan["subscription_days"]["quote_token"] for plan in plans]

        async def buy(token: str) -> int:
            async with factory() as session:
                payment = await purchase_with_days(
                    session,
                    service,
                    user_id=1,
                    selection=AddonSelection.parse("topup", "standard", 5),
                    token=token,
                    description="Traffic",
                )
                await session.commit()
                return int(payment.payment_id)

        results = await asyncio.wait_for(
            asyncio.gather(
                buy(tokens[0]),
                buy(tokens[0] if same_quote else tokens[1]),
                return_exceptions=True,
            ),
            timeout=20,
        )
        if same_quote:
            assert isinstance(results[0], int) and results[0] == results[1]
        else:
            assert sum(isinstance(result, int) for result in results) == 1
            errors = [result for result in results if isinstance(result, SubscriptionDaysError)]
            assert len(errors) == 1 and errors[0].code == "subscription_days_quote_stale"
        async with factory() as session:
            sub = await session.get(Subscription, 1)
            assert sub.end_date == end - timedelta(days=4)
            assert sub.topup_balance_bytes == 5 * 1024**3
            assert await session.scalar(select(func.count()).select_from(Payment)) == 2
            assert await session.scalar(select(func.count()).select_from(TrafficTopup)) == 1

    run_scenario(scenario)


def test_batch_matches_sql_for_overlapping_future_expired_and_empty_entitlements() -> None:
    async def scenario(factory: Any) -> None:
        async with factory() as session:
            for start, end, amount in ((-1, 1, 100), (-1, 2, 200), (-2, 0, 500), (1, 2, 1000)):
                session.add(
                    FlexibleTrafficLimit(
                        subscription_id=1,
                        kind="premium_traffic",
                        tariff_key="test",
                        limit_bytes=amount,
                        valid_from=NOW + timedelta(days=start),
                        valid_until=NOW + timedelta(days=end),
                    )
                )
            for devices, hwid_start, hwid_end, bonus in (
                (2, None, None, None),
                (3, -1, 1, 512),
                (9, -1, 0, 0),
                (4, 1, 2, 0),
            ):
                session.add(
                    HwidDevicePurchase(
                        subscription_id=1,
                        purchased_devices=devices,
                        traffic_bonus_bytes=bonus,
                        valid_from=NOW + timedelta(days=hwid_start)
                        if hwid_start is not None
                        else None,
                        valid_until=NOW + timedelta(days=hwid_end)
                        if hwid_end is not None
                        else None,
                    )
                )
            for amount, offset, kind in (
                (100, 0, "premium_topup"),
                (200, 1, "premium_topup"),
                (999, -1, "premium_topup"),
                (888, 0, "other"),
            ):
                session.add(
                    TrafficTopup(
                        subscription_id=1,
                        purchased_bytes=amount,
                        kind=kind,
                        created_at=NOW + timedelta(seconds=offset),
                    )
                )
            for i in (1, 2):
                sub = await session.get(Subscription, i)
                sub.premium_period_start_at = NOW
                await tariff_dal.create_warning(
                    session,
                    subscription_id=i,
                    period_start_at=NOW,
                    level=1095,
                    traffic_limit_bytes=None,
                )
            await session.commit()
            subs = list(
                await session.scalars(select(Subscription).order_by(Subscription.subscription_id))
            )

            async def read() -> list[Any]:
                return [
                    (
                        await tariff_dal.get_active_flexible_traffic_limits(
                            session, subscription_id=sub.subscription_id, at=NOW
                        ),
                        await tariff_dal.get_flexible_traffic_limit_history_start(
                            session, subscription_id=sub.subscription_id, kind="premium_traffic"
                        ),
                        await tariff_dal.get_hwid_device_entitlement_summary(
                            session, subscription_id=sub.subscription_id, at=NOW
                        ),
                        await tariff_dal.sum_traffic_topups(
                            session,
                            subscription_id=sub.subscription_id,
                            kinds=["premium_topup"],
                            created_at_gte=NOW,
                        ),
                    )
                    for sub in subs
                ]

            expected = await read()
            assert expected[0][0] == {"premium_traffic": 200}
            assert expected[0][2]["active_devices"] == 5
            assert expected[0][2]["next_valid_from"] == NOW + timedelta(days=1)
            assert expected[0][3] == 300
            assert expected[1][0] == {} and expected[1][3] == 0
            statements: list[str] = []
            connection = (await session.connection()).sync_connection

            def record_statement(*args: Any) -> None:
                statements.append(args[2])

            event.listen(connection, "before_cursor_execute", record_statement)
            try:
                await prefetch_tariff_read_batch(session, subs)
            finally:
                event.remove(connection, "before_cursor_execute", record_statement)
            assert len(statements) == 1

            async def warned(sub_id: int, period: datetime | None, level: int = 1095) -> bool:
                return (
                    await tariff_dal.get_warning(
                        session, subscription_id=sub_id, period_start_at=period, level=level
                    )
                    is not None
                )

            statements.clear()
            event.listen(connection, "before_cursor_execute", record_statement)
            try:
                assert await warned(1, NOW) and await warned(2, NOW)
                assert not await warned(1, NOW, 1100)
                assert len(statements) == 1
            finally:
                event.remove(connection, "before_cursor_execute", record_statement)
            assert not await warned(1, NOW + timedelta(days=1))
            assert not await warned(1, None)
            await tariff_dal.create_warning(
                session,
                subscription_id=1,
                period_start_at=NOW,
                level=1100,
                traffic_limit_bytes=None,
            )
            assert await warned(1, NOW, 1100)
            await tariff_dal.clear_period_warnings(session, 2)
            assert not await warned(2, NOW)
            assert await read() == expected
            assert (
                await user_panel_squad_override_dal.deactivate_panel_internal_overrides_for_squads(
                    session, user_id=1, panel_user_uuid="panel-1", squad_uuids=["managed"]
                )
                == 0
            )
            assert "tariff_read_batch" in session.info
            await user_panel_squad_override_dal.upsert_internal_override(
                session, user_id=1, panel_user_uuid="panel-1", squad_uuid="manual", source="admin"
            )
            batch = session.info["tariff_read_batch"]
            assert 1 not in batch.user_ids and batch.subscription_ids == {1, 2}
            assert await read() == expected
            assert "manual" in await user_panel_squad_override_dal.get_active_internal_squad_uuids(
                session, user_id=1, panel_user_uuid="panel-1"
            )
            await tariff_dal.create_traffic_topup(
                session,
                subscription_id=1,
                payment_id=None,
                purchased_bytes=77,
                kind="premium_topup",
            )
            assert (
                await tariff_dal.sum_traffic_topups(
                    session, subscription_id=1, kinds=["premium_topup"]
                )
                == 1376
            )
            await session.rollback()

    run_scenario(scenario)


def test_reload_and_row_lock_preserve_a_purchase_between_worker_batches() -> None:
    async def scenario(factory: Any) -> None:
        async with factory() as worker:
            stale = await worker.get(Subscription, 1)
            relinked = await worker.get(Subscription, 2)
            assert stale.premium_topup_balance_bytes == 100
            for candidate in (stale, relinked):
                candidate.tariff_key = "standard"
                candidate.premium_is_limited = True
            await worker.commit()
            async with factory() as purchase:
                sub = await purchase.get(Subscription, 1, with_for_update=True)
                other = await purchase.get(Subscription, 2)
                other.panel_user_uuid = "relinked"
                sub.premium_topup_balance_bytes += 250
                await tariff_dal.create_traffic_topup(
                    purchase,
                    subscription_id=1,
                    payment_id=None,
                    purchased_bytes=250,
                    kind="premium_topup",
                )
                await purchase.commit()
            settings = Settings(_env_file=None)
            panel = AsyncMock(spec=PanelApiService)
            traffic = TariffTrafficWorker(
                settings, factory, panel, SubscriptionService(settings, panel)
            )
            refreshed = await traffic._refresh_fast_candidates(worker, [stale, relinked], NOW)
            assert set(refreshed) == {1}
            current = refreshed[1]
            await prefetch_tariff_read_batch(worker, [current])
            assert current.premium_topup_balance_bytes == 350
            assert await tariff_dal.sum_traffic_topups(worker, subscription_id=1) == 250
            current.premium_used_bytes = 40
            clear_tariff_read_batch(worker)
            await worker.commit()
        async with factory() as verify:
            saved = await verify.get(Subscription, 1)
            assert saved.premium_topup_balance_bytes == 350 and saved.premium_used_bytes == 40

    run_scenario(scenario)


def test_full_sync_does_not_overwrite_a_concurrent_extension() -> None:
    async def scenario(factory: Any) -> None:
        async with factory() as sync:
            snapshot = await capture_subscription_snapshot(sync)
            assert snapshot is not None
            stale = await sync.get(Subscription, 1)
            original_end = stale.end_date
            async with factory() as purchase:
                sub = await purchase.get(Subscription, 1, with_for_update=True)
                sub.end_date += timedelta(days=30)
                await purchase.commit()
            applied = await subscription_dal.update_subscription(
                sync,
                1,
                {"end_date": original_end, "is_active": False},
                expected_version=snapshot.versions[1],
                refresh=False,
            )
            assert applied is None
            # An untouched row from the same snapshot is still applied.
            assert (
                await subscription_dal.update_subscription(
                    sync,
                    2,
                    {"status_from_panel": "ACTIVE"},
                    expected_version=snapshot.versions[2],
                    refresh=False,
                )
                is not None
            )
            await sync.commit()
        async with factory() as verify:
            sub = await verify.get(Subscription, 1)
            assert sub.end_date == original_end + timedelta(days=30)
            assert sub.is_active

    run_scenario(scenario)


@pytest.mark.parametrize("days", [1, 2])
def test_regular_missed_resets_use_expired_flexible_and_device_entitlements(days: int) -> None:
    async def scenario(factory: Any) -> None:
        gb = 1024**3
        start = datetime(2026, 9, 1, tzinfo=UTC)
        end = start + timedelta(days=days)
        settings = Settings(HWID_DEVICE_TRAFFIC_BONUS_GB=0)
        service = SubscriptionService(settings, PanelApiService(settings))
        source = SimpleNamespace(
            get_user_bandwidth_stats=AsyncMock(
                return_value={
                    "categories": ["2026-09-01", "2026-09-02"],
                    "sparklineData": [80 * gb, 80 * gb],
                }
            )
        )
        async with factory() as session:
            sub = await session.get(Subscription, 1)
            sub.tier_baseline_bytes = 50 * gb
            sub.topup_balance_bytes = 50 * gb
            sub.traffic_topup_accounting_state = RegularTopupPeriod(
                period_start_at=start,
                lifetime_start_bytes=480 * gb,
                allowance_bytes=50 * gb,  # the worker last ran before the purchases
                observed_used_bytes=0,
                observed_overflow_bytes=0,
                panel_user_uuid="panel-1",
                traffic_strategy="DAY",
                tariff_baseline_bytes=50 * gb,
                regular_bonus_bytes=0,
                unlimited=False,
            ).model_dump_json()
            session.add_all(
                [
                    FlexibleTrafficLimit(
                        subscription_id=1,
                        kind="traffic",
                        tariff_key="standard",
                        limit_bytes=100 * gb,
                        valid_from=start,
                        valid_until=start + timedelta(days=1),
                    ),
                    HwidDevicePurchase(
                        subscription_id=1,
                        purchased_devices=1,
                        traffic_bonus_bytes=15 * gb,
                        valid_from=start,
                        valid_until=start + timedelta(days=1),
                    ),
                ]
            )
            await session.commit()
            await prefetch_tariff_read_batch(session, [sub])
            consumed = await settle_regular_topup(
                session,
                sub,
                SimpleNamespace(monthly_bytes=50 * gb),
                subscription_service=service,
                used_bytes=0,
                panel_user_data={
                    "userTraffic": {"lifetimeUsedTrafficBytes": (480 + 80 * days) * gb}
                },
                previous_period_start=start,
                period_start=end,
                traffic_strategy="DAY",
                now=end,
                usage_source=source,
            )
            await session.commit()
            # Day one had 115 GB; day two had 50 GB and spent 30 GB of the pack.
            expected = 30 * gb if days == 2 else 0
            assert (consumed, sub.topup_balance_bytes) == (expected, 50 * gb - expected)
            await session.refresh(sub)
            state = RegularTopupPeriod.model_validate_json(sub.traffic_topup_accounting_state)
            assert (state.allowance_bytes, state.lifetime_start_bytes) == (
                50 * gb,
                (480 + 80 * days) * gb,
            )
            clear_tariff_read_batch(session)
        if days == 2:
            source.get_user_bandwidth_stats.assert_awaited_once_with(
                "panel-1", start="2026-09-01", end="2026-09-02"
            )
        else:
            source.get_user_bandwidth_stats.assert_not_awaited()

    run_scenario(scenario)


def test_regular_accounting_migrations_are_nullable_and_idempotent() -> None:
    async def scenario(factory: Any) -> None:
        async with factory() as session:
            await session.execute(
                text("ALTER TABLE subscriptions DROP COLUMN traffic_period_lifetime_start_bytes")
            )
            await session.execute(
                text("ALTER TABLE subscriptions DROP COLUMN traffic_topup_accounting_state")
            )
            connection = await session.connection()
            migrations = [*CHAIN_0098_TOPUP_PERIOD_LIFETIME, *CHAIN_0099_REGULAR_TOPUP_ACCOUNTING]
            for _ in range(2):
                for migration in migrations:
                    await connection.run_sync(migration.upgrade)
            values = await session.execute(
                text(
                    "SELECT traffic_period_lifetime_start_bytes, "
                    "traffic_topup_accounting_state FROM subscriptions ORDER BY subscription_id"
                )
            )
            assert values.all() == [(None, None), (None, None)]
            await session.commit()

    run_scenario(scenario)


@pytest.mark.parametrize(
    "origin,target,price,opt_out",
    [
        ("trial", "standard", 150, False),
        ("admin", "assigned", 220, False),
        ("trial", "standard", 150, True),
        ("trial", "", 200, False),
    ],
)
def test_funded_grant_renews_once_without_checkout(
    tmp_path: Path, origin: str, target: str, price: int, opt_out: bool
) -> None:
    tariff_path = tmp_path / "tariffs.json"
    tariff_path.write_text(
        json.dumps(
            {
                "default_tariff": "standard",
                "tariffs": [
                    {
                        "key": key,
                        "billing_model": "period",
                        "monthly_gb": 10,
                        "enabled_periods": [3, 1],
                        "prices_rub": {"1": monthly, "3": monthly * 2},
                    }
                    for key, monthly in [("standard", 150), ("assigned", 220)]
                ],
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(
        _env_file=None,
        TARIFFS_CONFIG_PATH=str(tariff_path if target else tmp_path / "absent.json"),
        REDIS_KEY_PREFIX=f"wallet-renewal-test:{uuid.uuid4().hex}",
        USER_BALANCE_ENABLED=True,
        USER_BALANCE_RECURRING_ENABLED=False,
    )
    panel = AsyncMock(spec=PanelApiService)
    i18n = JsonI18n("locales")
    service = SubscriptionService(settings, panel, i18n=i18n)
    service.recurring_provider_services["user_balance"] = BalanceRecurringService(
        settings,
        provider="user_balance",
        subscription_service=service,
        referral_service=None,
        bot=None,
        i18n=i18n,
    )
    panel_uuid = str(uuid.uuid4())
    deadline = datetime.now(UTC) + timedelta(hours=2)
    panel_state = {
        "uuid": panel_uuid,
        "shortUuid": "qa-wallet",
        "status": "ACTIVE",
        "expireAt": deadline.isoformat(),
        "userTraffic": {"usedTrafficBytes": 0, "lifetimeUsedTrafficBytes": 0},
    }
    service._get_or_create_panel_user_link_details = AsyncMock(
        return_value=(panel_uuid, "qa-wallet", "qa-wallet", False)
    )
    panel.get_user_by_uuid.side_effect = lambda *args, **kwargs: dict(panel_state)

    async def update_panel(_uuid: str, payload: dict) -> dict:
        panel_state.update(payload)
        return dict(panel_state)

    panel.update_user_details_on_panel.side_effect = update_panel
    panel.reset_user_traffic.return_value = True

    async def scenario(factory: Any) -> None:
        worker = AutoRenewRetryWorker(settings, factory, service)
        async with AsyncExitStack() as cleanup, factory() as session:
            cleanup.push_async_callback(close_redis)
            session.add(User(user_id=42, panel_user_uuid=panel_uuid, language_code="en"))
            await session.flush()
            sub = Subscription(
                subscription_id=42,
                user_id=42,
                panel_user_uuid=panel_uuid,
                panel_subscription_uuid="qa-wallet",
                provider=origin,
                tariff_key="assigned" if origin == "admin" else None,
                auto_renew_enabled=False,
                is_active=True,
                end_date=deadline + timedelta(days=2),
            )
            session.add(sub)
            await session.flush()
            wallet = UserBalanceService(settings)

            async def fund(amount: int, key: str) -> None:
                await wallet.admin_adjust(
                    session,
                    user_id=42,
                    actor_admin_id=42,
                    mode="add",
                    amount=amount,
                    reason="Wallet funding",
                    idempotency_key=key,
                )
                await session.commit()

            await fund(price - 1, "partial")
            settings.USER_BALANCE_RECURRING_ENABLED = True
            await worker.tick()
            assert await session.scalar(select(func.count()).select_from(Payment)) == 0
            settings.USER_BALANCE_RECURRING_ENABLED = False
            await fund(1, "remainder")
            await worker.tick()
            assert await session.scalar(select(func.count()).select_from(Payment)) == 0
            settings.USER_BALANCE_RECURRING_ENABLED = True
            await worker.tick()
            await session.refresh(sub)
            assert sub.auto_renew_enabled and sub.balance_renewal_tariff_key == target
            assert (sub.provider, sub.balance_renewal_duration_days) == (origin, 30)
            assert await session.scalar(select(func.count()).select_from(Payment)) == 0
            if opt_out:
                await subscription_dal.set_auto_renew(session, sub.subscription_id, False)
            sub.end_date = deadline
            await session.commit()
            await worker.tick()
            await worker.tick()
            if opt_out:
                assert await session.scalar(select(func.count()).select_from(Payment)) == 0
                assert await user_balance_dal.balance_minor(session, 42, "RUB") == price * 100
                return
            payment = (await session.scalars(select(Payment))).one()
            assert (payment.provider, payment.status, payment.user_balance_amount_minor) == (
                "user_balance",
                "succeeded",
                price * 100,
            )
            assert await user_balance_dal.balance_minor(session, 42, "RUB") == 0
            await session.refresh(sub)
            assert (sub.provider, sub.tariff_key) == ("user_balance", target or None)
            assert sub.end_date > deadline + timedelta(days=28)

    run_scenario(scenario)
