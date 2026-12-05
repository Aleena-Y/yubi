"""SQLAlchemy ORM models for structured financial and market data."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class DataSourceRecord(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    report_json: Mapped[str] = mapped_column(Text, nullable=True)


class InstrumentRecord(Base):
    __tablename__ = "instruments"

    isin: Mapped[str] = mapped_column(String(12), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    instrument_type: Mapped[str] = mapped_column(String(32), nullable=False)
    face_value: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    coupon_rate: Mapped[float] = mapped_column(Float, nullable=False)
    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    maturity_date: Mapped[date] = mapped_column(Date, nullable=False)
    coupon_frequency: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    redemption_value: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    day_count_convention: Mapped[str] = mapped_column(String(32), nullable=False)
    business_day_convention: Mapped[str] = mapped_column(String(32), nullable=False)
    holiday_calendar: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")


class CouponScheduleRecord(Base):
    __tablename__ = "coupon_schedules"
    __table_args__ = (
        UniqueConstraint("isin", "payment_date", name="uq_coupon_isin_date"),
        Index("ix_coupon_isin", "isin"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    isin: Mapped[str] = mapped_column(
        String(12), ForeignKey("instruments.isin", ondelete="CASCADE"), nullable=False
    )
    period_index: Mapped[int] = mapped_column(Integer, nullable=False)
    accrual_start: Mapped[date] = mapped_column(Date, nullable=False)
    accrual_end: Mapped[date] = mapped_column(Date, nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    coupon_amount: Mapped[float] = mapped_column(Float, nullable=False)
    redemption_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class MarketPriceRecord(Base):
    __tablename__ = "market_prices"
    __table_args__ = (
        UniqueConstraint(
            "trade_date", "isin", "platform", "source_id", name="uq_market_price_obs"
        ),
        Index("ix_market_prices_date_isin", "trade_date", "isin"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    isin: Mapped[str] = mapped_column(String(12), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False, default="ALL")
    is_aggregate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    trades: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    volume_cr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    high_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    low_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_traded_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    wtd_avg_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_traded_ytm: Mapped[float | None] = mapped_column(Float, nullable=True)
    wtd_avg_yield: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False
    )


class YieldCurveRecord(Base):
    __tablename__ = "yield_curves"
    __table_args__ = (
        UniqueConstraint("curve_date", "curve_name", "version", name="uq_curve_version"),
        Index("ix_yield_curves_date", "curve_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    curve_date: Mapped[date] = mapped_column(Date, nullable=False)
    curve_name: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    compounding: Mapped[str] = mapped_column(String(32), nullable=False, default="CONTINUOUS")
    source_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class NSSParameterRecord(Base):
    __tablename__ = "nss_parameters"
    __table_args__ = (UniqueConstraint("curve_id", name="uq_nss_curve_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    curve_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("yield_curves.id", ondelete="CASCADE"), nullable=False
    )
    beta0: Mapped[float] = mapped_column(Float, nullable=False)
    beta1: Mapped[float] = mapped_column(Float, nullable=False)
    beta2: Mapped[float] = mapped_column(Float, nullable=False)
    beta3: Mapped[float] = mapped_column(Float, nullable=False)
    tau1: Mapped[float] = mapped_column(Float, nullable=False)
    tau2: Mapped[float] = mapped_column(Float, nullable=False)


class ZeroRateRecord(Base):
    __tablename__ = "zero_rates"
    __table_args__ = (
        UniqueConstraint("curve_id", "maturity_years", name="uq_zero_rate_curve_mat"),
        Index("ix_zero_rates_curve_id", "curve_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    curve_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("yield_curves.id", ondelete="CASCADE"), nullable=False
    )
    maturity_years: Mapped[float] = mapped_column(Float, nullable=False)
    zero_rate_pct: Mapped[float] = mapped_column(Float, nullable=False)


class DemandObservationRecord(Base):
    __tablename__ = "demand_observations"
    __table_args__ = (
        Index("ix_demand_isin_date", "isin", "observation_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    isin: Mapped[str] = mapped_column(String(12), nullable=False)
    observation_date: Mapped[date] = mapped_column(Date, nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    quantity_demanded: Mapped[float] = mapped_column(Float, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    scenario_label: Mapped[str] = mapped_column(String(64), nullable=False, default="EMPIRICAL")


class PricingRequestRecord(Base):
    __tablename__ = "pricing_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    isin: Mapped[str] = mapped_column(String(12), nullable=False)
    valuation_date: Mapped[date] = mapped_column(Date, nullable=False)
    settlement_date: Mapped[date] = mapped_column(Date, nullable=False)
    curve_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class PricingResultRecord(Base):
    __tablename__ = "pricing_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("pricing_requests.request_id", ondelete="CASCADE"), nullable=False
    )
    clean_price: Mapped[float] = mapped_column(Float, nullable=False)
    dirty_price: Mapped[float] = mapped_column(Float, nullable=False)
    accrued_interest: Mapped[float] = mapped_column(Float, nullable=False)
    ytm: Mapped[float] = mapped_column(Float, nullable=True)
    macaulay_duration: Mapped[float] = mapped_column(Float, nullable=True)
    modified_duration: Mapped[float] = mapped_column(Float, nullable=True)
    convexity: Mapped[float] = mapped_column(Float, nullable=True)
    breakdown_json: Mapped[str] = mapped_column(Text, nullable=True)
