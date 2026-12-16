from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.audience_snapshot import AudienceSnapshot
from db.dal.user_broadcast_dal import active_subscription_counts
from db.dal.user_sources import active_source_counts
from db.dal.user_subscription_plans import get_active_subscription_plan_counts


async def record_audience(session: AsyncSession, now: datetime) -> None:
    total, paid, trial, free = await active_subscription_counts(session, now)
    tariffs = {
        str(row["tariff_key"] or ""): int(row["active_users"])
        for row in await get_active_subscription_plan_counts(session, now=now)
        if not row["is_trial"]
    }
    sources = await active_source_counts(session, now)
    stmt = insert(AudienceSnapshot).values(
        day=now.astimezone(UTC).date(),
        observed_at=now,
        total=total,
        paid=paid,
        trial=trial,
        free=free,
        tariffs=tariffs,
        tariffs_restored=False,
        sources=sources,
        sources_restored=False,
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[AudienceSnapshot.day],
            set_={
                name: getattr(stmt.excluded, name)
                for name in (
                    "observed_at",
                    "total",
                    "paid",
                    "trial",
                    "free",
                    "tariffs",
                    "tariffs_restored",
                    "sources",
                    "sources_restored",
                )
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
            "tariffs": row.tariffs,
            "tariffs_restored": row.tariffs_restored,
            "sources": row.sources,
            "sources_restored": row.sources_restored,
        }
        for row in reversed(rows)
    ]
