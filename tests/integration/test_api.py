"""FastAPI endpoint tests via TestClient."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.conftest import VALID_ISIN

from bond_engine.api.app import create_app

INSTRUMENT = {
    "isin": VALID_ISIN,
    "name": "7.18% GOI 2033",
    "instrument_type": "FIXED_RATE_GSEC",
    "coupon_rate": 0.0718,
    "issue_date": "2023-08-14",
    "maturity_date": "2033-08-14",
    "coupon_frequency": 2,
    "day_count_convention": "30/360_BOND_BASIS",
    "currency": "INR",
}

CURVE = {
    "beta0": 7.4683,
    "beta1": -1.9505,
    "beta2": 4.1793,
    "beta3": 2.8341,
    "tau1": 17.8794,
    "tau2": 2.0894,
    "curve_date": "2026-12-04",
}

SETTLEMENT = "2026-12-04"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "api.db"))
    monkeypatch.setenv("PROCESSED_DATA_DIR", str(tmp_path / "processed"))
    import bond_engine.storage.database as database

    monkeypatch.setattr(database, "_ENGINE", None)
    monkeypatch.setattr(database, "_SESSION_FACTORY", None)
    with TestClient(create_app()) as test_client:
        yield test_client


def test_health(client) -> None:
    body = client.get("/api/v1/health").json()
    assert body["status"] == "ok"
    assert body["backend"] in {"rust", "python"}


def test_zero_rates(client) -> None:
    response = client.post(
        "/api/v1/curves/zero-rates",
        json={"curve": CURVE, "maturities": [30, 0.5, 1, 5]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["maturities"] == [0.5, 1, 5, 30]
    assert len(body["discount_factors"]) == 4
    assert all(0 < df <= 1 for df in body["discount_factors"])


def test_price_and_explain(client) -> None:
    response = client.post(
        "/api/v1/price",
        json={"instrument": INSTRUMENT, "settlement_date": SETTLEMENT, "curve": CURVE},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["isin"] == VALID_ISIN
    assert body["cashflow_count"] > 0
    assert body["clean_price"] == pytest.approx(body["dirty_price"] - body["accrued_interest"])

    explained = client.post(
        "/api/v1/price/explain",
        json={"instrument": INSTRUMENT, "settlement_date": SETTLEMENT, "curve": CURVE},
    ).json()
    assert len(explained["cashflows"]) == body["cashflow_count"]
    assert sum(r["weight"] for r in explained["cashflows"]) == pytest.approx(1.0)


def test_batch_price(client) -> None:
    response = client.post(
        "/api/v1/price/batch",
        json={
            "instruments": [INSTRUMENT, {**INSTRUMENT, "maturity_date": "2031-03-12"}],
            "settlement_date": SETTLEMENT,
            "curve": CURVE,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 2


def test_invalid_instrument_returns_422(client) -> None:
    bad = {**INSTRUMENT, "isin": "IN002023008X"}
    response = client.post(
        "/api/v1/price",
        json={"instrument": bad, "settlement_date": SETTLEMENT, "curve": CURVE},
    )
    assert response.status_code == 422
    assert response.json()["error"] == "INVALID_ISIN"


def test_invalid_curve_returns_422(client) -> None:
    bad_curve = {**CURVE, "tau1": 0}
    response = client.post(
        "/api/v1/curves/zero-rates",
        json={"curve": bad_curve, "maturities": [1, 2]},
    )
    assert response.status_code == 422


def test_demand_fit(client) -> None:
    points = [
        {"price": 100 * (1 + s), "quantity": 1000 * (1 + s) ** -1.5}
        for s in (-0.1, -0.05, 0, 0.05, 0.1)
    ]
    body = client.post("/api/v1/demand/fit", json={"points": points}).json()
    assert body["elasticity"] == pytest.approx(-1.5, rel=1e-9)
    assert body["is_elastic"]


def test_database_endpoints_empty(client) -> None:
    assert client.get("/api/v1/curves/dates").json() == {"dates": []}
    assert client.get("/api/v1/instruments").json()["count"] == 0
    assert client.get("/api/v1/market/prices").json()["count"] == 0
    assert client.get("/api/v1/demand/elasticity").status_code == 404
