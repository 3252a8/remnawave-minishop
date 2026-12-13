from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.audience_snapshot import AudienceSnapshot
from db.dal.user_broadcast_dal import active_subscription_counts


async def record_audience(session: AsyncSession, now: datetime) -> None:
    total, paid, trial, free = await active_subscription_counts(session, now)
    stmt = insert(AudienceSnapshot).values(
        day=now.astimezone(UTC).date(),
        observed_at=now,
        total=total,
        paid=paid,
        trial=trial,
        free=free,
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[AudienceSnapshot.day],
            set_={
                name: getattr(stmt.excluded, name)
                for name in ("observed_at", "total", "paid", "trial", "free")
            },
            where=AudienceSnapshot.observed_at < stmt.excluded.observed_at,
        )
    )


async def audience_history(session: AsyncSession) -> list[dict[str, object]]:
    rows = (
        await session.scalars(
            select(AudienceSnapshot).order_by(AudienceSnapshot.day.desc()).limit(730)
        )
    ).all()
    return [
        {
            "date": row.day.isoformat(),
            "total": row.total,
            "paid": row.paid,
            "trial": row.trial,
            "free": row.free,
        }
        for row in reversed(rows)
    ]
