"""Shared access on a tariff without a device limit, and the way to a tariff that has one."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services import family_access
from bot.services.family_access import MAX_DEVICES, FamilyAccessError
from bot.services.subscription_order_terms import gift_tariff
from db.dal import family_dal
from db.models import AccountRole
from tests.support.family_shop import (
    FATHER,
    FRIEND,
    MOM,
    OWNER,
    FamilyShop,
    Site,
    check,
    code,
    needs_postgres,
)

pytestmark = needs_postgres


async def _limits(shop: FamilyShop, *people: int) -> list[int]:
    """Device limits that the panel applies."""
    return [(await shop.profile(user_id))["hwidDeviceLimit"] for user_id in people]


async def _numbers(shop: FamilyShop, *memberships: int) -> list[int]:
    return [int((await shop.member(item)).devices) for item in memberships]


async def _owners(shop: FamilyShop) -> list[int]:
    return list(await shop.run(lambda s: family_dal.owners_to_check(s, datetime.now(UTC))))


async def _shares(shop: FamilyShop, *people: tuple[str, int], tariff: str = "unlimited") -> Any:
    """People of an owner on ``tariff``, invited without a number."""
    await shop.subscribe(OWNER, tariff, 40)
    return [
        (await shop.join(await shop.invite(name, 0, used=None), user_id)).id
        for name, user_id in people
    ]


async def _save(site: Site, membership: int, devices: int, name: str = "Mom") -> tuple[int, str]:
    status, payload = await site.post(
        "/api/family/member", OWNER, id=membership, name=name, devices=devices
    )
    return status, payload.get("error", "")


async def _invite(site: Site, devices: int, name: str = "Mom") -> tuple[int, str]:
    status, payload = await site.post("/api/family/invite", OWNER, name=name, devices=devices)
    return status, payload.get("error", "")


def test_a_person_without_a_number_has_no_limit_and_costs_the_owner_nothing() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        sub = await shop.need(MOM)
        terms = gift_tariff(sub)
        assert terms is not None
        assert (sub.hwid_device_limit, terms.hwid_device_limit) == (0, 0)
        assert await _limits(shop, OWNER, MOM) == [0, 0]
        assert (await shop.need(OWNER)).family_devices == 0
        assert await _numbers(shop, mom) == [0]

        # A number of the owner's choice limits that person only.
        await shop.join(await shop.invite("Friend", 2, used=None), FRIEND)
        assert await _limits(shop, OWNER, MOM, FRIEND) == [0, 0, 2]
        # It is a finished state: neither the worker nor the repair of limits touches it.
        with patch.object(shop.panel, "update_user_details_on_panel") as update:
            await shop.tick()
            await shop.tick(full=True)
        update.assert_not_called()
        repair = shop.service.sync_hwid_device_limit_to_panel
        for person, expected in ((OWNER, 0), (MOM, 0), (FRIEND, 2)):
            assert await shop.run(partial(repair, user_id=person)) == expected
        assert await _limits(shop, OWNER, MOM, FRIEND) == [0, 0, 2]

    check(scenario)


def test_the_cabinet_without_a_device_limit() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "unlimited", 40)
        async with shop.site() as site:
            # The panel tells nothing about devices, and its refusal to change a profile does
            # not matter either: nothing is taken from the owner.
            shop.panel.available = False
            assert await _invite(site, 0) == (200, "")
            assert await _invite(site, 3, "Friend") == (200, "")
            assert await _invite(site, MAX_DEVICES + 1, "Father") == (400, "invalid_payload")
            assert await _invite(site, -1, "Father") == (400, "invalid_payload")
            payload = await site.family()
            assert (payload["plan"]["capacity"], payload["plan"]["occupied"]) == (0, None)
            assert payload["plan"]["devices_left"] == MAX_DEVICES
            assert payload["excess"] is None
            assert [item["devices"] for item in payload["members"]] == [0, 3]

            # Places are still counted.
            assert await _invite(site, 0, "Father") == (200, "")
            assert await _invite(site, 0, "Aunt") == (409, "family_full")

            shop.panel.available = True
            members = await shop.run(lambda s: family_dal.open_for_owner(s, OWNER))
            token = str(members[0].token)
            _, payload = await site.post("/api/family/invitation", token=token)
            assert payload["invitation"]["devices"] == 0
            status, _ = await site.post("/api/family/accept", MOM, token=token)
            assert status == 200
            await shop.connect(MOM, "phone", "tablet")
            access = (await site.family(MOM))["access"]
            assert (access["devices"], access["occupied"]) == (0, 2)

            async def promote(session: AsyncSession) -> None:
                session.add(AccountRole(user_id=FATHER, role="admin"))

            await shop.run(promote)
            _, payload = await site.get("/api/admin/family", FATHER)
            [shared] = payload["families"]
            assert shared["capacity"] == 0
            assert [(item["devices"], item["closes_at"]) for item in shared["members"]] == [
                (0, None),
                (3, None),
                (0, None),
            ]

    check(scenario)


def test_a_number_and_no_limit_in_both_directions() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        async with shop.site() as site:
            # A number must not disconnect anything, so the panel has to answer first.
            assert await _save(site, mom, 3) == (502, "family_panel_unavailable")
            profile = await shop.connect(MOM, "phone", "tablet", "laptop")
            assert await _save(site, mom, 2) == (409, "family_devices_unavailable")
            assert await _numbers(shop, mom) == [0]
            assert await _save(site, mom, 3) == (200, "")
            assert await _limits(shop, OWNER, MOM) == [0, 3]

            # Without a limit nothing has to be counted.
            del shop.panel.devices[profile]
            assert await _save(site, mom, 0) == (200, "")
            assert await _limits(shop, OWNER, MOM) == [0, 0]
            # A new name alone changes nothing else.
            assert await _save(site, mom, 0, "Mother") == (200, "")
            assert await _limits(shop, OWNER, MOM) == [0, 0]
        assert (await shop.member(mom)).name == "Mother"

    check(scenario)


def test_no_limit_cannot_be_given_from_a_tariff_that_has_one() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        with pytest.raises(FamilyAccessError) as error:
            await shop.invite("Mom", 0)
        assert code(error) == "family_devices_unavailable"
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        async with shop.site() as site:
            # Here the panel has a say: nothing is offered that may be in use.
            plan = (await site.family())["plan"]
            assert (plan["occupied"], plan["devices_left"]) == (None, 0)
            assert await _invite(site, 1, "Friend") == (502, "family_panel_unavailable")
            await shop.connect(OWNER, "phone")
            await shop.connect(MOM, "mom-phone")
            assert await _invite(site, 0, "Friend") == (409, "family_devices_unavailable")
            assert await _save(site, joined.id, 0) == (409, "family_devices_unavailable")
        assert await _limits(shop, OWNER, MOM) == [3, 2]

    check(scenario)


def test_a_tariff_with_a_limit_gives_everybody_what_they_use() -> None:
    async def scenario(shop: FamilyShop) -> None:
        mom, friend = await _shares(shop, ("Mom", MOM), ("Friend", FRIEND))
        invited = await shop.invite("Father", 0, used=None)
        await shop.connect(MOM, "phone", "tablet", "laptop")
        await shop.connect(FRIEND)
        await shop.move(OWNER, "plus")
        await shop.tick()
        assert await _numbers(shop, mom, friend, invited.id) == [3, 1, 1]
        assert await _limits(shop, OWNER, MOM, FRIEND) == [5, 3, 1]
        assert (await shop.need(MOM)).tariff_key == "plus"
        assert (await shop.need(OWNER)).family_devices == 5
        assert (await shop.member(mom)).choose_until is None
        assert await _owners(shop) == []

    check(scenario)


def test_the_shops_own_change_of_tariff_there_and_back() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        await shop.connect(MOM, "phone", "tablet", "laptop")

        async def switch(tariff: str) -> None:
            assert await shop.run(
                lambda s: shop.service.switch_tariff_without_payment(
                    s, OWNER, tariff, "recalc_days"
                )
            )

        await switch("plus")
        # Until the worker has counted, nobody loses anything.
        assert await _limits(shop, OWNER, MOM) == [10, 0]
        await shop.tick()
        assert await _limits(shop, OWNER, MOM) == [7, 3]
        await switch("unlimited")
        await shop.tick()
        assert await _limits(shop, OWNER, MOM) == [0, 3]
        assert (await shop.need(MOM)).tariff_key == "unlimited"
        assert await _numbers(shop, mom) == [3]
        # The number counts again on the way back, before the worker too.
        await switch("plus")
        assert await _limits(shop, OWNER, MOM) == [7, 3]

    check(scenario)


@pytest.mark.parametrize("silence", ["no answer", "hanging"])
def test_a_silent_panel_leaves_one_person_for_the_next_pass(silence: str) -> None:
    async def scenario(shop: FamilyShop) -> None:
        mom, friend = await _shares(shop, ("Mom", MOM), ("Friend", FRIEND))
        await shop.connect(FRIEND, "phone", "tablet")
        profile = str((await shop.need(MOM)).panel_user_uuid)
        if silence == "hanging":
            shop.panel.hanging.add(profile)
        await shop.move(OWNER, "plus")
        await shop.tick()
        # The others do not wait.
        assert await _numbers(shop, mom, friend) == [0, 2]
        assert await _limits(shop, OWNER, MOM, FRIEND) == [8, 0, 2]
        assert (await shop.need(MOM)).tariff_key == "unlimited"
        # The quick pass keeps coming back until the panel answers.
        assert await _owners(shop) == [OWNER]
        async with shop.site() as site:
            # Counted as one device meanwhile: on this tariff nobody is without a limit.
            assert [item["devices"] for item in (await site.family())["members"]] == [1, 2]

        shop.panel.hanging.clear()
        await shop.connect(MOM, "phone", "tablet", "laptop")
        await shop.tick()
        assert await _numbers(shop, mom, friend) == [3, 2]
        assert await _limits(shop, OWNER, MOM, FRIEND) == [5, 3, 2]
        assert await _owners(shop) == []

    check(scenario)


@pytest.mark.parametrize("paused", [True, False])
def test_devices_of_people_who_wait_for_the_renewal_are_counted(paused: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        await shop.connect(MOM, "phone", "tablet", "laptop")
        # The unlimited tariff ends, and the owner renews with a limited one: days later or
        # within the minutes in which a charge may still come.
        ended = datetime.now(UTC) - (timedelta(days=1) if paused else timedelta(minutes=5))
        await shop.edit(OWNER, end_date=ended)
        await shop.edit(MOM, end_date=ended)
        await shop.tick()
        assert ((await shop.member(mom)).paused_at is not None) is paused
        assert await shop.active(MOM) is None
        await shop.move(OWNER, "plus", end_date=datetime.now(UTC) + timedelta(days=30))
        await shop.tick()
        assert await _numbers(shop, mom) == [3]
        assert await _limits(shop, OWNER, MOM) == [7, 3]

    check(scenario)


def test_paused_access_resumes_also_when_devices_cannot_be_counted() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        await shop.edit(OWNER, end_date=datetime.now(UTC) - timedelta(days=1))
        await shop.tick()
        await shop.move(OWNER, "plus", end_date=datetime.now(UTC) + timedelta(days=30))
        await shop.tick()
        # One device at once is better than no access, and the number follows.
        assert await _limits(shop, MOM) == [1]
        assert await _numbers(shop, mom) == [0]
        await shop.connect(MOM, "phone", "tablet")
        await shop.tick(full=True)
        assert await _numbers(shop, mom) == [2]
        assert await _limits(shop, OWNER, MOM) == [8, 2]

    check(scenario)


def test_too_many_devices_in_use_start_the_excess() -> None:
    async def scenario(shop: FamilyShop) -> None:
        people = await _shares(shop, ("Mom", MOM), ("Friend", FRIEND), ("Father", FATHER))
        for user_id in (MOM, FRIEND, FATHER):
            await shop.connect(user_id, f"phone-{user_id}", f"tablet-{user_id}")
        await shop.move(OWNER, "basic")
        await shop.tick()
        assert await _numbers(shop, *people) == [2, 2, 2]
        async with shop.site() as site:
            payload = await site.family()
            assert (payload["excess"]["people"], payload["excess"]["devices"]) == (1, 2)
            until = datetime.fromisoformat(payload["excess"]["until"])
            assert abs(until - datetime.now(UTC) - timedelta(days=7)) < timedelta(minutes=1)
            assert [item["closes_at"] for item in payload["members"]] == [
                None,
                None,
                payload["excess"]["until"],
            ]
        # Nobody is switched off before that day.
        assert await _limits(shop, MOM, FRIEND, FATHER) == [2, 2, 2]
        await shop.end_of_excess()
        await shop.tick()
        assert [(await shop.member(item)).status for item in people] == [
            "active",
            "active",
            "closed",
        ]

    check(scenario)


def test_an_old_invitation_gives_limited_access_right_after_the_move() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "unlimited", 40)
        invited = await shop.invite("Mom", 0, used=None)
        await shop.move(OWNER, "plus")
        async with shop.site() as site:
            token = str(invited.token)
            _, payload = await site.post("/api/family/invitation", token=token)
            assert payload["invitation"]["devices"] == 1
            assert (await site.post("/api/family/accept", MOM, token=token))[0] == 200
        # The worker has not seen the move yet.
        assert await _numbers(shop, invited.id) == [1]
        assert await _limits(shop, OWNER, MOM) == [9, 1]
        assert (await shop.need(OWNER)).family_devices == 1

    check(scenario)


def test_a_new_name_before_the_count_does_not_limit_the_person() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        await shop.connect(OWNER, "owner-phone")
        await shop.connect(MOM, "phone", "tablet", "laptop")
        await shop.move(OWNER, "plus")
        async with shop.site() as site:
            # A window opened before the move still says "no limit".
            assert await _save(site, mom, 0, "Mother") == (200, "")
        # One device would be less than the person uses, so the terms wait for the worker.
        assert await _limits(shop, MOM) == [0]
        await shop.tick()
        assert (await shop.member(mom)).name == "Mother"
        assert await _numbers(shop, mom) == [3]
        assert await _limits(shop, OWNER, MOM) == [7, 3]

    check(scenario)


def test_numbers_stay_on_a_tariff_without_a_limit() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        await shop.move(OWNER, "unlimited")
        profile = str((await shop.need(OWNER)).panel_user_uuid)
        # The change of the tariff lifts the owner's own limit.
        shop.panel.users[profile]["hwidDeviceLimit"] = 0
        await shop.tick()
        assert (await shop.need(MOM)).tariff_key == "unlimited"
        assert await _numbers(shop, joined.id) == [2]
        assert await _limits(shop, OWNER, MOM) == [0, 2]
        async with shop.site() as site:
            # The silent panel has nothing to say about lifting the limit.
            assert await _save(site, joined.id, 0) == (200, "")
        assert await _limits(shop, OWNER, MOM) == [0, 0]

    check(scenario)


def test_a_limit_set_by_the_administrator_is_found_by_the_quick_pass() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        await shop.connect(MOM, "phone", "tablet")
        # The tariff stays the same, only this customer's limit changes.
        await shop.edit(OWNER, hwid_device_limit=4, hwid_device_limit_is_override=True)
        assert await _owners(shop) == [OWNER]
        await shop.tick()
        assert await _numbers(shop, mom) == [2]
        assert await _limits(shop, OWNER, MOM) == [2, 2]
        assert await _owners(shop) == []

    check(scenario)


def test_a_waiting_invitation_takes_its_device_after_the_move() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "unlimited", 40)
        invited = await shop.invite("Mom", 0, used=None)
        assert await _owners(shop) == []
        await shop.move(OWNER, "plus")
        assert await _owners(shop) == [OWNER]
        await shop.tick()
        assert await _numbers(shop, invited.id) == [1]
        assert await _limits(shop, OWNER) == [9]
        assert await _owners(shop) == []

    check(scenario)


def test_a_plan_by_the_gigabyte_keeps_the_terms_until_the_day_comes() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        catalog = shop.service.settings.tariffs_config
        assert catalog is not None
        catalog.require("packs").hwid_device_limit = 5
        await shop.connect(MOM, "phone", "tablet")
        await shop.edit(OWNER, tariff_key="packs", hwid_device_limit=5)
        await shop.tick()
        # Nothing is sold there that could be shared, so the person keeps what they had.
        assert (await shop.need(MOM)).tariff_key == "unlimited"
        assert await _limits(shop, MOM) == [0]
        async with shop.site() as site:
            payload = await site.family()
            assert payload["excess"]["people"] == 1
            assert payload["members"][0]["closes_at"] == payload["excess"]["until"]
        await shop.end_of_excess()
        await shop.tick()
        assert (await shop.member(mom)).close_reason == "no_room"
        assert await shop.active(MOM) is None

    check(scenario)


def test_a_tariff_missing_from_the_catalog_keeps_people_without_a_limit() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        catalog = shop.service.settings.tariffs_config
        assert catalog is not None
        catalog.tariffs = [item for item in catalog.tariffs if item.key != "unlimited"]
        longer = datetime.now(UTC) + timedelta(days=90)
        await shop.edit(OWNER, end_date=longer)
        await shop.tick(full=True)
        assert (await shop.need(MOM)).end_date == longer
        assert await _limits(shop, MOM) == [0]
        assert await _numbers(shop, mom) == [0]

    check(scenario)


@pytest.mark.parametrize("silent", [False, True])
def test_a_merge_of_two_owners_counts_the_people_of_both(silent: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        profile = await shop.connect(MOM, "phone", "tablet")
        if silent:
            shop.panel.hanging.add(profile)
        await shop.subscribe(FATHER, "plus", 400)
        # The more expensive plan survives the merge.
        await shop.edit(FATHER, effective_monthly_price_rub=500)
        invited = await shop.run(
            lambda s: family_access.invite(
                s, shop.service, FATHER, name="F", devices=3, share_premium=False, occupied=1
            )
        )
        await shop.join(invited, FRIEND)
        await shop.merge(OWNER, FATHER)
        owner = await shop.need(FATHER)
        assert owner.tariff_key == "plus"
        for membership in (mom, invited.id):
            assert (await shop.member(membership)).owner_id == FATHER
        assert await _numbers(shop, mom, invited.id) == [0 if silent else 2, 3]
        shop.panel.hanging.clear()
        await shop.tick()
        assert await _numbers(shop, mom, invited.id) == [2, 3]
        assert (await shop.need(FATHER)).family_devices == 5
        assert await _limits(shop, FATHER, MOM, FRIEND) == [5, 2, 3]

    check(scenario)


def test_a_merged_person_stays_without_a_limit() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        await shop.merge(MOM, FRIEND)
        assert (await shop.member(mom)).member_id == FRIEND
        assert await _limits(shop, OWNER, FRIEND) == [0, 0]

    check(scenario)


def test_numbers_are_settled_before_anything_else_is_given_away() -> None:
    async def scenario(shop: FamilyShop) -> None:
        mom, friend = await _shares(shop, ("Mom", MOM), ("Friend", FRIEND))
        await shop.connect(OWNER, "owner-phone")
        await shop.connect(MOM, "phone", "tablet", "laptop")
        await shop.connect(FRIEND, "friend-phone", "friend-tablet")
        await shop.move(OWNER, "plus")
        async with shop.site() as site:
            # The worker has not come yet, and the owner already sees what is really free.
            payload = await site.family()
            assert [item["devices"] for item in payload["members"]] == [3, 2]
            assert (payload["plan"]["devices_left"], payload["excess"]) == (4, None)
            assert await _invite(site, 5, "Father") == (409, "family_devices_unavailable")
            assert await _invite(site, 4, "Father") == (200, "")
            assert await _save(site, mom, 3, "Mother") == (200, "")
        await shop.tick()
        assert await _numbers(shop, mom, friend) == [3, 2]
        assert await _limits(shop, OWNER, MOM, FRIEND) == [1, 3, 2]
        assert (await shop.member(friend)).choose_until is None

    check(scenario)


def test_nothing_is_given_while_the_devices_of_a_person_are_unknown() -> None:
    async def scenario(shop: FamilyShop) -> None:
        mom, friend = await _shares(shop, ("Mom", MOM), ("Friend", FRIEND))
        await shop.connect(OWNER, "owner-phone")
        await shop.connect(FRIEND, "phone", "tablet")
        shop.panel.hanging.add(str((await shop.need(MOM)).panel_user_uuid))
        await shop.move(OWNER, "plus")
        async with shop.site() as site:
            assert await _invite(site, 1, "Father") == (502, "family_panel_unavailable")
            assert await _save(site, friend, 4, "Friend") == (502, "family_panel_unavailable")
            # The owner sees one device for her meanwhile, and a new name needs no count.
            assert await _save(site, mom, 1, "Mother") == (200, "")
        assert (await shop.member(mom)).name == "Mother"
        assert await _numbers(shop, mom) == [0]
        assert await _limits(shop, MOM) == [0]

    check(scenario)


def test_devices_are_counted_together_and_before_anybody_has_to_wait() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _shares(shop, ("Mom", MOM), ("Friend", FRIEND), ("Father", FATHER))
        for user_id in (MOM, FRIEND, FATHER):
            await shop.connect(user_id, f"phone-{user_id}")
        await shop.move(OWNER, "plus")
        shop.panel.asked_together = 0
        order: list[str] = []
        lock, ask = family_access.lock_people, shop.panel.get_user_devices

        async def locked(*args: Any) -> None:
            order.append("lock")
            await lock(*args)

        async def asked(*args: Any, **kwargs: Any) -> Any:
            order.append("ask")
            return await ask(*args, **kwargs)

        with (
            patch.object(family_access, "lock_people", locked),
            patch.object(shop.panel, "get_user_devices", asked),
        ):
            await shop.tick()
        assert order[:4] == ["ask", "ask", "ask", "lock"]
        assert shop.panel.asked_together == 3

    check(scenario)


def test_a_panel_that_never_answers_is_not_waited_for() -> None:
    async def scenario(shop: FamilyShop) -> None:
        [mom] = await _shares(shop, ("Mom", MOM))
        await shop.move(OWNER, "plus")

        async def never(*_args: Any, **_kwargs: Any) -> None:
            await asyncio.Event().wait()

        with (
            patch.object(family_access, "_COUNT_TIMEOUT", 0.05),
            patch.object(shop.panel, "get_user_devices", never),
        ):
            await asyncio.wait_for(shop.tick(), 10)
        assert await _numbers(shop, mom) == [0]
        assert await _owners(shop) == [OWNER]

    check(scenario)


def test_the_tariff_limits_the_devices_of_every_person() -> None:
    async def scenario(shop: FamilyShop) -> None:
        # Nobody chose a number, and the owner still has no limit.
        [mom] = await _shares(shop, ("Mom", MOM), tariff="capped")
        assert await _limits(shop, OWNER, MOM) == [0, 3]
        assert (await shop.need(OWNER)).family_devices == 0
        async with shop.site() as site:
            view = await site.family()
            assert (view["plan"]["capacity"], view["plan"]["person_limit"]) == (0, 3)
            assert (view["plan"]["devices_left"], view["members"][0]["devices"]) == (3, 3)
            assert (await site.family(MOM))["access"]["devices"] == 3

            # Less is the owner's choice, more is not.
            await shop.connect(MOM, "phone")
            assert await _invite(site, 4, "Friend") == (409, "family_devices_unavailable")
            assert await _save(site, mom, 4) == (409, "family_devices_unavailable")
            assert await _save(site, mom, 2) == (200, "")
            assert await _limits(shop, MOM) == [2]
            # The whole limit is not a number of one's own: it follows the tariff.
            assert await _save(site, mom, 3) == (200, "")
            assert (await _limits(shop, MOM), await _numbers(shop, mom)) == ([3], [0])

        catalog = shop.service.settings.tariffs_config
        assert catalog is not None
        catalog.require("capped").family_member_devices = 5
        await shop.tick(full=True)
        assert await _limits(shop, OWNER, MOM) == [0, 5]
        # It is a finished state.
        with patch.object(shop.panel, "update_user_details_on_panel") as update:
            await shop.tick(full=True)
        update.assert_not_called()
        catalog.require("capped").family_member_devices = None
        await shop.tick(full=True)
        assert await _limits(shop, OWNER, MOM) == [0, 0]

    check(scenario)


@pytest.mark.parametrize("gone", ["subscription", "tariff"])
def test_the_limit_of_a_person_is_shown_while_the_owner_has_no_tariff(gone: str) -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _shares(shop, ("Mom", MOM), tariff="capped")
        if gone == "subscription":
            await shop.invite("Father", 0, used=None)
        await shop.subscribe(FRIEND, "basic", 30)

        async def administrator(session: AsyncSession) -> None:
            session.add(AccountRole(user_id=FRIEND, role="admin"))

        await shop.run(administrator)
        if gone == "tariff":
            catalog = shop.service.settings.tariffs_config
            assert catalog is not None
            catalog.tariffs = [item for item in catalog.tariffs if item.key != "capped"]
        else:
            await shop.edit(OWNER, is_active=False, end_date=datetime.now(UTC) - timedelta(days=1))
            await shop.tick()
        async with shop.site() as site:
            members = (await site.family())["members"]
            # An open invitation would give the same.
            assert {item["devices"] for item in members} == {3}
            _, payload = await site.get("/api/admin/family", FRIEND)
            shown = [item["devices"] for item in payload["families"][0]["members"]]
            assert shown == [3] * len(members)
            _, payload = await site.get(f"/api/admin/users/{MOM}/family", FRIEND)
            # Nothing was taken from the owner, so nothing would come back to them.
            assert (payload["received"]["devices"], payload["received"]["returns_devices"]) == (
                3,
                False,
            )

    check(scenario)


def test_the_limit_of_a_merged_person_is_that_of_the_access_they_have() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "capped", 40)
        friend = await shop.join(await shop.invite("Friend", 0, used=None), FRIEND)
        mom = await shop.join(await shop.invite("Mom", 1), MOM)
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, mom.id))
        await shop.merge(MOM, FRIEND)
        await shop.edit(OWNER, is_active=False, end_date=datetime.now(UTC) - timedelta(days=1))
        async with shop.site() as site:
            [shown] = (await site.family())["members"]
        assert (shown["id"], shown["devices"]) == (friend.id, 3)

    check(scenario)


def test_a_larger_number_waits_while_the_tariff_gives_less() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "unlimited", 40)
        mom = await shop.join(await shop.invite("Mom", 5, used=None), MOM)
        assert await _limits(shop, MOM) == [5]
        await shop.move(OWNER, "capped")
        await shop.tick()
        assert (await _limits(shop, OWNER, MOM), await _numbers(shop, mom.id)) == ([0, 3], [5])
        await shop.move(OWNER, "unlimited")
        await shop.tick()
        assert await _limits(shop, OWNER, MOM) == [0, 5]

        # On a tariff that divides its devices the limit of one person means nothing.
        await shop.move(OWNER, "capped")
        await shop.edit(OWNER, hwid_device_limit=10, hwid_device_limit_is_override=True)
        await shop.run(partial(shop.service.sync_hwid_device_limit_to_panel, user_id=OWNER))
        await shop.tick(full=True)
        assert await _limits(shop, OWNER, MOM) == [5, 5]

    check(scenario)
