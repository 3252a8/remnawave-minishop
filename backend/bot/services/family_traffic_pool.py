"""One regular traffic allowance for a customer and the people they share it with.

The panel limits every profile on its own and resets its counter by its own calendar, so a
profile may use what it already has plus what is left of the owner's allowance. What a person
spends is measured with the panel's lifetime counter, which no reset touches, and is kept on
the membership until the owner's period ends: whoever leaves does not give the traffic back.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.regular_topup_settlement import (
    regular_accounting_traffic_limit,
    regular_topup_period,
    settle_regular_topup,
)
from bot.services.subscription_order_terms import gift_tariff
from bot.services.subscription_service_impl.entitlement_helpers import subscription_is_shared
from bot.services.subscription_service_impl.traffic import resolve_main_traffic_baseline
from config.tariffs_config import Tariff
from db.dal import family_dal, tariff_dal
from db.models import Subscription

if TYPE_CHECKING:
    from bot.services.subscription_service_impl._typing import SubscriptionServiceMixinContract

# Every write makes the panel send an event, so a limit follows the others' traffic in steps:
# a twentieth of what is left, but never less than this.
_STEP_BYTES = 64 * 1024**2


@dataclass(frozen=True)
class TrafficPool:
    """The owner's allowance of this period and who spent how much. ``limit_bytes`` 0: no limit."""

    limit_bytes: int
    owner_used_bytes: int
    people_used_bytes: int

    @property
    def used_bytes(self) -> int:
        return self.owner_used_bytes + self.people_used_bytes

    @property
    def left_bytes(self) -> int:
        return max(0, self.limit_bytes - self.used_bytes)

    def limit_for(self, profile_used_bytes: int) -> int:
        """Limit of one profile in the panel, which reads zero as no limit."""
        return max(1, profile_used_bytes + self.left_bytes) if self.limit_bytes else 0

    def matches(self, panel_limit: int | None, profile_used_bytes: int) -> bool:
        """Whether the panel's limit is close enough, and closed only when nothing is left."""
        wanted = self.limit_for(profile_used_bytes)
        if panel_limit == wanted:
            return True
        if not wanted or not panel_limit:
            return False
        closed = profile_used_bytes >= panel_limit
        if closed or not self.left_bytes:
            return closed and not self.left_bytes
        return abs(panel_limit - wanted) <= max(_STEP_BYTES, self.left_bytes // 20)


async def _allowance(
    session: AsyncSession,
    service: SubscriptionServiceMixinContract,
    sub: Subscription,
    tariff: Tariff,
) -> int:
    """What the owner's subscription gives for the period, 0 without a limit."""
    now = datetime.now(UTC)
    summary = await tariff_dal.get_hwid_device_entitlement_summary(
        session, subscription_id=sub.subscription_id, at=now, include_future=False
    )
    limit = service._compute_main_traffic_limit_bytes(
        tier_baseline_bytes=await resolve_main_traffic_baseline(session, sub, tariff, at=now),
        topup_balance_bytes=max(0, int(sub.topup_balance_bytes or 0)),
        regular_bonus_bytes=int(sub.regular_bonus_bytes or 0),
        regular_unlimited_override=bool(sub.regular_unlimited_override),
        traffic_used_bytes=int(sub.traffic_used_bytes or 0),
        hwid_device_bonus_bytes=service._hwid_traffic_bonus_bytes_from_summary(summary),
    )
    return regular_accounting_traffic_limit(sub, limit)


async def traffic_pool(
    session: AsyncSession, service: SubscriptionServiceMixinContract, sub: Subscription | None
) -> TrafficPool | None:
    """What this subscription spends from, or ``None`` when nobody shares it.

    Also ``None`` while the owner's tariff is not known or sells traffic by the gigabyte:
    people keep the limits they have then.
    """
    owner = sub
    if subscription_is_shared(sub):
        assert sub is not None
        owner = await family_dal.owner_subscription(session, int(sub.user_id))
    if owner is None or not await family_dal.shares_traffic(session, int(owner.user_id)):
        return None
    catalog = service.settings.tariffs_config
    tariff = gift_tariff(owner) or (
        catalog.get(owner.tariff_key) if catalog and owner.tariff_key else None
    )
    if tariff is None or tariff.billing_model != "period":
        return None
    return TrafficPool(
        limit_bytes=await _allowance(session, service, owner, tariff),
        owner_used_bytes=int(owner.traffic_used_bytes or 0),
        people_used_bytes=await family_dal.spent_traffic(session, int(owner.user_id)),
    )


async def shown_traffic(
    session: AsyncSession,
    service: SubscriptionServiceMixinContract,
    sub: Subscription,
    used_bytes: int | None,
    limit_bytes: int | None,
) -> tuple[int | None, int | None]:
    """The profile's own numbers, or one count for everybody when the traffic is shared."""
    pool = await traffic_pool(session, service, sub) if limit_bytes else None
    if pool is None or not pool.limit_bytes:
        return used_bytes, limit_bytes
    return pool.used_bytes, pool.limit_bytes


async def period_subscription(session: AsyncSession, sub: Subscription) -> Subscription:
    """The subscription whose traffic period this customer lives by: the owner's or their own."""
    owner = (
        await family_dal.owner_subscription(session, int(sub.user_id))
        if subscription_is_shared(sub)
        else None
    )
    return owner or sub


async def count_person(
    session: AsyncSession, sub: Subscription, lifetime_used_bytes: int | None, pool: TrafficPool
) -> TrafficPool:
    """Add what this person used since the last look, and return the allowance after it.

    The first look only remembers the counter: what the profile used before is not the owner's.
    So does a look while the owner has no limit, and one at another profile of the person.
    """
    member = await family_dal.active_for_member(session, int(sub.user_id))
    if member is None or lifetime_used_bytes is None:
        return pool
    profile = str(sub.panel_user_uuid or "")
    mark = member.traffic_mark_bytes if member.traffic_profile == profile else None
    # An answer of the panel can be older than the last one: the counter never goes back.
    spent = max(0, lifetime_used_bytes - mark) if mark is not None else 0
    member.traffic_profile = profile
    member.traffic_mark_bytes = max(lifetime_used_bytes, mark or 0)
    if not spent or not pool.limit_bytes:
        return pool
    member.traffic_used_bytes += spent
    await session.flush()
    return TrafficPool(pool.limit_bytes, pool.owner_used_bytes, pool.people_used_bytes + spent)


async def current_pool(
    session: AsyncSession,
    service: SubscriptionServiceMixinContract,
    sub: Subscription,
    panel_user: dict[str, Any],
) -> TrafficPool | None:
    """The allowance with what the panel has just told about this profile."""
    pool = await traffic_pool(session, service, sub)
    if pool is None or not subscription_is_shared(sub):
        return pool
    return await count_person(
        session, sub, service._extract_lifetime_used_traffic(panel_user), pool
    )


async def settle_shared_topup(
    session: AsyncSession, sub: Subscription, tariff: Any, **details: Any
) -> None:
    """Settle the owner's period with the traffic of their people, who then start anew too."""
    owner_id = int(sub.user_id)
    people = await family_dal.spent_traffic(session, owner_id)
    before = regular_topup_period(sub)
    await settle_regular_topup(session, sub, tariff, people_used_bytes=people, **details)
    after = regular_topup_period(sub)
    if after is not None and (
        before is None
        or before.lifetime_start_bytes != after.lifetime_start_bytes
        or before.period_start_at != after.period_start_at
    ):
        await family_dal.restart_traffic(session, owner_id)
