"""A gift paid from the buyer's balance, through the routes of the cabinet."""

from __future__ import annotations

import asyncio
import warnings
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal, cast
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from aiohttp.web_exceptions import NotAppKeyWarning
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.app.web.context import (
    BOT,
    REFERRAL_SERVICE,
    SESSION_FACTORY,
    SETTINGS,
    SUBSCRIPTION_SERVICE,
    WEBAPP_RATE_LIMIT_BUCKETS,
    WEBAPP_RATE_LIMIT_LOCK,
    WEBAPP_SETTINGS_CACHE,
)
from bot.app.web.webapp.billing_checkout_quote import subscription_quote_route
from bot.app.web.webapp.billing_payments import create_payment_route
from bot.app.web.webapp.billing_promo_quote import quote_promo_route
from bot.services.gift_revoke import revoke_paid_gift
from bot.services.referral_service import ReferralService
from bot.services.subscription_gifts import claim_gift
from bot.services.user_balance_service import UserBalanceService
from db.dal import user_balance_dal
from db.gift_models import SubscriptionGift
from db.models import Payment
from db.partner_models import PartnerProfile
from db.promo_models import PromoCode
from tests.support.family_shop import MOM, OWNER, FamilyShop, Site, check, needs_postgres

pytestmark = needs_postgres

# One month of any tariff in this shop.
PRICE = 200


async def _balance(shop: FamilyShop) -> float:
    minor = await shop.run(lambda s: user_balance_dal.balance_minor(s, OWNER, "RUB"))
    return float(minor) / 100


async def _count(shop: FamilyShop, model: type[Payment] | type[SubscriptionGift]) -> int:
    return int(await shop.run(lambda s: s.scalar(select(func.count()).select_from(model))))


async def _add_money(shop: FamilyShop, amount: float, target: Literal["user", "partner"]) -> None:
    async def add(session: AsyncSession) -> None:
        if target == "partner":
            session.add(
                PartnerProfile(
                    user_id=OWNER,
                    status="active",
                    partner_code="owner",
                    display_label_snapshot="Owner",
                )
            )
            await session.flush()
        await UserBalanceService(shop.service.settings).admin_adjust(
            session,
            user_id=OWNER,
            actor_admin_id=OWNER,
            target=target,
            mode="set",
            amount=amount,
            reason="test",
            idempotency_key=f"{target}-{amount}",
        )

    await shop.run(add)


@asynccontextmanager
async def _cabinet(
    shop: FamilyShop, *, user: float = 0, partner: float = 0, **settings: Any
) -> AsyncIterator[Site]:
    shop.service.settings = shop.service.settings.model_copy(
        update={
            "GIFTS_ENABLED": True,
            "USER_BALANCE_ENABLED": True,
            "USER_BALANCE_CURRENCY": "RUB",
            "DEFAULT_CURRENCY_SYMBOL": "RUB",
            "PARTNER_PROGRAM_ENABLED": True,
            **settings,
        }
    )
    if user:
        await _add_money(shop, user, "user")
    if partner:
        await _add_money(shop, partner, "partner")
    app = web.Application()
    app[SETTINGS] = shop.service.settings
    app[SESSION_FACTORY] = cast(Any, shop.factory)
    app[SUBSCRIPTION_SERVICE] = shop.service
    app[REFERRAL_SERVICE] = ReferralService(shop.service.settings, shop.service, None, None)
    app[BOT] = AsyncMock()
    app[WEBAPP_SETTINGS_CACHE] = {}
    app[WEBAPP_RATE_LIMIT_BUCKETS] = {}
    app[WEBAPP_RATE_LIMIT_LOCK] = asyncio.Lock()
    app.router.add_post("/api/payments", create_payment_route)
    app.router.add_post("/api/subscription/quote", subscription_quote_route)
    app.router.add_post("/api/subscription/quote-promo", quote_promo_route)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotAppKeyWarning)
        async with TestClient(TestServer(app, host="127.0.0.1")) as client:
            yield Site(client, shop)


ORDER = {"gift": True, "method": "balance", "tariff_key": "basic", "duration_days": 30}


@pytest.mark.parametrize("source", ["user", "partner"])
def test_a_gift_is_paid_entirely_from_the_balance(source: Literal["user", "partner"]) -> None:
    async def scenario(shop: FamilyShop) -> None:
        async with _cabinet(shop, user=PRICE + 50, partner=PRICE + 50) as site:
            status, quote = await site.post("/api/subscription/quote", OWNER, **ORDER)
            assert (status, quote.get("error")) == (200, None)
            assert (quote["effective_amount"], quote["end_date"]) == (PRICE, None)

            status, answer = await site.post(
                "/api/payments", OWNER, **ORDER, balance_source=source, gift_show_sender=True
            )
            assert (status, answer.get("error")) == (200, None)
            assert (answer["action"], answer["paid"]) == ("completed", True)

        async def read(session: AsyncSession) -> tuple[Payment, SubscriptionGift]:
            payment = await session.scalar(select(Payment))
            gift = await session.scalar(select(SubscriptionGift))
            assert payment is not None and gift is not None
            return payment, gift

        payment, gift = await shop.run(read)
        assert (payment.payment_id, payment.status) == (answer["payment_id"], "succeeded")
        assert (payment.provider, payment.sale_mode) == (
            f"{source}_balance",
            "subscription@basic|gift|d30",
        )
        assert float(payment.checkout_total_amount) == PRICE
        assert (gift.payment_id, gift.purchaser_id) == (payment.payment_id, OWNER)
        assert (gift.status, gift.show_sender) == ("ready", True)
        assert await _balance(shop) == (50 if source == "user" else PRICE + 50)
        # The buyer gets nothing: the plan belongs to whoever opens the link.
        assert await shop.active(OWNER) is None

        await shop.run(
            lambda s: claim_gift(s, token=str(gift.token), user_id=MOM, service=shop.service)
        )
        assert (await shop.need(MOM)).tariff_key == "basic"

    check(scenario)


def test_a_gift_dearer_than_the_balance_takes_nothing() -> None:
    async def scenario(shop: FamilyShop) -> None:
        async with _cabinet(shop, user=PRICE - 1) as site:
            order = {**ORDER, "balance_source": "user"}
            status, answer = await site.post("/api/payments", OWNER, **order)
            assert (status, answer["error"]) == (409, "balance_insufficient")
            # A balance is not chosen: the order says how to pay, but not from where.
            status, answer = await site.post("/api/payments", OWNER, **ORDER)
            assert (status, answer["error"]) == (400, "balance_source_required")
            # Nobody renews a gift.
            status, answer = await site.post(
                "/api/payments", OWNER, **order, balance_auto_renew=True
            )
            assert (status, answer["error"]) == (409, "balance_auto_renew_unavailable")
        assert await _balance(shop) == PRICE - 1
        assert (await _count(shop, Payment), await _count(shop, SubscriptionGift)) == (0, 0)

    check(scenario)


def test_a_code_lowers_what_the_balance_pays() -> None:
    async def scenario(shop: FamilyShop) -> None:
        async def add(session: AsyncSession) -> None:
            session.add(
                PromoCode(code="HALF", bonus_days=0, discount_percent=50, max_activations=5)
            )

        await shop.run(add)
        # Less than the full price: only the code makes the balance enough.
        async with _cabinet(shop, user=PRICE - 50) as site:
            order = {**ORDER, "promo_code": "HALF"}
            for path in ("/api/subscription/quote", "/api/subscription/quote-promo"):
                status, quote = await site.post(path, OWNER, **order)
                assert (status, quote.get("error")) == (200, None)
                assert quote["effective_amount"] == PRICE / 2
            status, answer = await site.post("/api/payments", OWNER, **order, balance_source="user")
            assert (status, answer.get("error")) == (200, None)
        assert await _balance(shop) == PRICE / 2 - 50
        code = await shop.run(lambda s: s.scalar(select(PromoCode)))
        assert code.current_activations == 1
        assert await _count(shop, SubscriptionGift) == 1

    check(scenario)


def test_a_code_that_covers_everything_takes_nothing_from_the_balance() -> None:
    async def scenario(shop: FamilyShop) -> None:
        async def add(session: AsyncSession) -> None:
            for code, percent in (("FULL", 100), ("HALF", 50)):
                session.add(
                    PromoCode(code=code, bonus_days=0, discount_percent=percent, max_activations=5)
                )

        await shop.run(add)
        async with _cabinet(shop, user=PRICE * 2) as site:
            # A balance has to be named only when something is left to pay.
            status, answer = await site.post("/api/payments", OWNER, **ORDER, promo_code="HALF")
            assert (status, answer["error"]) == (409, "balance_insufficient")
            assert await _count(shop, SubscriptionGift) == 0
            status, answer = await site.post("/api/payments", OWNER, **ORDER, promo_code="FULL")
            assert (status, answer.get("error")) == (200, None)
        assert await _balance(shop) == PRICE * 2
        assert await _count(shop, SubscriptionGift) == 1

    check(scenario)


def test_two_orders_at_once_do_not_spend_the_same_money() -> None:
    async def scenario(shop: FamilyShop) -> None:
        async with _cabinet(shop, user=PRICE + 50) as site:
            order = {**ORDER, "balance_source": "user"}
            answers = await asyncio.gather(
                *(site.post("/api/payments", OWNER, **order) for _ in range(3))
            )
        assert sorted(status for status, _ in answers) == [200, 409, 409]
        assert await _balance(shop) == 50
        assert await _count(shop, SubscriptionGift) == 1

    check(scenario)


def test_gifts_switched_off_are_not_sold_for_the_balance() -> None:
    async def scenario(shop: FamilyShop) -> None:
        async with _cabinet(shop, user=PRICE, GIFTS_ENABLED=False) as site:
            for path in ("/api/subscription/quote", "/api/payments"):
                status, answer = await site.post(path, OWNER, **ORDER, balance_source="user")
                assert (status, answer["error"]) == (400, "gift_purchase_unavailable")
        assert await _balance(shop) == PRICE

    check(scenario)


@pytest.mark.parametrize("refund", [True, False])
def test_a_cancelled_gift_returns_the_money_once(refund: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        async with _cabinet(shop, user=PRICE) as site:
            status, _ = await site.post("/api/payments", OWNER, **ORDER, balance_source="user")
            assert status == 200
        assert await _balance(shop) == 0
        gift = await shop.run(lambda s: s.scalar(select(SubscriptionGift)))
        for _ in range(2):
            await shop.run(
                lambda s: revoke_paid_gift(
                    s,
                    gift_id=int(gift.gift_id),
                    actor_admin_id=OWNER,
                    reason="bought by mistake",
                    restore_promo_usage=False,
                    refund_to_balance=refund,
                )
            )
        assert await _balance(shop) == (PRICE if refund else 0)

    check(scenario)
