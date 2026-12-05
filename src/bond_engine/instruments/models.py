"""Financial instrument domain models."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from bond_engine.instruments.enums import (
    BusinessDayConvention,
    CouponFrequency,
    DayCountConvention,
    HolidayCalendarType,
    InstrumentType,
)
from bond_engine.instruments.validators import validate_term_sheet


@dataclass(frozen=True)
class BondInstrument:
    """Validated, immutable representation of a fixed-income security."""

    isin: str
    name: str
    instrument_type: InstrumentType
    face_value: float = 100.0
    coupon_rate: float = 0.0  # decimal, e.g. 0.0694 for 6.94%
    issue_date: date | None = None
    maturity_date: date = field(default_factory=lambda: date(2030, 1, 1))
    coupon_frequency: CouponFrequency = CouponFrequency.SEMIANNUAL
    redemption_value: float = 100.0
    day_count_convention: DayCountConvention = DayCountConvention.THIRTY_360_BOND_BASIS
    business_day_convention: BusinessDayConvention = BusinessDayConvention.UNADJUSTED
    holiday_calendar: HolidayCalendarType = HolidayCalendarType.INDIA_RBI
    currency: str = "INR"
    first_coupon_date: date | None = None
    penultimate_coupon_date: date | None = None
    explicit_coupon_dates: tuple[date, ...] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "isin", self.isin.strip().upper())
        validate_term_sheet(
            isin=self.isin,
            instrument_type=self.instrument_type,
            face_value=self.face_value,
            coupon_rate=self.coupon_rate,
            issue_date=self.issue_date,
            maturity_date=self.maturity_date,
            coupon_frequency=self.coupon_frequency,
            redemption_value=self.redemption_value,
            currency=self.currency,
        )

    @property
    def is_zero_coupon(self) -> bool:
        return (
            self.instrument_type
            in {InstrumentType.ZERO_COUPON_TBILL, InstrumentType.ZERO_COUPON_BOND}
            or self.coupon_frequency == CouponFrequency.ZERO
            or self.coupon_rate == 0.0
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "isin": self.isin,
            "name": self.name,
            "instrument_type": self.instrument_type.value,
            "face_value": self.face_value,
            "coupon_rate": self.coupon_rate,
            "issue_date": self.issue_date.isoformat() if self.issue_date else None,
            "maturity_date": self.maturity_date.isoformat(),
            "coupon_frequency": self.coupon_frequency.value,
            "redemption_value": self.redemption_value,
            "day_count_convention": self.day_count_convention.value,
            "business_day_convention": self.business_day_convention.value,
            "holiday_calendar": self.holiday_calendar.value,
            "currency": self.currency,
            "first_coupon_date": (
                self.first_coupon_date.isoformat() if self.first_coupon_date else None
            ),
            "penultimate_coupon_date": (
                self.penultimate_coupon_date.isoformat()
                if self.penultimate_coupon_date
                else None
            ),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BondInstrument:
        return cls(
            isin=data["isin"],
            name=data.get("name", data["isin"]),
            instrument_type=InstrumentType(data["instrument_type"]),
            face_value=float(data.get("face_value", 100.0)),
            coupon_rate=float(data.get("coupon_rate", 0.0)),
            issue_date=(
                date.fromisoformat(data["issue_date"]) if data.get("issue_date") else None
            ),
            maturity_date=date.fromisoformat(data["maturity_date"]),
            coupon_frequency=CouponFrequency(int(data.get("coupon_frequency", 2))),
            redemption_value=float(data.get("redemption_value", 100.0)),
            day_count_convention=DayCountConvention(
                data.get("day_count_convention", DayCountConvention.THIRTY_360_BOND_BASIS.value)
            ),
            business_day_convention=BusinessDayConvention(
                data.get("business_day_convention", BusinessDayConvention.UNADJUSTED.value)
            ),
            holiday_calendar=HolidayCalendarType(
                data.get("holiday_calendar", HolidayCalendarType.INDIA_RBI.value)
            ),
            currency=data.get("currency", "INR"),
            first_coupon_date=(
                date.fromisoformat(data["first_coupon_date"])
                if data.get("first_coupon_date")
                else None
            ),
            penultimate_coupon_date=(
                date.fromisoformat(data["penultimate_coupon_date"])
                if data.get("penultimate_coupon_date")
                else None
            ),
        )
