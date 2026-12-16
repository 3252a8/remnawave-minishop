"""Keep the daily audience by source and estimate it for the days already recorded.

A source is where a user came from: a partner, an invitation, an ad campaign or on
their own, in that order of precedence. Partner and ad attributions carry their date,
so a user counts under them only from that day; an invitation has no date and counts
for the whole history. A purchase kept without a snapshot of the subscription it bought
can outlast that subscription; a user with nothing live counts only until their
subscriptions ended. Rollback is application-first: both columns are additive and
older code ignores them.
"""

import json
import logging
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from .chain_0144_audience_history import Period, _historical_periods, _timestamp
from .chain_0156_audience_tariffs import _segment_spans
from .engine import Migration

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UserSources:
    invited: bool
    partner_from: date | None
    ad_from: date | None

    def on(self, day: date) -> str:
        if self.partner_from is not None and self.partner_from <= day:
            return "partner"
        if self.invited:
            return "invited"
        if self.ad_from is not None and self.ad_from <= day:
            return "ad"
        return "self"

    def changes_between(self, start: date, end: date) -> list[date]:
        return sorted(
            {day for day in (self.partner_from, self.ad_from) if day and start < day < end}
        )


_SOURCES = text("""
    SELECT u.user_id, u.referred_by_id IS NOT NULL AS invited,
           (SELECT min(pc.attributed_at) FROM partner_clients pc
            WHERE pc.client_user_id = u.user_id) AS partner_at,
           (SELECT min(aa.first_start_at) FROM ad_attributions aa
            WHERE aa.user_id = u.user_id) AS ad_at
    FROM users u
    WHERE u.is_banned IS NOT TRUE
""")


# Users with no live subscription and the latest end any of their subscriptions had.
_ENDED = text("""
    SELECT user_id, max(end_date) AS ended FROM subscriptions
    GROUP BY user_id
    HAVING NOT bool_or(is_active AND end_date > :now)
""")


def _ended_periods(
    connection: Connection, periods: dict[int, list[Period]], now: datetime
) -> dict[int, list[Period]]:
    """Cut each period of a user without a live subscription at their last expiry."""
    for row in connection.execute(_ENDED, {"now": now}):
        ended = _timestamp(row.ended)
        if ended is not None and row.user_id in periods:
            periods[row.user_id] = [
                period.between(end=ended) for period in periods[row.user_id] if period.start < ended
            ]
    return periods


def _day(value: object) -> date | None:
    at = _timestamp(value)
    return at.date() if at is not None else None


def _user_sources(connection: Connection) -> dict[int, UserSources]:
    return {
        row.user_id: UserSources(bool(row.invited), _day(row.partner_at), _day(row.ad_at))
        for row in connection.execute(_SOURCES, execution_options={"yield_per": 1000})
    }


def _daily_sources(
    periods: dict[int, list[Period]], sources: dict[int, UserSources], first: date, today: date
) -> dict[date, dict[str, int]]:
    unknown = UserSources(invited=False, partner_from=None, ad_from=None)
    deltas: dict[date, Counter[str]] = defaultdict(Counter)
    for user_id, user_periods in periods.items():
        user = sources.get(user_id, unknown)
        for start, end, _ in _segment_spans(user_periods, first, today):
            for since, until in pairwise([start, *user.changes_between(start, end), end]):
                source = user.on(since)
                deltas[since][source] += 1
                deltas[until][source] -= 1
    result: dict[date, dict[str, int]] = {}
    counts: Counter[str] = Counter()
    day = first
    while day < today:
        counts.update(deltas.get(day, {}))
        result[day] = {source: count for source, count in sorted(counts.items()) if count > 0}
        day += timedelta(days=1)
    return result


def backfill_audience_sources(connection: Connection, now: datetime) -> None:
    today = now.astimezone(UTC).date()
    days = set(
        connection.execute(
            text("SELECT day FROM admin_audience_snapshots WHERE sources IS NULL AND day < :today"),
            {"today": today},
        ).scalars()
    )
    if not days:
        return
    periods = _ended_periods(connection, _historical_periods(connection, now), now)
    counts = _daily_sources(periods, _user_sources(connection), min(days), today)
    connection.execute(
        text("""
            UPDATE admin_audience_snapshots
            SET sources = CAST(:sources AS json), sources_restored = TRUE
            WHERE day = :day AND sources IS NULL
        """),
        [{"day": day, "sources": json.dumps(counts[day])} for day in sorted(days)],
    )
    logger.info("Estimated the audience by source for %s recorded days", len(days))


def _upgrade(connection: Connection) -> None:
    columns = {
        column["name"] for column in inspect(connection).get_columns("admin_audience_snapshots")
    }
    for name, definition in {
        "sources": "JSON",
        "sources_restored": "BOOLEAN NOT NULL DEFAULT FALSE",
    }.items():
        if name not in columns:
            connection.execute(
                text(f"ALTER TABLE admin_audience_snapshots ADD COLUMN {name} {definition}")
            )
    backfill_audience_sources(connection, datetime.now(UTC))


CHAIN_0160_AUDIENCE_SOURCES = [
    Migration("0160_audience_sources", "Keep the daily audience by source", _upgrade)
]
