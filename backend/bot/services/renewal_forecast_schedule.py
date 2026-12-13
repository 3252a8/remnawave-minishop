"""Read-only two-month scenario. All monetary arithmetic uses integer minor units."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import datetime, timedelta


def add_months(at: datetime, count: int) -> datetime:
    year, month = divmod(at.year * 12 + at.month - 1 + count, 12)
    return at.replace(year=year, month=month + 1, day=min(at.day, monthrange(year, month + 1)[1]))


@dataclass(frozen=True, slots=True)
class RenewalSchedule:
    due: datetime
    amount: int
    automatic: bool
    days: int = 0
    months: int = 0
    limit: int | None = None
    wallet: int | None = None
    calendar_anchor: datetime | None = None

    def events(self, now: datetime, stop: datetime):
        if self.amount <= 0 or max(self.days, self.months) <= 0:
            raise ValueError("Invalid renewal price or cadence")
        due = self.due
        wallet = self.wallet
        cycle = 0
        while now <= due < stop and (self.limit is None or cycle < self.limit):
            if wallet is not None and wallet >= self.amount:
                yield due, "balance", self.amount
                wallet -= self.amount
            else:
                # A wallet-only renewal without cover requires a new manual purchase.
                yield (
                    due,
                    "automatic" if self.automatic and wallet is None else "manual",
                    self.amount,
                )
            cycle += 1
            if self.calendar_anchor is not None:
                due = add_months(self.calendar_anchor, self.months * (cycle + 1))
            elif self.months:
                due = add_months(self.due, self.months * cycle)
            else:
                due += timedelta(days=self.days)
