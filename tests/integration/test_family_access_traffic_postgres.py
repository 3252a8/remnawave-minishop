"""Regular traffic with a limit is one allowance for the owner and their people."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services import family_access
from bot.services.regular_topup_settlement import regular_topup_period
from bot.services.tariff_worker import TariffTrafficWorker
from db.dal import family_dal
from db.models import AccountRole
from tests.support.family_shop import (
    FATHER,
    FRIEND,
    GIB,
    MOM,
    OWNER,
    FamilyShop,
    check,
    needs_postgres,
)

pytestmark = needs_postgres


def _worker(shop: FamilyShop) -> TariffTrafficWorker:
    return TariffTrafficWorker(
        settings=shop.service.settings,
        session_factory=shop.factory,  # type: ignore[arg-type]
        panel_service=shop.panel,  # type: ignore[arg-type]
        subscription_service=shop.service,
    )


async def _count(shop: FamilyShop, times: int = 2) -> None:
    """Passes of the worker. The owner sees what people spent with the second one."""
    worker = _worker(shop)
    for _ in range(times):
        await shop.run(worker.traffic_period_tick)


async def _use(shop: FamilyShop, user_id: int, gigabytes: int) -> None:
    shop.panel.use(str((await shop.need(user_id)).panel_user_uuid), gigabytes * GIB)


async def _left(shop: FamilyShop, *people: int) -> list[float]:
    """What the panel still lets each profile use, in gigabytes."""
    result = []
    for user_id in people:
        profile = await shop.profile(user_id)
        used = profile["userTraffic"]["usedTrafficBytes"]
        result.append(round((profile["trafficLimitBytes"] - used) / GIB, 1))
    return result


async def _shown(shop: FamilyShop, user_id: int) -> tuple[int, int]:
    details: dict[str, Any] = await shop.run(
        lambda s: shop.service.get_active_subscription_details(s, user_id)
    )
    fast: dict[str, Any] = await shop.run(
        lambda s: shop.service.get_active_subscription_details(s, user_id, prefer_local=True)
    )
    numbers = (details["traffic_used_bytes"] // GIB, details["traffic_limit_bytes"] // GIB)
    assert numbers == (fast["traffic_used_bytes"] // GIB, fast["traffic_limit_bytes"] // GIB)
    return numbers


async def _family(shop: FamilyShop, *people: tuple[str, int], tariff: str = "quota") -> list[int]:
    await shop.subscribe(OWNER, tariff, 40)
    await _count(shop, 1)
    return [(await shop.join(await shop.invite(name, 1), user_id)).id for name, user_id in people]


async def _new_month(shop: FamilyShop) -> None:
    """The panel starts the owner's counter anew, and the period behind it was the last month."""
    shop.panel.restart(str((await shop.need(OWNER)).panel_user_uuid))

    async def turn(session: AsyncSession) -> None:
        sub = await shop.service_subscription(session, OWNER)
        state = regular_topup_period(sub)
        assert state is not None
        before = (state.period_start_at.replace(day=1) - timedelta(days=1)).replace(day=1)
        sub.traffic_topup_accounting_state = state.model_copy(
            update={"period_start_at": before}
        ).model_dump_json()
        sub.period_start_at = before

    await shop.run(turn)


def test_everybody_spends_the_same_gigabytes() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop, ("Mom", MOM))
        assert await _left(shop, OWNER, MOM) == [100, 100]
        await _use(shop, OWNER, 10)
        await _use(shop, MOM, 30)
        await _count(shop)
        assert await _left(shop, OWNER, MOM) == [60, 60]
        for person in (OWNER, MOM):
            assert await _shown(shop, person) == (40, 100)

        # A person who joins now gets what is left, not the whole limit once more.
        await shop.join(await shop.invite("Friend", 1), FRIEND)
        assert await _left(shop, FRIEND) == [60]

        # When all of it is spent, nobody has any more.
        await _use(shop, MOM, 25)
        await _use(shop, OWNER, 35)
        await _count(shop)
        assert await _left(shop, OWNER, MOM, FRIEND) == [0, 0, 0]
        assert (await shop.profile(FRIEND))["trafficLimitBytes"] == 1

        # Gigabytes the owner buys are for everybody as well.
        await shop.edit(OWNER, topup_balance_bytes=20 * GIB)
        await _count(shop)
        assert await _left(shop, OWNER, MOM, FRIEND) == [20, 20, 20]

    check(scenario)


def test_the_owners_new_period_starts_the_count_anew() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _family(shop, ("Mom", MOM))
        await shop.edit(OWNER, topup_balance_bytes=50 * GIB)
        await _use(shop, OWNER, 20)
        await _use(shop, MOM, 90)
        await _count(shop)
        assert await _left(shop, OWNER, MOM) == [40, 40]
        # The person's own counter starts anew by the panel's calendar: nothing is given back.
        shop.panel.restart(str((await shop.need(MOM)).panel_user_uuid))
        await _count(shop)
        assert await _left(shop, OWNER, MOM) == [40, 40]

        await _new_month(shop)
        await _count(shop)
        assert (await shop.member(mom)).traffic_used_bytes == 0
        # Together they used 10 GB of the pack, and the other 40 are still there.
        assert (await shop.need(OWNER)).topup_balance_bytes == 40 * GIB
        assert await _left(shop, OWNER, MOM) == [140, 140]

    check(scenario)


def test_a_pack_pays_for_people_while_the_owner_uses_nothing() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop, ("Mom", MOM))
        await shop.edit(OWNER, topup_balance_bytes=50 * GIB)
        await _use(shop, MOM, 130)
        await _count(shop)
        await _new_month(shop)
        await _count(shop)
        assert (await shop.need(OWNER)).topup_balance_bytes == 20 * GIB
        assert await _left(shop, OWNER, MOM) == [120, 120]

    check(scenario)


def test_traffic_of_the_old_period_is_not_carried_into_the_new_one() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop, ("Mom", MOM))
        await shop.edit(OWNER, topup_balance_bytes=50 * GIB)
        await _use(shop, MOM, 5)
        await _count(shop)
        # The worker stood still until the next period.
        await _use(shop, MOM, 85)
        await _new_month(shop)
        await _count(shop)
        assert (await shop.need(OWNER)).topup_balance_bytes == 50 * GIB
        assert await _left(shop, OWNER, MOM) == [150, 150]
        await _use(shop, MOM, 10)
        await _count(shop)
        assert await _left(shop, OWNER, MOM) == [140, 140]

    check(scenario)


def test_everybody_sees_the_day_the_owners_period_ends() -> None:
    async def scenario(shop: FamilyShop) -> None:
        catalog = shop.service.settings.tariffs_config
        assert catalog is not None
        catalog.require("quota").traffic_limit_strategy = "MONTH_ROLLING"
        await shop.subscribe(OWNER, "quota", 40)
        started = datetime.now(UTC) - timedelta(days=20)
        await shop.edit(OWNER, start_date=started, period_start_at=started)
        await shop.join(await shop.invite("Mom", 1), MOM)
        for local in (False, True):

            async def details(user_id: int, local: bool = local) -> dict[str, Any]:
                found: dict[str, Any] = await shop.run(
                    lambda s: shop.service.get_active_subscription_details(
                        s, user_id, prefer_local=local
                    )
                )
                return found

            owner, person = await details(OWNER), await details(MOM)
            assert person["traffic_next_reset_at"] == owner["traffic_next_reset_at"]
            assert person["premium_next_reset_at"] == owner["premium_next_reset_at"]
            assert person["period_start_at"].date() == started.date()

    check(scenario)


def test_who_leaves_does_not_give_the_traffic_back() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _family(shop, ("Mom", MOM))
        await _use(shop, MOM, 30)
        await _count(shop)
        # Spent after the last look of the worker: counted when the access is closed.
        await _use(shop, MOM, 20)
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, mom))
        await _count(shop)
        assert await _left(shop, OWNER) == [50]

        again = await shop.join(await shop.invite("Mom", 1), MOM)
        assert await _left(shop, MOM) == [50]
        # What the profile used before is not charged to the owner a second time.
        await _count(shop)
        assert again.traffic_used_bytes == 0
        assert await _shown(shop, MOM) == (50, 100)

        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, again.id))
        await _new_month(shop)
        await _count(shop)
        assert await _left(shop, OWNER) == [100]
        assert await shop.run(family_dal.traffic_sharing_owners) == frozenset()

    check(scenario)


def test_traffic_used_before_the_invitation_is_not_the_owners() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(MOM, "endless", 10, provider="trial")
        await _use(shop, MOM, 90)
        await _family(shop, ("Mom", MOM))
        assert await _left(shop, OWNER, MOM) == [100, 100]
        await _count(shop)
        assert await _shown(shop, OWNER) == (0, 100)

    check(scenario)


def test_a_change_of_the_tariff_keeps_one_allowance() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "endless", 40)
        await shop.join(await shop.invite("Mom", 1), MOM)
        await _use(shop, MOM, 70)
        await _count(shop)
        # Without a limit there is nothing to divide.
        assert (await shop.profile(MOM))["trafficLimitBytes"] == 0
        assert (await shop.profile(OWNER))["trafficLimitBytes"] == 0

        await shop.move(OWNER, "small", tier_baseline_bytes=40 * GIB)
        await shop.tick()
        await _count(shop)
        assert await _left(shop, OWNER, MOM) == [40, 40]
        await _use(shop, MOM, 15)
        await _count(shop)
        assert await _left(shop, OWNER, MOM) == [25, 25]

        await shop.move(OWNER, "endless", tier_baseline_bytes=0)
        await shop.tick()
        await _count(shop)
        assert (await shop.profile(MOM))["trafficLimitBytes"] == 0
        assert (await shop.profile(OWNER))["trafficLimitBytes"] == 0

    check(scenario)


def test_the_panel_is_not_asked_for_every_megabyte() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop, ("Mom", MOM))
        await _count(shop)
        with patch.object(
            shop.panel,
            "update_user_details_on_panel",
            wraps=shop.panel.update_user_details_on_panel,
        ) as update:
            await _use(shop, MOM, 2)
            await _count(shop)
            update.assert_not_called()
            await _use(shop, MOM, 8)
            await _count(shop)
            # The person's own limit does not change by what that person uses.
            assert [call.args[0] for call in update.call_args_list] == [
                (await shop.need(OWNER)).panel_user_uuid
            ]

    check(scenario)


def test_the_administrator_resets_the_shared_count() -> None:
    async def scenario(shop: FamilyShop) -> None:
        async def administrator(session: AsyncSession) -> None:
            session.add(AccountRole(user_id=FATHER, role="admin"))

        await shop.run(administrator)
        [mom] = await _family(shop, ("Mom", MOM))
        # The second time only the person has used something.
        for own in (20, 0):
            await _use(shop, OWNER, own)
            await _use(shop, MOM, 50)
            await _count(shop)
            assert await _left(shop, OWNER, MOM) == [50 - own, 50 - own]
            async with shop.site() as site:
                # The person's own counter decides nothing, so there is nothing to reset in it.
                status, payload = await site.post(f"/api/admin/users/{MOM}/traffic-reset", FATHER)
                assert (status, payload["error"]) == (409, "shared_access_traffic")
                status, _ = await site.post(f"/api/admin/users/{OWNER}/traffic-reset", FATHER)
            assert status == 200
            assert (await shop.member(mom)).traffic_used_bytes == 0
            assert await _left(shop, OWNER) == [100]
            await _count(shop)
            assert await _left(shop, OWNER, MOM) == [100, 100]

    check(scenario)


def test_an_unknown_tariff_leaves_the_limits_alone() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop, ("Mom", MOM))
        await _use(shop, MOM, 40)
        await _count(shop)
        await shop.edit(OWNER, tariff_key="gone", end_date=datetime.now(UTC) + timedelta(days=60))
        await shop.tick()
        await _count(shop)
        assert await _left(shop, MOM) == [60]

    check(scenario)
