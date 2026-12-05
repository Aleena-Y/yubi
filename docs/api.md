# HTTP API

Run locally:

```bash
uvicorn bond_engine.api.app:app --host 0.0.0.0 --port 8000
```

OpenAPI docs are served at `/docs`.  All endpoints are under `/api/v1`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | status, version, active backend |
| POST | `/curves/zero-rates` | NSS zero rates and discount factors |
| GET | `/curves/dates` | ingested curve dates |
| GET | `/curves/{date}` | NSS snapshot + published zero rates |
| POST | `/price` | clean/dirty/AI/YTM/duration/convexity |
| POST | `/price/explain` | per-cash-flow breakdown |
| POST | `/price/batch` | portfolio pricing (Rust batch kernel) |
| GET | `/instruments` | ingested instruments |
| GET | `/market/prices` | market price observations |
| POST | `/demand/fit` | log-log elasticity from points |
| GET | `/demand/elasticity` | elasticity from ingested market data |

## Example

```bash
curl -s http://localhost:8000/api/v1/price -H "Content-Type: application/json" -d '{
  "instrument": {
    "isin": "IN0020230085",
    "instrument_type": "FIXED_RATE_GSEC",
    "coupon_rate": 0.0718,
    "issue_date": "2023-08-14",
    "maturity_date": "2033-08-14",
    "coupon_frequency": 2
  },
  "settlement_date": "2026-12-04",
  "curve": {"beta0": 7.4683, "beta1": -1.9505, "beta2": 4.1793,
            "beta3": 2.8341, "tau1": 17.8794, "tau2": 2.0894}
}'
```

Errors from the domain layer are returned as HTTP 422:

```json
{"error": "INVALID_ISIN", "message": "Invalid ISIN 'IN002023008X': ..."}
```
