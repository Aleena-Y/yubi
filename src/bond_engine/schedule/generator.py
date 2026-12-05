"""Deterministic coupon and redemption schedule generation.

Coupon boundaries are anchored to the maturity date and stepped backwards
(or forwards from an explicit first coupon date), with end-of-month clamping.
Accrual dates stay unadjusted; payment dates are shifted by the instrument's
business-day convention so cash-flow timing matches settlement practice.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from bond_engine.daycount.calendar import BusinessDayAdjuster, HolidayCalendar
from bond_engine.daycount.conventions import day_count_fraction
from bond_engine.exceptions import ValidationError
from bond_engine.instruments.models import BondInstrument


@lru_cache(maxsize=None)
def _month_length(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def add_months_clamped(anchor: date, months: int) -> date:
    """Add calendar months, preserving month-end and clamping otherwise.

    A maturity on the last day of its month anchors a month-end coupon
    ladder (the standard Indian G-Sec convention); other anchors clamp to
    the target month length.
    """
    total = anchor.year * 12 + (anchor.month - 1) + months
    year, month_index = divmod(total, 12)
    month = month_index + 1
    target_last = _month_length(year, month)
    anchor_last = _month_length(anchor.year, anchor.month)
    day = target_last if anchor.day == anchor_last else min(anchor.day, target_last)
    return date(year, month, day)


@dataclass(frozen=True)
class CashFlow:
    """Single scheduled cash flow with accrual and payment metadata."""

    period_index: int
    accrual_start: date
    accrual_end: date
    payment_date: date
    coupon_amount: float
    redemption_amount: float = 0.0

    @property
    def total_amount(self) -> float:
        return self.coupon_amount + self.redemption_amount

    def to_dict(self) -> dict:
        return {
            "period_index": self.period_index,
            "accrual_start": self.accrual_start.isoformat(),
            "accrual_end": self.accrual_end.isoformat(),
            "payment_date": self.payment_date.isoformat(),
            "coupon_amount": self.coupon_amount,
            "redemption_amount": self.redemption_amount,
            "total_amount": self.total_amount,
        }


def _regular_fraction(instrument: BondInstrument, period_end: date, months: int) -> float:
    start = add_months_clamped(period_end, -months)
    freq = int(instrument.coupon_frequency.value) or 1
    return day_count_fraction(
        start,
        period_end,
        instrument.day_count_convention,
        period_start=start,
        period_end=period_end,
        frequency=freq,
    )


def _boundaries(instrument: BondInstrument, earliest_needed: date) -> list[date]:
    freq = int(instrument.coupon_frequency.value)
    if freq <= 0:
        return []
    months = 12 // freq
    maturity = instrument.maturity_date

    if instrument.explicit_coupon_dates:
        dates = sorted(set(instrument.explicit_coupon_dates))
        if any(d > maturity for d in dates):
            raise ValidationError("Explicit coupon dates cannot exceed maturity")
        if instrument.issue_date is not None and any(
            d <= instrument.issue_date for d in dates
        ):
            raise ValidationError("Explicit coupon dates must follow the issue date")
        if dates[-1] != maturity:
            dates.append(maturity)
        if instrument.issue_date is not None and dates[0] > instrument.issue_date:
            dates.insert(0, instrument.issue_date)
        return dates

    if instrument.first_coupon_date is not None:
        forward = [instrument.first_coupon_date]
        while forward[-1] < maturity:
            nxt = add_months_clamped(forward[-1], months)
            forward.append(min(nxt, maturity))
            if nxt > maturity:
                break
        if instrument.issue_date is not None and instrument.issue_date < forward[0]:
            forward.insert(0, instrument.issue_date)
        return sorted(set(forward))

    anchor = instrument.penultimate_coupon_date or maturity
    boundaries: list[date] = [maturity]
    if instrument.penultimate_coupon_date is not None:
        boundaries.append(instrument.penultimate_coupon_date)
    k = 1
    while True:
        candidate = add_months_clamped(anchor, -k * months)
        boundaries.append(candidate)
        if candidate <= earliest_needed:
            break
        k += 1
        if k > 1200:
            raise ValidationError("Coupon schedule exceeds 1200 periods")
    if instrument.issue_date is not None:
        boundaries = [b for b in boundaries if b >= instrument.issue_date]
        boundaries.append(instrument.issue_date)
    return sorted(set(boundaries))


def generate_schedule(
    instrument: BondInstrument,
    from_date: date | None = None,
) -> list[CashFlow]:
    """Generate cash flows for an instrument.

    ``from_date`` (typically the settlement date) trims the schedule to the
    period containing that date plus all future periods.  With ``None`` the
    full contractual schedule is returned.
    """
    freq = int(instrument.coupon_frequency.value)
    adjuster = BusinessDayAdjuster(
        instrument.business_day_convention,
        HolidayCalendar.for_type(instrument.holiday_calendar),
    )

    if instrument.is_zero_coupon or freq <= 0:
        flows = [
            CashFlow(
                period_index=0,
                accrual_start=instrument.issue_date or instrument.maturity_date,
                accrual_end=instrument.maturity_date,
                payment_date=adjuster.adjust(instrument.maturity_date),
                coupon_amount=0.0,
                redemption_amount=instrument.redemption_value,
            )
        ]
        if from_date is not None and instrument.maturity_date <= from_date:
            return []
        return flows

    if from_date is None and instrument.issue_date is None:
        raise ValidationError(
            f"Instrument {instrument.isin} has no issue date; pass from_date "
            "(settlement) to generate a schedule window"
        )
    earliest = instrument.issue_date or from_date
    boundaries = _boundaries(instrument, earliest)
    if len(boundaries) < 2:
        raise ValidationError(
            f"Instrument {instrument.isin} needs at least two coupon boundaries"
        )

    months = 12 // freq
    annual_coupon = instrument.coupon_rate * instrument.face_value
    flows: list[CashFlow] = []
    for idx in range(len(boundaries) - 1):
        start, end = boundaries[idx], boundaries[idx + 1]
        if end <= start:
            continue
        if from_date is not None and end <= from_date:
            continue
        regular = _regular_fraction(instrument, end, months)
        actual = day_count_fraction(
            start,
            end,
            instrument.day_count_convention,
            period_start=start,
            period_end=end,
            frequency=freq,
        )
        ratio = actual / regular if regular > 0 else 1.0
        coupon = annual_coupon / freq * ratio
        redemption = instrument.redemption_value if end == instrument.maturity_date else 0.0
        flows.append(
            CashFlow(
                period_index=idx,
                accrual_start=start,
                accrual_end=end,
                payment_date=adjuster.adjust(end),
                coupon_amount=coupon,
                redemption_amount=redemption,
            )
        )
    return flows


def current_period(schedule: list[CashFlow], as_of: date) -> CashFlow | None:
    """Return the accrual period containing ``as_of``."""
    for flow in schedule:
        if flow.accrual_start <= as_of < flow.accrual_end:
            return flow
    return None
