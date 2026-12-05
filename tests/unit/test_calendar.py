"""Holiday calendar and business-day adjustment."""

from __future__ import annotations

from datetime import date

import pytest

from bond_engine.daycount.calendar import (
    BusinessDayAdjuster,
    HolidayCalendar,
    load_holiday_file,
)
from bond_engine.instruments.enums import BusinessDayConvention, HolidayCalendarType


def test_weekend_detection() -> None:
    cal = HolidayCalendar()
    assert cal.is_weekend(date(2026, 12, 5))  # Saturday
    assert cal.is_weekend(date(2026, 12, 6))  # Sunday
    assert not cal.is_weekend(date(2026, 12, 4))


def test_fixed_national_holiday() -> None:
    cal = HolidayCalendar()
    assert not cal.is_business_day(date(2026, 1, 26))
    assert cal.next_business_day(date(2026, 1, 26)) == date(2026, 1, 27)


def test_null_calendar_keeps_weekends_only() -> None:
    cal = HolidayCalendar.for_type(HolidayCalendarType.NULL_CALENDAR)
    assert cal.holidays == frozenset()
    assert not cal.is_business_day(date(2026, 12, 5))


@pytest.mark.parametrize(
    "convention,expected",
    [
        (BusinessDayConvention.UNADJUSTED, date(2026, 12, 5)),
        (BusinessDayConvention.FOLLOWING, date(2026, 12, 7)),
        (BusinessDayConvention.PRECEDING, date(2026, 12, 4)),
        (BusinessDayConvention.MODIFIED_FOLLOWING, date(2026, 12, 7)),
    ],
)
def test_adjusters_on_saturday(convention, expected) -> None:
    adjuster = BusinessDayAdjuster(convention, HolidayCalendar())
    assert adjuster.adjust(date(2026, 12, 5)) == expected


def test_modified_following_rolls_back_across_month() -> None:
    # 2026-10-31 is a Saturday; following would be 2026-11-02.
    adjuster = BusinessDayAdjuster(
        BusinessDayConvention.MODIFIED_FOLLOWING, HolidayCalendar()
    )
    assert adjuster.adjust(date(2026, 10, 31)) == date(2026, 10, 30)


def test_holiday_file_loading(tmp_path) -> None:
    path = tmp_path / "holidays.csv"
    path.write_text("date\n2026-03-03\n# comment\nnot-a-date\n2026-03-04\n", encoding="utf-8")
    holidays = load_holiday_file(path)
    assert holidays == frozenset({date(2026, 3, 3), date(2026, 3, 4)})
    assert load_holiday_file(tmp_path / "missing.csv") == frozenset()
