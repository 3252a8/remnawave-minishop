"""Recount estimated audience days without access past the end of a user's subscriptions.

Migration 0144 rebuilt days before snapshots were recorded, and 0156 estimated their
split by tariff. Both turn a purchase kept without a snapshot of the subscription it
bought into a period of its full term, which can outlast a subscription that has since
expired. Such users stayed in the estimate after their access ended. This recounts the
estimated days with each period of a user without a live subscription cut at the
latest end of their subscriptions, as 0160 does for sources. Days observed by the
snapshot worker keep their recorded totals.
"""

import json
import logging
from datetime import UTC, datetime, time

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .chain_0144_audience_history import _daily_counts, _historical_periods
from .chain_0156_audience_tariffs import _daily_tariffs, _tariff_events
from .chain_0160_audience_sources import _ended_periods
from .engine import Migration

logger = logging.getLogger(__name__)


def recount_estimated_audience(connection: Connection, now: datetime) -> None:
    today = now.astimezone(UTC).date()
    rows = connection.execute(
        text("""
            SELECT day, observed_at, total, paid, trial, free, tariffs, tariffs_restored
            FROM admin_audience_snapshots WHERE day < :today ORDER BY day
        """),
        {"today": today},
    ).all()
    # 0144 marks the days it rebuilt with the last moment of the day.
    rebuilt = [row for row in rows if row.observed_at == datetime.combine(row.day, time.max, UTC)]
    tariff_days = [row for row in rows if row.tariffs_restored]
    if not rebuilt and not tariff_days:
        return
    periods = _ended_periods(connection, _historical_periods(connection, now), now)

    totals = []
    if rebuilt:
        counts = dict(_daily_counts(periods.values(), today))
        for row in rebuilt:
            # Counting covers the last two years only; an older day keeps its estimate.
            if row.day not in counts:
                continue
            paid, trial, free = counts[row.day]
            if (paid, trial, free) != (row.paid, row.trial, row.free):
                totals.append(
                    {
                        "day": row.day,
                        "total": paid + trial + free,
                        "paid": paid,
                        "trial": trial,
                        "free": free,
                    }
                )
    if totals:
        connection.execute(
            text("""
                UPDATE admin_audience_snapshots
                SET total = :total, paid = :paid, trial = :trial, free = :free
                WHERE day = :day
            """),
            totals,
        )

    tariffs = []
    if tariff_days:
        events, current = _tariff_events(connection)
        estimate = _daily_tariffs(periods, events, current, tariff_days[0].day, today)
        for row in tariff_days:
            fixed_tariffs = estimate.get(row.day)
            if fixed_tariffs is not None and fixed_tariffs != row.tariffs:
                tariffs.append({"day": row.day, "tariffs": json.dumps(fixed_tariffs)})
    if tariffs:
        connection.execute(
            text("""
                UPDATE admin_audience_snapshots SET tariffs = CAST(:tariffs AS json)
                WHERE day = :day AND tariffs_restored
            """),
            tariffs,
        )
    logger.info(
        "Recounted the estimated audience: %s days by type, %s days by tariff",
        len(totals),
        len(tariffs),
    )


def _upgrade(connection: Connection) -> None:
    recount_estimated_audience(connection, datetime.now(UTC))


CHAIN_0161_AUDIENCE_ENDED_PURCHASES = [
    Migration(
        "0161_audience_ended_purchases",
        "Recount estimated audience days without access past expired subscriptions",
        _upgrade,
    )
]
