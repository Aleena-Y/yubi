"""Pydantic request/response schemas for the HTTP API."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from bond_engine.instruments.enums import (
    BusinessDayConvention,
    CouponFrequency,
    DayCountConvention,
    HolidayCalendarType,
    InstrumentType,
)


class InstrumentIn(BaseModel):
    isin: str = Field(min_length=12, max_length=12)
    name: str = "Unnamed instrument"
    instrument_type: InstrumentType = InstrumentType.FIXED_RATE_GSEC
    face_value: float = 100.0
    coupon_rate: float = 0.0
    issue_date: date | None = None
    maturity_date: date
    coupon_frequency: CouponFrequency = CouponFrequency.SEMIANNUAL
    redemption_value: float = 100.0
    day_count_convention: DayCountConvention = DayCountConvention.THIRTY_360_BOND_BASIS
    business_day_convention: BusinessDayConvention = BusinessDayConvention.UNADJUSTED
    holiday_calendar: HolidayCalendarType = HolidayCalendarType.INDIA_RBI
    currency: str = "INR"
    first_coupon_date: date | None = None
    penultimate_coupon_date: date | None = None


class NSSCurveIn(BaseModel):
    """NSS parameters in CCIL percent convention."""

    beta0: float
    beta1: float
    beta2: float
    beta3: float
    tau1: float = Field(gt=0)
    tau2: float = Field(gt=0)
    curve_date: date | None = None
    curve_name: str = "CCIL_NSS_ZCYC"


class ZeroRateRequest(BaseModel):
    curve: NSSCurveIn
    maturities: list[float] = Field(min_length=1, max_length=2000)


class PriceRequest(BaseModel):
    instrument: InstrumentIn
    settlement_date: date
    curve: NSSCurveIn


class ExplainRequest(PriceRequest):
    pass


class BatchPriceRequest(BaseModel):
    instruments: list[InstrumentIn] = Field(min_length=1, max_length=10_000)
    settlement_date: date
    curve: NSSCurveIn


class DemandPointIn(BaseModel):
    price: float = Field(gt=0)
    quantity: float = Field(ge=0)
    weight: float = Field(default=1.0, gt=0)
    label: str = ""


class DemandFitRequest(BaseModel):
    points: list[DemandPointIn] = Field(min_length=2, max_length=100_000)


class ErrorResponse(BaseModel):
    error: str
    message: str
