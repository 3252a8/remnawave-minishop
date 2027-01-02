"""Disposable PostgreSQL only: shared access follows the owner's subscription."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services import family_access
from bot.services.family_access import FamilyAccessError
from bot.services.family_premium_pool import owner_premium_allowance, sharers_premium_usage
from db.dal import family_dal, subscription_dal
from db.family_models import FamilyMember
from tests.support.family_shop import (
    FATHER,
    FRIEND,
    MAIN,
    MOM,
    OWNER,
    PREMIUM,
    FamilyShop,
    check,
    code,
    needs_postgres,
)

pytestmark = needs_postgres


def test_invited_person_gets_devices_taken_from_the_owner() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        invited = await shop.invite("  Mom  ", 2)
        assert invited.name == "Mom"
        # Devices are reserved before the link is opened.
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 3

        joined = await shop.join(invited, MOM)
        sub = await shop.need(MOM)
        owner = await shop.need(OWNER)
        assert joined.token is None
        assert (sub.provider, sub.tariff_key, sub.end_date) == ("family", "basic", owner.end_date)
        profile = await shop.profile(MOM)
        assert profile["hwidDeviceLimit"] == 2
        assert shop.panel.squads(str(sub.panel_user_uuid)) == {MAIN}
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 3

    check(scenario)


def test_premium_servers_are_given_only_when_shared() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        await shop.join(await shop.invite("Mom", 1, premium=True), MOM)
        assert shop.panel.squads(str((await shop.need(MOM)).panel_user_uuid)) == {MAIN, PREMIUM}

    check(scenario)


def test_invitation_limits() -> None:
    async def scenario(shop: FamilyShop) -> None:
        with pytest.raises(FamilyAccessError) as error:
            await shop.invite("Mom", 1)
        assert code(error) == "family_not_in_plan"
        await shop.subscribe(OWNER, "basic", 40)
        with pytest.raises(FamilyAccessError) as error:
            await shop.invite("Mom", 4, used=2)
        assert code(error) == "family_devices_unavailable"
        await shop.invite("Mom", 3, used=2)
        with pytest.raises(FamilyAccessError) as error:
            await shop.invite("Friend", 1, used=2)
        assert code(error) == "family_devices_unavailable"
        await shop.invite("Friend", 1, used=1)
        with pytest.raises(FamilyAccessError) as error:
            await shop.invite("Father", 1, used=0)
        assert code(error) == "family_full"

    check(scenario)


def test_link_works_once_and_not_for_a_paying_customer() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        await shop.subscribe(FRIEND, "lite", 10)
        invited = await shop.invite("Mom", 1)
        with pytest.raises(FamilyAccessError) as error:
            await shop.join(invited, OWNER)
        assert code(error) == "family_own_link"
        with pytest.raises(FamilyAccessError) as error:
            await shop.join(invited, FRIEND)
        assert code(error) == "family_own_subscription"
        token = str(invited.token)
        await shop.join(invited, MOM)
        with pytest.raises(FamilyAccessError) as error:
            await shop.join(SimpleNamespace(token=token), FATHER)  # type: ignore[arg-type]
        assert code(error) == "family_link_used"

    check(scenario)


def test_trial_gives_way_to_shared_access() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        await shop.subscribe(MOM, "basic", 2, provider="trial")
        await shop.join(await shop.invite("Mom", 1), MOM)
        assert (await shop.need(MOM)).provider == "family"
        assert (await shop.profile(MOM))["hwidDeviceLimit"] == 1

    check(scenario)


def test_access_follows_every_change_of_the_owners_end() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 5)
        await shop.join(await shop.invite("Mom", 2), MOM)
        for days in (400, 20):
            end_at = datetime.now(UTC) + timedelta(days=days)
            await shop.edit(OWNER, end_date=end_at)
            await shop.tick()
            assert (await shop.need(MOM)).end_date == end_at
            expires = datetime.fromisoformat((await shop.profile(MOM))["expireAt"])
            assert abs(expires - end_at) < timedelta(seconds=1)

    check(scenario)


def test_expired_owner_pauses_access_and_renewal_restores_it() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 5)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        reference = str((await shop.need(MOM)).panel_user_uuid)
        past = datetime.now(UTC) - timedelta(minutes=1)
        await shop.edit(OWNER, end_date=past)
        await shop.tick()
        assert await shop.active(MOM) is None
        ends = datetime.fromisoformat(shop.panel.users[reference]["expireAt"])
        assert ends < datetime.now(UTC) + timedelta(minutes=2)
        assert (await shop.member(joined.id)).paused_at is not None
        await shop.tick()

        end_at = datetime.now(UTC) + timedelta(days=30)
        await shop.edit(OWNER, end_date=end_at)
        await shop.tick()
        sub = await shop.need(MOM)
        assert (sub.end_date, sub.panel_user_uuid) == (end_at, reference)
        assert (await shop.member(joined.id)).paused_at is None

    check(scenario)


def test_suspended_owner_stops_access() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 5)
        await shop.join(await shop.invite("Mom", 2), MOM)
        await shop.edit(OWNER, suspended_at=datetime.now(UTC))
        await shop.tick()
        assert await shop.active(MOM) is None

    check(scenario)


def test_own_purchase_ends_the_membership_and_returns_devices() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        # What a successful payment leaves behind on the same profile.
        end_at = datetime.now(UTC) + timedelta(days=30)
        await shop.edit(
            MOM, provider="platega", tariff_key="lite", gift_terms_snapshot=None, end_date=end_at
        )
        paid = dict(await shop.profile(MOM))
        with patch.object(family_access, "defer_event_until_commit") as event:
            await shop.tick()
        closed = await shop.member(joined.id)
        assert (closed.status, closed.close_reason) == ("closed", "own_subscription")
        # The owner hears that the devices are back; the paid profile is not touched.
        assert [call.args[1].reason for call in event.call_args_list] == ["own_subscription"]
        assert await shop.profile(MOM) == paid
        assert (await shop.need(MOM)).end_date == end_at
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 5

    check(scenario)


def test_owner_changes_and_closes_access() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)

        async def change(devices: int, *, used: int = 2, member_used: int = 1) -> None:
            await shop.run(
                lambda s: family_access.change(
                    s,
                    shop.service,
                    OWNER,
                    joined.id,
                    name="Mother",
                    devices=devices,
                    share_premium=False,
                    occupied=used,
                    member_occupied=member_used,
                )
            )

        await change(3)
        assert (await shop.profile(MOM))["hwidDeviceLimit"] == 3
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 2
        with pytest.raises(FamilyAccessError):
            await change(4)
        with pytest.raises(FamilyAccessError):
            await change(1, member_used=2)
        await change(1)
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 4

        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, joined.id))
        assert await shop.active(MOM) is None
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 5

    check(scenario)


def test_smaller_tariff_gives_the_owner_time_to_choose() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        people = [
            await shop.join(await shop.invite(name, 1), user_id)
            for name, user_id in (("Mom", MOM), ("Friend", FRIEND), ("Father", FATHER))
        ]
        await shop.edit(OWNER, tariff_key="basic", hwid_device_limit=5)
        await shop.tick()
        # Everyone keeps the access while the owner decides.
        assert all([await shop.active(item) for item in (MOM, FRIEND, FATHER)])
        assert (await shop.member(people[0].id)).choose_until is not None
        with pytest.raises(FamilyAccessError) as error:
            await shop.run(
                lambda s: family_access.keep_only(s, shop.service, OWNER, [m.id for m in people])
            )
        assert code(error) == "family_full"
        await shop.run(
            lambda s: family_access.keep_only(s, shop.service, OWNER, [people[0].id, people[2].id])
        )
        assert await shop.active(FRIEND) is None
        assert await shop.active(FATHER) is not None
        assert (await shop.member(people[2].id)).choose_until is None

    check(scenario)


def test_without_a_choice_the_first_invited_stay() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        people = [
            await shop.join(await shop.invite(name, 2), user_id)
            for name, user_id in (("Mom", MOM), ("Friend", FRIEND), ("Father", FATHER))
        ]
        await shop.edit(OWNER, tariff_key="basic", hwid_device_limit=5)
        await shop.tick()

        async def expire(session: AsyncSession) -> None:
            for member in await family_dal.open_for_owner(session, OWNER):
                member.choose_until = datetime.now(UTC) - timedelta(seconds=1)

        await shop.run(expire)
        await shop.tick()
        assert [(await shop.member(m.id)).status for m in people] == ["active", "active", "closed"]
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 1

    check(scenario)


def test_unused_invitation_expires_and_frees_devices() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        invited = await shop.invite("Mom", 2)

        async def expire(session: AsyncSession) -> None:
            member = await session.get(FamilyMember, invited.id)
            assert member is not None
            member.invite_expires_at = datetime.now(UTC) - timedelta(seconds=1)

        await shop.run(expire)
        with pytest.raises(FamilyAccessError) as error:
            await shop.join(invited, MOM)
        assert code(error) == "family_link_expired"
        await shop.tick()
        assert (await shop.member(invited.id)).close_reason == "expired"
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 5

    check(scenario)


def test_unavailable_panel_leaves_everything_as_it_was() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        shop.panel.available = False
        with pytest.raises(FamilyAccessError) as error:
            await shop.run(lambda s: family_access.close(s, shop.service, OWNER, joined.id))
        assert code(error) == "family_panel_unavailable"
        assert (await shop.member(joined.id)).status == "active"
        assert await shop.active(MOM) is not None

        end_at = datetime.now(UTC) + timedelta(days=90)
        await shop.edit(OWNER, end_date=end_at)
        await shop.tick()
        assert (await shop.need(MOM)).end_date != end_at
        shop.panel.available = True
        await shop.tick()
        assert (await shop.need(MOM)).end_date == end_at

    check(scenario)


def test_bonus_days_wait_for_the_persons_own_subscription() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        await shop.join(await shop.invite("Mom", 2), MOM)
        before = (await shop.need(MOM)).end_date
        assert (
            await shop.run(
                lambda s: shop.service.extend_active_subscription_days(s, MOM, 7, "referral")
            )
            is None
        )
        assert (await shop.need(MOM)).end_date == before

    check(scenario)


def test_access_without_a_membership_is_ended() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)

        async def forget(session: AsyncSession) -> None:
            await session.delete(await session.get_one(FamilyMember, joined.id))

        await shop.run(forget)
        await shop.tick()
        assert await shop.active(MOM) is None

    check(scenario)


def test_premium_traffic_is_one_allowance_for_everyone() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        mom = await shop.join(await shop.invite("Mom", 1, premium=True), MOM)
        await shop.join(await shop.invite("Friend", 1), FRIEND)
        await shop.edit(
            OWNER,
            premium_baseline_bytes=65,
            premium_topup_balance_bytes=10,
            premium_bonus_bytes=5,
            premium_used_bytes=30,
        )
        spent: dict[str, int] = {
            str((await shop.need(MOM)).panel_user_uuid): 7,
            str((await shop.need(FRIEND)).panel_user_uuid): 100,
        }

        asked: list[tuple[str, str]] = []

        async def usage(reference: str, first: str, last: str) -> int | None:
            asked.append((first, last))
            return spent[reference]

        async def unknown(_reference: str, _first: str, _last: str) -> int | None:
            return None

        today = datetime.now(UTC).date().isoformat()

        async def spend(session: AsyncSession, count: Any) -> int | None:
            owner = await subscription_dal.get_active_subscription_by_user_id(session, OWNER)
            assert owner is not None
            used: int | None = await sharers_premium_usage(
                session, owner, count, start_date="2026-01-01", end_date="2099-01-01"
            )
            return used

        async def allowances(session: AsyncSession) -> None:
            owner = await subscription_dal.get_active_subscription_by_user_id(session, OWNER)
            person = await subscription_dal.get_active_subscription_by_user_id(session, MOM)
            other = await subscription_dal.get_active_subscription_by_user_id(session, FRIEND)
            assert owner is not None and person is not None and other is not None
            # Only people with shared premium servers spend the owner's allowance.
            assert await spend(session, usage) == 7
            # Traffic from before the person joined is not charged to the owner.
            assert asked == [(today, "2099-01-01")]
            assert await spend(session, unknown) is None
            allowance = await owner_premium_allowance(session, person)
            assert allowance is not None
            assert (allowance.limit_bytes, allowance.used_bytes) == (80, 30)
            assert await owner_premium_allowance(session, owner) is None
            assert await owner_premium_allowance(session, other) is None

        await shop.run(allowances)
        # Closing the access keeps what was spent, or a new person would start from zero.
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, mom.id))
        asked.clear()
        assert await shop.run(lambda s: spend(s, usage)) == 7
        assert asked == [(today, today)]

    check(scenario)


def test_administrator_finds_a_family_by_either_side() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        await shop.join(await shop.invite("Mom", 1), MOM)
        await shop.invite("Friend", 1)

        async def find(query: str) -> tuple[list[int], int]:
            found: tuple[list[int], int] = await shop.run(
                lambda s: family_dal.search_owners(s, query=query, page=0, page_size=25)
            )
            return found

        for query in ("", "mom", str(MOM), str(OWNER)):
            assert await find(query) == ([OWNER], 1)
        assert await find("nobody") == ([], 0)
        assert await shop.run(family_dal.totals) == {
            "owners": 1,
            "active": 1,
            "invited": 1,
            "own_subscription": 0,
        }

    check(scenario)


@pytest.mark.parametrize("had_a_subscription", [True, False])
def test_merged_person_keeps_the_access_on_the_surviving_account(had_a_subscription: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        if had_a_subscription:
            await shop.subscribe(FRIEND, "lite", 10)
            await shop.edit(FRIEND, is_active=False, end_date=datetime.now(UTC) - timedelta(days=5))
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        await shop.merge(MOM, FRIEND)
        member = await shop.member(joined.id)
        assert (member.status, member.member_id, member.paused_at) == ("active", FRIEND, None)
        sub = await shop.need(FRIEND)
        assert sub.provider == "family"
        assert sub.end_date == (await shop.need(OWNER)).end_date
        assert (await shop.profile(FRIEND))["hwidDeviceLimit"] == 2
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 3

    check(scenario)


@pytest.mark.parametrize("person_survives", [True, False])
def test_merge_never_adds_shared_days_to_a_paid_subscription(person_survives: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 400)
        await shop.subscribe(FRIEND, "plus", 10)
        paid_until = (await shop.need(FRIEND)).end_date
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        source, target = (FRIEND, MOM) if person_survives else (MOM, FRIEND)
        await shop.merge(source, target)
        sub = await shop.need(target)
        assert (sub.provider, sub.tariff_key) == ("platega", "plus")
        assert abs(sub.end_date - paid_until) < timedelta(minutes=2)
        assert (await shop.member(joined.id)).close_reason == "own_subscription"
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 5

    check(scenario)


def test_trial_of_the_merged_account_does_not_replace_shared_access() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        joined = await shop.join(await shop.invite("Mom", 2), MOM)
        await shop.subscribe(FRIEND, "lite", 3, provider="trial")
        await shop.merge(FRIEND, MOM)
        sub = await shop.need(MOM)
        assert (sub.provider, sub.tariff_key) == ("family", "basic")
        assert sub.end_date == (await shop.need(OWNER)).end_date
        assert (await shop.member(joined.id)).status == "active"

    check(scenario)


@pytest.mark.parametrize("owner_survives", [True, False])
def test_owner_merged_with_their_own_person_gets_the_devices_back(owner_survives: bool) -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        ends = (await shop.need(OWNER)).end_date
        mom = await shop.join(await shop.invite("Mom", 2), MOM)
        friend = await shop.join(await shop.invite("Friend", 1), FRIEND)
        source, target = (MOM, OWNER) if owner_survives else (OWNER, MOM)
        await shop.merge(source, target)
        assert (await shop.member(mom.id)).close_reason == "account_merged"
        assert (await shop.member(friend.id)).owner_id == target
        sub = await shop.need(target)
        assert (sub.provider, sub.family_devices) == ("platega", 1)
        assert abs(sub.end_date - ends) < timedelta(minutes=2)
        assert (await shop.profile(target))["hwidDeviceLimit"] == 4

    check(scenario)
