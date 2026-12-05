# Yubi High-Precision Bond Pricing Engine

Deterministic, high-throughput bond pricing for Indian Government Securities.
Built for the Yubi Engineering Campus Challenge, Problem 1: market-data
ingestion, Nelson-Siegel-Svensson zero curves, exact day-count and schedule
conventions, accrued interest, YTM, duration/convexity, batch pricing, price
elasticity of demand, a Rust (PyO3) computational core, FastAPI backend and a
React + TypeScript + Plotly dashboard.

## One-command execution

```bash
make run
```

Builds the Rust core if needed and runs the end-to-end evaluation on the
checked-in CCIL data (`scripts/run_evaluation.py`), printing PASS/FAIL
invariants.  Without `make`:

```bash
.venv/Scripts/python scripts/run_evaluation.py    # Windows
.venv/bin/python scripts/run_evaluation.py        # Unix
```

Containerised alternative:

```bash
docker compose up --build
```

## Features

- **Market data**: idempotent (SHA-256) ingestion of CCIL NSS parameters,
  zero-rate comparison, trading-platform trades, outright volumes and
  settlement summaries from CSV/XLSX into PostgreSQL/SQLite + Parquet.
- **Curves**: NSS closed-form zero rates, discount factors, forwards, and a
  published zero-rate knot curve with flat extrapolation.
- **Conventions**: 30/360 Bond Basis, 30E/360, ACT/ACT ISMA, ACT/365F,
  ACT/360; following / modified-following / preceding business-day rules
  against an RBI calendar.
- **Schedules**: front/back stubs, explicit coupon dates, penultimate coupon
  dates, month-end ladders and end-of-month clamping.
- **Pricing**: clean/dirty price, accrued interest, YTM (Newton + Brent
  fallback), Macaulay/modified duration, convexity, DV01, batch pricing and a
  per-cash-flow `explain` breakdown.
- **Demand elasticity**: arc elasticity, weighted log-log OLS, linear demand
  and deterministic scenario simulation.
- **Rust core**: NSS zero rates, discount factors, cash-flow PV and CSR batch
  pricing through PyO3, with an exact pure-Python fallback.
- **Interfaces**: FastAPI (OpenAPI at `/docs`) and a four-screen dashboard
  (curve, pricer, batch lab, demand elasticity).

## Architecture

```
data/raw (CCIL files)
   └─ market_data.ingestion ──► SQLAlchemy (PostgreSQL/SQLite) + Parquet
                                   └─ repository ──► curves ──► pricing ──► FastAPI ──► React
                                                      │            │
                                                      └─ daycount ─┴─ schedule
                                                      rust_backend (PyO3) / Python fallback
```

See `docs/architecture.md` and `docs/methodology.md`.

## Setup

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"      # Windows
.venv/bin/pip install -e ".[dev]"          # Unix
maturin develop --release                 # build the Rust core
```

All Python, Rust and npm dependencies are pinned (`pyproject.toml`,
`Cargo.lock`, `frontend/package-lock.json`).

## Commands

| Command | Purpose |
| --- | --- |
| `make run` | build Rust core + end-to-end evaluation |
| `make test` | unit, integration, property, regression, adversarial suites |
| `make benchmark` | pricing and batch throughput benchmarks |
| `make lint` | ruff |
| `make build-rust` | `maturin develop --release` |
| `uvicorn bond_engine.api.app:app --port 8000` | API |
| `cd frontend && npm run dev` | dashboard (proxies `/api` to :8000) |

The API serves `frontend/dist` when it has been built.

## Testing

`pytest` covers 150+ tests: unit invariants, Hypothesis properties, QuantLib
1.44 parity (day counts, ISMA, schedules, bond prices, discount factors),
adversarial leap-day/month-end/extreme inputs, real-data ingestion and API
contracts. See `docs/testing.md`.

## Performance

~1,100 bonds/s single-bond (p50 865 µs) including YTM and risk analytics; the
Rust batch discounting kernel is ~8x faster than the Python fallback over
66k cash flows with 7e-14 max parity difference. Details in
`docs/performance.md`.

## Repository layout

```
src/bond_engine/     Python engine (instruments, market_data, storage,
                     daycount, schedule, curves, pricing, demand, api)
src/rust_core/       PyO3 Rust core
tests/               unit, integration, property, regression, adversarial
benchmarks/          pricing and batch benchmarks
frontend/            React + TypeScript + Plotly dashboard (4 screens)
scripts/             run_evaluation.py
docs/                architecture, methodology, API, performance, testing, AI audit
data/raw/            CCIL sample datasets
```

## Assumptions and limitations

- The valuation/settlement date is used directly (no T+1 lag).
- Coupons are discounted from payment date (no ex-coupon adjustment).
- NSS parameters are taken as published; the engine does not refit the curve.
- The RBI holiday list is data-driven (weekends plus national holidays by
  default); add `data/reference/rbi_holidays.csv` for a full calendar.
- Cross-sectional market elasticity is descriptive, not causal.

## AI assistance

LLM tooling (opencode CLI) was used during construction. Mistakes it produced
and their fixes are documented in `docs/ai_audit.md` and `SUBMISSION.md`.
