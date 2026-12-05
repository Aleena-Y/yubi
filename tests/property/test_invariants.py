"""Hypothesis-driven invariants for schedules, pricing and curves."""

from __future__ import annotations

import math
from datetime import date, timedelta

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from tests.conftest import VALID_ISIN

from bond_engine.curves.nss import NSSCurve
from bond_engine.daycount.conventions import day_count_fraction
from bond_engine.instruments.enums import CouponFrequency, DayCountConvention, InstrumentType
from bond_engine.instruments.models import BondInstrument
from bond_engine.pricing.bond import (
    accrued_interest,
    price_from_yield,
    solve_ytm,
)
from bond_engine.schedule.generator import add_months_clamped, generate_schedule

SETTINGS = settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)

frequencies = st.sampled_from(
    [CouponFrequency.ANNUAL, CouponFrequency.SEMIANNUAL, CouponFrequency.QUARTERLY]
)
conventions = st.sampled_from(
    [
        DayCountConvention.THIRTY_360_BOND_BASIS,
        DayCountConvention.THIRTY_E_360,
        DayCountConvention.ACTUAL_ACTUAL_ISMA,
        DayCountConvention.ACTUAL_365_FIXED,
        DayCountConvention.ACTUAL_360,
    ]
)


@st.composite
def instruments(draw):
    issue = draw(st.dates(min_value=date(2005, 1, 1), max_value=date(2018, 12, 31)))
    years = draw(st.integers(min_value=2, max_value=30))
    maturity = add_months_clamped(issue, years * 12)
    coupon = draw(st.floats(min_value=0.001, max_value=0.14, allow_nan=False))
    freq = draw(frequencies)
    convention = draw(conventions)
    settlement = issue + timedelta(
        days=draw(st.integers(min_value=1, max_value=max(2, (maturity - issue).days - 1)))
    )
    return (
        BondInstrument(
            isin=VALID_ISIN,
            name="property bond",
            instrument_type=InstrumentType.FIXED_RATE_GSEC,
            coupon_rate=coupon,
            issue_date=issue,
            maturity_date=maturity,
            coupon_frequency=freq,
            day_count_convention=convention,
        ),
        settlement,
    )


@given(instruments())
@SETTINGS
def test_schedule_is_a_partition(case) -> None:
    instrument, settlement = case
    flows = generate_schedule(instrument, from_date=settlement)
    assert flows
    for prev, nxt in zip(flows, flows[1:]):
        assert prev.accrual_end == nxt.accrual_start
        assert prev.accrual_start < prev.accrual_end
        assert prev.payment_date <= nxt.payment_date
    assert flows[0].accrual_start <= settlement < flows[0].accrual_end
    assert flows[-1].accrual_end == instrument.maturity_date
    assert flows[-1].redemption_amount == instrument.redemption_value
    assert all(f.coupon_amount >= 0 for f in flows)


@given(instruments())
@SETTINGS
def test_accrued_interest_bounded(case) -> None:
    instrument, settlement = case
    ai = accrued_interest(instrument, settlement)
    period_coupon = instrument.coupon_rate * instrument.face_value / int(
        instrument.coupon_frequency.value
    )
    assert 0.0 <= ai <= period_coupon + 1e-9


@given(
    instruments(),
    st.floats(min_value=-0.02, max_value=0.30, allow_nan=False),
)
@SETTINGS
def test_price_yield_roundtrip(case, ytm) -> None:
    instrument, settlement = case
    result = price_from_yield(instrument, settlement, ytm)
    assert result.dirty_price > 0
    assert solve_ytm(instrument, settlement, result.dirty_price) == pytest.approx(
        ytm, abs=1e-9
    )


@given(instruments())
@SETTINGS
def test_yield_monotonicity_and_risk(case) -> None:
    instrument, settlement = case
    low = price_from_yield(instrument, settlement, 0.04)
    high = price_from_yield(instrument, settlement, 0.09)
    assert low.dirty_price > high.dirty_price
    assert high.macaulay_duration is not None and high.macaulay_duration > 0
    assert high.modified_duration is not None and high.modified_duration > 0
    assert high.convexity is not None and high.convexity > 0
    assert high.dv01 is not None and high.dv01 > 0


@given(
    st.floats(min_value=1.0, max_value=40.0),
    st.floats(min_value=1.0, max_value=40.0),
    st.floats(min_value=-0.05, max_value=0.15),
    st.floats(min_value=-0.05, max_value=0.15),
    st.floats(min_value=-0.05, max_value=0.15),
    st.floats(min_value=-0.05, max_value=0.15),
)
@SETTINGS
def test_nss_discount_identity(tau1, tau2, b0, b1, b2, b3) -> None:
    curve = NSSCurve(b0, b1, b2, b3, tau1, tau2)
    for t in (0.0, 0.25, 1.0, 7.5, 30.0):
        z = curve.zero_rate(t)
        assert math.isfinite(z)
        assert curve.discount_factor(t) == pytest.approx(math.exp(-z * t), rel=1e-14)


@given(
    st.dates(min_value=date(1990, 1, 1), max_value=date(2050, 12, 31)),
    st.integers(min_value=1, max_value=10_000),
    st.integers(min_value=1, max_value=10_000),
)
@SETTINGS
def test_actual_daycount_additivity(start, delta1, delta2) -> None:
    mid = start + timedelta(days=delta1)
    end = mid + timedelta(days=delta2)
    for convention in (DayCountConvention.ACTUAL_365_FIXED, DayCountConvention.ACTUAL_360):
        total = day_count_fraction(start, end, convention)
        parts = day_count_fraction(start, mid, convention) + day_count_fraction(
            mid, end, convention
        )
        assert total == pytest.approx(parts, rel=1e-12)
