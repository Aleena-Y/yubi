"""Cash-flow schedule generation."""

from __future__ import annotations

from datetime import date

import pytest
from tests.conftest import make_instrument

from bond_engine.exceptions import ValidationError
from bond_engine.instruments.enums import (
    BusinessDayConvention,
    CouponFrequency,
    InstrumentType,
)
from bond_engine.schedule.generator import add_months_clamped, generate_schedule


def test_regular_semiannual_schedule(sample_instrument) -> None:
    flows = generate_schedule(sample_instrument)
    assert len(flows) == 20
    assert flows[0].accrual_start == date(2023, 8, 14)
    assert flows[-1].accrual_end == date(2033, 8, 14)
    assert flows[-1].redemption_amount == 100.0
    assert all(f.coupon_amount == pytest.approx(3.59) for f in flows[:-1])
    assert flows[-1].coupon_amount == pytest.approx(3.59)
    for prev, nxt in zip(flows, flows[1:]):
        assert prev.accrual_end == nxt.accrual_start
        assert prev.payment_date <= nxt.payment_date


def test_schedule_trimmed_at_settlement(sample_instrument) -> None:
    settlement = date(2026, 12, 4)
    flows = generate_schedule(sample_instrument, from_date=settlement)
    assert flows[0].accrual_start <= settlement < flows[0].accrual_end
    assert all(f.payment_date > settlement for f in flows)
    assert flows[-1].accrual_end == sample_instrument.maturity_date


def test_front_stub_from_issue_date() -> None:
    instrument = make_instrument(
        issue_date=date(2023, 10, 1),
        maturity_date=date(2033, 8, 14),
    )
    flows = generate_schedule(instrument)
    assert flows[0].accrual_start == date(2023, 10, 1)
    assert flows[0].accrual_end == date(2024, 2, 14)
    assert flows[0].coupon_amount < 3.59


def test_first_coupon_date_forward_generation() -> None:
    instrument = make_instrument(
        issue_date=date(2023, 9, 20),
        first_coupon_date=date(2024, 2, 14),
    )
    flows = generate_schedule(instrument)
    assert flows[0].accrual_start == date(2023, 9, 20)
    assert flows[0].accrual_end == date(2024, 2, 14)
    assert flows[1].accrual_end == date(2024, 8, 14)


def test_explicit_coupon_dates() -> None:
    dates = (date(2024, 3, 1), date(2024, 9, 1), date(2025, 3, 1))
    instrument = make_instrument(
        issue_date=date(2023, 9, 1),
        maturity_date=date(2025, 3, 1),
        explicit_coupon_dates=dates,
    )
    flows = generate_schedule(instrument)
    assert [f.accrual_end for f in flows] == list(dates)


def test_penultimate_coupon_date() -> None:
    instrument = make_instrument(
        maturity_date=date(2033, 8, 14),
        penultimate_coupon_date=date(2033, 2, 10),
    )
    flows = generate_schedule(instrument, from_date=date(2026, 12, 4))
    assert flows[-2].accrual_end == date(2033, 2, 10)
    assert flows[-1].accrual_start == date(2033, 2, 10)
    assert flows[-1].accrual_end == date(2033, 8, 14)


def test_zero_coupon_single_flow() -> None:
    instrument = make_instrument(
        instrument_type=InstrumentType.ZERO_COUPON_TBILL,
        coupon_rate=0.0,
        coupon_frequency=CouponFrequency.ZERO,
        issue_date=date(2026, 6, 1),
        maturity_date=date(2026, 12, 10),
    )
    flows = generate_schedule(instrument)
    assert len(flows) == 1
    assert flows[0].coupon_amount == 0.0
    assert flows[0].redemption_amount == 100.0
    assert generate_schedule(instrument, from_date=date(2027, 1, 1)) == []


def test_business_day_adjusted_payment_dates() -> None:
    instrument = make_instrument(
        maturity_date=date(2033, 8, 14),
        business_day_convention=BusinessDayConvention.FOLLOWING,
    )
    flows = generate_schedule(instrument, from_date=date(2026, 12, 4))
    for flow in flows:
        assert flow.payment_date.weekday() < 5
        assert flow.payment_date >= flow.accrual_end


def test_end_of_month_clamping() -> None:
    assert add_months_clamped(date(2024, 8, 31), -6) == date(2024, 2, 29)
    assert add_months_clamped(date(2023, 8, 31), -6) == date(2023, 2, 28)
    instrument = make_instrument(
        issue_date=date(2023, 2, 28), maturity_date=date(2033, 8, 31)
    )
    flows = generate_schedule(instrument)
    assert flows[-1].accrual_end == date(2033, 8, 31)
    assert flows[-2].accrual_end == date(2033, 2, 28)


def test_no_issue_date_requires_window() -> None:
    instrument = make_instrument(issue_date=None)
    with pytest.raises(ValidationError):
        generate_schedule(instrument)
    assert generate_schedule(instrument, from_date=date(2026, 12, 4))
