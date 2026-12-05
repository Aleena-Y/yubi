"""FastAPI application exposing curve, pricing and demand services."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from bond_engine import __version__, rust_backend
from bond_engine.api.schemas import (
    BatchPriceRequest,
    DemandFitRequest,
    ExplainRequest,
    InstrumentIn,
    NSSCurveIn,
    PriceRequest,
    ZeroRateRequest,
)
from bond_engine.curves.discount import DiscountCurve
from bond_engine.curves.nss import NSSCurve
from bond_engine.demand.elasticity import (
    DemandPoint,
    analyze_market_observations,
    fit_log_log_elasticity,
)
from bond_engine.exceptions import BondEngineError
from bond_engine.instruments.models import BondInstrument
from bond_engine.market_data.repository import SQLAlchemyMarketDataRepository
from bond_engine.pricing.bond import explain, price_batch, price_bond
from bond_engine.storage.database import get_session, init_db


def _instrument(payload: InstrumentIn) -> BondInstrument:
    return BondInstrument.from_dict(payload.model_dump(mode="json"))


def _curve(payload: NSSCurveIn) -> DiscountCurve:
    nss = NSSCurve.from_percent_params(
        payload.beta0,
        payload.beta1,
        payload.beta2,
        payload.beta3,
        payload.tau1,
        payload.tau2,
        curve_date=payload.curve_date,
        curve_name=payload.curve_name,
    )
    return DiscountCurve.from_nss(nss)


def _db_session():
    with get_session() as session:
        yield session


def create_app(init_database: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if init_database:
            init_db()
        yield

    app = FastAPI(
        title="Yubi High-Precision Bond Pricing Engine",
        version=__version__,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(BondEngineError)
    async def bond_engine_error(_: Request, exc: BondEngineError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": exc.code, "message": str(exc)},
        )

    @app.get("/api/v1/health")
    def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "backend": rust_backend.backend_name(),
            "environment": "production",
        }

    @app.post("/api/v1/curves/zero-rates")
    def zero_rates(payload: ZeroRateRequest) -> dict:
        curve = _curve(payload.curve)
        maturities = sorted(payload.maturities)
        return {
            "curve_date": payload.curve.curve_date.isoformat()
            if payload.curve.curve_date
            else None,
            "maturities": maturities,
            "zero_rates_pct": [curve.zero_rate(t) * 100 for t in maturities],
            "discount_factors": [curve.discount_factor(t) for t in maturities],
        }

    @app.post("/api/v1/price")
    def price(payload: PriceRequest) -> dict:
        result = price_bond(
            _instrument(payload.instrument), payload.settlement_date, _curve(payload.curve)
        )
        return result.to_dict()

    @app.post("/api/v1/price/explain")
    def price_explain(payload: ExplainRequest) -> dict:
        return explain(
            _instrument(payload.instrument), payload.settlement_date, _curve(payload.curve)
        )

    @app.post("/api/v1/price/batch")
    def price_many(payload: BatchPriceRequest) -> dict:
        instruments = [_instrument(i) for i in payload.instruments]
        results = price_batch(instruments, payload.settlement_date, _curve(payload.curve))
        return {
            "count": len(results),
            "results": [r.to_dict() for r in results],
        }

    @app.post("/api/v1/demand/fit")
    def demand_fit(payload: DemandFitRequest) -> dict:
        points = [
            DemandPoint(p.price, p.quantity, p.weight, p.label) for p in payload.points
        ]
        return fit_log_log_elasticity(points).to_dict()

    @app.get("/api/v1/curves/dates")
    def curve_dates(session: Session = Depends(_db_session)) -> dict:
        repo = SQLAlchemyMarketDataRepository(session)
        return {"dates": [d.isoformat() for d in repo.list_curve_dates()]}

    @app.get("/api/v1/curves/{curve_date}")
    def curve_snapshot(curve_date: date, session: Session = Depends(_db_session)) -> dict:
        repo = SQLAlchemyMarketDataRepository(session)
        snapshot = repo.get_nss_curve(curve_date)
        published = repo.get_published_zero_rates(curve_date)
        return {
            "snapshot": {
                "curve_date": snapshot.curve_date.isoformat(),
                "curve_name": snapshot.curve_name,
                "version": snapshot.version,
                "beta0": snapshot.beta0,
                "beta1": snapshot.beta1,
                "beta2": snapshot.beta2,
                "beta3": snapshot.beta3,
                "tau1": snapshot.tau1,
                "tau2": snapshot.tau2,
            },
            "published_zero_rates": [
                {"maturity_years": m, "zero_rate_pct": r} for m, r in published
            ],
        }

    @app.get("/api/v1/instruments")
    def instruments(
        instrument_type: str | None = Query(default=None),
        session: Session = Depends(_db_session),
    ) -> dict:
        repo = SQLAlchemyMarketDataRepository(session)
        items = repo.list_instruments(instrument_type)
        return {"count": len(items), "instruments": [i.to_dict() for i in items]}

    @app.get("/api/v1/market/prices")
    def market_prices(
        isin: str | None = Query(default=None),
        trade_date: date | None = Query(default=None),
        session: Session = Depends(_db_session),
    ) -> dict:
        repo = SQLAlchemyMarketDataRepository(session)
        rows = repo.get_market_prices(isin, trade_date)
        return {
            "count": len(rows),
            "prices": [
                {
                    "trade_date": r.trade_date.isoformat(),
                    "isin": r.isin,
                    "platform": r.platform,
                    "trades": r.trades,
                    "volume_cr": r.volume_cr,
                    "wtd_avg_price": r.wtd_avg_price,
                    "wtd_avg_yield": r.wtd_avg_yield,
                }
                for r in rows
            ],
        }

    @app.get("/api/v1/demand/elasticity")
    def demand_elasticity(session: Session = Depends(_db_session)) -> dict:
        repo = SQLAlchemyMarketDataRepository(session)
        observations = [o for o in repo.get_market_prices() if (o.wtd_avg_price or 0) > 0]
        if len({o.isin for o in observations}) < 2:
            raise HTTPException(
                status_code=404,
                detail="Insufficient market observations; ingest market data first",
            )
        return analyze_market_observations(observations).to_dict()

    frontend = Path(__file__).resolve().parents[3] / "frontend" / "dist"
    if frontend.exists():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")

    return app


app = create_app()
