"""Exact day-count fraction implementations.

All conventions operate on unadjusted calendar dates and return exact
rational fractions converted to float at the boundary.  Integer day counts
are computed with calendar arithmetic only, which keeps the implementation
deterministic across platforms.
"""

from __future__ import annotations

from datetime import date

from bond_engine.exceptions import ConventionError
from bond_engine.instruments.enums import DayCountConvention

_SUPPORTED = {
    DayCountConvention.THIRTY_360_BOND_BASIS,
    DayCountConvention.THIRTY_E_360,
    DayCountConvention.ACTUAL_ACTUAL_ISMA,
    DayCountConvention.ACTUAL_365_FIXED,
    DayCountConvention.ACTUAL_360,
}


def is_supported(convention: DayCountConvention) -> bool:
    return convention in _SUPPORTED


def days_between(start: date, end: date) -> int:
    """Actual calendar days between two dates (end - start)."""
    return (end - start).days


def _thirty_360_bond_basis(start: date, end: date) -> float:
    d1, d2 = start.day, end.day
    if d1 == 31:
        d1 = 30
    if d2 == 31 and d1 >= 30:
        d2 = 30
    return (360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)) / 360.0


def _thirty_e_360(start: date, end: date) -> float:
    d1 = min(start.day, 30)
    d2 = min(end.day, 30)
    return (360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)) / 360.0


def _act_365_fixed(start: date, end: date) -> float:
    return days_between(start, end) / 365.0


def _act_360(start: date, end: date) -> float:
    return days_between(start, end) / 360.0


def _add_months(anchor: date, months: int) -> date:
    total = anchor.year * 12 + (anchor.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    import calendar

    day = min(anchor.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _act_act_isma(
    start: date,
    end: date,
    period_start: date | None,
    period_end: date | None,
    frequency: int,
) -> float:
    """ACT/ACT (ISMA) fraction.

    For a segment fully inside one coupon period the fraction is
    ``days(segment) / days(period) / frequency``.  When the reference period
    is supplied and the segment spans multiple periods, the segment is split
    at coupon boundaries and each slice is weighted by its period length.
    """
    if end < start:
        raise ConventionError(f"End date {end} precedes start date {start}")
    if frequency <= 0:
        raise ConventionError("ACT/ACT ISMA requires a positive coupon frequency")
    if start == end:
        return 0.0

    if period_start is None or period_end is None:
        # No schedule context: fall back to the ISMA day-count over the
        # segment treated as a single reference period.
        span = days_between(start, end)
        return span / (365.0 * frequency) if span else 0.0

    if period_end <= period_start:
        raise ConventionError("Reference coupon period must have positive length")

    period_days = days_between(period_start, period_end)
    if period_days <= 0:
        raise ConventionError("Reference coupon period must have positive length")

    # Fast path: segment lies within the reference period.
    if start >= period_start and end <= period_end:
        return days_between(start, end) / period_days / frequency

    # General path: walk coupon periods from start to end.
    months = max(1, round(12 / frequency))
    p_start, p_end = period_start, period_end
    while start < p_start:
        p_end = p_start
        p_start = _add_months(p_start, -months)
    total = 0.0
    cursor = start
    guard = 0
    while cursor < end:
        guard += 1
        if guard > 1000:
            raise ConventionError("ACT/ACT ISMA period walk did not terminate")
        while cursor >= p_end:
            p_start = p_end
            p_end = _add_months(p_end, months)
        slice_end = min(end, p_end)
        total += days_between(cursor, slice_end) / days_between(p_start, p_end) / frequency
        cursor = slice_end
    return total


def day_count_fraction(
    start: date,
    end: date,
    convention: DayCountConvention,
    *,
    period_start: date | None = None,
    period_end: date | None = None,
    frequency: int = 2,
) -> float:
    """Year fraction between two dates under the requested convention.

    ``period_start``/``period_end`` are only consumed by ACT/ACT ISMA to
    identify the reference coupon period; all other conventions ignore them.
    """
    if end < start:
        raise ConventionError(f"End date {end} precedes start date {start}")
    if convention == DayCountConvention.THIRTY_360_BOND_BASIS:
        return _thirty_360_bond_basis(start, end)
    if convention == DayCountConvention.THIRTY_E_360:
        return _thirty_e_360(start, end)
    if convention == DayCountConvention.ACTUAL_365_FIXED:
        return _act_365_fixed(start, end)
    if convention == DayCountConvention.ACTUAL_360:
        return _act_360(start, end)
    if convention == DayCountConvention.ACTUAL_ACTUAL_ISMA:
        return _act_act_isma(start, end, period_start, period_end, frequency)
    raise ConventionError(f"Unsupported day-count convention: {convention}")
