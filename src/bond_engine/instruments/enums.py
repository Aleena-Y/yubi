"""Financial instrument and market convention enumerations."""

from __future__ import annotations

from enum import Enum


class InstrumentType(str, Enum):
    FIXED_RATE_GSEC = "FIXED_RATE_GSEC"
    STATE_GOVERNMENT_SECURITY = "SGS"
    ZERO_COUPON_TBILL = "TBILL"
    ZERO_COUPON_BOND = "ZERO_COUPON_BOND"


class DayCountConvention(str, Enum):
    THIRTY_360_BOND_BASIS = "30/360_BOND_BASIS"
    THIRTY_E_360 = "30E/360"
    ACTUAL_ACTUAL_ISMA = "ACT/ACT_ISMA"
    ACTUAL_365_FIXED = "ACT/365F"
    ACTUAL_360 = "ACT/360"


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


class CouponFrequency(int, Enum):
    ZERO = 0
    ANNUAL = 1
    SEMIANNUAL = 2
    QUARTERLY = 4
    MONTHLY = 12


class CompoundingConvention(str, Enum):
    CONTINUOUS = "CONTINUOUS"
    SEMIANNUAL = "SEMIANNUAL"
    ANNUAL = "ANNUAL"


class HolidayCalendarType(str, Enum):
    INDIA_RBI = "INDIA_RBI"
    INDIA_NSE = "INDIA_NSE"
    NULL_CALENDAR = "NULL"
