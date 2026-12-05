"""Bond pricing, yield solving and risk analytics."""

from __future__ import annotations

from datetime import date

import pytest
from tests.conftest import make_instrument

from bond_engine.curves.discount import DiscountCurve
from bond_engine.curves.nss import NSSCurve
from bond_engine.exceptions import ValidationError
from bond_engine.instruments.enums import CouponFrequency, InstrumentType
from bond_engine.pricing.bond import (
    accrued_interest,
    explain,
    price_batch,
    price_bond,
    price_from_yield,
    solve_ytm,
)


def test_zero_coupon_price_is_discounted_redemption(settlement, discount_curve) -> None:
    instrument = make_instrument(
        instrument_type=InstrumentType.ZERO_COUPON_TBILL,
        coupon_rate=0.0,
        coupon_frequency=CouponFrequency.ZERO,
        issue_date=date(2026, 6, 1),
        maturity_date=date(2027, 6, 1),
    )
    result = price_bond(instrument, settlement, discount_curve)
    t = (date(2027, 6, 1) - settlement).days / 365
    assert result.dirty_price == pytest.approx(100 * discount_curve.discount_factor(t))
    assert result.accrued_interest == 0.0
    assert result.clean_price == pytest.approx(result.dirty_price)


def test_accrued_interest_zero_on_coupon_date(sample_instrument) -> None:
    assert accrued_interest(sample_instrument, date(2027, 2, 14)) == pytest.approx(0.0)


def test_accrued_interest_mid_period(sample_instrument) -> None:
    # 2026-08-14 -> 2026-12-04 under 30/360: 110 days of a 180-day period.
    ai = accrued_interest(sample_instrument, date(2026, 12, 4))
    assert ai == pytest.approx(3.59 * 110 / 180)


def test_accrued_bounds(sample_instrument) -> None:
    for day in (date(2026, 8, 15), date(2026, 11, 1), date(2027, 2, 13)):
        ai = accrued_interest(sample_instrument, day)
        assert 0 <= ai < 3.59 + 1e-12


def test_price_yield_roundtrip(sample_instrument, settlement, discount_curve) -> None:
    result = price_bond(sample_instrument, settlement, discount_curve)
    rebuilt = price_from_yield(sample_instrument, settlement, result.ytm)
    assert rebuilt.dirty_price == pytest.approx(result.dirty_price, rel=1e-12)
    assert rebuilt.clean_price == pytest.approx(result.clean_price, rel=1e-12)
    assert solve_ytm(sample_instrument, settlement, result.dirty_price) == pytest.approx(
        result.ytm, rel=1e-12
    )


def test_curve_price_consistent_with_yield_price(sample_instrument, settlement) -> None:
    import math

    ytm = 0.0718
    # z(t) = f * ln(1 + y/f) makes continuous discounting identical to the
    # street-convention yield discounting used by the analytics.
    flat = DiscountCurve.from_nss(NSSCurve(2 * math.log1p(ytm / 2), 0, 0, 0, 5, 2))
    result = price_bond(sample_instrument, settlement, flat)
    from_yield = price_from_yield(sample_instrument, settlement, ytm)
    assert result.dirty_price == pytest.approx(from_yield.dirty_price, rel=1e-12)
    assert result.ytm == pytest.approx(ytm, abs=1e-10)


def test_modified_duration_matches_finite_difference(
    sample_instrument, settlement, discount_curve
) -> None:
    result = price_bond(sample_instrument, settlement, discount_curve)
    bump = 1e-5
    up = price_from_yield(sample_instrument, settlement, result.ytm + bump).dirty_price
    down = price_from_yield(sample_instrument, settlement, result.ytm - bump).dirty_price
    numeric = -(up - down) / (2 * bump) / result.dirty_price
    assert result.modified_duration == pytest.approx(numeric, rel=1e-6)


def test_convexity_matches_finite_difference(sample_instrument, settlement, discount_curve) -> None:
    result = price_bond(sample_instrument, settlement, discount_curve)
    bump = 1e-4
    base = result.dirty_price
    up = price_from_yield(sample_instrument, settlement, result.ytm + bump).dirty_price
    down = price_from_yield(sample_instrument, settlement, result.ytm - bump).dirty_price
    numeric = (up - 2 * base + down) / (bump * bump) / base
    assert result.convexity == pytest.approx(numeric, rel=1e-5)


def test_dv01_definition(sample_instrument, settlement, discount_curve) -> None:
    result = price_bond(sample_instrument, settlement, discount_curve)
    assert result.dv01 == pytest.approx(
        result.modified_duration * result.dirty_price * 1e-4
    )


def test_price_monotone_decreasing_in_yield(sample_instrument, settlement) -> None:
    prices = [
        price_from_yield(sample_instrument, settlement, y).dirty_price
        for y in (0.01, 0.03, 0.05, 0.07, 0.10)
    ]
    assert all(a > b for a, b in zip(prices, prices[1:]))


def test_batch_matches_single(sample_instrument, settlement, discount_curve) -> None:
    instruments = [
        sample_instrument,
        make_instrument(isin="IN0020230085", maturity_date=date(2031, 3, 12)),
        make_instrument(
            instrument_type=InstrumentType.ZERO_COUPON_TBILL,
            coupon_rate=0.0,
            coupon_frequency=CouponFrequency.ZERO,
            issue_date=date(2026, 6, 1),
            maturity_date=date(2027, 6, 1),
        ),
    ]
    batch = price_batch(instruments, settlement, discount_curve)
    singles = [price_bond(i, settlement, discount_curve) for i in instruments]
    assert len(batch) == 3
    for b, s in zip(batch, singles):
        assert b.clean_price == pytest.approx(s.clean_price, rel=1e-12)
        assert b.ytm == pytest.approx(s.ytm, rel=1e-10)
    assert price_batch([], settlement, discount_curve) == []


def test_explain_weights_and_totals(sample_instrument, settlement, discount_curve) -> None:
    report = explain(sample_instrument, settlement, discount_curve)
    rows = report["cashflows"]
    assert sum(r["weight"] for r in rows) == pytest.approx(1.0)
    assert sum(r["present_value"] for r in rows) == pytest.approx(
        report["summary"]["dirty_price"]
    )
    assert report["summary"]["clean_price"] == pytest.approx(
        report["summary"]["dirty_price"] - report["summary"]["accrued_interest"]
    )
    assert all(0 < r["discount_factor"] <= 1 for r in rows)


def test_settlement_after_maturity_rejected(sample_instrument, discount_curve) -> None:
    with pytest.raises(ValidationError):
        price_bond(sample_instrument, date(2033, 8, 14), discount_curve)


def test_settlement_before_issue_rejected(sample_instrument, discount_curve) -> None:
    with pytest.raises(ValidationError):
        accrued_interest(sample_instrument, date(2023, 1, 1))
