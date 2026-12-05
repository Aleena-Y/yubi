"""End-to-end ingestion, Parquet export and repository queries on CCIL data."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from bond_engine.curves.discount import DiscountCurve
from bond_engine.curves.nss import NSSCurve
from bond_engine.market_data.ingestion import ingest_directory
from bond_engine.market_data.repository import SQLAlchemyMarketDataRepository
from bond_engine.pricing.bond import price_bond

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "bond_engine.db"))
    monkeypatch.setenv("PROCESSED_DATA_DIR", str(tmp_path / "processed"))
    monkeypatch.setenv("USE_SQLITE_FALLBACK", "true")
    import bond_engine.storage.database as database

    monkeypatch.setattr(database, "_ENGINE", None)
    monkeypatch.setattr(database, "_SESSION_FACTORY", None)
    database.init_db()
    with database.get_session() as db:
        yield db


@pytest.fixture
def ingested(session):
    reports = ingest_directory(session, RAW_DIR)
    return session, {r.source_type: r for r in reports}


def test_all_sources_ingested(ingested) -> None:
    _, reports = ingested
    assert set(reports) == {
        "NSS_ZCYC",
        "ZERO_RATES_COMPARISON",
        "VOLUME_OUTRIGHT",
        "TRADING_PLATFORM",
        "SETTLEMENT_SUMMARY",
    }
    assert reports["NSS_ZCYC"].rows_inserted == 2
    assert reports["TRADING_PLATFORM"].rows_inserted == 624
    assert reports["VOLUME_OUTRIGHT"].rows_inserted == 279
    assert reports["ZERO_RATES_COMPARISON"].rows_inserted == 202
    assert all(r.invalid_rows == 0 for r in reports.values())


def test_ingestion_is_idempotent(session, ingested) -> None:
    reports = ingest_directory(session, RAW_DIR)
    assert all(r.already_ingested for r in reports)
    assert all(r.rows_inserted == 0 for r in reports)


def test_parquet_exports(ingested, tmp_path) -> None:
    processed = tmp_path / "processed"
    for name in (
        "nss_parameters.parquet",
        "zero_rates.parquet",
        "trading_platform.parquet",
        "volume_outright.parquet",
        "settlement_summary.parquet",
    ):
        assert (processed / name).exists(), name


def test_repository_curve_and_prices(ingested) -> None:
    session, _ = ingested
    repo = SQLAlchemyMarketDataRepository(session)
    snapshot = repo.get_nss_curve(date(2026, 12, 4))
    assert snapshot.beta0 == pytest.approx(7.4683)
    assert snapshot.tau2 == pytest.approx(2.0894)
    assert date(2026, 12, 4) in repo.list_curve_dates()

    zero_rates = repo.get_published_zero_rates(date(2026, 12, 4))
    assert len(zero_rates) == 101
    assert zero_rates[0] == (pytest.approx(0.0), pytest.approx(5.52))

    instruments = repo.list_instruments()
    assert len(instruments) > 100
    instrument = repo.get_instrument("IN2220260060")
    assert instrument.maturity_date == date(2054, 4, 22)

    prices = repo.get_market_prices(isin="IN2220260060", trade_date=date(2026, 12, 4))
    assert prices
    assert prices[0].wtd_avg_price == pytest.approx(97.6673)


def test_repository_prices_an_ingested_instrument(ingested) -> None:
    session, _ = ingested
    repo = SQLAlchemyMarketDataRepository(session)
    snapshot = repo.get_nss_curve(date(2026, 12, 4))
    curve = DiscountCurve.from_nss(
        NSSCurve.from_percent_params(
            snapshot.beta0,
            snapshot.beta1,
            snapshot.beta2,
            snapshot.beta3,
            snapshot.tau1,
            snapshot.tau2,
            curve_date=snapshot.curve_date,
        )
    )
    instrument = repo.get_instrument("IN2220260060")
    result = price_bond(instrument, date(2026, 12, 4), curve)
    assert 50 < result.clean_price < 150
    assert -0.05 < result.ytm < 0.25
    assert result.cashflow_count > 0


def test_missing_instrument_raises(ingested) -> None:
    session, _ = ingested
    repo = SQLAlchemyMarketDataRepository(session)
    from bond_engine.exceptions import MissingMarketDataError

    with pytest.raises(MissingMarketDataError):
        repo.get_instrument("IN9999999999")
