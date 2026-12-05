"""Shared fixtures for the bond engine test suite."""

from __future__ import annotations

from datetime import date

import pytest

from bond_engine.curves.discount import DiscountCurve
from bond_engine.curves.nss import NSSCurve
from bond_engine.instruments.enums import CouponFrequency, InstrumentType
from bond_engine.instruments.models import BondInstrument

VALID_ISIN = "IN0020230085"


def make_instrument(**overrides) -> BondInstrument:
    params = dict(
        isin=VALID_ISIN,
        name="7.18% GOI 2033",
        instrument_type=InstrumentType.FIXED_RATE_GSEC,
        coupon_rate=0.0718,
        issue_date=date(2023, 8, 14),
        maturity_date=date(2033, 8, 14),
        coupon_frequency=CouponFrequency.SEMIANNUAL,
    )
    params.update(overrides)
    return BondInstrument(**params)


@pytest.fixture
def sample_instrument() -> BondInstrument:
    return make_instrument()


@pytest.fixture
def settlement() -> date:
    return date(2026, 12, 4)


@pytest.fixture
def nss_curve() -> NSSCurve:
    return NSSCurve.from_percent_params(
        7.4683, -1.9505, 4.1793, 2.8341, 17.8794, 2.0894, curve_date=date(2026, 12, 4)
    )


@pytest.fixture
def discount_curve(nss_curve: NSSCurve) -> DiscountCurve:
    return DiscountCurve.from_nss(nss_curve)
