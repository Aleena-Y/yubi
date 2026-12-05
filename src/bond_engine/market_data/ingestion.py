"""Idempotent, auditable CCIL market data ingestion pipeline."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl
import polars as pl
from sqlalchemy.orm import Session

from bond_engine.config import get_settings
from bond_engine.exceptions import IngestionError, InvalidISINError
from bond_engine.instruments.enums import (
    BusinessDayConvention,
    CompoundingConvention,
    CouponFrequency,
    DayCountConvention,
    HolidayCalendarType,
    InstrumentType,
)
from bond_engine.instruments.validators import validate_isin
from bond_engine.storage.models import (
    DataSourceRecord,
    InstrumentRecord,
    MarketPriceRecord,
    NSSParameterRecord,
    YieldCurveRecord,
    ZeroRateRecord,
)

_COUPON_REGEX = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*%")


@dataclass
class IngestionReport:
    filename: str
    sha256: str
    source_type: str
    already_ingested: bool
    rows_read: int
    rows_inserted: int
    invalid_rows: int
    warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_dd_mm_yyyy(val: Any) -> date:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip()
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise IngestionError(f"Unrecognized date format: {s}")


def parse_instrument_metadata(
    isin: str, name: str, sec_type_raw: str
) -> tuple[InstrumentType, float, CouponFrequency]:
    sec_upper = sec_type_raw.strip().upper()
    if "TREASURY" in sec_upper or sec_upper == "TB":
        return InstrumentType.ZERO_COUPON_TBILL, 0.0, CouponFrequency.ZERO

    if "STATE" in sec_upper or sec_upper == "SGS":
        inst_type = InstrumentType.STATE_GOVERNMENT_SECURITY
    else:
        inst_type = InstrumentType.FIXED_RATE_GSEC

    m = _COUPON_REGEX.match(name)
    coupon_rate = float(m.group(1)) / 100.0 if m else 0.0
    freq = CouponFrequency.ZERO if coupon_rate == 0.0 else CouponFrequency.SEMIANNUAL
    return inst_type, coupon_rate, freq


def _register_source(
    session: Session,
    path: Path,
    source_type: str,
    sha256: str,
    row_count: int,
) -> DataSourceRecord | None:
    existing = session.query(DataSourceRecord).filter_by(sha256_checksum=sha256).first()
    if existing is not None:
        return None
    rec = DataSourceRecord(
        filename=path.name,
        sha256_checksum=sha256,
        source_type=source_type,
        row_count=row_count,
    )
    session.add(rec)
    session.flush()
    return rec


def ingest_nss_zcyc(session: Session, path: Path) -> IngestionReport:
    sha = compute_sha256(path)
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(values_only=True))
    data_rows = [r for r in rows[1:] if r and r[0] is not None]

    source = _register_source(session, path, "NSS_ZCYC", sha, len(data_rows))
    if source is None:
        return IngestionReport(
            filename=path.name,
            sha256=sha,
            source_type="NSS_ZCYC",
            already_ingested=True,
            rows_read=len(data_rows),
            rows_inserted=0,
            invalid_rows=0,
            warnings=[],
        )

    inserted = 0
    invalid = 0
    warnings: list[str] = []
    parquet_rows: list[dict[str, Any]] = []

    for r in data_rows:
        try:
            c_date = parse_dd_mm_yyyy(r[0])
            b0, b1, b2, b3, t1, t2 = (float(r[i]) for i in range(1, 7))
            if t1 <= 0 or t2 <= 0:
                raise IngestionError(f"Non-positive tau parameters for {c_date}")
            existing_curve = (
                session.query(YieldCurveRecord)
                .filter_by(curve_date=c_date, curve_name="CCIL_NSS_ZCYC")
                .order_by(YieldCurveRecord.version.desc())
                .first()
            )
            version = 1 if existing_curve is None else existing_curve.version + 1
            yc = YieldCurveRecord(
                curve_date=c_date,
                curve_name="CCIL_NSS_ZCYC",
                version=version,
                compounding=CompoundingConvention.CONTINUOUS.value,
                source_id=source.id,
            )
            session.add(yc)
            session.flush()
            session.add(
                NSSParameterRecord(
                    curve_id=yc.id,
                    beta0=b0,
                    beta1=b1,
                    beta2=b2,
                    beta3=b3,
                    tau1=t1,
                    tau2=t2,
                )
            )
            parquet_rows.append(
                {
                    "curve_date": c_date.isoformat(),
                    "curve_name": "CCIL_NSS_ZCYC",
                    "version": version,
                    "beta0": b0,
                    "beta1": b1,
                    "beta2": b2,
                    "beta3": b3,
                    "tau1": t1,
                    "tau2": t2,
                }
            )
            inserted += 1
        except Exception as exc:
            invalid += 1
            warnings.append(f"Row {r}: {exc}")

    if parquet_rows:
        out_dir = get_settings().processed_data_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        pl.DataFrame(parquet_rows).write_parquet(out_dir / "nss_parameters.parquet")

    report = IngestionReport(
        filename=path.name,
        sha256=sha,
        source_type="NSS_ZCYC",
        already_ingested=False,
        rows_read=len(data_rows),
        rows_inserted=inserted,
        invalid_rows=invalid,
        warnings=warnings,
    )
    source.report_json = json.dumps(report.to_dict())
    return report


def ingest_zero_rates(session: Session, path: Path) -> IngestionReport:
    sha = compute_sha256(path)
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(values_only=True))
    header = rows[0]
    date_cols: list[tuple[int, date]] = []
    for idx in range(1, len(header)):
        if header[idx] is not None:
            date_cols.append((idx, parse_dd_mm_yyyy(header[idx])))

    data_rows = [r for r in rows[1:] if r and r[0] is not None]
    source = _register_source(
        session, path, "ZERO_RATES_COMPARISON", sha, len(data_rows) * len(date_cols)
    )
    if source is None:
        return IngestionReport(
            filename=path.name,
            sha256=sha,
            source_type="ZERO_RATES_COMPARISON",
            already_ingested=True,
            rows_read=len(data_rows) * len(date_cols),
            rows_inserted=0,
            invalid_rows=0,
            warnings=[],
        )

    inserted = 0
    invalid = 0
    warnings: list[str] = []
    parquet_rows: list[dict[str, Any]] = []

    curve_map: dict[date, YieldCurveRecord] = {}
    for _, c_date in date_cols:
        yc = (
            session.query(YieldCurveRecord)
            .filter_by(curve_date=c_date, curve_name="CCIL_NSS_ZCYC")
            .order_by(YieldCurveRecord.version.desc())
            .first()
        )
        if yc is None:
            yc = YieldCurveRecord(
                curve_date=c_date,
                curve_name="CCIL_NSS_ZCYC",
                version=1,
                compounding=CompoundingConvention.CONTINUOUS.value,
                source_id=source.id,
            )
            session.add(yc)
            session.flush()
        curve_map[c_date] = yc

    for r in data_rows:
        try:
            maturity = float(r[0])
            for col_idx, c_date in date_cols:
                rate_val = r[col_idx]
                if rate_val is None:
                    continue
                rate_pct = float(rate_val)
                yc = curve_map[c_date]
                session.add(
                    ZeroRateRecord(
                        curve_id=yc.id,
                        maturity_years=maturity,
                        zero_rate_pct=rate_pct,
                    )
                )
                parquet_rows.append(
                    {
                        "curve_date": c_date.isoformat(),
                        "maturity_years": maturity,
                        "zero_rate_pct": rate_pct,
                    }
                )
                inserted += 1
        except Exception as exc:
            invalid += 1
            warnings.append(f"Row {r}: {exc}")

    if parquet_rows:
        out_dir = get_settings().processed_data_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        pl.DataFrame(parquet_rows).write_parquet(out_dir / "zero_rates.parquet")

    report = IngestionReport(
        filename=path.name,
        sha256=sha,
        source_type="ZERO_RATES_COMPARISON",
        already_ingested=False,
        rows_read=len(data_rows) * len(date_cols),
        rows_inserted=inserted,
        invalid_rows=invalid,
        warnings=warnings,
    )
    source.report_json = json.dumps(report.to_dict())
    return report


def _upsert_instrument(
    session: Session,
    isin: str,
    name: str,
    inst_type: InstrumentType,
    coupon_rate: float,
    freq: CouponFrequency,
    maturity_date: date,
) -> None:
    existing = session.get(InstrumentRecord, isin)
    if existing is None:
        session.add(
            InstrumentRecord(
                isin=isin,
                name=name,
                instrument_type=inst_type.value,
                face_value=100.0,
                coupon_rate=coupon_rate,
                issue_date=None,
                maturity_date=maturity_date,
                coupon_frequency=freq.value,
                redemption_value=100.0,
                day_count_convention=DayCountConvention.THIRTY_360_BOND_BASIS.value,
                business_day_convention=BusinessDayConvention.UNADJUSTED.value,
                holiday_calendar=HolidayCalendarType.INDIA_RBI.value,
                currency="INR",
            )
        )


def ingest_volume_outright_csv(session: Session, path: Path) -> IngestionReport:
    sha = compute_sha256(path)
    df = pl.read_csv(path, encoding="utf8-lossy")
    source = _register_source(session, path, "VOLUME_OUTRIGHT", sha, df.height)
    if source is None:
        return IngestionReport(
            filename=path.name,
            sha256=sha,
            source_type="VOLUME_OUTRIGHT",
            already_ingested=True,
            rows_read=df.height,
            rows_inserted=0,
            invalid_rows=0,
            warnings=[],
        )

    # Normalize column names
    rename_map = {}
    for col in df.columns:
        norm = col.strip().lower().replace("(`)", "").replace("(`cr)", "cr").strip()
        norm = re.sub(r"[^a-z0-9]+", "_", norm).strip("_")
        rename_map[col] = norm
    df = df.rename(rename_map)

    inserted = 0
    invalid = 0
    warnings: list[str] = []
    seen_keys: set[tuple[date, str, str]] = set()

    for row in df.iter_rows(named=True):
        try:
            t_date = parse_dd_mm_yyyy(row["date"])
            m_date = parse_dd_mm_yyyy(row["maturity_date"])
            isin = validate_isin(row["isin_id"], verify_checksum=True)
            name = str(row["isin_name"]).strip()
            sec_type_raw = str(row["security_type"])
            inst_type, coupon_rate, freq = parse_instrument_metadata(isin, name, sec_type_raw)

            _upsert_instrument(session, isin, name, inst_type, coupon_rate, freq, m_date)

            key = (t_date, isin, "ALL")
            if key in seen_keys:
                warnings.append(f"Duplicate in-file observation skipped: {key}")
                continue
            seen_keys.add(key)

            session.add(
                MarketPriceRecord(
                    trade_date=t_date,
                    isin=isin,
                    platform="ALL",
                    is_aggregate=True,
                    trades=int(row["trades"]),
                    volume_cr=float(row["volume_cr"]),
                    high_price=float(row["high_price"]),
                    low_price=float(row["low_price"]),
                    last_traded_price=None,
                    wtd_avg_price=float(row["wtd_avg_price"]),
                    last_traded_ytm=None,
                    wtd_avg_yield=float(row["wtd_avg_yield"]),
                    source_id=source.id,
                )
            )
            inserted += 1
        except (InvalidISINError, Exception) as exc:
            invalid += 1
            warnings.append(f"Row {row.get('isin_id')}: {exc}")

    out_dir = get_settings().processed_data_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    df.write_parquet(out_dir / "volume_outright.parquet")

    report = IngestionReport(
        filename=path.name,
        sha256=sha,
        source_type="VOLUME_OUTRIGHT",
        already_ingested=False,
        rows_read=df.height,
        rows_inserted=inserted,
        invalid_rows=invalid,
        warnings=warnings,
    )
    source.report_json = json.dumps(report.to_dict())
    return report


def ingest_trading_platform_csv(session: Session, path: Path) -> IngestionReport:
    sha = compute_sha256(path)
    df = pl.read_csv(path, encoding="utf8-lossy")
    source = _register_source(session, path, "TRADING_PLATFORM", sha, df.height)
    if source is None:
        return IngestionReport(
            filename=path.name,
            sha256=sha,
            source_type="TRADING_PLATFORM",
            already_ingested=True,
            rows_read=df.height,
            rows_inserted=0,
            invalid_rows=0,
            warnings=[],
        )

    rename_map = {}
    for col in df.columns:
        norm = col.strip().lower().replace("(`)", "").replace("(%)", "pct").strip()
        norm = re.sub(r"[^a-z0-9]+", "_", norm).strip("_")
        rename_map[col] = norm
    df = df.rename(rename_map)

    inserted = 0
    invalid = 0
    warnings: list[str] = []
    seen_keys: set[tuple[date, str, str]] = set()

    for row in df.iter_rows(named=True):
        try:
            t_date = parse_dd_mm_yyyy(row["date"])
            m_date = parse_dd_mm_yyyy(row["maturity_date"])
            isin = validate_isin(row["isin_no"], verify_checksum=True)
            name = str(row["security_description"]).strip()
            sec_type_raw = str(row["type"])
            platform = str(row["platform"]).strip()
            is_agg = platform.upper() == "ALL"
            plat_norm = "ALL" if is_agg else platform

            inst_type, coupon_rate, freq = parse_instrument_metadata(isin, name, sec_type_raw)
            _upsert_instrument(session, isin, name, inst_type, coupon_rate, freq, m_date)

            key = (t_date, isin, plat_norm)
            if key in seen_keys:
                warnings.append(f"Duplicate in-file observation skipped: {key}")
                continue
            seen_keys.add(key)

            session.add(
                MarketPriceRecord(
                    trade_date=t_date,
                    isin=isin,
                    platform=plat_norm,
                    is_aggregate=is_agg,
                    trades=int(row["trades"]),
                    volume_cr=float(row["total_volume"]),
                    high_price=float(row["high_price"]),
                    low_price=float(row["low_price"]),
                    last_traded_price=float(row["last_traded_price"]),
                    wtd_avg_price=float(row["wtdavgprice"]),
                    last_traded_ytm=float(row["last_traded_ytm_pct"]),
                    wtd_avg_yield=float(row["wtdavgyield"]),
                    source_id=source.id,
                )
            )
            inserted += 1
        except (InvalidISINError, Exception) as exc:
            invalid += 1
            warnings.append(f"Row {row.get('isin_no')}: {exc}")

    out_dir = get_settings().processed_data_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    df.write_parquet(out_dir / "trading_platform.parquet")

    report = IngestionReport(
        filename=path.name,
        sha256=sha,
        source_type="TRADING_PLATFORM",
        already_ingested=False,
        rows_read=df.height,
        rows_inserted=inserted,
        invalid_rows=invalid,
        warnings=warnings,
    )
    source.report_json = json.dumps(report.to_dict())
    return report


def ingest_settlement_summary_xlsx(session: Session, path: Path) -> IngestionReport:
    sha = compute_sha256(path)
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(values_only=True))
    headers = [re.sub(r"[^a-z0-9]+", "_", str(h).lower()).strip("_") for h in rows[0]]
    data_rows = [r for r in rows[1:] if r and r[0] is not None]

    source = _register_source(session, path, "SETTLEMENT_SUMMARY", sha, len(data_rows))
    if source is None:
        return IngestionReport(
            filename=path.name,
            sha256=sha,
            source_type="SETTLEMENT_SUMMARY",
            already_ingested=True,
            rows_read=len(data_rows),
            rows_inserted=0,
            invalid_rows=0,
            warnings=[],
        )

    records: list[dict[str, Any]] = []
    for r in data_rows:
        rec = dict(zip(headers, r))
        rec["date"] = parse_dd_mm_yyyy(rec["date"]).isoformat()
        records.append(rec)

    out_dir = get_settings().processed_data_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    if records:
        pl.DataFrame(records).write_parquet(out_dir / "settlement_summary.parquet")

    report = IngestionReport(
        filename=path.name,
        sha256=sha,
        source_type="SETTLEMENT_SUMMARY",
        already_ingested=False,
        rows_read=len(data_rows),
        rows_inserted=len(records),
        invalid_rows=0,
        warnings=[],
    )
    source.report_json = json.dumps(report.to_dict())
    return report


def ingest_directory(session: Session, raw_dir: Path | None = None) -> list[IngestionReport]:
    """Ingest all recognized CCIL datasets from raw_dir idempotently."""
    target_dir = raw_dir or get_settings().raw_data_dir
    reports: list[IngestionReport] = []
    for path in sorted(target_dir.iterdir()):
        if not path.is_file():
            continue
        name_lower = path.name.lower()
        if name_lower.startswith("nss zcyc") and path.suffix == ".xlsx":
            reports.append(ingest_nss_zcyc(session, path))
        elif name_lower.startswith("zero rates comparison") and path.suffix == ".xlsx":
            reports.append(ingest_zero_rates(session, path))
        elif name_lower.startswith("volumeoutrighttrade") and path.suffix == ".csv":
            reports.append(ingest_volume_outright_csv(session, path))
        elif name_lower.startswith("trading_platform") and path.suffix == ".csv":
            reports.append(ingest_trading_platform_csv(session, path))
        elif name_lower.startswith("outright and repo settlement") and path.suffix == ".xlsx":
            reports.append(ingest_settlement_summary_xlsx(session, path))
    return reports
