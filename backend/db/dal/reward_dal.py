"""Queries on recorded reward deliveries."""

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.reward_models import RewardGrant

AWAITING_PAYMENT = "awaiting_payment"


async def grant_for_event(
    session: AsyncSession, user_id: int, source: str, event_key: str
) -> RewardGrant | None:
    return await session.scalar(
        select(RewardGrant).where(
            RewardGrant.user_id == user_id,
            RewardGrant.source == source,
            RewardGrant.event_key == event_key,
        )
    )


async def grants_by_ids(session: AsyncSession, ids: set[int]) -> dict[int, RewardGrant]:
    if not ids:
        return {}
    grants = await session.scalars(select(RewardGrant).where(RewardGrant.id.in_(ids)))
    return {grant.id: grant for grant in grants}


async def grants_for_events(
    session: AsyncSession, user_id: int, source: str, event_keys: set[str]
) -> dict[str, RewardGrant]:
    if not event_keys:
        return {}
    grants = await session.scalars(
        select(RewardGrant).where(
            RewardGrant.user_id == user_id,
            RewardGrant.source == source,
            RewardGrant.event_key.in_(event_keys),
        )
    )
    return {grant.event_key: grant for grant in grants}


async def awaiting_login_rewards(session: AsyncSession, user_id: int) -> list[RewardGrant]:
    grants = await session.scalars(
        select(RewardGrant)
        .where(
            RewardGrant.user_id == user_id,
            RewardGrant.source == "login_method",
            RewardGrant.status == AWAITING_PAYMENT,
        )
        .order_by(RewardGrant.id)
    )
    return list(grants)


async def login_method_grants(
    session: AsyncSession, user_id: int, methods: frozenset[str]
) -> list[RewardGrant]:
    grants = await session.scalars(
        select(RewardGrant).where(
            RewardGrant.user_id == user_id,
            RewardGrant.source == "login_method",
            RewardGrant.event_key.in_(methods),
            RewardGrant.status.in_((AWAITING_PAYMENT, "pending", "applied", "failed")),
        )
    )
    return list(grants)


async def permanent_traffic(session: AsyncSession, user_id: int) -> tuple[int, int]:
    statement = (
        select(func.sum(RewardGrant.regular_bytes), func.sum(RewardGrant.premium_bytes))
        .where(
            RewardGrant.user_id == user_id,
            RewardGrant.permanent.is_(True),
            RewardGrant.traffic_applied.is_(True),
        )
        .group_by(RewardGrant.user_id)
    )
    for regular, premium in await session.execute(statement):
        return int(regular or 0), int(premium or 0)
    return 0, 0


async def received_totals(session: AsyncSession, user_id: int, source: str) -> dict:
    rows = (
        await session.execute(
            select(
                RewardGrant.currency,
                func.sum(case((RewardGrant.days_applied, RewardGrant.days), else_=0)),
                func.sum(case((RewardGrant.traffic_applied, RewardGrant.regular_bytes), else_=0)),
                func.sum(case((RewardGrant.traffic_applied, RewardGrant.premium_bytes), else_=0)),
                func.sum(
                    case(
                        (RewardGrant.balance_pending.is_(False), RewardGrant.amount_minor), else_=0
                    )
                ),
            )
            .where(RewardGrant.user_id == user_id, RewardGrant.source == source)
            .group_by(RewardGrant.currency)
        )
    ).all()
    return {
        "days": sum(int(r[1] or 0) for r in rows),
        "regular_bytes": sum(int(r[2] or 0) for r in rows),
        "premium_bytes": sum(int(r[3] or 0) for r in rows),
        "balance": {r[0]: int(r[4]) for r in rows if r[0] and r[4]},
    }


async def merge_grants(session: AsyncSession, source_id: int, target_id: int) -> None:
    rows = (
        await session.execute(select(RewardGrant).where(RewardGrant.user_id == source_id))
    ).scalars()
    for row in rows.all():
        duplicate = await grant_for_event(session, target_id, row.source, row.event_key)
        if duplicate is not None:
            # Keep the settled history of both accounts. A duplicate pending component
            # must never run again after the two accounts share an event identity.
            row.event_key = f"merged:{row.id}"
            duplicate.skip_days |= bool(row.days and row.days_applied)
            duplicate.skip_traffic |= bool(
                (row.regular_bytes or row.premium_bytes) and row.traffic_applied
            )
            if duplicate.balance_pending and row.amount_minor and not row.balance_pending:
                # The source account has already received this event's cash. Its settled
                # history moves with it; discard the duplicate unpaid promise.
                duplicate.amount_minor = 0
                duplicate.balance_pending = False
            if row.status != "applied":
                row.status = "merged"
        row.user_id = target_id
    await session.flush()
