"""Contract coverage for provider-managed Wata subscriptions."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.payment_providers.wata import WataConfig, WataService
from bot.payment_providers.wata import service as wata_service
from bot.payment_providers.wata import subscriptions as wata_subscriptions
from db.dal import payment_dal, subscription_dal, wata_subscription_dal
from db.models import Payment, Subscription, User


def test_subscription_schedule_accepts_subscription_periods_only():
    assert wata_subscriptions.subscription_terms_for_checkout(1, "subscription@base|d30") == (
        1,
        "Month",
    )
    assert wata_subscriptions.subscription_terms_for_checkout(14, "subscription@base|d14") == (
        2,
        "Week",
    )
    assert not wata_subscriptions.subscription_context_supported(None, 10, "traffic@base")
    assert not wata_subscriptions.subscription_context_supported(None, 1, "hwid_devices@base")
    assert wata_subscriptions.subscription_terms_for_checkout(365, "subscription@base|d365") is None


def test_recurring_bundle_rejects_proration_but_repeats_checkout_limits():
    bundle = {
        "items": [
            {
                "kind": "traffic",
                "selected_units": 150,
                "amount": 50,
                "future_amount": 50,
                "stars_amount": 25,
                "future_stars_amount": 25,
                "immediate_amount": 0,
                "immediate_stars_amount": 0,
            }
        ],
        "addons_amount": 50,
        "addons_stars": 25,
        "active_context": None,
    }
    encoded = json.dumps(bundle)

    assert wata_subscriptions.subscription_bundle_supported(encoded)

    active = SimpleNamespace(
        subscription_id=91,
        tariff_key="base",
        end_date=datetime(2026, 11, 1, tzinfo=UTC),
    )
    renewed = json.loads(wata_subscriptions.renewal_bundle_snapshot(encoded, active) or "{}")
    assert renewed["items"][0]["selected_units"] == 150
    assert renewed["items"][0]["amount"] == 50
    assert renewed["items"][0]["immediate_amount"] == 0
    assert renewed["active_context"] == {
        "subscription_id": 91,
        "tariff_key": "base",
        "end_at": "2026-11-01T00:00:00+00:00",
    }

    bundle["items"][0]["immediate_amount"] = 10
    bundle["items"][0]["amount"] = 60
    assert not wata_subscriptions.subscription_bundle_supported(json.dumps(bundle))


def test_subscription_mirror_freezes_authorized_terms(monkeypatch):
    monkeypatch.setattr(
        wata_subscription_dal,
        "get_subscription",
        AsyncMock(return_value=None),
    )
    session = SimpleNamespace(add=Mock(), flush=AsyncMock())
    anchor = SimpleNamespace(
        payment_id=11,
        user_id=42,
        amount=175,
        currency="RUB",
        subscription_duration_months=1,
        subscription_duration_days=30,
        subscription_terms_snapshot='{"monthly_gb":100}',
        checkout_bundle_snapshot='{"items":[]}',
        sale_mode="subscription@base|d30",
        tariff_key="base",
    )

    record = asyncio.run(
        wata_subscription_dal.create_from_anchor(
            session,
            subscription_id="sub-1",
            anchor=anchor,
            interval="Month",
            period=1,
            max_periods=120,
        )
    )

    assert record.subscription_terms_snapshot == anchor.subscription_terms_snapshot
    assert record.checkout_bundle_snapshot == anchor.checkout_bundle_snapshot
    assert record.amount == 175
    assert record.tariff_key == "base"


def test_cancel_recurrence_marks_only_confirmed_remote_completions(monkeypatch):
    first = SimpleNamespace(wata_subscription_id="sub-1")
    second = SimpleNamespace(wata_subscription_id="sub-2")
    list_live = AsyncMock(return_value=[first, second])
    mark_status = AsyncMock()
    monkeypatch.setattr(wata_subscriptions.wata_subscription_dal, "list_live_for_user", list_live)
    monkeypatch.setattr(wata_subscriptions.wata_subscription_dal, "mark_status", mark_status)

    service = object.__new__(wata_subscriptions.WataSubscriptionMixin)
    service.complete_remote_subscription = AsyncMock(side_effect=[True, False])
    session = SimpleNamespace()

    completed = asyncio.run(service.cancel_provider_recurrence(session, user_id=42))

    assert completed is False
    mark_status.assert_awaited_once_with(session, first, "completed")


@asynccontextmanager
async def _wata_sub_env(
    monkeypatch,
    *,
    anchor_status="pending_wata",
    anchor_tx="link-1",
    seed_sub=None,
    seed_status="active",
):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    finalized: list[tuple[int, str | None, bool]] = []

    async def fake_finalize(req):
        req.payment.status = "succeeded"
        if not await subscription_dal.get_active_subscription_by_user_id(req.session, req.user_id):
            now = datetime.now(UTC)
            req.session.add(
                Subscription(
                    user_id=req.user_id,
                    provider="wata",
                    panel_user_uuid="p-42",
                    start_date=now,
                    end_date=now + timedelta(days=30),
                    duration_months=1,
                    is_active=True,
                    auto_renew_enabled=False,
                )
            )
        await req.session.commit()
        p = req.payment
        finalized.append((int(p.payment_id), p.provider_payment_id, bool(p.is_auto_renew)))
        return SimpleNamespace()

    monkeypatch.setattr(wata_service, "finalize_successful_payment", fake_finalize)
    monkeypatch.setattr(wata_subscriptions, "finalize_successful_payment", fake_finalize)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(User.metadata.create_all)
        async with factory() as s:
            anchor = Payment(
                payment_id=11,
                user_id=42,
                provider="wata",
                status=anchor_status,
                provider_payment_id=anchor_tx,
                amount=175.0,
                currency="RUB",
                subscription_duration_months=1,
                sale_mode="subscription@base|d30",
            )
            s.add_all([User(user_id=42), anchor])
            await s.flush()
            if seed_sub:
                await wata_subscription_dal.create_from_anchor(
                    s,
                    subscription_id=seed_sub,
                    anchor=anchor,
                    interval="Month",
                    period=1,
                    max_periods=120,
                    status=seed_status,
                )
            await s.commit()
        ns = SimpleNamespace
        service = WataService(
            bot=ns(),
            settings=ns(
                DEFAULT_CURRENCY_SYMBOL="RUB",
                DEFAULT_LANGUAGE="ru",
                PAYMENT_REQUEST_TIMEOUT_SECONDS=15,
                traffic_sale_mode=False,
                trusted_proxies=[],
            ),
            config=WataConfig(
                ENABLED=True,
                API_TOKEN="t",
                WEBHOOK_VERIFY_SIGNATURE=False,
                SUBSCRIPTION_ENABLED=True,
            ),
            i18n=ns(gettext=lambda _l, k, **_kw: k),
            async_session_factory=factory,
            subscription_service=ns(),
            referral_service=ns(),
            default_return_url="test_bot",
        )
        profile = service.profile_for_method("wata")

        async def send(sub_id: str, tx_id: str, **extra) -> int:
            body = {
                "subscriptionId": sub_id,
                "transactionId": tx_id,
                "transactionStatus": "Paid",
                "amount": 175.0,
                "currency": "RUB",
                "paymentDateTime": "2026-10-01T10:00:00Z",
                **extra,
            }
            resp = await service.handle_subscription_transaction(body, profile=profile)
            return int(resp.status)

        yield service, factory, finalized, send
        await service.close()
    finally:
        await engine.dispose()


def test_refresh_before_webhook_records_first_charge_and_settles_second_renewal(monkeypatch):
    async def scenario():
        async with _wata_sub_env(monkeypatch) as (service, factory, finalized, send):
            service._find_paid_transaction_for_payment = AsyncMock(
                return_value={
                    "id": "tx-1",
                    "orderId": "11",
                    "status": "Paid",
                    "amount": 175.0,
                    "currency": "RUB",
                }
            )
            async with factory() as s:
                await service.refresh_payment_status(
                    s, await payment_dal.get_payment_by_db_id(s, 11)
                )
            assert finalized == [(11, "tx-1", False)]
            assert await send("sub-1", "tx-1", orderId="11") == 200
            assert await send("sub-1", "tx-1", orderId="11") == 200
            async with factory() as s:
                rec = await wata_subscription_dal.get_subscription(s, "sub-1")
                sub = await subscription_dal.get_active_subscription_by_user_id(s, 42)
                assert rec and rec.charges_count == 1 and rec.first_provider_payment_id == "tx-1"
                assert sub and sub.auto_renew_enabled is True
            assert await send("sub-1", "tx-2") == 200
            assert await send("sub-1", "tx-2") == 200
            async with factory() as s:
                rec = await wata_subscription_dal.get_subscription(s, "sub-1")
                ren = await payment_dal.get_payment_by_provider_payment_id(s, "wata", "tx-2")
                assert rec and rec.charges_count == 2
                assert ren and ren.is_auto_renew and ren.idempotence_key == "wata-sub:sub-1:tx-2"
            assert len(finalized) == 2 and finalized[1][1:] == ("tx-2", True)

    asyncio.run(scenario())


def test_initial_charge_redirects_to_renewal_when_anchor_succeeded_with_other_tx(monkeypatch):
    async def scenario():
        async with _wata_sub_env(
            monkeypatch, anchor_status="succeeded", anchor_tx="tx-1", seed_sub="sub-legacy"
        ) as (service, factory, finalized, send):
            service.complete_remote_subscription = AsyncMock(return_value=True)
            async with factory() as s:
                old_anchor = Payment(
                    payment_id=10,
                    user_id=42,
                    provider="wata",
                    status="succeeded",
                    provider_payment_id="tx-0",
                    amount=175.0,
                    currency="RUB",
                    subscription_duration_months=1,
                    sale_mode="subscription@base|d30",
                )
                s.add(old_anchor)
                await s.flush()
                await wata_subscription_dal.create_from_anchor(
                    s,
                    subscription_id="sub-old",
                    anchor=old_anchor,
                    interval="Month",
                    period=1,
                    max_periods=120,
                )
                await s.commit()
            assert await send("sub-legacy", "tx-2") == 200
            async with factory() as s:
                rec = await wata_subscription_dal.get_subscription(s, "sub-legacy")
                old = await wata_subscription_dal.get_subscription(s, "sub-old")
                sub = await subscription_dal.get_active_subscription_by_user_id(s, 42)
                ren = await payment_dal.get_payment_by_provider_payment_id(s, "wata", "tx-2")
                assert rec and rec.charges_count == 1 and ren and ren.is_auto_renew
                assert sub and sub.auto_renew_enabled is True
                assert old and old.status == "completed"
            service.complete_remote_subscription.assert_awaited_once_with("sub-old")
            assert len(finalized) == 1 and finalized[0][1:] == ("tx-2", True)

    asyncio.run(scenario())


def test_late_settled_initial_webhook_does_not_resurrect_stopped_mandate(monkeypatch):
    async def scenario():
        async with _wata_sub_env(
            monkeypatch,
            anchor_status="succeeded",
            anchor_tx="tx-1",
            seed_sub="sub-stopped",
            seed_status="completed",
        ) as (service, factory, finalized, send):
            service.complete_remote_subscription = AsyncMock(return_value=True)
            async with factory() as s:
                now = datetime.now(UTC)
                newer_anchor = Payment(
                    payment_id=12,
                    user_id=42,
                    provider="wata",
                    status="succeeded",
                    provider_payment_id="tx-new",
                    amount=175.0,
                    currency="RUB",
                    subscription_duration_months=1,
                    sale_mode="subscription@base|d30",
                )
                s.add_all(
                    [
                        Subscription(
                            user_id=42,
                            provider="wata",
                            panel_user_uuid="p-42",
                            start_date=now,
                            end_date=now + timedelta(days=30),
                            duration_months=1,
                            is_active=True,
                            auto_renew_enabled=False,
                        ),
                        newer_anchor,
                    ]
                )
                await s.flush()
                await wata_subscription_dal.create_from_anchor(
                    s,
                    subscription_id="sub-newer",
                    anchor=newer_anchor,
                    interval="Month",
                    period=1,
                    max_periods=120,
                )
                await s.commit()
            assert await send("sub-stopped", "tx-1", orderId="11") == 200
            async with factory() as s:
                stopped = await wata_subscription_dal.get_subscription(s, "sub-stopped")
                newer = await wata_subscription_dal.get_subscription(s, "sub-newer")
                sub = await subscription_dal.get_active_subscription_by_user_id(s, 42)
                assert stopped and stopped.status == "completed" and stopped.charges_count == 1
                assert newer and newer.status == "active"
                assert sub and sub.auto_renew_enabled is False
            service.complete_remote_subscription.assert_not_awaited()
            assert finalized == []

    asyncio.run(scenario())
