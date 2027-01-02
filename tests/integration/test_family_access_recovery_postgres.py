"""Shared access when the owner renews late, changes plan or an administrator steps in."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import partial
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.payment_providers.shared.entitlement_context import (
    build_entitlement_context_snapshot,
    preflight_payment_entitlement,
)
from bot.services import family_access
from bot.services.family_access import FamilyAccessError
from bot.services.panel_webhook_service import PanelWebhookService
from bot.services.registration_invite_gate import evaluate_registration_invite
from bot.services.reward_worker import RewardWorker
from db.dal import family_dal
from db.models import AccountRole, Payment, ProviderMandate, Subscription, User
from db.reward_models import RewardGrant
from tests.support.family_shop import (
    FATHER,
    FRIEND,
    MAIN,
    MOM,
    OWNER,
    FamilyShop,
    check,
    code,
    needs_postgres,
)

pytestmark = needs_postgres


def _ago(**units: float) -> datetime:
    return datetime.now(UTC) - timedelta(**units)


async def _family(shop: FamilyShop, *, days: int = 40, devices: int = 2) -> int:
    await shop.subscribe(OWNER, "basic", days)
    return int((await shop.join(await shop.invite("Mom", devices), MOM)).id)


async def _owners(shop: FamilyShop) -> list[int]:
    return list(await shop.run(lambda s: family_dal.owners_to_check(s, datetime.now(UTC))))


def test_a_charge_minutes_after_the_end_goes_unnoticed() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        await shop.run(lambda s: _grant(s, MOM))
        await shop.edit(OWNER, end_date=_ago(minutes=6))
        await shop.edit(MOM, end_date=_ago(minutes=6))
        with patch.object(family_access, "defer_event_until_commit") as event:
            await shop.tick()
            # The days earned meanwhile must not become a plan that replaces the access.
            await RewardWorker(shop.factory, shop.service).tick()
            assert await shop.active(MOM) is None
            assert (await shop.member(membership)).paused_at is None
            later = datetime.now(UTC) + timedelta(days=30)
            await shop.edit(OWNER, end_date=later)
            await shop.tick()
        event.assert_not_called()
        sub = await shop.need(MOM)
        assert (sub.provider, sub.end_date) == ("family", later)

    check(scenario)


async def _grant(session: AsyncSession, user_id: int) -> None:
    session.add(RewardGrant(user_id=user_id, source="test", event_key="1", days=5))


def test_without_a_renewal_the_access_waits_and_says_so_once() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        await shop.edit(OWNER, end_date=_ago(minutes=20))
        with patch.object(family_access, "defer_event_until_commit") as event:
            await shop.tick()
            await shop.tick()
            await shop.tick(full=True)
        assert [call.args[1].reason for call in event.call_args_list] == ["owner_inactive"]
        assert (await shop.member(membership)).paused_at is not None
        assert await _owners(shop) == []
        # Bonus days keep waiting for the same reason as while the access works.
        await shop.run(lambda s: _grant(s, MOM))
        await RewardWorker(shop.factory, shop.service).tick()
        assert await shop.active(MOM) is None
        assert (await shop.member(membership)).status == "active"

    check(scenario)


@pytest.mark.parametrize(
    ("action", "reason"), [("owner", "closed_by_owner"), ("admin", "closed_by_admin")]
)
def test_closing_while_paused_is_announced(action: str, reason: str) -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        await shop.edit(OWNER, end_date=_ago(days=1))
        await shop.tick()
        with patch.object(family_access, "defer_event_until_commit") as event:
            await shop.run(
                lambda s: family_access.close(
                    s, shop.service, OWNER, membership, by_admin=action == "admin"
                )
            )
        assert [call.args[1].reason for call in event.call_args_list] == [reason]

    check(scenario)


def test_a_cancelled_invitation_never_ends_accepted_access() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        with pytest.raises(FamilyAccessError) as error:
            await shop.run(
                lambda s: family_access.close(s, shop.service, OWNER, membership, seen_as="invited")
            )
        assert code(error) == "family_already_accepted"
        assert (await shop.need(MOM)).provider == "family"

    check(scenario)


async def _accept(session: AsyncSession, *, service: Any, token: str, user_id: int) -> None:
    await family_access.accept(session, service, token=token, user_id=user_id)


def test_the_same_link_again_tells_that_the_access_is_open() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        invited = await shop.invite("Mom", 2)
        token = str(invited.token)
        await shop.join(invited, MOM)
        for user_id, expected in ((MOM, "family_already_open"), (FRIEND, "family_link_used")):
            with pytest.raises(FamilyAccessError) as error:
                await shop.run(partial(_accept, service=shop.service, token=token, user_id=user_id))
            assert code(error) == expected

    check(scenario)


def test_owner_on_a_plan_by_the_gigabyte_gets_time_to_change_it() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        await shop.edit(OWNER, tariff_key="packs", end_date=datetime.now(UTC) + timedelta(days=900))
        await shop.tick()
        member = await shop.member(membership)
        assert (member.status, member.choose_until is not None) == ("active", True)
        assert (await shop.need(MOM)).tariff_key == "basic"

        await shop.end_of_excess()
        await shop.tick()
        assert (await shop.member(membership)).close_reason == "no_room"
        assert await shop.active(MOM) is None

    check(scenario)


def test_a_plan_by_the_gigabyte_is_not_handed_out() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        invited = await shop.invite("Friend", 1)
        await shop.edit(OWNER, tariff_key="packs")
        with pytest.raises(FamilyAccessError) as error:
            await shop.join(invited, FRIEND)
        assert code(error) == "family_owner_inactive"
        await shop.run(
            lambda s: family_access.change(
                s,
                shop.service,
                OWNER,
                membership,
                name="Mother",
                devices=2,
                share_premium=False,
                occupied=1,
                member_occupied=1,
            )
        )
        assert (await shop.member(membership)).name == "Mother"
        assert (await shop.need(MOM)).tariff_key == "basic"

    check(scenario)


def test_panel_reminders_are_recognised_as_not_theirs() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)

        async def ask(session: AsyncSession, user_id: int) -> bool:
            user = await session.get(User, user_id)
            assert user is not None
            shared: bool = await PanelWebhookService._uses_shared_access(session, user)
            return shared

        assert await shop.run(partial(ask, user_id=MOM))
        assert not await shop.run(partial(ask, user_id=OWNER))
        # Also after the end, when the panel sends its last reminders.
        await shop.edit(OWNER, end_date=_ago(days=1))
        await shop.tick()
        assert await shop.run(partial(ask, user_id=MOM))

    check(scenario)


def test_closing_one_person_ends_the_excess_at_once() -> None:
    async def scenario(shop: FamilyShop) -> None:
        mom = await _family(shop)
        friend = (await shop.join(await shop.invite("Friend", 1), FRIEND)).id
        # Room for two devices besides the owner's own.
        await shop.edit(OWNER, hwid_device_limit=3, hwid_device_limit_is_override=True)
        await shop.tick(full=True)
        assert (await shop.member(mom)).choose_until is not None
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, friend))
        assert (await shop.member(mom)).choose_until is None

    check(scenario)


def test_an_unknown_tariff_leaves_the_people_connected() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        # The catalog lost the tariff that both rows name.
        catalog = shop.service.settings.tariffs_config
        assert catalog is not None
        catalog.tariffs = [tariff for tariff in catalog.tariffs if tariff.key != "basic"]
        longer = datetime.now(UTC) + timedelta(days=90)
        await shop.edit(OWNER, end_date=longer)
        await shop.tick(full=True)
        assert (await shop.member(membership)).paused_at is None
        sub = await shop.need(MOM)
        assert (sub.provider, sub.end_date, sub.hwid_device_limit) == ("family", longer, 2)
        assert await _owners(shop) == []

    check(scenario)


def test_access_resumed_without_the_owner_is_ended() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        await shop.edit(OWNER, end_date=_ago(days=1))
        await shop.tick()
        # What lifting a suspension does to the row of this person.
        await shop.edit(MOM, is_active=True, end_date=datetime.now(UTC) + timedelta(days=50))
        await shop.tick()
        assert await shop.active(MOM) is None
        assert (await shop.member(membership)).status == "active"
        assert await _owners(shop) == []

    check(scenario)


def test_people_of_a_banned_owner_lose_access_within_a_minute() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)

        async def ban(session: AsyncSession) -> None:
            user = await session.get(User, OWNER)
            assert user is not None
            user.is_banned = True

        await shop.run(ban)
        await shop.tick()
        assert await shop.active(MOM) is None
        assert await _owners(shop) == []

    check(scenario)


def test_a_former_owner_keeps_the_devices_somebody_gives_them() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)
        await shop.edit(OWNER, end_date=_ago(days=1))
        await shop.tick()
        await shop.subscribe(FATHER, "plus", 40)
        invited = await shop.run(
            lambda s: family_access.invite(
                s, shop.service, FATHER, name="A", devices=3, share_premium=False, occupied=1
            )
        )
        await shop.join(invited, OWNER)
        await shop.tick(full=True)
        await shop.tick()
        sub = await shop.need(OWNER)
        assert (sub.provider, sub.family_devices) == ("family", 0)
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 3
        assert await _owners(shop) == []

    check(scenario)


def test_servers_of_the_grace_period_do_not_outlive_it() -> None:
    async def scenario(shop: FamilyShop) -> None:
        grace = "33333333-3333-4333-8333-333333333333"
        await shop.subscribe(MOM, "lite", 10)
        profile = str((await shop.need(MOM)).panel_user_uuid)
        shop.panel.users[profile]["activeInternalSquads"] = [{"uuid": grace}]
        await shop.edit(
            MOM,
            is_active=False,
            end_date=_ago(days=1),
            grace_until=datetime.now(UTC) + timedelta(days=2),
            grace_internal_squad_uuid=grace,
        )
        await _family(shop)
        sub = await shop.need(MOM)
        assert (sub.grace_until, sub.grace_internal_squad_uuid) == (None, None)
        assert shop.panel.squads(profile) == {MAIN}

    check(scenario)


def test_merge_with_an_abandoned_mandate_keeps_the_paid_plan() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop, days=400)
        await shop.subscribe(FRIEND, "plus", 30)
        paid_until = (await shop.need(FRIEND)).end_date

        async def mandate(session: AsyncSession) -> None:
            payment = Payment(user_id=MOM, amount=100, currency="RUB", status="canceled")
            session.add(payment)
            await session.flush()
            session.add(
                ProviderMandate(
                    user_id=MOM,
                    provider="wata",
                    remote_id="abandoned",
                    anchor_payment_id=payment.payment_id,
                    provider_customer_id="mom",
                    period_days=30,
                )
            )

        await shop.run(mandate)
        await shop.merge(FRIEND, MOM)
        await shop.tick()
        sub = await shop.need(MOM)
        assert (sub.provider, sub.tariff_key) == ("platega", "plus")
        assert abs(sub.end_date - paid_until) < timedelta(minutes=2)

    check(scenario)


def test_an_invoice_from_before_the_invitation_is_still_honoured() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(MOM, "lite", 3, provider="trial")
        trial = await shop.need(MOM)
        payment: Any = SimpleNamespace(
            sale_mode="traffic_package@packs",
            tariff_key="packs",
            checkout_bundle_snapshot=None,
            entitlement_context_snapshot=build_entitlement_context_snapshot(
                sale_mode="traffic_package@packs", active_subscription=trial
            ),
        )
        await _family(shop)
        shared = await shop.need(MOM)
        assert shared.subscription_id == trial.subscription_id
        assert preflight_payment_entitlement(payment, shared).allowed

    check(scenario)


def test_a_price_change_does_not_touch_the_people() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)
        catalog = shop.service.settings.tariffs_config
        assert catalog is not None
        catalog.require("basic").prices_rub["1"] = 999
        with patch.object(shop.panel, "update_user_details_on_panel") as update:
            await shop.tick(full=True)
        update.assert_not_called()
        rows = await shop.run(
            lambda s: s.scalar(
                select(Subscription.gift_terms_snapshot).where(Subscription.user_id == MOM)
            )
        )
        assert "999" not in rows

    check(scenario)


def test_an_old_link_waits_until_the_owner_has_room() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        invited = await shop.invite("Mom", 4)
        other = await shop.invite("Friend", 3)
        # A smaller plan: five devices for the owner and two people with seven.
        await shop.edit(OWNER, tariff_key="basic", hwid_device_limit=5)

        async def conflict(session: AsyncSession) -> str:
            found: str = await family_access.owner_conflict(session, shop.service, OWNER)
            return found

        assert await shop.run(conflict) == "family_owner_no_room"
        with pytest.raises(FamilyAccessError) as error:
            await shop.join(invited, MOM)
        assert (code(error), error.value.status) == ("family_owner_no_room", 409)
        assert await shop.active(MOM) is None
        assert (await shop.member(invited.id)).status == "invited"

        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, other.id))
        assert await shop.run(conflict) == ""
        await shop.join(invited, MOM)
        assert (await shop.profile(MOM))["hwidDeviceLimit"] == 4

        await shop.edit(OWNER, end_date=_ago(days=1))
        assert await shop.run(conflict) == "family_owner_inactive"

    check(scenario)


@pytest.mark.parametrize("action", ["close", "leave"])
def test_ended_access_stays_ended_when_the_owners_limit_is_refused(action: str) -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        profile = str((await shop.need(MOM)).panel_user_uuid)
        owner_profile = str((await shop.need(OWNER)).panel_user_uuid)
        shop.panel.broken.add(owner_profile)

        async def end(session: AsyncSession) -> None:
            if action == "close":
                await family_access.close(session, shop.service, OWNER, membership)
            else:
                await family_access.leave(session, shop.service, MOM)

        await shop.run(end)
        assert (await shop.member(membership)).status == "closed"
        assert await shop.active(MOM) is None
        ends = datetime.fromisoformat(shop.panel.users[profile]["expireAt"])
        assert ends < datetime.now(UTC) + timedelta(minutes=2)
        # The worker sees that the devices are still to be returned and tries every minute.
        assert shop.panel.users[owner_profile]["hwidDeviceLimit"] == 3
        assert await _owners(shop) == [OWNER]
        await shop.tick()
        assert await _owners(shop) == [OWNER]

        shop.panel.broken.clear()
        await shop.tick()
        assert shop.panel.users[owner_profile]["hwidDeviceLimit"] == 5
        assert (await shop.need(OWNER)).family_devices == 0
        assert await _owners(shop) == []

    check(scenario)


def test_an_abandoned_person_who_joined_again_is_left_alone() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)
        # The list was read just before the person accepted another invitation.
        with patch.object(family_dal, "abandoned_members", AsyncMock(return_value=[MOM])):
            await shop.tick()
        assert (await shop.need(MOM)).provider == "family"
        assert (await shop.profile(MOM))["status"] == "ACTIVE"

    check(scenario)


@pytest.mark.parametrize("switch", ["off", "admin_only"])
def test_links_sent_earlier_stop_with_the_feature(switch: str) -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        await shop.join(await shop.invite("Mom", 1), MOM)
        invited = await shop.invite("Friend", 1)
        settings = shop.service.settings
        settings.REGISTRATION_INVITE_ONLY_ENABLED = True

        async def registers(session: AsyncSession) -> bool:
            checked = await evaluate_registration_invite(
                session,
                f"family_{invited.token}",
                settings=settings,
                current_user_id=None,
                source="telegram_start",
            )
            assert checked.enabled
            return bool(checked.allowed)

        assert await shop.run(registers)
        if switch == "off":
            settings.FAMILY_ACCESS_ENABLED = False
        else:
            settings.FAMILY_ACCESS_ADMIN_ONLY = True
        assert not await shop.run(registers)
        with pytest.raises(FamilyAccessError) as error:
            await shop.join(invited, FRIEND)
        assert (code(error), error.value.status) == ("family_disabled", 403)

        # Whoever already has access keeps it.
        await shop.tick(full=True)
        assert (await shop.need(MOM)).provider == "family"

        async def promote(session: AsyncSession) -> None:
            session.add(AccountRole(user_id=OWNER, role="admin"))

        await shop.run(promote)
        # An administrator who tries the feature invites people without a role.
        assert await shop.run(registers) is (switch == "admin_only")
        if switch == "admin_only":
            await shop.join(invited, FRIEND)
            assert (await shop.need(FRIEND)).provider == "family"

    check(scenario)


def test_only_wrong_device_counts_bring_an_owner_back_to_the_worker() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)
        await shop.subscribe(FATHER, "plus", 40)
        assert await _owners(shop) == []
        # A row that forgot its people, and one that remembers people it does not have.
        await shop.edit(OWNER, family_devices=0)
        assert await _owners(shop) == [OWNER]
        await shop.edit(FATHER, family_devices=1)
        assert await _owners(shop) == [OWNER, FATHER]
        await shop.tick()
        assert await _owners(shop) == []
        assert (await shop.need(OWNER)).family_devices == 2
        assert (await shop.need(FATHER)).family_devices == 0
        # An ended row is counted again when it is renewed.
        await shop.edit(OWNER, is_active=False, family_devices=2)
        await shop.run(partial(_forget, owner_id=OWNER))
        assert await _owners(shop) == [OWNER]

    check(scenario)


async def _forget(session: AsyncSession, *, owner_id: int) -> None:
    for member in await family_dal.open_for_owner(session, owner_id):
        member.status = family_dal.CLOSED
