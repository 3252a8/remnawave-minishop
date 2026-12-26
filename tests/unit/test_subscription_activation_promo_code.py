"""Tests for recording and resolving subscription activation promo codes."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl import users as users_module
from bot.app.web.admin_api_impl import users_detail, users_suspension
from bot.app.web.admin_api_impl.subscription_promo_codes import (
    SubscriptionPromoInfo,
    resolve_subscription_promo_code,
    resolve_subscription_promo_codes,
)
from bot.services.payment_fulfillment import _INTEGER_FIELDS, _SUBSCRIPTION_SNAPSHOT_FIELDS
from bot.services.subscription_service_impl.entitlement_helpers import promo_code_id_for_provider
from db.dal.user_merge_entitlements import merge_subscription_state
from db.migrator import MIGRATIONS
from db.migrator.chain_0164_subscription_promo_code import CHAIN_0164_SUBSCRIPTION_PROMO_CODE
from db.models import Payment, PromoCode, PromoCodeActivation, Subscription, User


@asynccontextmanager
async def _sqlite_session() -> AsyncIterator[tuple[async_sessionmaker[AsyncSession], AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    tables = [
        User.__table__,
        PromoCode.__table__,
        Payment.__table__,
        PromoCodeActivation.__table__,
        Subscription.__table__,
    ]
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(lambda c: User.metadata.create_all(c, tables=tables))
        async with factory() as session:
            yield factory, session
    finally:
        await engine.dispose()


def _make_promo(
    promo_id: int,
    code: str,
    *,
    bonus_days: int = 14,
    archived_code: str | None = None,
    balance_amount_minor: int | None = None,
    target_tariff_key: str | None = None,
    regular_traffic_gb: float | None = None,
    bonus_requires_payment: bool = False,
) -> PromoCode:
    return PromoCode(
        promo_code_id=promo_id,
        code=code,
        archived_code=archived_code,
        bonus_days=bonus_days,
        balance_amount_minor=balance_amount_minor,
        target_tariff_key=target_tariff_key,
        regular_traffic_gb=regular_traffic_gb,
        bonus_requires_payment=bonus_requires_payment,
        applies_to="subscription",
        max_activations=10,
        current_activations=1,
        is_active=archived_code is None,
    )


def _make_subscription(
    sub_id: int,
    user_id: int,
    *,
    provider: str | None = "promo",
    promo_code_id: int | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    is_active: bool = True,
) -> Subscription:
    now = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    return Subscription(
        subscription_id=sub_id,
        user_id=user_id,
        panel_user_uuid=f"panel-{user_id}",
        panel_subscription_uuid=f"sub-{sub_id}",
        start_date=start_date,
        end_date=end_date or (now + timedelta(days=14)),
        duration_months=0,
        is_active=is_active,
        status_from_panel="ACTIVE_BONUS",
        provider=provider,
        promo_code_id=promo_code_id,
        auto_renew_enabled=False,
    )


def test_subscription_promo_code_migration_is_idempotent_and_registered() -> None:
    ids = [migration.id for migration in MIGRATIONS]
    assert "0164_subscription_promo_code" in ids
    assert ids.index("0164_subscription_promo_code") > ids.index("0163_support_help")
    assert "promo_code_id" in Subscription.__table__.columns

    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE promo_codes (promo_code_id INTEGER PRIMARY KEY)"))
            connection.execute(
                text(
                    "CREATE TABLE subscriptions "
                    "(subscription_id INTEGER PRIMARY KEY, provider VARCHAR)"
                )
            )
            connection.execute(
                text("INSERT INTO subscriptions (subscription_id, provider) VALUES (1, 'promo')")
            )
            for _ in range(2):
                CHAIN_0164_SUBSCRIPTION_PROMO_CODE[0].upgrade(connection)

            column = next(
                item
                for item in inspect(connection).get_columns("subscriptions")
                if item["name"] == "promo_code_id"
            )
            assert column["nullable"] is True
            assert connection.execute(
                text("SELECT subscription_id, provider, promo_code_id FROM subscriptions")
            ).all() == [(1, "promo", None)]
    finally:
        engine.dispose()


def test_promo_code_id_for_provider_only_keeps_promo_provider() -> None:
    assert promo_code_id_for_provider("promo", 7) == 7
    assert promo_code_id_for_provider(" Promo ", 7) == 7
    assert promo_code_id_for_provider("promo", None) is None
    assert promo_code_id_for_provider("yookassa", 7) is None
    assert promo_code_id_for_provider("offline", 7) is None


def test_resolve_direct_and_archived_promo_codes() -> None:
    async def run() -> None:
        async with _sqlite_session() as (_, session):
            t0 = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
            session.add_all(
                [
                    User(user_id=1, language_code="ru"),
                    User(user_id=2, language_code="ru"),
                    _make_promo(10, "WELCOME14"),
                    _make_promo(
                        11,
                        "__ARCHIVED_PROMO__11__OLDVIP30",
                        archived_code="OLDVIP30",
                    ),
                ]
            )
            sub_active = _make_subscription(
                101, 1, provider="promo", promo_code_id=10, start_date=t0
            )
            sub_archived = _make_subscription(
                102, 2, provider="promo", promo_code_id=11, start_date=t0
            )
            sub_paid = _make_subscription(
                103, 1, provider="yookassa", promo_code_id=10, start_date=t0
            )
            session.add_all([sub_active, sub_archived, sub_paid])
            await session.commit()

            resolved = await resolve_subscription_promo_codes(
                session, [sub_active, sub_archived, sub_paid]
            )
            assert resolved == {
                101: SubscriptionPromoInfo(promo_code_id=10, promo_code="WELCOME14"),
                102: SubscriptionPromoInfo(promo_code_id=11, promo_code="OLDVIP30"),
            }
            assert await resolve_subscription_promo_code(session, sub_paid) is None

    asyncio.run(run())


def test_resolve_historical_standalone_and_trial_upgrade_and_ignores_other_promos() -> None:
    async def run() -> None:
        async with _sqlite_session() as (_, session):
            t0 = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
            session.add_all(
                [
                    User(user_id=10, language_code="ru"),
                    User(user_id=11, language_code="ru"),
                    User(user_id=12, language_code="ru"),
                    _make_promo(20, "INIT14", bonus_days=14),
                    _make_promo(21, "EXTRA7", bonus_days=7),
                    _make_promo(22, "BAL100", bonus_days=0, balance_amount_minor=10000),
                    _make_promo(23, "TRAFFIC10", bonus_days=5, regular_traffic_gb=10.0),
                    _make_promo(24, "PRO_ASSIGN", bonus_days=0, target_tariff_key="pro"),
                    _make_promo(25, "SAVE10", bonus_days=0, bonus_requires_payment=True),
                    _make_promo(26, "__ARCHIVED_PROMO__26__LEGACY30", archived_code="LEGACY30"),
                ]
            )
            paid_payment = Payment(
                payment_id=501,
                user_id=10,
                provider="yookassa",
                funding_source="external",
                amount=300.0,
                currency="RUB",
                status="succeeded",
                promo_code_id=25,
            )
            session.add(paid_payment)
            await session.flush()

            # User 10: unrelated promos + initial activation at start_date + later extension.
            sub_standalone = _make_subscription(
                201,
                10,
                provider="promo",
                promo_code_id=None,
                start_date=t0,
                end_date=t0 + timedelta(days=21),
            )
            # User 11: trial started at t0, upgraded to promo at t0 + 2d, then extended at t0 + 5d.
            sub_trial_upgrade = _make_subscription(
                202,
                11,
                provider="promo",
                promo_code_id=None,
                start_date=t0,
                end_date=t0 + timedelta(days=30),
            )
            # User 12: legacy pre-snapshot activation (days NULL) on an archived code.
            sub_legacy = _make_subscription(
                203,
                12,
                provider="promo",
                promo_code_id=None,
                start_date=t0,
                end_date=t0 + timedelta(days=30),
            )
            session.add_all([sub_standalone, sub_trial_upgrade, sub_legacy])
            session.add_all(
                [
                    PromoCodeActivation(
                        promo_code_id=22,
                        user_id=10,
                        activated_at=t0 - timedelta(seconds=10),
                        balance_amount_minor=10000,
                    ),
                    PromoCodeActivation(
                        promo_code_id=24,
                        user_id=10,
                        activated_at=t0 - timedelta(seconds=5),
                        to_tariff_key="pro",
                    ),
                    PromoCodeActivation(
                        promo_code_id=23,
                        user_id=10,
                        activated_at=t0 - timedelta(seconds=2),
                        bonus_days=5,
                        granted_days=5,
                        regular_traffic_gb=10.0,
                        granted_regular_traffic_gb=10.0,
                    ),
                    PromoCodeActivation(
                        promo_code_id=25,
                        user_id=10,
                        payment_id=501,
                        activated_at=t0 - timedelta(seconds=1),
                    ),
                    PromoCodeActivation(
                        promo_code_id=20,
                        user_id=10,
                        activated_at=t0 + timedelta(seconds=2),
                        bonus_days=14,
                        granted_days=14,
                    ),
                    PromoCodeActivation(
                        promo_code_id=21,
                        user_id=10,
                        activated_at=t0 + timedelta(days=4),
                        bonus_days=7,
                        granted_days=7,
                    ),
                    PromoCodeActivation(
                        promo_code_id=20,
                        user_id=11,
                        activated_at=t0 + timedelta(days=2),
                        bonus_days=14,
                        granted_days=14,
                    ),
                    PromoCodeActivation(
                        promo_code_id=21,
                        user_id=11,
                        activated_at=t0 + timedelta(days=5),
                        bonus_days=7,
                        granted_days=7,
                    ),
                    PromoCodeActivation(
                        promo_code_id=26,
                        user_id=12,
                        activated_at=t0 + timedelta(seconds=1),
                    ),
                ]
            )
            await session.commit()

            resolved = await resolve_subscription_promo_codes(
                session, [sub_standalone, sub_trial_upgrade, sub_legacy]
            )
            assert resolved == {
                201: SubscriptionPromoInfo(promo_code_id=20, promo_code="INIT14"),
                202: SubscriptionPromoInfo(promo_code_id=20, promo_code="INIT14"),
                203: SubscriptionPromoInfo(promo_code_id=26, promo_code="LEGACY30"),
            }

            # An imported subscription without a start date cannot distinguish
            # the original code from the later extension.
            sub_standalone.start_date = None
            assert await resolve_subscription_promo_code(session, sub_standalone) is None
            sub_standalone.start_date = t0
            session.add(
                PromoCodeActivation(
                    promo_code_id=26,
                    user_id=10,
                    activated_at=t0 - timedelta(seconds=2),
                    granted_days=30,
                )
            )
            await session.flush()
            assert await resolve_subscription_promo_code(session, sub_standalone) is None

    asyncio.run(run())


def test_resolve_historical_100_percent_checkout_and_unmatched_promo_sub() -> None:
    async def run() -> None:
        async with _sqlite_session() as (_, session):
            t0 = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
            session.add_all(
                [
                    User(user_id=20, language_code="ru"),
                    User(user_id=21, language_code="ru"),
                    _make_promo(30, "FREE100", bonus_days=0, bonus_requires_payment=True),
                ]
            )
            promo_payment = Payment(
                payment_id=601,
                user_id=20,
                provider="promo",
                funding_source="checkout_promo",
                amount=0.0,
                currency="RUB",
                status="succeeded",
                promo_code_id=30,
            )
            session.add(promo_payment)
            await session.flush()

            # Subscription started at t0, then extended via 100% discount promo checkout.
            sub_checkout = _make_subscription(
                301,
                20,
                provider="promo",
                promo_code_id=None,
                start_date=t0,
                end_date=t0 + timedelta(days=60),
            )
            sub_unmatched = _make_subscription(
                302,
                21,
                provider="promo",
                promo_code_id=None,
                start_date=t0,
                end_date=t0 + timedelta(days=14),
            )
            session.add_all(
                [
                    sub_checkout,
                    sub_unmatched,
                    PromoCodeActivation(
                        promo_code_id=30,
                        user_id=20,
                        payment_id=601,
                        activated_at=t0 + timedelta(days=15),
                    ),
                ]
            )
            await session.commit()

            resolved = await resolve_subscription_promo_codes(
                session, [sub_checkout, sub_unmatched]
            )
            assert resolved == {
                301: SubscriptionPromoInfo(promo_code_id=30, promo_code="FREE100"),
            }

    asyncio.run(run())


def test_resolve_historical_ignores_100_percent_topup_premium_topup_and_gift_payments() -> None:
    async def run() -> None:
        async with _sqlite_session() as (_, session):
            t0 = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
            session.add_all(
                [
                    User(user_id=30, language_code="ru"),
                    User(user_id=31, language_code="ru"),
                    User(user_id=32, language_code="ru"),
                    User(user_id=33, language_code="ru"),
                    User(user_id=34, language_code="ru"),
                    _make_promo(31, "TRIAL2PROMO", bonus_days=14),
                    _make_promo(32, "FREE_TOPUP", bonus_days=0, bonus_requires_payment=True),
                    _make_promo(33, "FREE_PREM_TOPUP", bonus_days=0, bonus_requires_payment=True),
                    _make_promo(34, "FREE_GIFT", bonus_days=0, bonus_requires_payment=True),
                    _make_promo(35, "FREE_SUB", bonus_days=0, bonus_requires_payment=True),
                    _make_promo(36, "FREE_TRAFFIC", bonus_days=0, bonus_requires_payment=True),
                    _make_promo(37, "FREE_PACK", bonus_days=0, bonus_requires_payment=True),
                ]
            )
            payments = [
                Payment(
                    payment_id=701,
                    user_id=30,
                    provider="promo",
                    funding_source="checkout_promo",
                    sale_mode="topup",
                    amount=0.0,
                    currency="RUB",
                    status="succeeded",
                    promo_code_id=32,
                ),
                Payment(
                    payment_id=702,
                    user_id=30,
                    provider="promo",
                    funding_source="checkout_promo",
                    sale_mode="premium_topup",
                    amount=0.0,
                    currency="RUB",
                    status="succeeded",
                    promo_code_id=33,
                ),
                Payment(
                    payment_id=703,
                    user_id=30,
                    provider="promo",
                    funding_source="checkout_promo",
                    sale_mode="subscription@pro|gift",
                    amount=0.0,
                    currency="RUB",
                    status="succeeded",
                    promo_code_id=34,
                ),
                Payment(
                    payment_id=704,
                    user_id=31,
                    provider="promo",
                    funding_source="checkout_promo",
                    sale_mode="topup@pro",
                    amount=0.0,
                    currency="RUB",
                    status="succeeded",
                    promo_code_id=32,
                ),
                Payment(
                    payment_id=705,
                    user_id=31,
                    provider="promo",
                    funding_source="checkout_promo",
                    sale_mode="premium_topup@pro",
                    amount=0.0,
                    currency="RUB",
                    status="succeeded",
                    promo_code_id=33,
                ),
                Payment(
                    payment_id=706,
                    user_id=31,
                    provider="promo",
                    funding_source="checkout_promo",
                    sale_mode="subscription|gift",
                    amount=0.0,
                    currency="RUB",
                    status="succeeded",
                    promo_code_id=34,
                ),
                Payment(
                    payment_id=707,
                    user_id=32,
                    provider="promo",
                    funding_source="checkout_promo",
                    sale_mode="subscription@pro",
                    amount=0.0,
                    currency="RUB",
                    status="succeeded",
                    promo_code_id=35,
                ),
                Payment(
                    payment_id=708,
                    user_id=33,
                    provider="promo",
                    funding_source="checkout_promo",
                    sale_mode="traffic",
                    amount=0.0,
                    currency="RUB",
                    status="succeeded",
                    promo_code_id=36,
                ),
                Payment(
                    payment_id=709,
                    user_id=34,
                    provider="promo",
                    funding_source="checkout_promo",
                    sale_mode="traffic_package@pack",
                    amount=0.0,
                    currency="RUB",
                    status="succeeded",
                    promo_code_id=37,
                ),
            ]
            session.add_all(payments)
            await session.flush()

            sub_trial_upgrade = _make_subscription(
                310,
                30,
                provider="promo",
                promo_code_id=None,
                start_date=t0,
                end_date=t0 + timedelta(days=30),
            )
            sub_no_start = _make_subscription(
                311,
                31,
                provider="promo",
                promo_code_id=None,
                start_date=None,
                end_date=t0 + timedelta(days=30),
            )
            sub_checkout_sub = _make_subscription(
                312,
                32,
                provider="promo",
                promo_code_id=None,
                start_date=t0,
                end_date=t0 + timedelta(days=30),
            )
            sub_checkout_traffic = _make_subscription(
                313,
                33,
                provider="promo",
                promo_code_id=None,
                start_date=t0,
                end_date=t0 + timedelta(days=30),
            )
            sub_checkout_pack = _make_subscription(
                314,
                34,
                provider="promo",
                promo_code_id=None,
                start_date=t0,
                end_date=t0 + timedelta(days=30),
            )
            session.add_all(
                [
                    sub_trial_upgrade,
                    sub_no_start,
                    sub_checkout_sub,
                    sub_checkout_traffic,
                    sub_checkout_pack,
                    PromoCodeActivation(
                        promo_code_id=31,
                        user_id=30,
                        activated_at=t0 + timedelta(days=2),
                        bonus_days=14,
                        granted_days=14,
                    ),
                    PromoCodeActivation(
                        promo_code_id=32,
                        user_id=30,
                        payment_id=701,
                        activated_at=t0 + timedelta(days=3),
                    ),
                    PromoCodeActivation(
                        promo_code_id=33,
                        user_id=30,
                        payment_id=702,
                        activated_at=t0 + timedelta(days=4),
                    ),
                    PromoCodeActivation(
                        promo_code_id=34,
                        user_id=30,
                        payment_id=703,
                        activated_at=t0 + timedelta(days=5),
                    ),
                    PromoCodeActivation(
                        promo_code_id=32,
                        user_id=31,
                        payment_id=704,
                        activated_at=t0 + timedelta(days=1),
                    ),
                    PromoCodeActivation(
                        promo_code_id=33,
                        user_id=31,
                        payment_id=705,
                        activated_at=t0 + timedelta(days=2),
                    ),
                    PromoCodeActivation(
                        promo_code_id=34,
                        user_id=31,
                        payment_id=706,
                        activated_at=t0 + timedelta(days=3),
                    ),
                    PromoCodeActivation(
                        promo_code_id=35,
                        user_id=32,
                        payment_id=707,
                        activated_at=t0 + timedelta(days=1),
                    ),
                    PromoCodeActivation(
                        promo_code_id=36,
                        user_id=33,
                        payment_id=708,
                        activated_at=t0 + timedelta(days=1),
                    ),
                    PromoCodeActivation(
                        promo_code_id=37,
                        user_id=34,
                        payment_id=709,
                        activated_at=t0 + timedelta(days=1),
                    ),
                ]
            )
            await session.commit()

            resolved = await resolve_subscription_promo_codes(
                session,
                [
                    sub_trial_upgrade,
                    sub_no_start,
                    sub_checkout_sub,
                    sub_checkout_traffic,
                    sub_checkout_pack,
                ],
            )
            assert resolved == {
                310: SubscriptionPromoInfo(promo_code_id=31, promo_code="TRIAL2PROMO"),
                312: SubscriptionPromoInfo(promo_code_id=35, promo_code="FREE_SUB"),
                313: SubscriptionPromoInfo(promo_code_id=36, promo_code="FREE_TRAFFIC"),
                314: SubscriptionPromoInfo(promo_code_id=37, promo_code="FREE_PACK"),
            }

    asyncio.run(run())


def test_admin_user_detail_route_returns_activation_promo_code() -> None:
    async def run() -> None:
        async with _sqlite_session() as (factory, session):
            now = datetime.now(UTC)
            session.add_all(
                [
                    User(
                        user_id=77,
                        telegram_id=77,
                        username="promo_user",
                        first_name="Promo",
                        language_code="ru",
                        panel_user_uuid="panel-77",
                        referral_code="REF77",
                        is_banned=False,
                    ),
                    _make_promo(40, "SPRING30", bonus_days=30),
                ]
            )
            sub = _make_subscription(
                401,
                77,
                provider="promo",
                promo_code_id=40,
                start_date=now - timedelta(days=1),
                end_date=now + timedelta(days=29),
                is_active=True,
            )
            session.add(sub)
            await session.commit()

            settings = SimpleNamespace(
                SUBSCRIPTION_MINI_APP_URL=None,
                PANEL_API_URL=None,
                PANEL_PUBLIC_URL=None,
                SUBSCRIPTION_GATEWAY_ENABLED=False,
                SUBSCRIPTION_LINK_MODE="panel",
                DEFAULT_CURRENCY_SYMBOL="RUB",
                tariffs_config=None,
                traffic_sale_mode=False,
                TRIAL_TRAFFIC_STRATEGY="NO_RESET",
                USER_TRAFFIC_STRATEGY="NO_RESET",
                USER_HWID_DEVICE_LIMIT=None,
            )
            request = SimpleNamespace(
                app={
                    "settings": settings,
                    "async_session_factory": factory,
                },
                match_info={"user_id": "77"},
            )

            with (
                patch.object(users_detail, "_require_admin_user_id", return_value=1),
                patch.object(users_detail, "has_user_relationships", AsyncMock(return_value=False)),
                patch.object(
                    users_detail.message_log_dal,
                    "count_user_message_logs",
                    AsyncMock(return_value=0),
                ),
                patch.object(
                    users_detail.partner_dal,
                    "get_client_with_profile_for_user",
                    AsyncMock(return_value=None),
                ),
                patch.object(users_detail, "_bulk_user_avatar_keys", AsyncMock(return_value={})),
                patch.object(users_detail, "user_can_choose_reward", AsyncMock(return_value=False)),
                patch.object(
                    users_detail,
                    "ensure_user_install_guide_share_url",
                    AsyncMock(return_value=None),
                ),
                patch.object(
                    users_detail.UserBalanceService,
                    "snapshot",
                    AsyncMock(
                        return_value={
                            "enabled": False,
                            "currency": "RUB",
                            "currency_scale": 2,
                            "amount_minor": 0,
                            "amount": "0.00",
                            "topup_min_amount": 100,
                            "topup_max_amount": 100000,
                            "topup_presets": [],
                            "sources": [],
                            "history": [],
                        }
                    ),
                ),
            ):
                response = await users_module.admin_user_detail_route(request)

            assert response.status == 200
            payload = json.loads(response.text or "{}")
            assert payload["active_subscription"]["provider"] == "promo"
            assert payload["active_subscription"]["promo_code_id"] == 40
            assert payload["active_subscription"]["promo_code"] == "SPRING30"
            assert payload["subscriptions"][0]["promo_code"] == "SPRING30"

    asyncio.run(run())


def test_resolve_returns_empty_without_querying_for_non_promo_subscriptions() -> None:
    async def run() -> None:
        session = AsyncMock(spec=AsyncSession)
        sub = SimpleNamespace(
            subscription_id=1,
            user_id=1,
            provider="yookassa",
            promo_code_id=10,
        )
        assert await resolve_subscription_promo_codes(session, [sub]) == {}
        session.execute.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("provider", ["", None, "admin", "offline", "trial"])
def test_non_promo_providers_skip_resolution(provider: str | None) -> None:
    async def run() -> None:
        session = AsyncMock(spec=AsyncSession)
        sub = SimpleNamespace(subscription_id=1, user_id=1, provider=provider, promo_code_id=5)
        assert await resolve_subscription_promo_code(session, sub) is None
        session.execute.assert_not_awaited()

    asyncio.run(run())


def test_merge_and_fulfillment_snapshot_preserve_subscription_promo_code_id() -> None:
    assert "promo_code_id" in _SUBSCRIPTION_SNAPSHOT_FIELDS
    assert "promo_code_id" in _INTEGER_FIELDS

    now = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
    source = _make_subscription(
        501,
        100,
        provider="promo",
        promo_code_id=42,
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=30),
    )
    source.tariff_key = "standard"
    source.tier_baseline_bytes = 100 * 1024**3
    target = _make_subscription(
        502,
        101,
        provider="trial",
        promo_code_id=None,
        start_date=now - timedelta(days=2),
        end_date=now + timedelta(days=3),
    )
    target.status_from_panel = "TRIAL"
    merge_subscription_state(
        source,
        target,
        now=now,
        source_has_recurring=False,
        target_has_recurring=False,
    )
    assert target.provider == "promo"
    assert target.promo_code_id == 42

    paid_source = _make_subscription(
        503,
        102,
        provider="yookassa",
        promo_code_id=None,
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=30),
    )
    paid_source.status_from_panel = "ACTIVE"
    merge_subscription_state(
        paid_source,
        target,
        now=now,
        source_has_recurring=False,
        target_has_recurring=False,
    )
    assert target.provider == "yookassa"
    assert target.promo_code_id is None


def test_suspension_route_preserves_activation_promo_code_on_resume() -> None:
    async def run() -> None:
        async with _sqlite_session() as (factory, session):
            now = datetime.now(UTC)
            session.add_all(
                [
                    User(user_id=88, language_code="ru", panel_user_uuid="panel-88"),
                    _make_promo(55, "RESUME14", bonus_days=14),
                ]
            )
            sub = _make_subscription(
                601,
                88,
                provider="promo",
                promo_code_id=55,
                start_date=now - timedelta(days=1),
                end_date=now + timedelta(days=13),
                is_active=True,
            )
            session.add(sub)
            await session.commit()

            request = SimpleNamespace(
                app={"settings": SimpleNamespace(), "async_session_factory": factory},
                match_info={"user_id": "88"},
            )
            body = SimpleNamespace(subscription_id=601, suspended=False)
            with (
                patch.object(users_suspension, "_require_admin_user_id", return_value=1),
                patch.object(users_suspension, "parse_body_or_400", AsyncMock(return_value=body)),
                patch.object(
                    users_suspension, "user_panel_service", return_value=SimpleNamespace()
                ),
                patch.object(
                    users_suspension,
                    "set_subscription_suspended",
                    AsyncMock(return_value=sub),
                ),
            ):
                response = await users_suspension.admin_user_subscription_suspension_route(request)

            assert response.status == 200
            payload = json.loads(response.text or "{}")
            assert payload["subscription"]["provider"] == "promo"
            assert payload["subscription"]["promo_code_id"] == 55
            assert payload["subscription"]["promo_code"] == "RESUME14"

    asyncio.run(run())
