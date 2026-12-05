"""Market data repository abstraction decoupling pricing from storage."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from bond_engine.exceptions import CurveNotFoundError, MissingMarketDataError
from bond_engine.instruments.enums import (
    BusinessDayConvention,
    CompoundingConvention,
    CouponFrequency,
    DayCountConvention,
    HolidayCalendarType,
    InstrumentType,
)
from bond_engine.instruments.models import BondInstrument
from bond_engine.storage.models import (
    InstrumentRecord,
    MarketPriceRecord,
    NSSParameterRecord,
    YieldCurveRecord,
    ZeroRateRecord,
)


@dataclass(frozen=True)
class NSSCurveSnapshot:
    curve_id: int
    curve_date: date
    curve_name: str
    version: int
    compounding: CompoundingConvention
    beta0: float
    beta1: float
    beta2: float
    beta3: float
    tau1: float
    tau2: float


@dataclass(frozen=True)
class MarketPriceObservation:
    trade_date: date
    isin: str
    platform: str
    is_aggregate: bool
    trades: int
    volume_cr: float
    wtd_avg_price: float | None
    wtd_avg_yield: float | None
    last_traded_price: float | None
    last_traded_ytm: float | None


class MarketDataRepository(ABC):
    """Abstract repository interface for instruments, curves, and market prices."""

    @abstractmethod
    def get_instrument(self, isin: str) -> BondInstrument: ...

    @abstractmethod
    def list_instruments(self, instrument_type: str | None = None) -> list[BondInstrument]: ...

    @abstractmethod
    def get_nss_curve(
        self, valuation_date: date, curve_name: str = "CCIL_NSS_ZCYC", version: int | None = None
    ) -> NSSCurveSnapshot: ...

    @abstractmethod
    def list_curve_dates(self, curve_name: str = "CCIL_NSS_ZCYC") -> list[date]: ...

    @abstractmethod
    def get_published_zero_rates(
        self, valuation_date: date, curve_name: str = "CCIL_NSS_ZCYC"
    ) -> list[tuple[float, float]]: ...

    @abstractmethod
    def get_market_prices(
        self, isin: str | None = None, trade_date: date | None = None
    ) -> list[MarketPriceObservation]: ...


class SQLAlchemyMarketDataRepository(MarketDataRepository):
    """SQLAlchemy-backed market data repository."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_instrument(self, isin: str) -> BondInstrument:
        rec = self._session.get(InstrumentRecord, isin.strip().upper())
        if rec is None:
            raise MissingMarketDataError(f"Instrument '{isin}' not found in repository")
        return self._to_instrument(rec)

    def list_instruments(self, instrument_type: str | None = None) -> list[BondInstrument]:
        q = self._session.query(InstrumentRecord)
        if instrument_type:
            q = q.filter(InstrumentRecord.instrument_type == instrument_type)
        return [self._to_instrument(r) for r in q.order_by(InstrumentRecord.isin).all()]

    def get_nss_curve(
        self, valuation_date: date, curve_name: str = "CCIL_NSS_ZCYC", version: int | None = None
    ) -> NSSCurveSnapshot:
        q = self._session.query(YieldCurveRecord).filter_by(
            curve_date=valuation_date, curve_name=curve_name
        )
        if version is not None:
            q = q.filter_by(version=version)
        else:
            q = q.order_by(YieldCurveRecord.version.desc())
        yc = q.first()
        if yc is None:
            raise CurveNotFoundError(valuation_date.isoformat())
        nss = self._session.query(NSSParameterRecord).filter_by(curve_id=yc.id).first()
        if nss is None:
            raise MissingMarketDataError(
                f"NSS parameters missing for curve_id={yc.id} on {valuation_date}"
            )
        return NSSCurveSnapshot(
            curve_id=yc.id,
            curve_date=yc.curve_date,
            curve_name=yc.curve_name,
            version=yc.version,
            compounding=CompoundingConvention(yc.compounding),
            beta0=nss.beta0,
            beta1=nss.beta1,
            beta2=nss.beta2,
            beta3=nss.beta3,
            tau1=nss.tau1,
            tau2=nss.tau2,
        )

    def list_curve_dates(self, curve_name: str = "CCIL_NSS_ZCYC") -> list[date]:
        rows = (
            self._session.query(YieldCurveRecord.curve_date)
            .filter_by(curve_name=curve_name)
            .distinct()
            .order_by(YieldCurveRecord.curve_date.desc())
            .all()
        )
        return [r[0] for r in rows]

    def get_published_zero_rates(
        self, valuation_date: date, curve_name: str = "CCIL_NSS_ZCYC"
    ) -> list[tuple[float, float]]:
        yc = (
            self._session.query(YieldCurveRecord)
            .filter_by(curve_date=valuation_date, curve_name=curve_name)
            .order_by(YieldCurveRecord.version.desc())
            .first()
        )
        if yc is None:
            raise CurveNotFoundError(valuation_date.isoformat())
        rows = (
            self._session.query(ZeroRateRecord)
            .filter_by(curve_id=yc.id)
            .order_by(ZeroRateRecord.maturity_years)
            .all()
        )
        return [(r.maturity_years, r.zero_rate_pct) for r in rows]

    def get_market_prices(
        self, isin: str | None = None, trade_date: date | None = None
    ) -> list[MarketPriceObservation]:
        q = self._session.query(MarketPriceRecord)
        if isin:
            q = q.filter(MarketPriceRecord.isin == isin.strip().upper())
        if trade_date:
            q = q.filter(MarketPriceRecord.trade_date == trade_date)
        return [
            MarketPriceObservation(
                trade_date=r.trade_date,
                isin=r.isin,
                platform=r.platform,
                is_aggregate=r.is_aggregate,
                trades=r.trades,
                volume_cr=r.volume_cr,
                wtd_avg_price=r.wtd_avg_price,
                wtd_avg_yield=r.wtd_avg_yield,
                last_traded_price=r.last_traded_price,
                last_traded_ytm=r.last_traded_ytm,
            )
            for r in q.all()
        ]

    @staticmethod
    def _to_instrument(rec: InstrumentRecord) -> BondInstrument:
        return BondInstrument(
            isin=rec.isin,
            name=rec.name,
            instrument_type=InstrumentType(rec.instrument_type),
            face_value=rec.face_value,
            coupon_rate=rec.coupon_rate,
            issue_date=rec.issue_date,
            maturity_date=rec.maturity_date,
            coupon_frequency=CouponFrequency(rec.coupon_frequency),
            redemption_value=rec.redemption_value,
            day_count_convention=DayCountConvention(rec.day_count_convention),
            business_day_convention=BusinessDayConvention(rec.business_day_convention),
            holiday_calendar=HolidayCalendarType(rec.holiday_calendar),
            currency=rec.currency,
        )
