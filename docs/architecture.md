# Architecture

## Layering

```
bond_engine
├── instruments     immutable term sheets, enums, ISIN/term-sheet validators
├── market_data     CCIL ingestion (CSV/XLSX) + repository abstraction
├── storage         SQLAlchemy ORM models, engine/session management
├── daycount        exact day-count fractions + RBI business-day calendar
├── schedule        coupon/redemption cash-flow generation
├── curves          NSS parametric curve + discount-curve abstraction
├── pricing         clean/dirty/AI/YTM/duration/convexity/batch/explain
├── demand          price elasticity of demand estimators
├── rust_backend    optional PyO3 accelerator with Python fallback
└── api             FastAPI HTTP surface (serves the built dashboard)
```

Dependencies point downward only: `pricing` depends on `schedule`, `curves`,
`daycount`, `instruments`; nothing in the numerical core imports FastAPI or
SQLAlchemy.  The repository abstraction (`market_data/repository.py`) keeps
pricing decoupled from storage.

## Data flow

1. Raw CCIL files land in `data/raw` (NSS parameters, zero-rate comparison,
   trading platform, outright volume, settlement summary).
2. `ingest_directory` hashes each file (SHA-256), registers it in
   `data_sources` and skips already-ingested content.  Rows are validated and
   written to SQLAlchemy (PostgreSQL in production, SQLite fallback) and
   mirrored to Parquet for analytical consumers.
3. `SQLAlchemyMarketDataRepository` exposes instruments, curve snapshots,
   published zero rates and market prices to the pricing engine.
4. `NSSCurve` turns CCIL percent parameters into continuous decimal zero
   rates; `DiscountCurve` wraps it (or published knots).
5. `generate_schedule` produces the contractual cash flows; `price_bond`
   discounts them, solves YTM and derives risk analytics.
6. FastAPI exposes the same objects over HTTP and the React dashboard
   consumes them.

## Determinism and reproducibility

- Every dependency is pinned in `pyproject.toml`; Rust crates are locked by
  `Cargo.lock`; the frontend ships `package-lock.json`.
- No random state is used in the engine.  Benchmarks and demand scenarios use
  seeded generators.
- Ingestion is content-addressed (SHA-256), so re-running is idempotent.
- The Rust core and the Python fallback implement identical formulas; the
  test suite asserts parity at machine precision.

## Runtime primitives

| Workload | Primitive | Rationale |
| --- | --- | --- |
| Curve evaluation | closed-form NSS | O(1), no bootstrapping |
| Cash-flow PV | `math.fsum` / Rust f64 accumulators | stable summation |
| YTM | safeguarded Newton, Brent fallback | 5-8 evals typical, guaranteed bracket |
| Batch PV | Rust CSR over flat arrays | one Python boundary crossing |
| Ingestion | Polars / openpyxl | fast columnar CSV, streaming XLSX |
| Storage | SQLAlchemy 2 ORM | PostgreSQL + SQLite parity |
| API | FastAPI + Pydantic v2 | schema validation, OpenAPI |
| Dashboard | React + TypeScript + Plotly | interactive charts, typed API |
