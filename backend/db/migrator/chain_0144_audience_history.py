"""Rebuild missing historical audience snapshots from retained Core records."""

import json
import logging
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import IntEnum

from sqlalchemy import text
from sqlalchemy.engine import Connection

from bot.services.subscription_service_impl.sale_mode import parse_sale_mode_context
from bot.utils.date_utils import add_months

from .engine import Migration

logger = logging.getLogger(__name__)
_HISTORY_DAYS = 730
_DAY = timedelta(days=1)


class Segment(IntEnum):
    PAID = 0
    TRIAL = 1
    FREE = 2


@dataclass(frozen=True)
class Period:
    start: datetime
    end: datetime
    segment: Segment

    def between(self, start: datetime | None = None, end: datetime | None = None) -> "Period":
        return Period(
            max(self.start, start) if start is not None else self.start,
            min(self.end, end) if end is not None else self.end,
            self.segment,
        )


@dataclass(frozen=True)
class Change:
    at: datetime
    before: Period | None
    after: Period | None


def _timestamp(value: object) -> datetime | None:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return None


def _subscription_period(
    start: object, end: object, provider: object, status: str | None = None
) -> Period | None:
    start_at, end_at = _timestamp(start), _timestamp(end)
    if start_at is None or end_at is None or start_at >= end_at:
        return None
    provider_key = str(provider or "").lower()
    if provider_key == "trial" or str(status or "").upper() == "TRIAL":
        segment = Segment.TRIAL
    else:
        segment = Segment.PAID if provider_key else Segment.FREE
    return Period(start_at, end_at, segment)


def _payment_snapshot(raw: str | None, at: datetime) -> dict[tuple[int, int], Period | None] | None:
    if not raw:
        return None
    try:
        snapshot = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(snapshot, dict) or snapshot.get("version") != 1:
        return None
    users = snapshot.get("users")
    if not isinstance(users, list):
        return None
    result: dict[tuple[int, int], Period | None] = {}
    for user in users:
        if not isinstance(user, dict) or not isinstance(user.get("user_id"), int):
            continue
        subscriptions = user.get("subscriptions")
        if not isinstance(subscriptions, list):
            continue
        for item in subscriptions:
            if not isinstance(item, dict) or not isinstance(item.get("subscription_id"), int):
                continue
            period = _subscription_period(
                item.get("start_date"), item.get("end_date"), item.get("provider")
            )
            if period is not None and item.get("is_active") is False and period.end > at:
                period = None
            result[(user["user_id"], item["subscription_id"])] = period
    return result


def _periods_from_changes(
    changes: list[Change], current: Period | None, *, has_current: bool
) -> Iterable[Period]:
    previous_at = None
    for index, change in enumerate(changes):
        if change.before is not None:
            yield change.before.between(previous_at, change.at)
        if change.after is not None:
            next_at = changes[index + 1].at if index + 1 < len(changes) else None
            # A retained row gives the latest expiry, including later manual corrections.
            if next_at is None and has_current:
                next_at = current.end if current is not None else change.at
            yield change.after.between(change.at, next_at)
        previous_at = change.at
    if current is not None:
        yield current.between(previous_at)


def _legacy_purchase_period(
    at: datetime,
    previous_end: datetime | None,
    days: int,
    months: int,
    reversed_at: datetime | None,
) -> Period | None:
    if days <= 0 and months <= 0:
        return None
    start = max(at, previous_end) if previous_end is not None else at
    try:
        end = start + timedelta(days=days) if days > 0 else add_months(start, months)
    except (OverflowError, ValueError):
        return None
    # An early renewal extends access already active at the time of purchase.
    return Period(at, min(end, reversed_at) if reversed_at else end, Segment.PAID)


_PAYMENTS = text("""
    WITH payment_success AS (
        SELECT user_id, (substring(content FROM 'payment_id=([0-9]+)')) AS payment_id,
               min(timestamp) AS paid_at
        FROM message_logs
        WHERE event_type = 'payment_succeeded'
        GROUP BY user_id, payment_id
    )
    SELECT p.user_id, p.sale_mode, p.status, p.reversed_at,
           COALESCE(p.fulfilled_at, log.paid_at, p.updated_at, p.created_at) AS applied_at,
           p.fulfillment_before_snapshot AS before_snapshot,
           p.fulfillment_after_snapshot AS after_snapshot,
           p.subscription_duration_days AS days, p.subscription_duration_months AS months
    FROM payments p
    LEFT JOIN payment_success log ON log.user_id = p.user_id AND log.payment_id = p.payment_id::text
    WHERE p.status IN ('succeeded', 'refunded', 'reversed')
      AND (p.fulfillment_before_snapshot IS NOT NULL OR p.fulfillment_after_snapshot IS NOT NULL
           OR p.subscription_duration_days > 0 OR p.subscription_duration_months > 0)
    ORDER BY applied_at, p.payment_id
""")


def _historical_periods(connection: Connection, now: datetime) -> dict[int, list[Period]]:
    eligible = set(
        connection.execute(text("SELECT user_id FROM users WHERE is_banned IS NOT TRUE")).scalars()
    )
    periods: dict[int, list[Period]] = defaultdict(list)
    changes: dict[tuple[int, int], list[Change]] = defaultdict(list)
    legacy_ends: dict[int, datetime] = {}
    for payment in connection.execute(_PAYMENTS, execution_options={"yield_per": 1000}):
        at = _timestamp(payment.applied_at)
        if at is None or at >= now:
            continue
        reversed_at = _timestamp(payment.reversed_at)
        before = _payment_snapshot(payment.before_snapshot, at)
        after = _payment_snapshot(payment.after_snapshot, at)
        if before is not None and after is not None:
            for key in before.keys() | after.keys():
                old, new = before.get(key), after.get(key)
                if key[0] in eligible and old != new:
                    if new is not None and reversed_at is not None:
                        new = new.between(end=reversed_at)
                    changes[key].append(Change(at, old, new))
            continue
        user_id = payment.user_id
        mode = payment.sale_mode or "subscription"
        if (
            user_id not in eligible
            or (payment.status != "succeeded" and reversed_at is None)
            or parse_sale_mode_context(mode).base != "subscription"
            or "gift" in mode.split("|")[1:]
        ):
            continue
        period = _legacy_purchase_period(
            at, legacy_ends.get(user_id), payment.days or 0, payment.months or 0, reversed_at
        )
        if period is not None and period.start < period.end:
            periods[user_id].append(period)
            legacy_ends[user_id] = period.end
    for row in connection.execute(
        text("""
        SELECT s.user_id, s.subscription_id, s.start_date, s.end_date,
               s.provider, s.status_from_panel, s.is_active, s.suspended_at
        FROM subscriptions s
        JOIN users u ON u.user_id = s.user_id
        WHERE u.is_banned IS NOT TRUE
    """)
    ):
        key = (row.user_id, row.subscription_id)
        status = (row.status_from_panel or "").upper()
        current = _subscription_period(row.start_date, row.end_date, row.provider, status)
        if current is not None and not row.is_active:
            suspended_at = _timestamp(row.suspended_at)
            if suspended_at is not None:
                current = current.between(end=suspended_at)
            elif current.end > now or status in {"MERGED_INTO_ACCOUNT", "PANEL_UPDATE_FAILED"}:
                current = None
        periods[row.user_id].extend(
            _periods_from_changes(changes.pop(key, []), current, has_current=True)
        )
    for (user_id, _), subscription_changes in changes.items():
        periods[user_id].extend(
            _periods_from_changes(subscription_changes, None, has_current=False)
        )
    return periods


def _daily_counts(
    periods: Iterable[list[Period]], today: date
) -> Iterable[tuple[date, tuple[int, ...]]]:
    first_allowed = today - timedelta(days=_HISTORY_DAYS)
    first_day = today
    daily_deltas: dict[date, list[int]] = defaultdict(lambda: [0] * len(Segment))
    for user_periods in periods:
        events: dict[date, list[int]] = defaultdict(lambda: [0] * len(Segment))
        for period in user_periods:
            # A period counts on a day if it contains that day's closing observation.
            start = max(period.start.date(), first_allowed)
            end = min(period.end.date(), today)
            if start < end:
                events[start][period.segment] += 1
                events[end][period.segment] -= 1
                first_day = min(first_day, start)
        active = [0] * len(Segment)
        previous = None
        for day, delta in sorted(events.items()):
            for segment in Segment:
                active[segment] += delta[segment]
            current = next((segment for segment in Segment if active[segment] > 0), None)
            if current != previous:
                if previous is not None:
                    daily_deltas[day][previous] -= 1
                if current is not None:
                    daily_deltas[day][current] += 1
            previous = current
    counts = [0] * len(Segment)
    while first_day < today:
        for segment in Segment:
            counts[segment] += daily_deltas[first_day][segment]
        yield first_day, tuple(counts)
        first_day += _DAY


def backfill_audience_history(connection: Connection, now: datetime) -> None:
    periods = _historical_periods(connection, now)
    rows = [
        {
            "day": day,
            "observed_at": datetime.combine(day, time.max, UTC),
            "total": sum(counts),
            "paid": counts[Segment.PAID],
            "trial": counts[Segment.TRIAL],
            "free": counts[Segment.FREE],
        }
        for day, counts in _daily_counts(periods.values(), now.astimezone(UTC).date())
    ]
    if rows:
        result = connection.execute(
            text("""
                INSERT INTO admin_audience_snapshots (day, observed_at, total, paid, trial, free)
                VALUES (:day, :observed_at, :total, :paid, :trial, :free)
                ON CONFLICT (day) DO NOTHING
            """),
            rows,
        )
        logger.info("Reconstructed %s historical subscription audience snapshots", result.rowcount)


def _upgrade(connection: Connection) -> None:
    backfill_audience_history(connection, datetime.now(UTC))


CHAIN_0144_AUDIENCE_HISTORY = [
    Migration("0144_audience_history", "Reconstruct historical subscription audience", _upgrade)
]
