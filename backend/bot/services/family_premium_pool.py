"""One premium traffic allowance for a customer and the people they share it with."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from db.dal import family_dal
from db.models import Subscription


@dataclass(frozen=True)
class SharedPremiumAllowance:
    """The owner's allowance as the worker last stored it."""

    limit_bytes: int
    used_bytes: int
    unlimited: bool


async def owner_premium_allowance(
    session: AsyncSession, sub: Subscription
) -> SharedPremiumAllowance | None:
    """What a person spends from, or ``None`` for everyone with an allowance of their own."""
    if getattr(sub, "provider", None) != family_dal.PROVIDER:
        return None
    owner = await family_dal.owner_subscription(session, int(sub.user_id))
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


async def sharers_premium_usage(
    session: AsyncSession,
    sub: Subscription,
    usage_of: Callable[[str, str, str], Awaitable[int | None]],
    *,
    start_date: str,
    end_date: str,
) -> int | None:
    """Premium traffic the people of this owner spent from it, ``None`` if it is unknown.

    Only the days of sharing count (the panel keeps traffic by days): what a person used
    before joining or after leaving is theirs.
    """
    if getattr(sub, "provider", None) == family_dal.PROVIDER:
        return 0
    period_start = datetime.fromisoformat(start_date).replace(tzinfo=UTC)
    days: dict[str, list[tuple[str, str]]] = {}
    for panel_user_uuid, since, until in await family_dal.premium_sharers(
        session, int(sub.user_id), period_start
    ):
        first = max(start_date, since.astimezone(UTC).date().isoformat())
        last = min(end_date, until.astimezone(UTC).date().isoformat()) if until else end_date
        days.setdefault(panel_user_uuid, []).append((first, last))
    total = 0
    for panel_user_uuid, ranges in days.items():
        for first, last in _joined(ranges):
            used = await usage_of(panel_user_uuid, first, last)
            if used is None:
                return None
            total += used
    return total


def _joined(ranges: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Ranges without common days: a person who left and came back on one day is counted once."""
    joined: list[tuple[str, str]] = []
    for first, last in sorted(ranges):
        if joined and first <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(joined[-1][1], last))
        else:
            joined.append((first, last))
    return joined
