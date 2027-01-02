"""Shared access against the rest of the shop: bonuses, add-ons, bans, failures and merges."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.payment_providers.shared.entitlement_context import (
    EntitlementContextError,
    build_entitlement_context_snapshot,
    preflight_payment_entitlement,
)
from bot.services import family_access
from bot.services.referral_accrual_worker import ReferralAccrualWorker
from bot.services.reward_worker import RewardWorker
from db.dal.promo_usage_dal import new_customer_redemption_allowed
from db.dal.user_merge_dal import UserMergeConflictError
from db.models import AccountRole, Payment, Subscription, User
from db.referral_accrual_models import ReferralPeriodAccrual
from db.reward_models import RewardGrant
from tests.support.family_shop import (
    FATHER,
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


async def _family(shop: FamilyShop, *, days: int = 360, premium: bool = False) -> int:
    await shop.subscribe(OWNER, "basic", days)
    return int((await shop.join(await shop.invite("Mom", 2, premium=premium), MOM)).id)


async def _user(shop: FamilyShop, user_id: int) -> User:
    user: User = await shop.run(lambda s: s.get(User, user_id))
    return user


def test_bonus_days_never_count_from_the_owners_end() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)

        async def earn(session: AsyncSession) -> None:
            payment = Payment(user_id=FATHER, amount=100, currency="RUB", status="succeeded")
            session.add(payment)
            await session.flush()
            session.add(
                ReferralPeriodAccrual(
                    payment_id=payment.payment_id,
                    referee_user_id=FATHER,
                    user_id=MOM,
                    role="inviter",
                    days=3,
                )
            )
            session.add(RewardGrant(user_id=MOM, source="test", event_key="1", days=5))

        await shop.run(earn)
        referral = ReferralAccrualWorker(shop.factory, SimpleNamespace(), shop.service)  # type: ignore[arg-type]
        reward = RewardWorker(shop.factory, shop.service)

        async def deliver() -> None:
            async def due(session: AsyncSession) -> None:
                for model in (ReferralPeriodAccrual, RewardGrant):
                    for row in await session.scalars(select(model)):
                        row.next_attempt_at = None

            await shop.run(due)
            accrual_id = await shop.run(
                lambda s: s.scalar(select(ReferralPeriodAccrual.accrual_id))
            )
            await referral._apply(accrual_id, MOM)
            await reward.tick()

        for _ in range(15):
            await deliver()
        accrual = await shop.run(lambda s: s.scalar(select(ReferralPeriodAccrual)))
        grant = await shop.run(lambda s: s.scalar(select(RewardGrant)))
        assert (accrual.state, accrual.target_end_date) == ("pending", None)
        # Waiting is not a failure: the earned days must survive a long shared access.
        assert (grant.status, grant.attempts, grant.target_end_date) == ("pending", 0, None)
        assert (await _user(shop, MOM)).period_accrual_reserved_until is None

        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, membership))
        await deliver()
        sub = await shop.need(MOM)
        assert sub.provider != "family"
        assert sub.end_date < datetime.now(UTC) + timedelta(days=9)

    check(scenario)


def test_add_ons_and_plan_changes_are_not_sold_to_the_person() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)
        sub = await shop.need(MOM)
        for sale_mode in ("topup@basic", "premium_topup@basic", "hwid_devices@basic"):
            with pytest.raises(EntitlementContextError, match="shared_access"):
                build_entitlement_context_snapshot(sale_mode=sale_mode, active_subscription=sub)
        stale = SimpleNamespace(
            sale_mode="premium_topup@basic", tariff_key="basic", checkout_bundle_snapshot=None
        )
        assert preflight_payment_entitlement(stale, sub).reason == "shared_access"
        changed = await shop.run(
            lambda s: shop.service.switch_tariff_without_payment(s, MOM, "plus", "recalc_days")
        )
        assert changed is None
        assert (await shop.need(MOM)).tariff_key == "basic"

    check(scenario)


def test_own_purchase_does_not_depend_on_what_happens_to_the_shared_access() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        payment: Any = SimpleNamespace(
            sale_mode="subscription@plus",
            tariff_key="plus",
            checkout_bundle_snapshot=None,
            entitlement_context_snapshot=build_entitlement_context_snapshot(
                sale_mode="subscription@plus",
                active_subscription=await shop.need(MOM),
                bind_to_active_subscription=False,
            ),
        )
        assert preflight_payment_entitlement(payment, await shop.need(MOM)).allowed
        traffic: Any = SimpleNamespace(
            sale_mode="traffic_package@packs",
            tariff_key="packs",
            checkout_bundle_snapshot=None,
            entitlement_context_snapshot=build_entitlement_context_snapshot(
                sale_mode="traffic_package@packs", active_subscription=await shop.need(MOM)
            ),
        )
        assert preflight_payment_entitlement(traffic, await shop.need(MOM)).allowed
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, membership))
        assert preflight_payment_entitlement(payment, None).allowed
        assert preflight_payment_entitlement(traffic, None).allowed

    check(scenario)


def test_devices_return_to_an_owner_whose_plan_ended_meanwhile() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "basic", 40)
        invited = await shop.invite("Mom", 2)
        past = datetime.now(UTC) - timedelta(days=1)
        await shop.edit(OWNER, is_active=False, end_date=past)

        async def expire(session: AsyncSession) -> None:
            row = await session.get(type(invited), invited.id)
            assert row is not None
            row.invite_expires_at = past

        await shop.run(expire)
        await shop.tick()
        await shop.edit(OWNER, is_active=True, end_date=datetime.now(UTC) + timedelta(days=30))
        assert (await shop.need(OWNER)).family_devices == 0

    check(scenario)


def test_devices_return_when_the_persons_account_is_deleted() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)

        async def remove(session: AsyncSession) -> None:
            await session.execute(delete(Subscription).where(Subscription.user_id == MOM))
            await session.execute(delete(User).where(User.user_id == MOM))

        await shop.run(remove)
        await shop.tick()
        assert (await shop.need(OWNER)).family_devices == 0
        assert (await shop.profile(OWNER))["hwidDeviceLimit"] == 5

    check(scenario)


def test_a_banned_person_stays_switched_off() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop, days=40)
        profile = await shop.profile(MOM)

        async def ban(session: AsyncSession, banned: bool) -> None:
            user = await session.get(User, MOM)
            assert user is not None
            user.is_banned = banned

        await shop.run(lambda s: ban(s, True))
        profile["status"] = "DISABLED"
        longer = datetime.now(UTC) + timedelta(days=70)
        await shop.edit(OWNER, end_date=longer)
        await shop.tick(full=True)
        assert (await shop.profile(MOM))["status"] == "DISABLED"
        await shop.run(lambda s: ban(s, False))
        await shop.tick()
        assert (await shop.need(MOM)).end_date == longer

    check(scenario)


def test_one_persons_failure_does_not_stop_the_others() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop, days=40)
        await shop.join(await shop.invite("Friend", 1), FRIEND)
        reference = str((await shop.need(MOM)).panel_user_uuid)
        shop.panel.broken.add(reference)
        before, longer = (await shop.need(MOM)).end_date, datetime.now(UTC) + timedelta(days=70)
        await shop.edit(OWNER, end_date=longer)
        await shop.tick()
        assert (await shop.need(FRIEND)).end_date == longer
        # Nothing of the refused change is stored, so the next minute repeats it.
        assert (await shop.need(MOM)).end_date == before
        shop.panel.broken.clear()
        await shop.tick()
        assert (await shop.need(MOM)).end_date == longer

        shop.panel.broken.add(reference)
        await shop.edit(OWNER, is_active=False, end_date=datetime.now(UTC) - timedelta(days=1))
        await shop.tick()
        assert await shop.active(FRIEND) is None
        assert await shop.active(MOM) is not None
        shop.panel.broken.clear()
        await shop.tick()
        assert await shop.active(MOM) is None

    check(scenario)


def test_a_refused_closure_does_not_stop_the_others() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await shop.subscribe(OWNER, "plus", 40)
        mom, friend, father = [
            (await shop.join(await shop.invite(name, 2), user_id)).id
            for name, user_id in (("Mom", MOM), ("Friend", FRIEND), ("Father", FATHER))
        ]
        # Room for two devices next to the owner's own: only the first person stays.
        await shop.move(OWNER, "basic")
        await shop.edit(OWNER, hwid_device_limit=3, hwid_device_limit_is_override=True)
        await shop.tick()
        await shop.end_of_excess()
        longer = datetime.now(UTC) + timedelta(days=70)
        await shop.edit(OWNER, end_date=longer)
        shop.panel.broken.add(str((await shop.need(FRIEND)).panel_user_uuid))
        await shop.tick()
        assert await shop.active(FATHER) is None
        assert (await shop.need(MOM)).end_date == longer
        assert (await shop.member(friend)).status == "active"

        shop.panel.broken.clear()
        await shop.tick()
        for membership in (friend, father):
            assert (await shop.member(membership)).close_reason == "no_room"
        assert await shop.active(FRIEND) is None
        assert (await shop.member(mom)).choose_until is None

    check(scenario)


def test_premium_servers_leave_together_with_the_permission() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop, premium=True)
        reference = str((await shop.need(MOM)).panel_user_uuid)
        assert shop.panel.squads(reference) == {MAIN, PREMIUM}
        await shop.run(
            lambda s: family_access.change(
                s,
                shop.service,
                OWNER,
                membership,
                name="Mom",
                devices=2,
                share_premium=False,
                occupied=1,
                member_occupied=1,
            )
        )
        assert shop.panel.squads(reference) == {MAIN}

    check(scenario)


def test_shared_access_is_not_a_past_purchase_for_new_customer_codes() -> None:
    async def scenario(shop: FamilyShop) -> None:
        membership = await _family(shop)
        await shop.run(lambda s: family_access.close(s, shop.service, OWNER, membership))
        assert await shop.run(lambda s: new_customer_redemption_allowed(s, MOM))

    check(scenario)


def test_refused_merge_leaves_the_panel_alone() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)
        await shop.subscribe(FRIEND, "lite", 10)
        before = dict(await shop.profile(MOM))
        await shop.run(lambda s: _privilege(s, MOM))
        with pytest.raises(UserMergeConflictError):
            await shop.merge(MOM, FRIEND)
        assert await shop.profile(MOM) == before
        assert (await shop.need(MOM)).provider == "family"

    check(scenario)


async def _privilege(session: AsyncSession, user_id: int) -> None:
    session.add(AccountRole(user_id=user_id, role="admin"))


def test_merge_repeats_what_the_panel_refused() -> None:
    async def scenario(shop: FamilyShop) -> None:
        await _family(shop)
        await shop.subscribe(FRIEND, "lite", 10)
        await shop.edit(FRIEND, is_active=False, end_date=datetime.now(UTC) - timedelta(days=5))
        friend = str((await _user(shop, FRIEND)).panel_user_uuid)
        shop.panel.broken.add(friend)
        await shop.merge(MOM, FRIEND)
        assert await shop.active(FRIEND) is None
        shop.panel.broken.clear()
        await shop.tick()
        sub = await shop.need(FRIEND)
        assert (sub.provider, sub.end_date) == ("family", (await shop.need(OWNER)).end_date)

    check(scenario)
