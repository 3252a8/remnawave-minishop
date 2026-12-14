"""Keep the daily audience by tariff and estimate it for the days already recorded.

Rollback is application-first: both columns are additive and older code ignores them.
"""

import json
import logging
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from bot.services.subscription_service_impl.sale_mode import parse_sale_mode_context

from .chain_0144_audience_history import Period, Segment, _historical_periods, _timestamp
from .engine import Migration

logger = logging.getLogger(__name__)
_NO_TARIFF = ""


@dataclass(frozen=True)
class TariffEvent:
    """A moment with a known tariff. ``before`` is None when only the result is known."""

    at: datetime
    before: str | None
    after: str


def _snapshot_tariffs(raw: str | None, at: datetime) -> dict[int, str]:
    """The tariff each user had in a fulfillment snapshot, by the longest live subscription."""
    try:
        snapshot = json.loads(raw or "null")
    except ValueError:
        return {}
    users = snapshot.get("users") if isinstance(snapshot, dict) else None
    result: dict[int, str] = {}
    for user in users if isinstance(users, list) else []:
        if not isinstance(user, dict) or not isinstance(user.get("user_id"), int):
            continue
        subscriptions = user.get("subscriptions")
        latest = at
        for item in subscriptions if isinstance(subscriptions, list) else []:
            end = _timestamp(item.get("end_date")) if isinstance(item, dict) else None
            if end is not None and end > latest and item.get("is_active") is not False:
                latest = end
                result[user["user_id"]] = str(item.get("tariff_key") or _NO_TARIFF).strip()
    return result


_PAYMENTS = text("""
    WITH payment_success AS (
        SELECT user_id, (substring(content FROM 'payment_id=([0-9]+)')) AS payment_id,
               min(timestamp) AS paid_at
        FROM message_logs
        WHERE event_type = 'payment_succeeded'
        GROUP BY user_id, payment_id
    )
    SELECT p.user_id, p.sale_mode, p.tariff_key,
           COALESCE(p.fulfilled_at, log.paid_at, p.updated_at, p.created_at) AS applied_at,
           p.fulfillment_before_snapshot AS before_snapshot,
           p.fulfillment_after_snapshot AS after_snapshot
    FROM payments p
    LEFT JOIN payment_success log ON log.user_id = p.user_id AND log.payment_id = p.payment_id::text
    WHERE p.status IN ('succeeded', 'refunded', 'reversed')
    ORDER BY applied_at, p.payment_id
""")

_CHANGES = text("""
    SELECT s.user_id, c.created_at, c.from_tariff_key, c.to_tariff_key
    FROM tariff_changes c JOIN subscriptions s ON s.subscription_id = c.subscription_id
    ORDER BY c.created_at, c.change_id
""")

# The subscription with the latest expiry comes last and gives the current tariff.
_SUBSCRIPTIONS = text("""
    SELECT user_id, tariff_key, tariff_bound_at FROM subscriptions
    ORDER BY end_date NULLS FIRST, subscription_id
""")


def _tariff_events(connection: Connection) -> tuple[dict[int, list[TariffEvent]], dict[int, str]]:
    events: dict[int, list[TariffEvent]] = defaultdict(list)
    for payment in connection.execute(_PAYMENTS, execution_options={"yield_per": 1000}):
        at = _timestamp(payment.applied_at)
        if at is None:
            continue
        before = _snapshot_tariffs(payment.before_snapshot, at)
        after = _snapshot_tariffs(payment.after_snapshot, at)
        for user_id, tariff in after.items():
            events[user_id].append(TariffEvent(at, before.get(user_id), tariff))
        mode = payment.sale_mode or "subscription"
        # A gift names the recipient's tariff, not the purchaser's.
        if payment.user_id in after or "gift" in mode.split("|")[1:]:
            continue
        paid_tariff = parse_sale_mode_context(mode, payment.tariff_key).tariff_key
        if paid_tariff:
            events[payment.user_id].append(TariffEvent(at, None, paid_tariff.strip()))
    for change in connection.execute(_CHANGES):
        at = _timestamp(change.created_at)
        if at is not None:
            events[change.user_id].append(
                TariffEvent(at, change.from_tariff_key or _NO_TARIFF, change.to_tariff_key)
            )
    current: dict[int, str] = {}
    for row in connection.execute(_SUBSCRIPTIONS):
        tariff = (row.tariff_key or _NO_TARIFF).strip()
        current[row.user_id] = tariff
        bound_at = _timestamp(row.tariff_bound_at)
        if bound_at is not None and tariff:
            events[row.user_id].append(TariffEvent(bound_at, None, tariff))
    for user_events in events.values():
        user_events.sort(key=lambda event: event.at)
    return events, current


def _segment_spans(
    periods: list[Period], first: date, today: date
) -> Iterable[tuple[date, date, Segment]]:
    """Split a user's access into day spans with one segment, paid before trial before free."""
    spans = [
        (max(period.start.date(), first), min(period.end.date(), today), period.segment)
        for period in periods
    ]
    spans = [span for span in spans if span[0] < span[1]]
    edges = sorted({edge for start, end, _ in spans for edge in (start, end)})
    for start, end in pairwise(edges):
        active = [segment for since, until, segment in spans if since <= start < until]
        if active:
            yield start, end, min(active)


def _daily_tariffs(
    periods: dict[int, list[Period]],
    events: dict[int, list[TariffEvent]],
    current: dict[int, str],
    first: date,
    today: date,
) -> dict[date, dict[str, int]]:
    deltas: dict[date, Counter[str]] = defaultdict(Counter)
    for user_id, user_periods in periods.items():
        timeline = events.get(user_id, [])
        days = [event.at.date() for event in timeline]
        for start, end, segment in _segment_spans(user_periods, first, today):
            # Trials are a segment of their own, whatever tariff they are bound to.
            if segment is Segment.TRIAL:
                continue
            edges = [start, *sorted({day for day in days if start < day < end}), end]
            for since, until in pairwise(edges):
                index = bisect_right(days, since) - 1
                if index >= 0:
                    tariff = timeline[index].after
                elif timeline:
                    before = timeline[0].before
                    tariff = timeline[0].after if before is None else before
                else:
                    tariff = current.get(user_id, _NO_TARIFF)
                deltas[since][tariff] += 1
                deltas[until][tariff] -= 1
    result: dict[date, dict[str, int]] = {}
    counts: Counter[str] = Counter()
    day = first
    while day < today:
        counts.update(deltas.get(day, {}))
        result[day] = {tariff: count for tariff, count in sorted(counts.items()) if count > 0}
        day += timedelta(days=1)
    return result


def backfill_audience_tariffs(connection: Connection, now: datetime) -> None:
    today = now.astimezone(UTC).date()
    days = set(
        connection.execute(
            text("SELECT day FROM admin_audience_snapshots WHERE tariffs IS NULL AND day < :today"),
            {"today": today},
        ).scalars()
    )
    if not days:
        return
    events, current = _tariff_events(connection)
    counts = _daily_tariffs(_historical_periods(connection, now), events, current, min(days), today)
    connection.execute(
        text("""
            UPDATE admin_audience_snapshots
            SET tariffs = CAST(:tariffs AS json), tariffs_restored = TRUE
            WHERE day = :day AND tariffs IS NULL
        """),
        [{"day": day, "tariffs": json.dumps(counts[day])} for day in sorted(days)],
    )
    logger.info("Estimated the audience by tariff for %s recorded days", len(days))


def _upgrade(connection: Connection) -> None:
    columns = {
        column["name"] for column in inspect(connection).get_columns("admin_audience_snapshots")
    }
    for name, definition in {
        "tariffs": "JSON",
        "tariffs_restored": "BOOLEAN NOT NULL DEFAULT FALSE",
    }.items():
        if name not in columns:
            connection.execute(
                text(f"ALTER TABLE admin_audience_snapshots ADD COLUMN {name} {definition}")
            )
    backfill_audience_tariffs(connection, datetime.now(UTC))


CHAIN_0156_AUDIENCE_TARIFFS = [
    Migration("0156_audience_tariffs", "Keep the daily audience by tariff", _upgrade)
]
