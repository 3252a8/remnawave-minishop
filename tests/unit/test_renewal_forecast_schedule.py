from datetime import UTC, datetime

from bot.services.renewal_forecast_schedule import RenewalSchedule


def test_wallet_exhaustion_across_year_boundary_is_manual():
    now = datetime(2026, 12, 20, tzinfo=UTC)
    end = datetime(2027, 2, 1, tzinfo=UTC)
    schedule = RenewalSchedule(now, 25050, True, days=30, wallet=45000)
    assert list(schedule.events(now, end)) == [
        (now, "balance", 25050),
        (datetime(2027, 1, 19, tzinfo=UTC), "manual", 25050),
    ]


def test_provider_mandate_anchors_last_day_and_respects_remaining_cycles():
    now = datetime(2028, 1, 31, tzinfo=UTC)
    stop = datetime(2028, 5, 1, tzinfo=UTC)
    schedule = RenewalSchedule(now, 10000, True, months=1, limit=3)
    assert [due.day for due, _, _ in schedule.events(now, stop)] == [31, 29, 31]
    assert list(RenewalSchedule(stop, 1, True, days=1).events(now, stop)) == []
