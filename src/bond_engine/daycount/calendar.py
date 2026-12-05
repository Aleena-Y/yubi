"""Holiday calendars and business-day adjustment for Indian markets.

The RBI calendar is modelled as weekends plus a data-driven holiday set.
Holidays can be loaded from ``data/reference/rbi_holidays.csv`` (ISO dates,
one per line) so the calendar is auditable and testable rather than hidden
inside code.  A small set of fixed national holidays is always included.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from bond_engine.exceptions import ConventionError
from bond_engine.instruments.enums import BusinessDayConvention, HolidayCalendarType

# Fixed-date national holidays observed by RBI settlement.
_FIXED_HOLIDAYS: frozenset[date] = frozenset(
    {
        date(2026, 1, 26),
        date(2026, 8, 15),
        date(2026, 10, 2),
        date(2027, 1, 26),
        date(2027, 8, 15),
        date(2027, 10, 2),
    }
)

INDIA_RBI_HOLIDAYS: frozenset[date] = _FIXED_HOLIDAYS


def load_holiday_file(path: Path) -> frozenset[date]:
    """Load ISO dates from a reference CSV/text file."""
    if not path.exists():
        return frozenset()
    holidays: set[date] = set()
    with path.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.reader(fh):
            if not row:
                continue
            token = row[0].strip()
            if not token or token.lower().startswith(("date", "#")):
                continue
            try:
                holidays.add(date.fromisoformat(token))
            except ValueError:
                continue
    return frozenset(holidays)


@dataclass(frozen=True)
class HolidayCalendar:
    """Immutable holiday calendar with weekend rules."""

    holidays: frozenset[date] = INDIA_RBI_HOLIDAYS
    calendar_type: HolidayCalendarType = HolidayCalendarType.INDIA_RBI

    @classmethod
    def for_type(cls, calendar_type: HolidayCalendarType) -> HolidayCalendar:
        if calendar_type == HolidayCalendarType.NULL_CALENDAR:
            return cls(holidays=frozenset(), calendar_type=calendar_type)
        return cls(holidays=INDIA_RBI_HOLIDAYS, calendar_type=calendar_type)

    def is_weekend(self, day: date) -> bool:
        return day.weekday() >= 5

    def is_business_day(self, day: date) -> bool:
        return not self.is_weekend(day) and day not in self.holidays

    def next_business_day(self, day: date) -> date:
        candidate = day
        for _ in range(370):
            if self.is_business_day(candidate):
                return candidate
            candidate += timedelta(days=1)
        raise ConventionError(f"No business day found within one year of {day}")

    def previous_business_day(self, day: date) -> date:
        candidate = day
        for _ in range(370):
            if self.is_business_day(candidate):
                return candidate
            candidate -= timedelta(days=1)
        raise ConventionError(f"No business day found within one year before {day}")


@dataclass(frozen=True)
class BusinessDayAdjuster:
    """Applies a business-day convention to a calendar date."""

    convention: BusinessDayConvention = BusinessDayConvention.UNADJUSTED
    calendar: HolidayCalendar = field(default_factory=HolidayCalendar)

    def adjust(self, day: date) -> date:
        if self.convention == BusinessDayConvention.UNADJUSTED:
            return day
        if self.calendar.is_business_day(day):
            return day
        if self.convention == BusinessDayConvention.FOLLOWING:
            return self.calendar.next_business_day(day)
        if self.convention == BusinessDayConvention.PRECEDING:
            return self.calendar.previous_business_day(day)
        if self.convention == BusinessDayConvention.MODIFIED_FOLLOWING:
            following = self.calendar.next_business_day(day)
            if following.month != day.month:
                return self.calendar.previous_business_day(day)
            return following
        raise ConventionError(f"Unsupported business-day convention: {self.convention}")
