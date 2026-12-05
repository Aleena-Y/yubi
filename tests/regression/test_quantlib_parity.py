"""Numerical parity against QuantLib 1.44.

Covers day-count fractions, schedule date generation (including month-end
rules and front stubs) and full bond dirty/clean/accrued prices on a discount
curve bootstrapped from the same NSS discount factors.
"""

from __future__ import annotations

from datetime import date

import pytest

ql = pytest.importorskip("QuantLib")

from tests.conftest import make_instrument

from bond_engine.curves.nss import NSSCurve
from bond_engine.daycount.conventions import day_count_fraction
from bond_engine.instruments.enums import DayCountConvention
from bond_engine.pricing.bond import price_bond
from bond_engine.schedule.generator import generate_schedule


def qdate(value: date) -> "ql.Date":
    return ql.Date(value.day, value.month, value.year)


def pydate(value: "ql.Date") -> date:
    return date(value.year(), value.month(), value.dayOfMonth())


DAY_PAIRS = [
    (date(2024, 1, 31), date(2024, 2, 29)),
    (date(2023, 8, 31), date(2024, 2, 29)),
    (date(2024, 1, 30), date(2024, 3, 31)),
    (date(2020, 2, 29), date(2021, 2, 28)),
    (date(2024, 1, 15), date(2024, 7, 15)),
    (date(2019, 12, 31), date(2024, 6, 30)),
]


@pytest.mark.parametrize(
    "ours,theirs",
    [
        (
            DayCountConvention.THIRTY_360_BOND_BASIS,
            lambda: ql.Thirty360(ql.Thirty360.BondBasis),
        ),
        (DayCountConvention.THIRTY_E_360, lambda: ql.Thirty360(ql.Thirty360.European)),
        (DayCountConvention.ACTUAL_365_FIXED, ql.Actual365Fixed),
        (DayCountConvention.ACTUAL_360, ql.Actual360),
    ],
)
@pytest.mark.parametrize("start,end", DAY_PAIRS)
def test_day_count_parity(ours, theirs, start, end) -> None:
    expected = theirs().yearFraction(qdate(start), qdate(end))
    assert day_count_fraction(start, end, ours) == pytest.approx(expected, abs=1e-14)


def test_act_act_isma_parity() -> None:
    schedule = ql.Schedule(
        qdate(date(2024, 1, 15)),
        qdate(date(2026, 1, 15)),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Forward,
        False,
    )
    quantlib_dc = ql.ActualActual(ql.ActualActual.ISMA, schedule)
    p_start, p_end = date(2024, 1, 15), date(2024, 7, 15)
    for start, end in [
        (date(2024, 2, 15), date(2024, 7, 15)),
        (date(2024, 1, 15), date(2025, 1, 15)),
        (date(2024, 3, 1), date(2024, 10, 1)),
        (date(2024, 6, 1), date(2024, 8, 1)),
    ]:
        ours = day_count_fraction(
            start,
            end,
            DayCountConvention.ACTUAL_ACTUAL_ISMA,
            period_start=p_start,
            period_end=p_end,
            frequency=2,
        )
        theirs = quantlib_dc.yearFraction(qdate(start), qdate(end))
        assert ours == pytest.approx(theirs, abs=1e-14)


def _quantlib_schedule(issue: date, maturity: date, end_of_month: bool = False):
    return ql.Schedule(
        qdate(issue),
        qdate(maturity),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        end_of_month,
    )


@pytest.mark.parametrize(
    "issue,maturity,end_of_month",
    [
        (date(2023, 8, 14), date(2033, 8, 14), False),
        (date(2023, 10, 1), date(2033, 8, 14), False),
        (date(2023, 2, 28), date(2033, 8, 31), True),
        (date(2024, 2, 29), date(2034, 2, 28), True),
    ],
)
def test_schedule_parity(issue, maturity, end_of_month) -> None:
    instrument = make_instrument(issue_date=issue, maturity_date=maturity)
    flows = generate_schedule(instrument)
    ours = [flows[0].accrual_start] + [f.accrual_end for f in flows]
    theirs = [pydate(d) for d in _quantlib_schedule(issue, maturity, end_of_month)]
    assert ours == theirs


def _quantlib_bond(instrument, settlement: date, curve):
    ql.Settings.instance().evaluationDate = qdate(settlement)
    schedule = _quantlib_schedule(instrument.issue_date, instrument.maturity_date)
    bond = ql.FixedRateBond(
        0,
        instrument.face_value,
        schedule,
        [instrument.coupon_rate],
        ql.Thirty360(ql.Thirty360.BondBasis),
        ql.Unadjusted,
        instrument.redemption_value,
        qdate(instrument.issue_date),
    )
    flows = generate_schedule(instrument, from_date=settlement)
    dates = [qdate(settlement)] + [qdate(f.payment_date) for f in flows]
    discounts = [1.0] + [
        curve.discount_factor((f.payment_date - settlement).days / 365.0) for f in flows
    ]
    handle = ql.YieldTermStructureHandle(ql.DiscountCurve(dates, discounts, ql.Actual365Fixed()))
    bond.setPricingEngine(ql.DiscountingBondEngine(handle))
    return bond


def test_bond_price_parity(sample_instrument, settlement, discount_curve) -> None:
    bond = _quantlib_bond(sample_instrument, settlement, discount_curve)
    result = price_bond(sample_instrument, settlement, discount_curve)
    assert result.dirty_price == pytest.approx(bond.dirtyPrice(), abs=1e-9)
    assert result.clean_price == pytest.approx(bond.cleanPrice(), abs=1e-9)
    assert result.accrued_interest == pytest.approx(bond.accruedAmount(), abs=1e-9)


def test_stub_bond_price_parity(settlement, discount_curve) -> None:
    instrument = make_instrument(
        issue_date=date(2023, 10, 1), maturity_date=date(2033, 8, 14)
    )
    bond = _quantlib_bond(instrument, settlement, discount_curve)
    result = price_bond(instrument, settlement, discount_curve)
    assert result.dirty_price == pytest.approx(bond.dirtyPrice(), abs=1e-9)
    assert result.accrued_interest == pytest.approx(bond.accruedAmount(), abs=1e-9)


def test_nss_discount_parity_with_quantlib_zero_curve(nss_curve: NSSCurve) -> None:
    from datetime import timedelta

    reference = date(2026, 12, 4)
    target_times = [0.0, 0.5, 1, 2, 5, 10, 20, 30]
    date_list = [reference] + [
        reference + timedelta(days=round(t * 365)) for t in target_times[1:]
    ]
    times = [(d - reference).days / 365.0 for d in date_list]
    dates = [qdate(d) for d in date_list]
    quotes = [nss_curve.zero_rate(t) for t in times]
    ql_curve = ql.ZeroCurve(
        dates,
        quotes,
        ql.Actual365Fixed(),
        ql.NullCalendar(),
        ql.Linear(),
        ql.Continuous,
        ql.Annual,
    )
    for d, t in zip(dates[1:], times[1:]):
        assert ql_curve.discount(d) == pytest.approx(nss_curve.discount_factor(t), rel=1e-12)
