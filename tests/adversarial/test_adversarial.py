"""Adversarial and boundary-condition tests.

Targets: leap days, month ends, coupon-date settlements, near-maturity
settlements, extreme yields, degenerate curve parameters, malformed term
sheets, oversized schedules and empty/impossible batches.
"""

from __future__ import annotations

import math
from datetime import date

import pytest
from tests.conftest import VALID_ISIN, make_instrument

from bond_engine.curves.discount import DiscountCurve
from bond_engine.curves.nss import NSSCurve
from bond_engine.demand.elasticity import DemandPoint, fit_log_log_elasticity
from bond_engine.exceptions import NumericalConvergenceError, ValidationError
from bond_engine.instruments.enums import (
    CouponFrequency,
    DayCountConvention,
    InstrumentType,
)
from bond_engine.pricing.bond import (
    accrued_interest,
    price_batch,
    price_bond,
    price_from_yield,
    solve_ytm,
)
from bond_engine.schedule.generator import generate_schedule


def test_leap_day_instrument() -> None:
    instrument = make_instrument(
        issue_date=date(2024, 2, 29),
        maturity_date=date(2032, 2, 29),
        day_count_convention=DayCountConvention.ACTUAL_ACTUAL_ISMA,
    )
    flows = generate_schedule(instrument)
    assert flows[-1].accrual_end == date(2032, 2, 29)
    assert len({f.accrual_end for f in flows}) == len(flows)
    assert all(f.accrual_start < f.accrual_end for f in flows)


def test_settlement_on_coupon_date(sample_instrument, discount_curve) -> None:
    result = price_bond(sample_instrument, date(2027, 2, 14), discount_curve)
    assert result.accrued_interest == pytest.approx(0.0)
    assert result.clean_price == pytest.approx(result.dirty_price)


def test_settlement_one_day_before_maturity(sample_instrument, discount_curve) -> None:
    result = price_bond(sample_instrument, date(2033, 8, 13), discount_curve)
    assert result.cashflow_count == 1
    assert result.dirty_price > 0


def test_settlement_on_maturity_rejected(sample_instrument, discount_curve) -> None:
    with pytest.raises(ValidationError):
        price_bond(sample_instrument, sample_instrument.maturity_date, discount_curve)


def test_negative_and_extreme_yields(sample_instrument) -> None:
    settlement = date(2026, 12, 4)
    for ytm in (-0.02, 0.0001, 0.5, 1.5):
        result = price_from_yield(sample_instrument, settlement, ytm)
        assert result.dirty_price > 0
        if ytm <= 0.5:
            assert solve_ytm(sample_instrument, settlement, result.dirty_price) == pytest.approx(
                ytm, abs=1e-8
            )


def test_unsolvable_yield_raises(sample_instrument) -> None:
    with pytest.raises(NumericalConvergenceError):
        solve_ytm(sample_instrument, date(2026, 12, 4), -10.0)


def test_very_long_monthly_schedule() -> None:
    instrument = make_instrument(
        issue_date=date(2000, 1, 15),
        maturity_date=date(2075, 1, 15),
        coupon_frequency=CouponFrequency.MONTHLY,
    )
    flows = generate_schedule(instrument)
    assert len(flows) == 900
    assert flows[-1].accrual_end == date(2075, 1, 15)


def test_explicit_coupon_dates_unsorted_with_duplicates() -> None:
    instrument = make_instrument(
        issue_date=date(2023, 8, 14),
        explicit_coupon_dates=(
            date(2025, 2, 14),
            date(2024, 2, 14),
            date(2025, 2, 14),
        ),
    )
    flows = generate_schedule(instrument)
    ends = [f.accrual_end for f in flows]
    assert ends == sorted(set(ends))
    assert ends[-1] == instrument.maturity_date


def test_explicit_coupon_date_after_maturity_rejected() -> None:
    instrument = make_instrument(explicit_coupon_dates=(date(2040, 1, 1),))
    with pytest.raises(ValidationError):
        generate_schedule(instrument)


def test_nan_coupon_rejected() -> None:
    with pytest.raises(ValidationError):
        make_instrument(coupon_rate=float("nan"))


def test_infinite_face_rejected() -> None:
    with pytest.raises(ValidationError):
        make_instrument(face_value=float("inf"))


@pytest.mark.parametrize("tau", [1e-9, 1e-3, 1e6])
def test_extreme_tau_stays_finite(tau: float) -> None:
    curve = NSSCurve(0.07, -0.02, 0.03, 0.01, tau, tau)
    for t in (0.0, 1e-12, 0.5, 30, 1e6):
        assert abs(curve.zero_rate(t)) < 1e6
        df = curve.discount_factor(t)
        assert 0.0 <= df <= 1.0
        assert math.isfinite(df) or df == 0.0


def test_underflowing_discount_factor_is_zero_not_negative() -> None:
    curve = NSSCurve(0.2, 0, 0, 0, 1, 1)
    assert curve.discount_factor(1e6) == 0.0


def test_negative_time_curve_rejected(nss_curve) -> None:
    with pytest.raises(ValidationError):
        nss_curve.discount_factor(-1.0)


def test_batch_with_matured_instrument_rejected(sample_instrument, discount_curve) -> None:
    matured = make_instrument(maturity_date=date(2024, 1, 1))
    with pytest.raises(ValidationError):
        price_batch([matured], date(2026, 12, 4), discount_curve)


def test_zero_coupon_after_maturity_has_no_flows(discount_curve) -> None:
    instrument = make_instrument(
        instrument_type=InstrumentType.ZERO_COUPON_TBILL,
        coupon_rate=0.0,
        coupon_frequency=CouponFrequency.ZERO,
        issue_date=date(2024, 1, 1),
        maturity_date=date(2025, 1, 1),
    )
    with pytest.raises(ValidationError):
        price_bond(instrument, date(2026, 1, 1), discount_curve)


def test_all_zero_demand_quantities_rejected() -> None:
    with pytest.raises(ValidationError):
        fit_log_log_elasticity([DemandPoint(100, 0), DemandPoint(101, 0)])


def test_discount_curve_with_single_knot() -> None:
    curve = DiscountCurve.from_zero_rates([1.0], [0.07])
    assert curve.zero_rate(0.1) == pytest.approx(0.07)
    assert curve.discount_factor(2.0) == pytest.approx(math.exp(-0.14))


def test_isin_is_normalized() -> None:
    instrument = make_instrument(isin=f"  {VALID_ISIN.lower()}  ")
    assert instrument.isin == VALID_ISIN


def test_accrued_interest_never_exceeds_coupon(sample_instrument) -> None:
    period_coupon = 3.59
    day = date(2026, 8, 15)
    while day < date(2027, 2, 14):
        assert 0 <= accrued_interest(sample_instrument, day) < period_coupon
        day = date.fromordinal(day.toordinal() + 17)


def test_bond_instrument_is_hashable(sample_instrument) -> None:
    assert hash(sample_instrument) == hash(make_instrument())
