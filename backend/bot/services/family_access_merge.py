"""Keep shared access right when two accounts of one person become one."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services import family_access
from bot.services.subscription_service_impl.entitlement_helpers import yields_to_purchase
from db.dal import family_dal, subscription_dal, user_dal
from db.models import Subscription

if TYPE_CHECKING:
    from bot.services.subscription_service_impl.core import SubscriptionService


async def _has_own_subscription(session: AsyncSession, user_id: int) -> bool:
    active = await subscription_dal.get_active_subscription_by_user_id(session, user_id)
    return active is not None and not yields_to_purchase(active)


async def _has_profile(session: AsyncSession, user_id: int) -> bool:
    user = await user_dal.get_user_by_id(session, user_id)
    return bool(user and user.panel_user_uuid) or bool(
        await session.scalar(
            select(Subscription.subscription_id).where(Subscription.user_id == user_id).limit(1)
        )
    )


async def lock(session: AsyncSession, source_user_id: int, target_user_id: int) -> set[int]:
    """The owners this merge concerns, locked in the order every other path uses.

    Taken before the merge locks the two accounts: afterwards it could wait for the worker,
    which waits for them.
    """
    owners = {
        int(member.owner_id)
        for user_id in (source_user_id, target_user_id)
        if (member := await family_dal.active_for_member(session, user_id)) is not None
    }
    for owner_id in (source_user_id, target_user_id):
        if await family_dal.open_for_owner(session, owner_id):
            owners.add(owner_id)
    if owners:
        await family_access.lock_people(session, source_user_id, target_user_id, *owners)
    return owners


async def prepare(
    session: AsyncSession,
    service: SubscriptionService,
    *,
    source_user_id: int,
    target_user_id: int,
) -> None:
    """Settle the shared access of both accounts before their subscriptions are merged.

    Shared days belong to somebody else, so they must not be added to the surviving
    subscription. Access that continues moves with its profile to an account that never had
    one; otherwise it ends here and the reconciliation gives it to the surviving profile.
    """
    source = await family_dal.active_for_member(session, source_user_id)
    target = await family_dal.active_for_member(session, target_user_id)
    for member, other_id in ((source, target_user_id), (target, source_user_id)):
        if member is None:
            continue
        if member.owner_id == other_id:
            await family_access.close_membership(session, service, member, "account_merged")
        elif await _has_own_subscription(session, other_id):
            await family_access.close_membership(session, service, member, "own_subscription")
    both = [member for member in (source, target) if member and member.status == family_dal.ACTIVE]
    if len(both) > 1:
        # One person keeps one access: the one that works now, else the surviving account's.
        works = both[1].paused_at is None or both[0].paused_at is not None
        await family_access.close_membership(
            session, service, both[0] if works else both[1], "account_merged"
        )
    if (
        source is not None
        and source.status == family_dal.ACTIVE
        and source.paused_at is None
        and await _has_profile(session, target_user_id)
        and not await service.end_family_access(session, source_user_id)
    ):
        raise family_access.FamilyAccessError("family_panel_unavailable", 502)


async def finish(session: AsyncSession, service: SubscriptionService, owners: set[int]) -> None:
    """Give the surviving account its access and recount the devices of its own people."""
    for owner_id in sorted(owners):
        await family_access.reconcile_owner(session, service, owner_id)
