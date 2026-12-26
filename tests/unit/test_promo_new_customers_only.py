from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl.schemas import PromoCreateBody, PromoUpdateBody
from bot.app.web.webapp.billing_checkout_context import apply_checkout_promo_context
from bot.infra.promo_policies import PromoRedemptionContext, evaluate_promo_redemption
from bot.middlewares.i18n import JsonI18n
from bot.payment_providers.base import WebAppPaymentContext
from bot.payment_providers.shared.common import create_webapp_payment_record
from bot.services.checkout_promos import (
    checkout_promo_payment_fields,
    resolve_checkout_promo,
    subscription_checkout_promo_allowed,
)
from bot.services.partner_checkout_promos import eligible_partner_code
from bot.services.payment_promo import consume_payment_promo, load_payment_promo_effects
from bot.services.promo_code_service import (
    PROMO_STATUS_REQUIRES_CHECKOUT,
    PROMO_STATUS_STANDALONE,
    PROMO_STATUS_UNAVAILABLE,
    PromoCodeService,
)
from bot.services.promo_effects import PromoEffects
from bot.services.subscription_service import SubscriptionService
from config.settings import Settings
from db.base import Base
from db.dal import promo_code_dal, user_dal
from db.dal.promo_usage_dal import new_customer_redemption_allowed
from db.migrator.chain_0165_promo_new_customers_only import CHAIN_0165_PROMO_NEW_CUSTOMERS_ONLY
from db.models import (
    Payment,
    PromoCode,
    Subscription,
    User,
)
from db.partner_models import PartnerClient, PartnerProfile


async def _with_db(
    scenario: Callable[[AsyncSession, PromoCode], Awaitable[None]],
    *,
    discount_percent: float | None = 20,
    bonus_days: int = 0,
    new_customers_only: bool = True,
    min_subscription_days: int | None = None,
) -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            session.add_all([User(user_id=101), User(user_id=102)])
            promo = PromoCode(
                code="WELCOME20",
                bonus_days=bonus_days,
                discount_percent=discount_percent,
                new_customers_only=new_customers_only,
                min_subscription_days=min_subscription_days,
                max_activations=20,
                max_uses_per_user=1,
            )
            session.add(promo)
            await session.flush()
            await scenario(session, promo)
    finally:
        await engine.dispose()


def _i18n_stub() -> SimpleNamespace:
    return SimpleNamespace(
        gettext=lambda lang, key, **kw: f"{lang}:{key}" + (f":{kw}" if kw else ""),
    )


def test_new_customer_allowed_and_non_purchase_history_does_not_disqualify() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        now = datetime.now(UTC)
        # Balance deposits, canceled/failed payments, free trials, referral/admin/gift
        # subscriptions must not turn a new user into an existing customer.
        session.add_all(
            [
                Payment(
                    user_id=101,
                    provider="yookassa",
                    amount=500,
                    currency="RUB",
                    status="succeeded",
                    sale_mode="balance_topup",
                ),
                Payment(
                    user_id=101,
                    provider="yookassa",
                    amount=500,
                    currency="RUB",
                    status="succeeded_pending_finalization",
                    sale_mode="balance_topup",
                ),
                Payment(
                    user_id=101,
                    provider="yookassa",
                    amount=500,
                    currency="RUB",
                    status="succeeded_pending_review",
                    sale_mode="balance_topup",
                ),
                Payment(
                    user_id=101,
                    provider="yookassa",
                    amount=290,
                    currency="RUB",
                    status="canceled",
                    sale_mode="subscription",
                ),
                Payment(
                    user_id=101,
                    provider="yookassa",
                    amount=290,
                    currency="RUB",
                    status="failed",
                    sale_mode="subscription",
                ),
                Subscription(
                    user_id=101,
                    panel_user_uuid="panel-trial",
                    end_date=now + timedelta(days=3),
                    provider="trial",
                    status_from_panel="TRIAL",
                    is_active=True,
                ),
                Subscription(
                    user_id=101,
                    panel_user_uuid="panel-ref",
                    end_date=now - timedelta(days=1),
                    provider="referral",
                    status_from_panel="EXPIRED",
                    is_active=False,
                ),
                Subscription(
                    user_id=101,
                    panel_user_uuid="panel-gift",
                    end_date=now + timedelta(days=5),
                    provider="gift",
                    status_from_panel="ACTIVE",
                    is_active=True,
                ),
                Subscription(
                    user_id=101,
                    panel_user_uuid="panel-bonus",
                    end_date=now + timedelta(days=5),
                    provider="bonus",
                    status_from_panel="ACTIVE",
                    is_active=True,
                ),
                Subscription(
                    user_id=101,
                    panel_user_uuid="panel-admin",
                    end_date=now + timedelta(days=5),
                    provider="admin",
                    status_from_panel="ACTIVE",
                    is_active=True,
                ),
            ]
        )
        await session.flush()

        assert await new_customer_redemption_allowed(
            session, 101, promo_code_id=promo.promo_code_id
        )
        decision = await evaluate_promo_redemption(
            PromoRedemptionContext(
                session=session,
                user_id=101,
                promo_model=promo,
                effects=PromoEffects.from_model(promo),
                sale_mode_base="subscription",
            )
        )
        assert decision.allowed

    asyncio.run(_with_db(run))


@pytest.mark.parametrize(
    "payment_kwargs",
    [
        {"provider": "yookassa", "amount": 290, "status": "succeeded", "sale_mode": "subscription"},
        {
            "provider": "yookassa",
            "amount": 290,
            "status": "succeeded_pending_finalization",
            "sale_mode": "subscription",
        },
        {
            "provider": "yookassa",
            "amount": 290,
            "status": "succeeded_pending_review",
            "sale_mode": "subscription",
        },
        {"provider": "yookassa", "amount": 290, "status": "refunded", "sale_mode": "subscription"},
        {"provider": "yookassa", "amount": 290, "status": "reversed", "sale_mode": "subscription"},
        {"provider": "offline", "amount": 290, "status": "succeeded", "sale_mode": "subscription"},
        {
            "provider": "balance",
            "funding_source": "internal_user_balance",
            "amount": 0,
            "checkout_total_amount": 290,
            "status": "succeeded",
            "sale_mode": "subscription",
        },
        {
            "provider": "user_balance",
            "funding_source": "internal_user_balance",
            "amount": 0,
            "checkout_total_amount": 290,
            "status": "succeeded_pending_finalization",
            "sale_mode": "subscription",
        },
        {
            "provider": "partner_balance",
            "funding_source": "internal_partner_balance",
            "amount": 0,
            "checkout_total_amount": 290,
            "status": "succeeded",
            "sale_mode": "subscription",
        },
        {
            "provider": "partner_balance",
            "funding_source": "internal_partner_balance",
            "amount": 0,
            "checkout_total_amount": 290,
            "status": "succeeded_pending_finalization",
            "sale_mode": "subscription",
        },
        {
            "provider": "promo",
            "funding_source": "checkout_promo",
            "amount": 0,
            "status": "succeeded",
            "sale_mode": "subscription",
        },
        {
            "provider": "promo",
            "funding_source": "checkout_promo",
            "amount": 0,
            "status": "succeeded_pending_finalization",
            "sale_mode": "subscription",
        },
    ],
)
def test_existing_customer_with_prior_payment_is_rejected(
    payment_kwargs: dict[str, object],
) -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        session.add(Payment(user_id=101, currency="RUB", **payment_kwargs))
        await session.flush()

        assert not await new_customer_redemption_allowed(
            session, 101, promo_code_id=promo.promo_code_id
        )
        assert await new_customer_redemption_allowed(
            session, 102, promo_code_id=promo.promo_code_id
        )
        decision = await evaluate_promo_redemption(
            PromoRedemptionContext(
                session=session,
                user_id=101,
                promo_model=promo,
                effects=PromoEffects.from_model(promo),
                sale_mode_base="subscription",
            )
        )
        assert not decision.allowed
        assert decision.reason_key == "promo_code_new_customers_only"

    asyncio.run(_with_db(run))


@pytest.mark.parametrize("provider", ["yookassa", "bedolaga", "remnashop", "tribute", "offline"])
def test_existing_customer_with_paid_subscription_without_payment_row_is_rejected(
    provider: str,
) -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        session.add(
            Subscription(
                user_id=101,
                panel_user_uuid=f"panel-{provider}",
                end_date=datetime.now(UTC) - timedelta(days=10),
                provider=provider,
                status_from_panel="EXPIRED",
                is_active=False,
            )
        )
        await session.flush()

        assert not await new_customer_redemption_allowed(
            session, 101, promo_code_id=promo.promo_code_id
        )

    asyncio.run(_with_db(run))


def test_pending_new_customer_invoice_blocks_second_code_until_canceled() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        second = PromoCode(
            code="WELCOME30",
            bonus_days=0,
            discount_percent=30,
            new_customers_only=True,
            max_activations=20,
            max_uses_per_user=1,
        )
        session.add(second)
        await session.flush()

        pending = Payment(
            user_id=101,
            provider="yookassa",
            amount=80,
            currency="RUB",
            status="pending",
            promo_code_id=promo.promo_code_id,
            promo_new_customers_only=True,
            sale_mode="subscription",
        )
        session.add(pending)
        await session.flush()

        assert not await new_customer_redemption_allowed(
            session, 101, promo_code_id=second.promo_code_id
        )
        pending.status = "canceled"
        await session.flush()
        assert await new_customer_redemption_allowed(
            session, 101, promo_code_id=second.promo_code_id
        )

    asyncio.run(_with_db(run))


def test_cryptopay_active_invoice_blocks_second_new_customer_promo() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        p = Payment(user_id=101, provider="cryptopay", amount=80, currency="RUB", status="active")
        p.promo_code_id, p.promo_new_customers_only = promo.promo_code_id, True
        session.add(p)
        await session.flush()
        assert not await new_customer_redemption_allowed(session, 101, promo_code_id=999)
        code_id = int(promo.promo_code_id)
        assert await promo_code_dal.user_has_pending_payment_with_promo(session, 101, code_id)
        assert await promo_code_dal.count_pending_payments_with_promo(session, code_id) == 1
        p.status = "expired"
        await session.flush()
        assert await new_customer_redemption_allowed(session, 101, promo_code_id=999)
        assert not await promo_code_dal.user_has_pending_payment_with_promo(session, 101, code_id)
        assert await promo_code_dal.count_pending_payments_with_promo(session, code_id) == 0

    asyncio.run(_with_db(run))


def test_new_customer_and_partner_first_purchase_promos_are_symmetric() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        client = PartnerClient(partner_id=1, client_user_id=101, source="partner_telegram_link")
        client.public_client_id, client.public_label_snapshot = "101", "101"
        client.eligible_from = datetime.now(UTC) - timedelta(days=1)
        offer = PromoCode(code="P20", partner_id=1, partner_enabled=True, bonus_days=0)
        offer.discount_percent, offer.max_activations = 20, 20
        p = Payment(user_id=101, provider="cryptopay", amount=0, currency="RUB", status="active")
        p.promo_code_id, p.promo_new_customers_only = promo.promo_code_id, True
        profile = PartnerProfile(partner_id=1, partner_code="P1", display_label_snapshot="P1")
        session.add_all([profile, client, offer, p])
        await session.flush()
        assert await session.scalar(eligible_partner_code(101)) is None

        p.status = "succeeded"
        await session.flush()
        assert await session.scalar(eligible_partner_code(101)) is None

        p.promo_new_customers_only, p.funding_source = False, "checkout_promo"
        await session.flush()
        assert await session.scalar(eligible_partner_code(101)) is None

        p.status, p.funding_source, p.partner_first_purchase_promo = "active", "external", True
        await session.flush()
        pid = int(promo.promo_code_id)
        assert not await new_customer_redemption_allowed(session, 101, promo_code_id=pid)
        assert await session.scalar(eligible_partner_code(101)) is None

        p.status = "canceled"
        await session.flush()
        assert await session.scalar(eligible_partner_code(101)) == "P20"
        assert await new_customer_redemption_allowed(session, 101, promo_code_id=pid)

    asyncio.run(_with_db(run))


def test_checkout_flow_snapshots_flag_and_fulfills_frozen_invoice() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        settings = Settings.model_construct(DEFAULT_LANGUAGE="en")
        quote, error = await resolve_checkout_promo(
            session=session,
            settings=settings,
            user_id=101,
            sale_mode="subscription",
            payment_units=1,
            traffic_gb=None,
            method="qa",
            base_amount=100,
            base_stars=None,
            code_input=promo.code,
            lock_for_checkout=True,
        )
        assert error is None and quote is not None
        assert checkout_promo_payment_fields(quote)["promo_new_customers_only"] is True

        ctx = apply_checkout_promo_context(
            WebAppPaymentContext(
                request=None,
                session=session,
                user_id=101,
                method="qa",
                months=1,
                price=100,
                stars_price=None,
                description="First subscription",
                sale_mode="subscription",
            ),
            price=quote.effective_amount,
            stars_price=None,
            promo_code_id=quote.promo_code_id,
            promo_result=quote,
        )
        payment = await create_webapp_payment_record(
            ctx,
            amount=ctx.price,
            currency="RUB",
            status="succeeded",
            provider="qa",
        )
        await session.refresh(payment)
        assert payment.promo_new_customers_only is True

        # Even after a paid subscription row is created for the user, the frozen
        # invoice keeps its quoted promo on fulfillment and webhook replay.
        session.add(
            Subscription(
                user_id=101,
                panel_user_uuid="panel-paid",
                end_date=datetime.now(UTC) + timedelta(days=30),
                provider="qa",
                status_from_panel="ACTIVE",
                is_active=True,
            )
        )
        await session.flush()

        loaded_model, loaded_effects = await load_payment_promo_effects(session, payment)
        assert loaded_model is not None and loaded_effects is not None
        assert loaded_effects.new_customers_only is True
        assert await consume_payment_promo(
            session=session,
            user_id=101,
            promo_model=loaded_model,
            effects=loaded_effects,
            payment_id=int(payment.payment_id),
            payment=payment,
            sale_mode_base="subscription",
            months=1,
            traffic_gb=None,
        )

    asyncio.run(_with_db(run))


def test_resolve_checkout_promo_denies_existing_customer_without_period_mismatch_preview() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        session.add(
            Payment(
                user_id=101,
                provider="yookassa",
                amount=290,
                currency="RUB",
                status="succeeded",
                sale_mode="subscription",
            )
        )
        await session.flush()

        settings = Settings.model_construct(DEFAULT_LANGUAGE="en")
        with patch("bot.middlewares.i18n.get_i18n_instance", return_value=_i18n_stub()):
            quote, error = await resolve_checkout_promo(
                session=session,
                settings=settings,
                user_id=101,
                sale_mode="subscription",
                payment_units=1,
                traffic_gb=None,
                method="qa",
                base_amount=100,
                base_stars=None,
                code_input=promo.code,
                preview_subscription_period=True,
            )
        assert quote is None and error is not None
        assert error.code == "promo_code_new_customers_only"
        assert error.message == "en:promo_code_new_customers_only"
        assert error.period_mismatch is None

        assert not await subscription_checkout_promo_allowed(
            session=session,
            settings=settings,
            user_id=101,
            promo=promo,
            tariff_key=None,
            duration_days=90,
            months=3,
        )
        assert await subscription_checkout_promo_allowed(
            session=session,
            settings=settings,
            user_id=102,
            promo=promo,
            tariff_key=None,
            duration_days=90,
            months=3,
        )

    asyncio.run(_with_db(run, min_subscription_days=90))


@pytest.mark.parametrize(
    "discount_percent,bonus_days,expected_new_status",
    [
        (20, 0, PROMO_STATUS_REQUIRES_CHECKOUT),
        (None, 7, PROMO_STATUS_STANDALONE),
    ],
)
def test_promo_code_service_status_and_apply_reject_existing_customer(
    discount_percent: float | None,
    bonus_days: int,
    expected_new_status: str,
) -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        session.add(
            Payment(
                user_id=101,
                provider="yookassa",
                amount=290,
                currency="RUB",
                status="succeeded",
                sale_mode="subscription",
            )
        )
        await session.flush()

        settings = Settings.model_construct(
            DEFAULT_LANGUAGE="ru",
            BRUTE_FORCE_MAX_FAILURES=5,
            BRUTE_FORCE_WINDOW_SECONDS=60,
            BRUTE_FORCE_LOCK_SECONDS=60,
            MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
        )
        service = PromoCodeService(
            settings=settings,
            subscription_service=cast(
                SubscriptionService,
                SimpleNamespace(
                    extend_active_subscription_days=AsyncMock(
                        return_value=datetime.now(UTC) + timedelta(days=7)
                    )
                ),
            ),
            bot=None,
            i18n=cast(JsonI18n, _i18n_stub()),
        )

        # Existing customer: unavailable status + clear localized error, no throttle failure.
        existing_status = await service.get_promo_code_status(session, 101, promo.code, "ru")
        assert existing_status.status == PROMO_STATUS_UNAVAILABLE
        assert existing_status.message == "ru:promo_code_new_customers_only"
        applied_ok, applied_result = await service.apply_promo_code(session, 101, promo.code, "ru")
        assert not applied_ok
        assert applied_result == "ru:promo_code_new_customers_only"

        # New customer: allowed.
        new_status = await service.get_promo_code_status(session, 102, promo.code, "ru")
        assert new_status.status == expected_new_status
        new_ok, _ = await service.apply_promo_code(session, 102, promo.code, "ru")
        assert new_ok

    asyncio.run(_with_db(run, discount_percent=discount_percent, bonus_days=bonus_days))


def test_resolve_checkout_promo_locks_user_before_promo_code() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        settings = Settings.model_construct(DEFAULT_LANGUAGE="en")
        events: list[tuple[str, object]] = []
        orig_lock_user = user_dal.lock_user_by_id
        orig_get_by_code = promo_code_dal.get_active_promo_code_by_code_str
        orig_get_by_id = promo_code_dal.get_promo_code_by_id

        async def traced_lock_user(
            s: AsyncSession, uid: int, *, with_suspension: bool = False
        ) -> User | None:
            events.append(("lock_user", uid))
            return await orig_lock_user(s, uid, with_suspension=with_suspension)

        async def traced_get_by_code(
            s: AsyncSession,
            code_str: str,
            *,
            preserve_case: bool = False,
            for_update: bool = False,
        ) -> PromoCode | None:
            events.append(("promo_by_code", for_update))
            return await orig_get_by_code(
                s, code_str, preserve_case=preserve_case, for_update=for_update
            )

        async def traced_get_by_id(
            s: AsyncSession,
            pid: int,
            *,
            for_update: bool = False,
        ) -> PromoCode | None:
            events.append(("promo_by_id", for_update))
            return await orig_get_by_id(s, pid, for_update=for_update)

        with (
            patch.object(user_dal, "lock_user_by_id", side_effect=traced_lock_user),
            patch.object(
                promo_code_dal,
                "get_active_promo_code_by_code_str",
                side_effect=traced_get_by_code,
            ),
            patch.object(promo_code_dal, "get_promo_code_by_id", side_effect=traced_get_by_id),
        ):
            quote, error = await resolve_checkout_promo(
                session=session,
                settings=settings,
                user_id=101,
                sale_mode="subscription",
                payment_units=1,
                traffic_gb=None,
                method="qa",
                base_amount=100,
                base_stars=None,
                code_input=promo.code,
                lock_for_checkout=True,
            )
            assert error is None and quote is not None
            assert events == [("lock_user", 101), ("promo_by_code", True)]

            events.clear()
            quote, error = await resolve_checkout_promo(
                session=session,
                settings=settings,
                user_id=101,
                sale_mode="subscription",
                payment_units=1,
                traffic_gb=None,
                method="qa",
                base_amount=100,
                base_stars=None,
                promo_code_id=int(promo.promo_code_id),
                lock_for_checkout=True,
            )
            assert error is None and quote is not None
            assert events == [("lock_user", 101), ("promo_by_id", True)]

            events.clear()
            quote, error = await resolve_checkout_promo(
                session=session,
                settings=settings,
                user_id=101,
                sale_mode="subscription",
                payment_units=1,
                traffic_gb=None,
                method="qa",
                base_amount=100,
                base_stars=None,
                code_input=promo.code,
                lock_for_checkout=False,
            )
            assert error is None and quote is not None
            assert events == [("promo_by_code", False)]

    asyncio.run(_with_db(run))


@pytest.mark.parametrize(
    "discount_percent,bonus_days",
    [
        (20, 0),
        (None, 7),
    ],
)
def test_apply_promo_code_locks_user_before_promo_code(
    discount_percent: float | None,
    bonus_days: int,
) -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        settings = Settings.model_construct(
            DEFAULT_LANGUAGE="ru",
            BRUTE_FORCE_MAX_FAILURES=5,
            BRUTE_FORCE_WINDOW_SECONDS=60,
            BRUTE_FORCE_LOCK_SECONDS=60,
            MIGRATION_REMNASHOP_PROMO_CODE_COMPAT_ENABLED=False,
        )
        service = PromoCodeService(
            settings=settings,
            subscription_service=cast(
                SubscriptionService,
                SimpleNamespace(
                    extend_active_subscription_days=AsyncMock(
                        return_value=datetime.now(UTC) + timedelta(days=7)
                    )
                ),
            ),
            bot=None,
            i18n=cast(JsonI18n, _i18n_stub()),
        )
        events: list[tuple[str, object]] = []
        orig_lock_user = user_dal.lock_user_by_id
        orig_get_by_code = promo_code_dal.get_active_promo_code_by_code_str

        async def traced_lock_user(
            s: AsyncSession, uid: int, *, with_suspension: bool = False
        ) -> User | None:
            events.append(("lock_user", uid))
            return await orig_lock_user(s, uid, with_suspension=with_suspension)

        async def traced_get_by_code(
            s: AsyncSession,
            code_str: str,
            *,
            preserve_case: bool = False,
            for_update: bool = False,
        ) -> PromoCode | None:
            events.append(("promo_by_code", for_update))
            return await orig_get_by_code(
                s, code_str, preserve_case=preserve_case, for_update=for_update
            )

        with (
            patch.object(user_dal, "lock_user_by_id", side_effect=traced_lock_user),
            patch.object(
                promo_code_dal,
                "get_active_promo_code_by_code_str",
                side_effect=traced_get_by_code,
            ),
        ):
            applied_ok, _ = await service.apply_promo_code(session, 102, promo.code, "ru")

        assert applied_ok
        assert events[:2] == [("lock_user", 102), ("promo_by_code", True)]

    asyncio.run(_with_db(run, discount_percent=discount_percent, bonus_days=bonus_days))


def test_schema_validation_for_new_customers_only_combinations() -> None:
    # Allowed: checkout discount, instant bonus days, personal balance credit.
    assert PromoCreateBody(
        discount_percent=15, new_customers_only=True, max_activations=10
    ).new_customers_only
    assert PromoCreateBody(
        bonus_days=7, new_customers_only=True, max_activations=10
    ).new_customers_only
    assert PromoCreateBody(
        balance_amount_minor=5000, new_customers_only=True, max_activations=10
    ).new_customers_only

    # Disallowed: repeat purchases with new_customers_only.
    for maximum in (2, None):
        with pytest.raises(ValueError, match="new_customers_only_single_use"):
            PromoCreateBody.model_validate(
                {
                    "discount_percent": 15,
                    "new_customers_only": True,
                    "max_uses_per_user": maximum,
                    "max_activations": 10,
                }
            )

    # Disallowed: tariff upgrade requires an active paid subscription.
    with pytest.raises(ValueError, match="promo_tariff_exclusive"):
        PromoCreateBody.model_validate(
            {
                "target_tariff_key": "pro",
                "new_customers_only": True,
                "max_activations": 10,
            }
        )

    assert "new_customers_only" not in PromoUpdateBody().model_fields_set
    assert PromoUpdateBody(new_customers_only=True).new_customers_only is True


def test_migration_0165_adds_columns_idempotently() -> None:
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE promo_codes (promo_code_id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE payments (payment_id INTEGER PRIMARY KEY)"))
        connection.execute(text("INSERT INTO promo_codes VALUES (1)"))
        connection.execute(text("INSERT INTO payments VALUES (1)"))
        migration = CHAIN_0165_PROMO_NEW_CUSTOMERS_ONLY[0]
        migration.upgrade(connection)
        assert connection.scalar(text("SELECT new_customers_only FROM promo_codes")) == 0
        assert connection.scalar(text("SELECT promo_new_customers_only FROM payments")) == 0
        connection.execute(text("UPDATE promo_codes SET new_customers_only = TRUE"))
        migration.upgrade(connection)
        assert connection.scalar(text("SELECT new_customers_only FROM promo_codes")) == 1
        inspector = inspect(connection)
        assert "new_customers_only" in {c["name"] for c in inspector.get_columns("promo_codes")}
        assert "promo_new_customers_only" in {c["name"] for c in inspector.get_columns("payments")}
    engine.dispose()
