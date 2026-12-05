"""ISIN and term-sheet validation."""

from __future__ import annotations

from datetime import date

import pytest
from tests.conftest import VALID_ISIN

from bond_engine.exceptions import InvalidISINError, ValidationError
from bond_engine.instruments.enums import CouponFrequency, InstrumentType
from bond_engine.instruments.validators import (
    compute_isin_check_digit,
    validate_isin,
    validate_term_sheet,
)


def test_valid_isin_passes_and_normalizes() -> None:
    assert validate_isin(VALID_ISIN.lower()) == VALID_ISIN


def test_check_digit_is_reproducible() -> None:
    assert compute_isin_check_digit(VALID_ISIN[:11]) == int(VALID_ISIN[11])


@pytest.mark.parametrize("bad", ["IN002023008", "IN002023008X", "US1234567890", ""])
def test_malformed_isin_rejected(bad: str) -> None:
    with pytest.raises(InvalidISINError):
        validate_isin(bad)


def test_checksum_mismatch_rejected() -> None:
    tampered = VALID_ISIN[:11] + str((int(VALID_ISIN[11]) + 1) % 10)
    with pytest.raises(InvalidISINError):
        validate_isin(tampered)


def test_checksum_can_be_skipped() -> None:
    tampered = VALID_ISIN[:11] + str((int(VALID_ISIN[11]) + 1) % 10)
    assert validate_isin(tampered, verify_checksum=False) == tampered


def _term_sheet(**overrides):
    params = dict(
        isin=VALID_ISIN,
        instrument_type=InstrumentType.FIXED_RATE_GSEC,
        face_value=100.0,
        coupon_rate=0.0718,
        issue_date=date(2023, 8, 14),
        maturity_date=date(2033, 8, 14),
        coupon_frequency=CouponFrequency.SEMIANNUAL,
        redemption_value=100.0,
        currency="INR",
    )
    params.update(overrides)
    validate_term_sheet(**params)


def test_valid_term_sheet() -> None:
    _term_sheet()


@pytest.mark.parametrize(
    "overrides",
    [
        {"face_value": 0.0},
        {"redemption_value": -1.0},
        {"coupon_rate": 1.5},
        {"coupon_rate": -0.1},
        {"issue_date": date(2033, 8, 14)},
        {"currency": "RUPEE"},
        {
            "instrument_type": InstrumentType.ZERO_COUPON_TBILL,
            "coupon_rate": 0.05,
            "coupon_frequency": CouponFrequency.ZERO,
        },
        {
            "instrument_type": InstrumentType.ZERO_COUPON_TBILL,
            "coupon_rate": 0.0,
            "coupon_frequency": CouponFrequency.SEMIANNUAL,
        },
        {"coupon_frequency": CouponFrequency.ZERO},
    ],
)
def test_invalid_term_sheets(overrides) -> None:
    with pytest.raises(ValidationError):
        _term_sheet(**overrides)
