# Submission Header: Problem 1 - High-Precision Bond Pricing Engine

Candidate Name: [Full Name]
Institution & Roll Identifier: [College Name | Roll Number]
GitHub Repository Link: [Public repository URL]
Target Commit Hash: [Exact 7-to-40 character SHA]

## 1. Problem Definition

Build a deterministic, high-throughput engine that ingests Indian bond market
data, represents complex term sheets, computes exact day-count fractions and
cash-flow schedules, prices bonds (clean, dirty, accrued, YTM, duration,
convexity), supports batch workloads and models price elasticity of demand.

## 2. Solution Approach with Use Case

1. CCIL CSV/XLSX files are content-hashed and ingested idempotently into a
   database (PostgreSQL, SQLite fallback) and Parquet.
2. The NSS parameter file becomes a continuous zero curve; discount factors
   are derived analytically.
3. A user submits a term sheet, settlement date and curve through the API or
   dashboard; the engine builds the schedule, accrues the coupon, discounts
   cash flows, solves YTM and returns risk metrics with a per-flow breakdown.
4. Portfolios are priced in one batch call through the Rust kernel.
5. Demand scenarios estimate elasticity and revenue implications.

Decision trade-offs: exact closed-form NSS over bootstrapping (O(1) evaluation,
no fitting), Newton with a Brent safeguard for YTM (speed with guaranteed
convergence), Rust only for hot numeric kernels (keeps the domain in Python
while removing discounting overhead), and SQLite fallback so evaluation runs
without external services.

## 3. User Interface Design

A four-screen React/TypeScript/Plotly dashboard: Curve Dashboard (NSS vs
published zero rates, discount factors, parameter editing), Bond Pricer (term
sheet form, result cards, cash-flow table and PV chart), Batch Lab (JSON
portfolio, yield histogram, CSV export) and Demand Elasticity (log-log fit,
demand and revenue curves). FastAPI exposes the same capabilities, with
OpenAPI documentation at `/docs`.

## 4. System Architecture & Technical Approach

Mathematically, `z(t) = b0 + b1L(t/τ1) + b2(L(t/τ1) - e^(-t/τ1)) +
b3(L(t/τ2) - e^(-t/τ2))`, `L(x) = (1-e^(-x))/x`, and
`DF(t) = exp(-z(t)t)`. Dirty price is `Σ CF_i DF(t_i)`; accrued interest is the
period coupon prorated by the instrument's day count; YTM solves
`P(y) = Σ CF_i (1+y/f)^(-f t_i)`; modified duration and convexity are analytic
derivatives of that function.

Data structures: frozen dataclasses for instruments, cash flows and curve
snapshots; tuples for immutable schedules; CSR-style flat arrays for batch
discounting. Algorithms: backward schedule generation with month-end
anchoring, `expm1`-stabilized NSS loading, `math.fsum` accumulation,
safeguarded Newton/Brent root finding. The Rust core (PyO3/maturin) implements
NSS, discount factors, cash-flow PV and batch PV; Python retains an exact
fallback. Performance fits the workload because curve evaluation is O(1),
schedules are cheap, and the only Python/Rust boundary crossings are batched.

## 5. Invariants, Concurrency & Edge Conditions

Invariants: schedules are gapless partitions ending at maturity;
`0 ≤ accrued < period coupon`; `clean = dirty - accrued`;
`solve_ytm(price_from_yield(y)) = y`; price is strictly decreasing in yield;
duration, convexity and DV01 are positive; batch equals single pricing; Rust
and Python backends agree at machine precision; ingestion is idempotent by
content hash. The API is stateless per request and sessions are request-scoped,
so concurrent requests do not share mutable pricing state.

Adversarial tests cover leap days, month ends, coupon-date and near-maturity
settlements, negative/extreme yields, NaN/Inf inputs, zero/negative taus,
900-period schedules, duplicate explicit coupon dates, matured instruments and
insufficient demand observations.

## 6. Empirical Benchmarks & Performance Metrics

Environment: Windows 11, CPython 3.11.9, release Rust wheel, 2,000 synthetic
G-Secs (2-40 years, 4-9.5% coupons) on the ingested CCIL curve. Single-bond
pricing: ~1,136 bonds/s, p50 865 µs, p95 1,608 µs, p99 2,028 µs. Rust batch
discounting over 66,799 cash flows: 24 ms vs 195 ms in Python (~8x) with
7.1e-14 maximum difference. The end-to-end evaluation prices 203 ingested
bonds in ~0.1 s and completes all checks in ~2 s. QuantLib parity errors are
below 1e-9 for prices and 1e-14 for day counts.

## 7. Trade-Off Analysis & Scalability Limits

Trade-offs: pure-Python domain logic favors auditability over raw speed; the
Rust boundary favors large batches over tiny calls; SQLite fallback favors
zero-setup evaluation over write throughput; Newton favors latency while Brent
preserves robustness. At 10x throughput the bottlenecks are per-bond YTM
solving (remediation: move the solver to Rust and parallelize with Rayon),
row-by-row ORM ingestion (remediation: bulk COPY and Parquet-first storage) and
the full Plotly bundle (remediation: per-screen code splitting).

## 8. AI Assistance Audit Log

LLM tooling used: opencode CLI (`subq-savant-1.4-free`) for code generation,
refactoring and review; QuantLib 1.44 served as an independent oracle. One
flawed AI output was `PricingResult.to_dict`, a comprehension using
`f.type is date and value.isoformat()`; because `and` short-circuits it
returned `False` for every non-date field, and dataclass field types are
strings under postponed annotations. Diagnosis: inspect the serialized output
against the dataclass fields. Fix: an explicit loop using
`isinstance(value, date)`, covered by an API test asserting the response
schema.
