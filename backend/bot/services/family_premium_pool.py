"""One premium traffic allowance for a customer and the people they share it with.

The panel keeps premium traffic of a profile by whole days. What a person spends is measured
from the day they got the servers, without what their profile had already used on that day.
The last number stays on the membership when the access ends, so nobody is charged for the
traffic of a plan the person buys later, and whoever leaves does not give the traffic back.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from bot.services.subscription_service_impl.entitlement_helpers import yields_to_purchase
from db.dal import family_dal, subscription_dal
from db.family_models import FamilyMember
from db.models import Subscription

# A session whose pass takes no common lock with sharing: it reads the numbers, never stores them.
READ_ONLY_PASS = "family_premium_read_only"

# Traffic of a panel profile between two days, and whether every server has answered.
type UsageOf = Callable[[str, date, date], Awaitable[tuple[int, bool] | None]]


@dataclass(frozen=True)
class SharedPremiumAllowance:
    """The owner's allowance as the worker last stored it."""

    limit_bytes: int
    used_bytes: int
    unlimited: bool


@dataclass(frozen=True)
class PremiumPeriod:
    """The days of one accounting period, up to today."""

    start: date
    end: date
    # The start that stored numbers have when it has moved and the period has not ended.
    earlier_start: date | None = None

    @classmethod
    def of(cls, start: datetime, end: datetime, earlier: datetime | None) -> PremiumPeriod:
        return cls(_day(start), _day(end), _day(earlier) if earlier else None)

    def holds(self, member: FamilyMember) -> bool:
        """Whether the stored numbers of this person belong to the period."""
        return member.premium_period is not None and (
            member.premium_period in (self.start, self.earlier_start)
        )


def only_reads(session: AsyncSession) -> bool:
    return isinstance(session, AsyncSession) and bool(session.info.get(READ_ONLY_PASS))


def _day(value: datetime) -> date:
    return (value if value.tzinfo is None else value.astimezone(UTC)).date()


def _midnight(value: date) -> datetime:
    return datetime.combine(value, time.min, UTC)


async def owner_premium_allowance(
    session: AsyncSession, sub: Subscription
) -> SharedPremiumAllowance | None:
    """What a person spends from, or ``None`` for everyone with an allowance of their own."""
    if getattr(sub, "provider", None) != family_dal.PROVIDER:
        return None
    owner = await family_dal.owner_subscription(session, int(sub.user_id), premium=True)
    if owner is None:
        return None
    return SharedPremiumAllowance(
        limit_bytes=sum(
            int(value or 0)
            for value in (
                owner.premium_baseline_bytes,
                owner.premium_topup_balance_bytes,
                owner.premium_topup_used_bytes,
                owner.premium_bonus_bytes,
            )
        ),
        used_bytes=int(owner.premium_used_bytes or 0),
        unlimited=bool(owner.premium_unlimited_override),
    )


async def people_premium_usage(
    session: AsyncSession, sub: Subscription, period: PremiumPeriod, usage_of: UsageOf
) -> int | None:
    """Premium traffic that people spent from this customer's allowance, ``None`` if unknown."""
    total = 0
    for member, profile in await family_dal.premium_members(session, int(sub.user_id)):
        if member.premium_profile == sub.panel_user_uuid:
            # The accounts have become one: this profile is the customer's own by now.
            continue
        spent = await _spent_by(session, member, profile, period, usage_of)
        if spent is None:
            return None
        total += spent
    return total


async def _spent_by(
    session: AsyncSession,
    member: FamilyMember,
    profile: str | None,
    period: PremiumPeriod,
    usage_of: UsageOf,
) -> int | None:
    same_period = period.holds(member)
    kept = int(member.premium_used_bytes) if same_period else 0
    stores = not only_reads(session)
    if same_period and stores:
        # The numbers stay when the start of the period moves, also of those who left.
        member.premium_period = period.start
    if member.status != family_dal.ACTIVE or member.premium_until is not None or not profile:
        return kept
    since = _day(member.premium_since)
    first_look = member.premium_profile != profile
    if first_look and member.premium_profile is not None:
        # The person's accounts were merged: the count goes on with the other profile.
        since = period.end
    # What the profile has used on that day so far was not spent from this allowance.
    splits_day = first_look and since == period.end
    if first_look and not splits_day:
        # That day is over, and nobody knows any more how much of it came before.
        since += timedelta(days=1)
    first = max(period.start, since)
    answer = await usage_of(profile, first, period.end)
    if answer is None:
        return None
    used, complete = answer
    if first_look:
        if not complete:
            return kept
        shift = kept - (used if splits_day else 0)
    else:
        shift = int(member.premium_shift_bytes) if same_period or since >= period.start else 0
        if not same_period:
            # What was spent with another profile stays in the period it belongs to.
            shift = min(0, shift)
    spent = max(0, used + shift)
    if not complete or not used:
        # An answer without some servers or without the profile never lowers the count.
        spent = max(spent, kept)
    if spent > kept and await _has_own_plan(session, member):
        # Paid for since the last look: this traffic is not the owner's any more.
        return kept
    if stores:
        member.premium_profile = profile
        member.premium_period = period.start
        member.premium_used_bytes = spent
        member.premium_shift_bytes = shift
        if since > _day(member.premium_since):
            member.premium_since = _midnight(since)
    return spent


async def _has_own_plan(session: AsyncSession, member: FamilyMember) -> bool:
    current = await subscription_dal.get_active_subscription_by_user_id(
        session, int(member.member_id)
    )
    return current is not None and not yields_to_purchase(current)


async def own_premium_start(
    session: AsyncSession, sub: Subscription, period: PremiumPeriod, usage_of: UsageOf
) -> tuple[date, int] | None:
    """The day from which a plan of their own counts, and that day's traffic of somebody else.

    Without this a former guest would start a new plan with the owner's spent gigabytes.
    """
    profile = str(sub.panel_user_uuid or "")
    member = await family_dal.last_premium_access(
        session, int(sub.user_id), profile, _midnight(period.start)
    )
    if member is None:
        return period.start, 0
    if member.status == family_dal.ACTIVE:
        # The purchase closes the access within a minute, and only then the plan is counted.
        return None
    left = _day(member.premium_until)
    if member.premium_left_bytes is not None:
        return left, int(member.premium_left_bytes)
    # The first look at this plan. The day so far belongs to the access: measured on the servers
    # of the plan, which may be others than the owner shared.
    answer = await usage_of(profile, left, left)
    if answer is None:
        return None
    used, complete = answer
    if member.premium_period is not None:
        # But not more than the panel had shown when the access ended, without the days before.
        seen = int(member.premium_used_bytes) - int(member.premium_shift_bytes)
        first = max(member.premium_period, _day(member.premium_since))
        if first < left:
            earlier = await usage_of(profile, first, left - timedelta(days=1))
            if earlier is None:
                return None
            seen -= earlier[0]
            complete = complete and earlier[1]
        used = min(used, max(0, seen))
    if complete and not only_reads(session):
        member.premium_left_bytes = used
    return left, used
