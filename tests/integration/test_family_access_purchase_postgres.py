"""The person buys a plan: the shop's own activation on top of shared access."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.subscription_order_terms import gift_tariff
from db.models import Payment
from db.reward_models import RewardGrant
from tests.support.family_shop import (
    FRIEND,
    MAIN,
    MOM,
    OWNER,
    PREMIUM,
    FamilyShop,
    check,
    needs_postgres,
)

pytestmark = needs_postgres


async def _buy(shop: FamilyShop, user_id: int, tariff: str) -> dict[str, Any] | None:
    async def pay(session: AsyncSession) -> dict[str, Any] | None:
        payment = Payment(
            user_id=user_id,
            amount=200,
            currency="RUB",
            status="succeeded",
            provider="platega",
            sale_mode=f"subscription@{tariff}",
            tariff_key=tariff,
            subscription_duration_months=1,
        )
        session.add(payment)
        await session.flush()
        result: dict[str, Any] | None = await shop.service.activate_subscription(
            session,
            user_id,
            1,
            200,
            payment.payment_id,
            provider="platega",
            sale_mode=f"subscription@{tariff}",
            tariff_key=tariff,
        )
        return result

    result: dict[str, Any] | None = await shop.run(pay)
    return result


@pytest.mark.parametrize(("tariff", "devices"), [("plus", 10), ("basic", 5), ("lite", 1)])
@pytest.mark.parametrize("premium", [True, False])
def test_own_plan_starts_from_its_payment_and_is_complete(
    tariff: str, devices: int, premium: bool
) -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 360)
        joined = await shop.join(await shop.invite("Mom", 2, premium=premium), MOM)
        profile = str((await shop.need(MOM)).panel_user_uuid)
        await shop.edit(MOM, premium_used_bytes=70, premium_is_limited=premium)

        assert await _buy(shop, MOM, tariff) is not None
        sub = await shop.need(MOM)
        now = datetime.now(UTC)
        assert (sub.provider, sub.tariff_key) == ("platega", tariff)
        # Neither the owner's 360 days nor anything else is added to the bought month.
        assert now + timedelta(days=27) < sub.end_date < now + timedelta(days=32)
        # A paying customer hears about the end of the plan again.
        assert (sub.skip_notifications, sub.suppress_early_expiry_notifications) == (False, False)
        assert gift_tariff(sub) is None
        assert (sub.hwid_device_limit, sub.family_devices) == (devices, 0)
        assert sub.premium_is_limited is False
        # The same profile, so the apps of this person keep working.
        assert str(sub.panel_user_uuid) == profile
        assert shop.panel.users[profile]["hwidDeviceLimit"] == devices
        assert shop.panel.squads(profile) == {MAIN, PREMIUM}

        await shop.tick()
        closed = await shop.member(joined.id)
        assert (closed.status, closed.close_reason) == ("closed", "own_subscription")
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 5
        assert (await shop.need(MOM)).end_date == sub.end_date

        # From now on it is an ordinary plan: a renewal adds a month.
        assert await _buy(shop, MOM, tariff) is not None
        assert (await shop.need(MOM)).end_date > now + timedelta(days=55)

    check(scenario)


def test_own_plan_while_the_owner_has_not_renewed() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        await shop.edit(OWNER, is_active=False, end_date=datetime.now(UTC) - timedelta(days=1))
        await shop.tick()
        assert await shop.active(MOM) is None

        assert await _buy(shop, MOM, "lite") is not None
        sub = await shop.need(MOM)
        assert (sub.provider, sub.skip_notifications, sub.family_devices) == ("platega", False, 0)
        await shop.tick()
        assert (await shop.member(joined.id)).close_reason == "own_subscription"
        # The owner's renewal no longer touches this person.
        assert await _buy(shop, OWNER, "basic") is not None
        await shop.tick(full=True)
        assert (await shop.need(MOM)).tariff_key == "lite"
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 5

    check(scenario)


def test_earned_permanent_traffic_returns_with_an_own_plan() -> None:
    async def scenario(shop: FamilyShop) -> None:
        async def reward(session: AsyncSession) -> None:
            session.add(
                RewardGrant(
                    user_id=MOM,
                    source="test",
                    event_key="1",
                    premium_bytes=20 * 1024**3,
                    permanent=True,
                    status="completed",
                    traffic_applied=True,
                )
            )

        await shop.run(reward)
        await shop.subscribe(OWNER, "basic", 40)
        await shop.join(await shop.invite("Mom", 2), MOM)
        assert await _buy(shop, MOM, "plus") is not None
        assert (await shop.need(MOM)).premium_bonus_bytes == 20 * 1024**3

    check(scenario)


def test_the_owners_renewal_keeps_the_given_devices() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 10)
        await shop.join(await shop.invite("Mom", 2), MOM)
        await shop.join(await shop.invite("Friend", 1), FRIEND)
        assert await _buy(shop, OWNER, "basic") is not None
        owner = await shop.need(OWNER)
        assert (owner.family_devices, (await shop.profile(OWNER))["hwidDeviceLimit"]) == (3, 2)
        await shop.tick()
        for person in (MOM, FRIEND):
            sub = await shop.need(person)
            assert (sub.provider, sub.end_date) == ("family", owner.end_date)

    check(scenario)
