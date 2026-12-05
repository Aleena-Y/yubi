"""ISIN and financial term-sheet validators."""

from __future__ import annotations

import math
import re
from datetime import date

from bond_engine.exceptions import InvalidISINError, ValidationError
from bond_engine.instruments.enums import CouponFrequency, InstrumentType

_ISIN_PATTERN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


def compute_isin_check_digit(isin_11: str) -> int:
    """Compute ISO 6166 Luhn check digit for the first 11 characters of an ISIN."""
    digits_str = ""
    for ch in isin_11:
        if ch.isdigit():
            digits_str += ch
        else:
            digits_str += str(ord(ch) - ord("A") + 10)

    total = 0
    reverse_digits = digits_str[::-1]
    for idx, ch in enumerate(reverse_digits):
        val = int(ch)
        if idx % 2 == 0:
            val *= 2
            if val > 9:
                val = (val // 10) + (val % 10)
        total += val
    return (10 - (total % 10)) % 10


def validate_isin(isin: str, verify_checksum: bool = True) -> str:
    """Validate ISIN format (ISO 6166) and optional Luhn check digit."""
    if not isinstance(isin, str):
        raise InvalidISINError(str(isin), "ISIN must be a string")
    cleaned = isin.strip().upper()
    if len(cleaned) != 12:
        raise InvalidISINError(cleaned, f"Expected length 12, got {len(cleaned)}")
    if not _ISIN_PATTERN.match(cleaned):
        raise InvalidISINError(
            cleaned, "Does not match ISO 6166 pattern ^[A-Z]{2}[A-Z0-9]{9}[0-9]$"
        )
    if verify_checksum:
        expected = compute_isin_check_digit(cleaned[:11])
        actual = int(cleaned[11])
        if expected != actual:
            raise InvalidISINError(
                cleaned, f"Checksum mismatch: expected {expected}, got {actual}"
            )
    return cleaned


def validate_term_sheet(
    *,
    isin: str,
    instrument_type: InstrumentType,
    face_value: float,
    coupon_rate: float,
    issue_date: date | None,
    maturity_date: date,
    coupon_frequency: CouponFrequency,
    redemption_value: float,
    currency: str,
) -> None:
    """Validate financial term-sheet invariants."""
    validate_isin(isin, verify_checksum=True)

    if not math.isfinite(face_value) or face_value <= 0:
        raise ValidationError(f"Face value must be finite and positive, got {face_value}")
    if not math.isfinite(redemption_value) or redemption_value <= 0:
        raise ValidationError(
            f"Redemption value must be finite and positive, got {redemption_value}"
        )
    if not math.isfinite(coupon_rate):
        raise ValidationError(f"Coupon rate must be finite, got {coupon_rate}")
    if coupon_rate < 0 or coupon_rate > 1.0:
        raise ValidationError(
            f"Coupon rate must be in decimal form [0.0, 1.0], got {coupon_rate}"
        )
    if issue_date is not None and issue_date >= maturity_date:
        raise ValidationError(
            f"Issue date ({issue_date}) must be strictly before maturity date ({maturity_date})"
        )
    if len(currency) != 3 or not currency.isalpha():
        raise ValidationError(f"Invalid ISO 4217 currency code: {currency}")

    if instrument_type in {InstrumentType.ZERO_COUPON_TBILL, InstrumentType.ZERO_COUPON_BOND}:
        if coupon_rate != 0.0:
            raise ValidationError(
                f"Zero-coupon instrument {isin} must have coupon_rate=0.0, got {coupon_rate}"
            )
        if coupon_frequency != CouponFrequency.ZERO:
            raise ValidationError(
                f"Zero-coupon instrument {isin} must have coupon_frequency=ZERO"
            )
    else:
        if coupon_frequency == CouponFrequency.ZERO and coupon_rate > 0:
            raise ValidationError(
                f"Coupon-bearing instrument {isin} cannot have coupon_frequency=ZERO"
            )
