"""The person buys a plan: the shop's own activation on top of shared access."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services import family_access
from bot.services.subscription_order_terms import gift_tariff
from db.dal import subscription_dal
from db.models import Payment, UserPanelSquadOverride
from db.reward_models import RewardGrant
from tests.support.family_shop import (
    EXTRA,
    FRIEND,
    GIB,
    MAIN,
    MOM,
    OWNER,
    PREMIUM,
    FamilyShop,
    check,
    needs_postgres,
)

pytestmark = needs_postgres


def _ago(**values: int) -> datetime:
    return datetime.now(UTC) - timedelta(**values)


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

        assert await shop.buy(MOM, tariff) is not None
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
        assert await shop.buy(MOM, tariff) is not None
        assert (await shop.need(MOM)).end_date > now + timedelta(days=55)

    check(scenario)


def test_own_plan_while_the_owner_has_not_renewed() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        await shop.edit(OWNER, is_active=False, end_date=datetime.now(UTC) - timedelta(days=1))
        await shop.tick()
        assert await shop.active(MOM) is None

        assert await shop.buy(MOM, "lite") is not None
        sub = await shop.need(MOM)
        assert (sub.provider, sub.skip_notifications, sub.family_devices) == ("platega", False, 0)
        await shop.tick()
        assert (await shop.member(joined.id)).close_reason == "own_subscription"
        # The owner's renewal no longer touches this person.
        assert await shop.buy(OWNER, "basic") is not None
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
        assert await shop.buy(MOM, "plus") is not None
        assert (await shop.need(MOM)).premium_bonus_bytes == 20 * 1024**3

    check(scenario)


def test_the_owners_renewal_keeps_the_given_devices() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 10)
        await shop.join(await shop.invite("Mom", 2), MOM)
        await shop.join(await shop.invite("Friend", 1), FRIEND)
        assert await shop.buy(OWNER, "basic") is not None
        owner = await shop.need(OWNER)
        assert (owner.family_devices, (await shop.profile(OWNER))["hwidDeviceLimit"]) == (3, 2)
        await shop.tick()
        for person in (MOM, FRIEND):
            sub = await shop.need(person)
            assert (sub.provider, sub.end_date) == ("family", owner.end_date)

    check(scenario)


@pytest.mark.parametrize("ended", [False, True])
def test_an_own_plan_starts_with_untouched_traffic(ended: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        await shop.join(await shop.invite("Mom", 2, premium=True), MOM)
        profile = str((await shop.need(MOM)).panel_user_uuid)
        shop.panel.spend(profile, 90 * GIB)
        # The worker keeps the usage of the whole family on this row: the allowance is spent.
        await shop.edit(
            MOM,
            traffic_used_bytes=90 * GIB,
            premium_used_bytes=65 * GIB,
            premium_period_start_at=_ago(days=10),
            premium_is_limited=True,
        )
        if ended:
            await shop.edit(OWNER, is_active=False, end_date=_ago(days=1))
            await shop.tick()
            assert await shop.active(MOM) is None

        assert await shop.buy(MOM, "metered") is not None
        sub = await shop.need(MOM)
        panel = shop.panel.users[profile]
        assert (panel["trafficLimitBytes"], panel["userTraffic"]["usedTrafficBytes"]) == (
            100 * GIB,
            0,
        )
        assert (sub.traffic_used_bytes, sub.premium_used_bytes) == (0, 0)
        assert (sub.premium_is_limited, sub.premium_period_start_at) == (False, None)
        assert shop.panel.squads(profile) == {MAIN, PREMIUM}

        # An ordinary renewal keeps what the customer has spent.
        shop.panel.spend(profile, 30 * GIB)
        await shop.edit(MOM, premium_used_bytes=7 * GIB, premium_period_start_at=_ago(days=1))
        assert await shop.buy(MOM, "metered") is not None
        assert shop.panel.users[profile]["userTraffic"]["usedTrafficBytes"] == 30 * GIB
        assert (await shop.need(MOM)).premium_used_bytes == 7 * GIB

    check(scenario)


async def _buy_traffic(shop: FamilyShop, user_id: int) -> None:
    async def pay(session: AsyncSession) -> None:
        payment = Payment(
            user_id=user_id,
            amount=50,
            currency="RUB",
            status="succeeded",
            provider="platega",
            sale_mode="traffic_package@packs",
            tariff_key="packs",
        )
        session.add(payment)
        await session.flush()
        assert await shop.service.activate_subscription(
            session,
            user_id,
            0,
            50,
            payment.payment_id,
            provider="platega",
            sale_mode="traffic_package@packs",
            traffic_gb=10,
            tariff_key="packs",
        )

    await shop.run(pay)


def test_a_traffic_package_does_not_inherit_the_familys_premium_usage() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        await shop.join(await shop.invite("Mom", 2, premium=True), MOM)
        await shop.edit(MOM, premium_used_bytes=65 * GIB, premium_period_start_at=_ago(days=10))
        await _buy_traffic(shop, MOM)
        sub = await shop.need(MOM)
        assert (sub.provider, sub.tariff_key) == ("platega", "packs")
        assert (sub.premium_used_bytes, sub.premium_period_start_at) == (0, None)

    check(scenario)


@pytest.mark.parametrize("tariff", ["basic", "packs"])
def test_a_late_renewal_leaves_the_given_devices_to_the_people(tariff: str) -> None:
    async def scenario(shop: FamilyShop) -> None:
        # A limit the traffic tariff would otherwise leave out.
        catalog = shop.service.settings.tariffs_config
        assert catalog is not None
        next(item for item in catalog.tariffs if item.key == "packs").hwid_device_limit = 5
        await shop.subscribe(OWNER, "basic", 40)
        await shop.join(await shop.invite("Mom", 2), MOM)
        await shop.invite("Friend", 1)
        await shop.edit(OWNER, is_active=False, end_date=_ago(days=1))
        assert await shop.active(OWNER) is None

        if tariff == "packs":
            await _buy_traffic(shop, OWNER)
        else:
            assert await shop.buy(OWNER, tariff) is not None
        # At once, not after the next tick of a worker.
        assert (await shop.need(OWNER)).family_devices == 3
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 2

    check(scenario)


def test_days_after_shared_access_are_an_ordinary_subscription() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "extra", 40)
        joined = await shop.join(await shop.invite("Mom", 2, premium=True), MOM)
        profile = str((await shop.need(MOM)).panel_user_uuid)
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, joined.id))
        assert shop.panel.squads(profile) == {MAIN, EXTRA, PREMIUM}

        assert await shop.run(
            lambda s: shop.service.extend_active_subscription_days(s, MOM, 10, "admin bonus")
        )
        sub = await shop.need(MOM)
        assert (sub.provider, sub.tariff_key) == ("admin", "basic")
        # Reminders work, and the owner's frozen terms do not stop activation codes.
        assert (sub.skip_notifications, sub.gift_terms_snapshot) == (False, None)
        # The server of the owner's tariff leaves; it was not added by hand.
        assert shop.panel.squads(profile) == {MAIN, PREMIUM}

        async def overrides(session: AsyncSession) -> int:
            rows = await session.scalars(
                select(UserPanelSquadOverride).where(
                    UserPanelSquadOverride.user_id == MOM,
                    UserPanelSquadOverride.is_active.is_(True),
                )
            )
            return len(rows.all())

        assert await shop.run(overrides) == 0

    check(scenario)


def test_renaming_a_person_does_not_replace_the_plan_they_have_just_bought() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 360)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)

        async def rename(session: AsyncSession) -> None:
            # The request counts the person's devices first; the payment arrives after that.
            before = await subscription_dal.get_active_subscription_by_user_id(session, MOM)
            assert before is not None and before.provider == "family"
            assert await shop.buy(MOM, "plus") is not None
            await family_access.change(
                session,
                shop.service,
                OWNER,
                joined.id,
                name="Mother",
                devices=1,
                share_premium=False,
                occupied=1,
                member_occupied=1,
            )

        await shop.run(rename)
        assert (await shop.member(joined.id)).name == "Mother"
        sub = await shop.need(MOM)
        assert (sub.provider, sub.tariff_key) == ("platega", "plus")
        assert sub.end_date < datetime.now(UTC) + timedelta(days=32)
        assert (await shop.profile(MOM))["hwidDeviceLimit"] == 10

        await shop.tick()
        assert (await shop.member(joined.id)).close_reason == "own_subscription"

    check(scenario)
