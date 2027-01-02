"""Premium traffic is one allowance, and nobody pays for the gigabytes of somebody else."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services import (
    family_access,
    tariff_worker_premium_warnings,
    tariff_worker_regular,
)
from bot.services.tariff_worker import TariffTrafficWorker
from config.tariffs_config import Tariff
from db.advisory_locks import acquire_subscription_background_sync_lock
from db.dal.subscription_panel_identity_dal import relink_panel_subscriptions
from db.family_models import FamilyMember
from db.models import User, UserPanelSquadOverride
from tests.support.family_shop import (
    FATHER,
    FRIEND,
    GIB,
    MOM,
    OWNER,
    PREMIUM,
    FamilyShop,
    check,
    needs_postgres,
)

pytestmark = needs_postgres


class Premium:
    """A shop whose panel keeps premium traffic by days, like Remnawave does."""

    def __init__(self, shop: FamilyShop) -> None:
        self.shop = shop
        self.days: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        # The first days of requests that the panel does not answer.
        self.silent: set[str] = set()
        # The first days of all requests.
        self.asked: list[str] = []
        panel: Any = shop.panel
        panel.get_internal_squad_accessible_nodes = self._nodes
        panel.get_node_users_bandwidth_stats = self._stats
        panel.drop_user_connections = panel.drop_users_connections = self._accept
        panel.get_internal_squads = self._nothing
        panel.update_users_internal_squads_exact = self._squads

    async def _nodes(self, _squad: str, **_: Any) -> list[dict[str, str]]:
        return [{"uuid": "premium-node", "name": "premium"}]

    async def _accept(self, *_: Any, **__: Any) -> bool:
        return True

    async def _nothing(self, **_: Any) -> None:
        return None

    async def _squads(self, references: list[str], squads: list[str]) -> bool:
        for reference in references:
            await self.shop.panel.update_user_details_on_panel(
                reference, {"activeInternalSquads": squads}
            )
        return True

    async def _stats(self, _node: str, *, start: str, end: str, **_: Any) -> dict[str, Any] | None:
        self.asked.append(start)
        if start in self.silent:
            return None
        return {
            "topUsers": [
                {
                    "userUuid": reference,
                    "total": sum(used for day, used in days.items() if start <= day <= end),
                }
                for reference, days in self.days.items()
                if reference in self.shop.panel.users
            ]
        }

    async def use(self, user_id: int, gigabytes: int, *, days_ago: int = 0) -> None:
        profile = str((await self.shop.need(user_id)).panel_user_uuid)
        self.days[profile][_day(days_ago)] += gigabytes * GIB

    async def count(self, passes: int = 2) -> None:
        """Passes of the worker. People see the owner's numbers with the second one."""
        for _ in range(passes):
            await self.shop.run(self.worker().traffic_period_tick)

    def worker(self) -> TariffTrafficWorker:
        return TariffTrafficWorker(
            settings=self.shop.service.settings,
            session_factory=self.shop.factory,  # type: ignore[arg-type]
            panel_service=self.shop.panel,  # type: ignore[arg-type]
            subscription_service=self.shop.service,
        )

    async def shown(self, user_id: int) -> tuple[float, bool]:
        """Gigabytes used, and whether the premium servers are open in the panel."""
        sub = await self.shop.need(user_id)
        opened = PREMIUM in self.shop.panel.squads(str(sub.panel_user_uuid))
        assert opened is not bool(sub.premium_is_limited)
        return round(int(sub.premium_used_bytes or 0) / GIB, 1), opened

    async def owner(self, *, ago: int = 20) -> None:
        """An owner whose period of 65 premium gigabytes began some days ago."""
        await self.shop.subscribe(OWNER, "basic", 40)
        start = datetime.now(UTC) - timedelta(days=ago)
        await self.shop.edit(OWNER, start_date=start, premium_period_start_at=start)
        profile = str((await self.shop.need(OWNER)).panel_user_uuid)
        self.shop.panel.users[profile]["lastTrafficResetAt"] = start.isoformat()

    async def share(self, user_id: int = MOM, *, ago: int = 10) -> int:
        joined = await self.shop.join(await self.shop.invite("Mom", 1, premium=True), user_id)

        owner = await self.shop.need(OWNER)
        profile = (await self.shop.need(user_id)).panel_user_uuid

        async def backdate(session: AsyncSession) -> None:
            """The worker first looked at the person on the day they joined."""
            member = await session.get_one(FamilyMember, joined.id)
            member.premium_since = datetime.now(UTC) - timedelta(days=ago)
            member.premium_profile = profile
            started = owner.premium_period_start_at or owner.start_date
            member.premium_period = started.astimezone(UTC).date()

        if ago:
            await self.shop.run(backdate)
        return int(joined.id)

    async def buy(self, user_id: int) -> None:
        assert await self.shop.buy(user_id, "basic")
        await self.shop.tick()

    def monthly(self, field: str) -> None:
        """Let a counter of the tariff, which never resets otherwise, start every month anew."""
        catalog = self.shop.service.settings.tariffs_config
        assert catalog is not None
        setattr(catalog.require("basic"), field, "MONTH")

    async def member(self, membership: int, **values: Any) -> FamilyMember:
        async def edit(session: AsyncSession) -> FamilyMember:
            member = await session.get_one(FamilyMember, membership)
            for field, value in values.items():
                setattr(member, field, value)
            return member

        found: FamilyMember = await self.shop.run(edit)
        return found


def _day(days_ago: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days_ago)).date().isoformat()


def test_everybody_spends_the_same_premium_gigabytes() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await premium.share()
        await shop.join(await shop.invite("Friend", 1), FRIEND)
        await premium.use(OWNER, 10, days_ago=5)
        await premium.use(MOM, 20, days_ago=5)
        # Before the person joined their traffic was their own.
        await premium.use(MOM, 9, days_ago=12)
        await premium.count()
        assert [await premium.shown(user) for user in (OWNER, MOM)] == [(30, True)] * 2

        await premium.use(MOM, 40)
        await premium.count()
        assert [await premium.shown(user) for user in (OWNER, MOM)] == [(70, False)] * 2
        # What the owner buys opens the servers for everybody.
        await shop.edit(OWNER, premium_topup_balance_bytes=20 * GIB)
        await premium.count()
        assert [await premium.shown(user) for user in (OWNER, MOM)] == [(70, True)] * 2
        assert PREMIUM not in shop.panel.squads(str((await shop.need(FRIEND)).panel_user_uuid))

    check(scenario)


def test_what_was_used_before_joining_is_not_charged() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await shop.subscribe(MOM, "basic", 3, provider="trial")
        await premium.use(MOM, 5)
        mom = await premium.share(ago=0)
        await premium.count()
        assert await premium.shown(OWNER) == (0, True)
        await premium.use(MOM, 7)
        await premium.count()
        assert await premium.shown(OWNER) == (7, True)

        # Leaving and coming back on the same day neither returns nor repeats anything.
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, mom))
        await premium.share(ago=0)
        await premium.count()
        assert await premium.shown(OWNER) == (7, True)
        await premium.use(MOM, 1)
        await premium.count()
        assert await premium.shown(OWNER) == (8, True)

    check(scenario)


@pytest.mark.parametrize("calendar", [False, True])
def test_an_own_plan_and_the_shared_one_are_counted_apart(calendar: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        if calendar:
            premium.monthly("premium_traffic_limit_strategy")
        await premium.owner()
        await premium.share()
        first = min(5, datetime.now(UTC).day - 1) if calendar else 5
        await premium.use(MOM, 40, days_ago=first)
        await premium.use(MOM, 15)
        await premium.count()
        assert await premium.shown(OWNER) == (55, True)

        await premium.buy(MOM)
        await premium.count()
        assert await premium.shown(MOM) == (0, True)
        await premium.use(MOM, 30)
        await premium.count()
        # The plan they paid for does not touch the allowance of the former owner.
        assert await premium.shown(MOM) == (30, True)
        assert await premium.shown(OWNER) == (55, True)

    check(scenario)


def test_an_own_plan_bought_later_starts_untouched() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        premium.monthly("premium_traffic_limit_strategy")
        await premium.owner()
        mom = await premium.share()
        await premium.use(MOM, 65)
        await premium.count()
        assert await premium.shown(MOM) == (65, False)
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, mom))
        await premium.buy(MOM)
        await premium.count()
        assert await premium.shown(MOM) == (0, True)
        # The one who shared still has nothing left until the new period.
        assert await premium.shown(OWNER) == (65, False)

    check(scenario)


def test_an_own_plan_is_not_looked_at_before_the_access_is_closed() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await premium.share()
        await premium.use(MOM, 66)
        await premium.count()
        assert await premium.shown(MOM) == (66, False)
        with patch.object(
            tariff_worker_premium_warnings, "deliver_traffic_warning", AsyncMock()
        ) as warning:
            assert await shop.buy(MOM, "basic")
            await premium.use(MOM, 3)
            # The worker comes before the access closes.
            await premium.count(1)
            assert await premium.shown(MOM) == (0, True)
            await shop.tick()
            await premium.count()
        warning.assert_not_called()
        assert await premium.shown(MOM) == (3, True)
        assert await premium.shown(OWNER) == (66, False)

    check(scenario)


@pytest.mark.parametrize("calendar", [False, True])
def test_an_own_plan_after_premium_without_a_limit_starts_untouched(calendar: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        if calendar:
            premium.monthly("premium_traffic_limit_strategy")
        catalog = shop.service.settings.tariffs_config
        assert catalog is not None
        free = {"key": "plus", "premium_unlimited": True, "premium_monthly_gb": None}
        basic = catalog.require("basic").model_dump(mode="json")
        catalog.tariffs = [item for item in catalog.tariffs if item.key != "plus"]
        catalog.tariffs.append(Tariff.model_validate({**basic, **free}))
        await premium.owner()
        await shop.move(OWNER, "plus")
        await shop.join(await shop.invite("Mom", 1, premium=True), MOM)
        await premium.use(MOM, 200)
        await premium.count()
        await premium.buy(MOM)
        await premium.count()
        await premium.use(MOM, 4)
        await premium.count()
        assert await premium.shown(MOM) == (4, True)

    check(scenario)


def test_an_own_plan_with_other_premium_servers_counts_all_of_its_own() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        premium.monthly("premium_traffic_limit_strategy")
        await premium.owner()
        mom = await premium.share(ago=0)
        # Most of it was spent on servers that the plan of her own does not have.
        await premium.use(MOM, 5)
        await premium.member(mom, premium_used_bytes=45 * GIB, premium_shift_bytes=40 * GIB)
        await premium.buy(MOM)
        await premium.count()
        await premium.use(MOM, 64)
        await premium.count()
        assert await premium.shown(MOM) == (64, True)

    check(scenario)


def test_a_silent_server_does_not_settle_the_start_of_an_own_plan() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await premium.share(ago=0)
        await premium.use(MOM, 30)
        await premium.count()
        await premium.buy(MOM)
        premium.silent.add(_day(0))
        await premium.count()
        premium.silent.clear()
        await premium.count()
        await premium.use(MOM, 6)
        await premium.count()
        assert await premium.shown(MOM) == (6, True)

    check(scenario)


@pytest.mark.parametrize("former", [False, True])
def test_a_new_reference_of_the_profile_changes_no_count(former: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        premium.monthly("premium_traffic_limit_strategy")
        await premium.owner()
        await premium.share(ago=0)
        await premium.count()
        await premium.use(MOM, 60)
        await premium.count()
        if former:
            await premium.buy(MOM)
            await premium.count()
            await premium.use(MOM, 7)
            await premium.count()
        expected = (7, True) if former else (60, True)
        assert await premium.shown(MOM) == expected

        old = str((await shop.need(MOM)).panel_user_uuid)
        shop.panel.users["77"] = {**shop.panel.users.pop(old), "uuid": "77"}
        premium.days["77"] = premium.days.pop(old)
        # The panel does not know the old reference any more, the shop not yet the new one.
        await premium.count()
        assert await premium.shown(OWNER) == (60, True)

        async def relink(session: AsyncSession) -> None:
            (await session.get_one(User, MOM)).panel_user_uuid = "77"
            await relink_panel_subscriptions(
                session,
                user_id=MOM,
                old_panel_user_uuid=old,
                new_panel_user_uuid="77",
                panel_subscription_uuid=None,
            )

        await shop.run(relink)
        await premium.count()
        assert await premium.shown(MOM) == expected
        assert await premium.shown(OWNER) == (60, True)

    check(scenario)


def test_the_day_of_joining_is_not_charged_when_the_first_look_comes_later() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await shop.subscribe(MOM, "basic", 3, provider="trial")
        mom = await premium.share(ago=1)
        # Nobody has looked yet: joined shortly before midnight.
        await premium.member(mom, premium_profile=None, premium_period=None)
        await premium.use(MOM, 50, days_ago=1)
        await premium.use(MOM, 2)
        await premium.count()
        assert await premium.shown(OWNER) == (2, True)

    check(scenario)


def test_an_old_period_is_not_carried_over_with_a_changed_profile() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner(ago=3)
        mom = await premium.share(ago=0)
        # The accounts became one today after 60 gigabytes, and today the owner's period ended.
        await premium.member(
            mom,
            premium_used_bytes=60 * GIB,
            premium_shift_bytes=60 * GIB,
            premium_period=date.fromisoformat(_day(9)),
            premium_profile=(await shop.need(MOM)).panel_user_uuid,
        )
        await premium.use(MOM, 6)
        await premium.count()
        assert await premium.shown(OWNER) == (6, True)

    check(scenario)


def test_the_fast_pass_leaves_a_moved_start_to_the_full_one() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        catalog = shop.service.settings.tariffs_config
        assert catalog is not None
        catalog.require("basic").premium_traffic_limit_strategy = "NO_RESET"
        await premium.owner()
        mom = await premium.share()
        await premium.use(OWNER, 20, days_ago=4)
        await premium.use(MOM, 40, days_ago=5)
        await premium.count()
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, mom))
        # An older paid account of the owner was merged in, so the period begins earlier.
        await shop.edit(OWNER, start_date=datetime.now(UTC) - timedelta(days=90))
        await shop.run(premium.worker().premium_fast_tick)
        await premium.count()
        assert await premium.shown(OWNER) == (60, True)

    check(scenario)


def test_names_in_an_old_panels_report_are_asked_once() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        panel: Any = shop.panel

        async def by_name(node: str, **values: Any) -> dict[str, Any] | None:
            answer = await premium._stats(node, **values)
            return answer and {
                "topUsers": [
                    {"username": f"user-{item['userUuid']}", "total": item["total"]}
                    for item in answer["topUsers"]
                ]
            }

        panel.get_node_users_bandwidth_stats = by_name
        await premium.owner()
        await premium.share()
        for reference, profile in shop.panel.users.items():
            profile["username"] = f"user-{reference}"
        await premium.use(OWNER, 10, days_ago=2)
        await premium.use(MOM, 20, days_ago=2)
        worker = premium.worker()
        await shop.run(worker.traffic_period_tick)
        assert (await premium.shown(OWNER))[0] == 30
        mom = str((await shop.need(MOM)).panel_user_uuid)
        assert worker._shared_profile_names == {mom: f"user-{mom}"}

    check(scenario)


@pytest.mark.parametrize("survivor", [OWNER, MOM])
def test_merging_with_an_own_second_account_counts_everything_once(survivor: int) -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await premium.share()
        await premium.use(OWNER, 35, days_ago=5)
        await premium.use(MOM, 1, days_ago=5)
        await premium.count()
        assert await premium.shown(OWNER) == (36, True)
        await shop.merge(MOM if survivor == OWNER else OWNER, survivor)
        await premium.count()
        used, opened = await premium.shown(survivor)
        # Merging into the second account takes its profile, whose own count is 1 GB.
        assert opened and used == (36 if survivor == OWNER else 1)

    check(scenario)


def test_merging_into_a_paid_account_leaves_its_traffic_alone() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await premium.share()
        await shop.subscribe(FRIEND, "basic", 25)
        await shop.edit(FRIEND, start_date=datetime.now(UTC) - timedelta(days=6))
        await premium.use(OWNER, 10, days_ago=5)
        await premium.use(MOM, 1, days_ago=5)
        await premium.use(FRIEND, 60, days_ago=5)
        await premium.count()
        assert await premium.shown(OWNER) == (11, True)
        before = await premium.shown(FRIEND)
        await shop.merge(MOM, FRIEND)
        await premium.count()
        assert await premium.shown(OWNER) == (11, True)
        assert await premium.shown(FRIEND) == before

    check(scenario)


def test_access_that_moves_to_another_account_keeps_what_was_spent() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await premium.share()
        # The other account of this person had a plan of its own, which has ended.
        await shop.subscribe(FRIEND, "basic", 25)
        await premium.use(FRIEND, 50, days_ago=5)
        await shop.edit(FRIEND, is_active=False, end_date=datetime.now(UTC) - timedelta(days=1))
        await premium.use(OWNER, 10, days_ago=5)
        await premium.use(MOM, 40, days_ago=5)
        await premium.count()
        await shop.merge(MOM, FRIEND)
        await shop.tick()
        await premium.count()
        assert [await premium.shown(user) for user in (OWNER, FRIEND)] == [(50, True)] * 2
        await premium.use(FRIEND, 20)
        await premium.count()
        assert [await premium.shown(user) for user in (OWNER, FRIEND)] == [(70, False)] * 2

    check(scenario)


def test_a_server_that_does_not_answer_gives_nothing_back() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await premium.share()
        await premium.use(OWNER, 10, days_ago=5)
        await premium.use(MOM, 60, days_ago=5)
        await premium.count()
        assert await premium.shown(OWNER) == (70, False)
        premium.silent.add(_day(10))
        await premium.count()
        assert [await premium.shown(user) for user in (OWNER, MOM)] == [(70, False)] * 2

    check(scenario)


def test_a_new_period_starts_for_everybody() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        premium.monthly("traffic_limit_strategy")
        await premium.owner()
        mom = await premium.share()
        await premium.share(FRIEND)
        await premium.use(MOM, 40, days_ago=3)
        await premium.use(FRIEND, 30, days_ago=3)
        await premium.count()
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, mom))
        await premium.count()
        # Whoever left does not take the spent gigabytes along.
        assert await premium.shown(OWNER) == (70, False)
        profile = str((await shop.need(OWNER)).panel_user_uuid)
        shop.panel.users[profile]["lastTrafficResetAt"] = datetime.now(UTC).isoformat()
        await premium.count()
        assert [await premium.shown(user) for user in (OWNER, FRIEND)] == [(0, True)] * 2

    check(scenario)


def test_the_fast_pass_closes_the_servers_and_stores_nothing_of_the_people() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        mom = await premium.share()
        await premium.use(MOM, 60)
        await premium.count()
        stored = (await shop.member(mom)).premium_used_bytes
        await premium.use(MOM, 6)
        await shop.run(premium.worker().premium_fast_tick)
        assert await premium.shown(OWNER) == (66, False)
        # It does not take the lock that sharing uses, so it must not write there.
        assert (await shop.member(mom)).premium_used_bytes == stored == 60 * GIB

    check(scenario)


def test_statistics_are_read_before_the_shop_is_locked() -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        await premium.share(ago=3)
        await premium.share(FRIEND, ago=4)
        await premium.count(1)
        premium.asked.clear()

        async def lock(session: AsyncSession) -> None:
            premium.asked.append("lock")
            await acquire_subscription_background_sync_lock(session)

        with patch.object(tariff_worker_regular, "acquire_subscription_background_sync_lock", lock):
            await premium.count(1)
        before = premium.asked[: premium.asked.index("lock")]
        assert set(before) >= {_day(20), _day(3), _day(4)}
        assert set(premium.asked[len(before) :]) == {"lock"}

    check(scenario)


@pytest.mark.parametrize("changes", [1, 2])
def test_a_pass_with_an_old_profile_does_not_open_premium_servers_for_good(changes: int) -> None:
    async def scenario(shop: FamilyShop) -> None:
        premium = Premium(shop)
        await premium.owner()
        joined = await shop.join(await shop.invite("Mom", 1, premium=True), MOM)
        profile = str((await shop.need(MOM)).panel_user_uuid)
        await premium.count(1)
        old = await shop.panel.get_user_by_uuid(profile)
        for _ in range(changes):
            await shop.run(
                lambda s: family_access.change(
                    s,
                    shop.service,
                    OWNER,
                    joined.id,
                    name="Mom",
                    devices=1,
                    share_premium=False,
                    occupied=1,
                )
            )
        current = shop.panel.get_user_by_uuid
        answers = [old]

        async def late(reference: str, **values: Any) -> dict[str, Any] | None:
            if reference == profile and answers:
                return answers.pop()
            return await current(reference, **values)

        panel: Any = shop.panel
        panel.get_user_by_uuid = late
        await premium.count(3)
        assert PREMIUM not in shop.panel.squads(profile)
        kept = await shop.run(
            lambda s: s.scalar(
                select(UserPanelSquadOverride.squad_uuid).where(
                    UserPanelSquadOverride.user_id == MOM
                )
            )
        )
        assert kept is None

    check(scenario)


def test_one_person_with_two_accesses_keeps_the_one_that_works() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        waiting = await shop.join(await shop.invite("Mom", 1), MOM)
        await shop.subscribe(FATHER, "basic", 30)
        invitation = await shop.run(
            lambda s: family_access.invite(
                s, shop.service, FATHER, name="Mom", devices=1, share_premium=False, occupied=1
            )
        )
        working = await shop.join(invitation, FRIEND)
        await shop.edit(OWNER, is_active=False, end_date=datetime.now(UTC) - timedelta(days=3))
        await shop.tick()
        assert await shop.active(MOM) is None
        await shop.merge(FRIEND, MOM)
        await shop.tick(full=True)
        assert await shop.active(MOM) is not None
        assert (await shop.member(waiting.id)).status == "closed"
        moved = await shop.member(working.id)
        assert (moved.status, moved.member_id, moved.owner_id) == ("active", MOM, FATHER)

    check(scenario)
