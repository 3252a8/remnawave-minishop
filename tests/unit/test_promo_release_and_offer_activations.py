from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch

from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.services.advertising.offers import offer_statistics
from db.advertising_models import AdOfferActivation, AdPromoBinding, AdPurchaseAttribution
from db.dal import promo_code_dal
from db.models import AdCampaign, Base, Payment, PromoCode, PromoCodeActivation, User


async def _run(fn: Callable[[AsyncSession, PromoCode, AdCampaign], Awaitable[None]]) -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    event.listen(engine.sync_engine, "connect", lambda c, _: c.execute("PRAGMA foreign_keys=ON"))
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            campaign = AdCampaign(source="YT", start_param="yt_1", cost=0)
            promo = PromoCode(code="ADOFFER", bonus_days=7, discount_percent=20, max_activations=10)
            session.add_all([User(user_id=101), campaign, promo])
            await session.flush()
            await fn(session, promo, campaign)
    finally:
        await engine.dispose()


def _payment(promo: PromoCode) -> Payment:
    return Payment(
        user_id=101,
        amount=80,
        currency="RUB",
        provider="qa",
        status="succeeded",
        promo_code_id=promo.promo_code_id,
    )


def _binding(campaign: AdCampaign, promo: PromoCode, purpose: str) -> AdPromoBinding:
    return AdPromoBinding(
        campaign_id=campaign.ad_campaign_id,
        promo_code_id=promo.promo_code_id,
        purpose=purpose,
        starts_at=datetime.now(UTC) - timedelta(minutes=5),
    )


def test_checkout_activation_records_and_releases_ad_offer_activation() -> None:
    async def run(session: AsyncSession, promo: PromoCode, campaign: AdCampaign) -> None:
        binding, payment = _binding(campaign, promo, "offer"), _payment(promo)
        session.add_all([binding, payment])
        await session.flush()
        session.add(
            AdPurchaseAttribution(
                payment_id=payment.payment_id,
                user_id=101,
                original_user_id=101,
                campaign_id=campaign.ad_campaign_id,
                binding_id=binding.id,
                evidence="tagged_link",
                checkout_at=datetime.now(UTC),
                currency="RUB",
            )
        )
        await session.flush()
        act = await promo_code_dal.consume_promo_activation(
            session, promo.promo_code_id, 101, payment_id=payment.payment_id
        )
        assert act is not None
        stats = await offer_statistics(session, campaign.ad_campaign_id)
        assert stats[binding.id]["activations"] == 1
        assert await promo_code_dal.release_promo_activation(
            session, promo.promo_code_id, 101, payment_id=payment.payment_id
        )
        assert await session.scalar(select(func.count(AdOfferActivation.activation_id))) == 0
        assert await session.scalar(select(func.count(PromoCodeActivation.activation_id))) == 0
        await session.refresh(promo)
        assert promo.current_activations == 0

    asyncio.run(_run(run))


def test_standalone_activation_records_and_releases_ad_offer_activation() -> None:
    async def run(session: AsyncSession, promo: PromoCode, campaign: AdCampaign) -> None:
        binding = _binding(campaign, promo, "manual_code_source")
        session.add(binding)
        await session.flush()
        act = await promo_code_dal.consume_promo_activation(session, promo.promo_code_id, 101)
        assert act is not None
        row = await session.get(AdOfferActivation, act.activation_id)
        assert row is not None and row.binding_id == binding.id and row.evidence == "manual_code"
        assert await promo_code_dal.release_promo_activation(session, promo.promo_code_id, 101)
        assert await session.get(AdOfferActivation, act.activation_id) is None

    asyncio.run(_run(run))


def test_release_with_none_payment_id_keeps_paid_activation() -> None:
    async def run(session: AsyncSession, promo: PromoCode, _campaign: AdCampaign) -> None:
        payment = _payment(promo)
        session.add(payment)
        await session.flush()
        paid = await promo_code_dal.consume_promo_activation(
            session, promo.promo_code_id, 101, payment_id=payment.payment_id
        )
        assert paid is not None
        assert not await promo_code_dal.release_promo_activation(
            session, promo.promo_code_id, 101, payment_id=None
        )
        assert await session.get(PromoCodeActivation, paid.activation_id) is not None
        await session.refresh(promo)
        assert promo.current_activations == 1

    asyncio.run(_run(run))


def test_release_locks_user_and_skips_decrement_when_delete_misses_row() -> None:
    async def run() -> None:
        row = SimpleNamespace(scalar_one_or_none=lambda: SimpleNamespace(activation_id=77))
        execute: Any = AsyncMock(
            side_effect=[row, SimpleNamespace(rowcount=0), SimpleNamespace(rowcount=0)]
        )
        session = cast(AsyncSession, SimpleNamespace(execute=execute, flush=AsyncMock()))
        with patch("db.dal.user_dal.lock_user_by_id", AsyncMock(return_value=object())) as lock:
            assert not await promo_code_dal.release_promo_activation(session, 5, 101, 12)
        lock.assert_awaited_once_with(session, 101)
        assert execute.await_count == 3
        cast(AsyncMock, session.flush).assert_not_awaited()

    asyncio.run(run())
