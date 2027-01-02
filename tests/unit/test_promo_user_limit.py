from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.app.web.admin_api_impl.schemas import PromoCreateBody, PromoUpdateBody
from bot.app.web.webapp.billing_checkout_adjustments import _resolve_checkout_promo
from bot.app.web.webapp.billing_checkout_context import apply_checkout_promo_context
from bot.infra.promo_policies import PromoRedemptionContext, evaluate_promo_redemption
from bot.payment_providers.base import WebAppPaymentContext
from bot.payment_providers.shared.common import create_webapp_payment_record
from bot.services.payment_promo import consume_payment_promo, load_payment_promo_effects
from bot.services.promo_effects import PromoEffects
from config.settings import Settings
from db.advertising_models import (
    AdOfferActivation,
    AdPromoBinding,
    AdPurchaseAttribution,
    AdTouchpoint,
)
from db.dal import promo_code_dal
from db.dal.promo_usage_dal import PromoUserLimit
from db.models import AdCampaign, Payment, PromoCode, PromoCodeActivation, User


async def _store(
    maximum: int | None, scenario: Callable[[AsyncSession, PromoCode], Awaitable[None]]
) -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda sync: User.metadata.create_all(
                sync,
                tables=[
                    User.__table__,
                    AdCampaign.__table__,
                    PromoCode.__table__,
                    AdPromoBinding.__table__,
                    AdTouchpoint.__table__,
                    Payment.__table__,
                    AdPurchaseAttribution.__table__,
                    PromoCodeActivation.__table__,
                    AdOfferActivation.__table__,
                ],
            )
        )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            session.add_all([User(user_id=101), User(user_id=102)])
            promo = PromoCode(
                code="SYNTHETIC_LIMIT",
                bonus_days=0,
                discount_percent=20,
                max_activations=20,
                max_uses_per_user=maximum,
            )
            session.add(promo)
            await session.flush()
            await scenario(session, promo)
    finally:
        await engine.dispose()


@pytest.mark.parametrize("maximum,accepted", [(1, 1), (2, 2), (3, 3), (None, 5)])
def test_per_person_limit_and_payment_replay(maximum: int | None, accepted: int) -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        rows = []
        for payment_id in range(1, 6):
            activation = await promo_code_dal.consume_promo_activation(
                session, promo.promo_code_id, 101, payment_id=payment_id
            )
            if activation is not None:
                rows.append(activation)
        assert len(rows) == accepted
        assert not rows[0].is_repeat_use
        assert all(row.is_repeat_use and not row.is_manual_override for row in rows[1:])
        replay = await promo_code_dal.consume_promo_activation(
            session, promo.promo_code_id, 101, payment_id=1
        )
        assert replay is not None and replay.activation_id == rows[0].activation_id
        assert (
            await session.scalar(select(func.count(PromoCodeActivation.activation_id))) == accepted
        )
        await session.refresh(promo)
        assert promo.current_activations == accepted
        assert (
            await promo_code_dal.consume_promo_activation(
                session, promo.promo_code_id, 102, payment_id=99
            )
            is not None
        )

    asyncio.run(_store(maximum, run))


def test_paid_invoice_retains_its_user_limit_after_admin_edit() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        assert await promo_code_dal.consume_promo_activation(session, promo.promo_code_id, 101, 1)
        promo.max_uses_per_user = 1
        await session.flush()
        assert await promo_code_dal.consume_promo_activation(
            session, promo.promo_code_id, 101, 2, user_limit=PromoUserLimit(2)
        )
        assert (
            await promo_code_dal.consume_promo_activation(session, promo.promo_code_id, 101, 3)
            is None
        )

    asyncio.run(_store(2, run))


def test_repeat_allowance_preserves_pending_payment_reservation() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        assert await promo_code_dal.consume_promo_activation(session, promo.promo_code_id, 101, 1)
        pending = Payment(
            user_id=101,
            amount=100,
            currency="RUB",
            provider="synthetic",
            status="pending_synthetic",
            promo_code_id=promo.promo_code_id,
        )
        session.add(pending)
        await session.flush()
        context = PromoRedemptionContext(
            session=session,
            user_id=101,
            promo_model=promo,
            effects=PromoEffects.from_model(promo),
            sale_mode_base="subscription",
        )
        assert (
            await evaluate_promo_redemption(context)
        ).reason_key == "promo_code_pending_payment_exists"
        pending.status = "canceled"
        await session.flush()
        assert (await evaluate_promo_redemption(context)).allowed

    asyncio.run(_store(2, run))


@pytest.mark.parametrize("maximum", [0, -1, True, 1.5, "2", 2147483648])
def test_admin_rejects_invalid_user_limit(maximum: object) -> None:
    with pytest.raises(ValueError):
        PromoCreateBody.model_validate(
            {"bonus_days": 1, "max_activations": 20, "max_uses_per_user": maximum}
        )
    with pytest.raises(ValueError):
        PromoUpdateBody.model_validate({"max_uses_per_user": maximum})


def test_admin_default_and_explicit_unlimited_are_distinct() -> None:
    assert PromoCreateBody(bonus_days=1, max_activations=20).max_uses_per_user == 1
    assert (
        PromoCreateBody(
            discount_percent=10, max_activations=20, max_uses_per_user=None
        ).max_uses_per_user
        is None
    )
    assert "max_uses_per_user" not in PromoUpdateBody().model_fields_set
    assert "max_uses_per_user" in PromoUpdateBody(max_uses_per_user=None).model_fields_set


@pytest.mark.parametrize("maximum", [2, None])
@pytest.mark.parametrize(
    "effect",
    [
        {"bonus_days": 7},
        {"regular_traffic_gb": 5},
        {"premium_traffic_gb": 2},
        {"balance_amount_minor": 500},
        {"discount_percent": 100},
        {"target_tariff_key": "plus"},
    ],
)
def test_free_grants_are_never_repeatable(maximum: int | None, effect: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="repeat_requires_paid_purchase"):
        PromoCreateBody.model_validate(
            {**effect, "max_activations": 20, "max_uses_per_user": maximum}
        )


def test_standalone_grant_cannot_repeat_even_if_stored_limit_is_unlimited() -> None:
    async def run(session: AsyncSession, promo: PromoCode) -> None:
        promo.discount_percent = None
        promo.bonus_days = 7
        await session.flush()
        assert await promo_code_dal.consume_promo_activation(session, promo.promo_code_id, 101)
        assert (
            await promo_code_dal.consume_promo_activation(session, promo.promo_code_id, 101) is None
        )
        await session.refresh(promo)
        assert promo.current_activations == 1

    asyncio.run(_store(None, run))


@pytest.mark.parametrize("maximum", [1, 2, None])
def test_mini_app_repeat_checkout_and_payment_replay(maximum: int | None) -> None:
    """Run the Mini App quote, invoice, and fulfillment against the same database."""

    async def run(session: AsyncSession, promo: PromoCode) -> None:
        settings = Settings.model_construct()
        ctx = WebAppPaymentContext(
            request=None,
            session=session,
            user_id=101,
            method="qa",
            months=1,
            price=100,
            stars_price=None,
            description="Monthly subscription",
            sale_mode="subscription",
        )
        accepted = maximum or 3
        payments: list[Payment] = []
        for i in range(accepted + int(maximum is not None)):
            quote, error = await _resolve_checkout_promo(
                session=session,
                settings=settings,
                user_id=101,
                sale_mode=ctx.sale_mode,
                payment_units=1,
                traffic_gb=None,
                method=ctx.method,
                base_amount=100,
                base_stars=None,
                code_input=promo.code,
                lock_for_checkout=True,
            )
            if i == accepted:
                assert quote is None and error and error.code == "promo_code_already_used_by_user"
                break
            assert error is None and quote is not None and quote.effective_amount == 80
            checkout = apply_checkout_promo_context(
                ctx,
                price=quote.effective_amount,
                stars_price=None,
                promo_code_id=quote.promo_code_id,
                promo_result=quote,
            )
            payment = await create_webapp_payment_record(
                checkout,
                amount=checkout.price,
                currency="RUB",
                status="succeeded",
                provider="qa",
            )
            await session.refresh(payment)
            assert payment.promo_max_uses_per_user == maximum
            assert payment.amount == 80
            payments.append(payment)
            if i == 1:
                promo.max_uses_per_user = 1
                await session.flush()
            await redeem(session, payment)
            promo.max_uses_per_user = maximum
            await session.flush()
        await redeem(session, payments[0])
        await session.refresh(promo)
        assert promo.current_activations == accepted
        assert (
            await session.scalar(select(func.count(PromoCodeActivation.activation_id))) == accepted
        )

    async def redeem(session: AsyncSession, payment: Payment) -> None:
        model, effects = await load_payment_promo_effects(session, payment)
        assert model is not None and effects is not None
        assert await consume_payment_promo(
            session=session,
            user_id=101,
            promo_model=model,
            effects=effects,
            payment_id=payment.payment_id,
            payment=payment,
            sale_mode_base="subscription",
            months=1,
            traffic_gb=None,
        )

    with (
        patch(
            "bot.services.checkout_promos.check_code_attempt",
            AsyncMock(return_value=SimpleNamespace(locked=False)),
        ),
        patch("bot.services.advertising.capture.record_payment_created", AsyncMock()),
    ):
        asyncio.run(_store(maximum, run))
