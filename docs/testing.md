# Testing strategy

Run everything:

```bash
python -m pytest tests -v
```

| Suite | What it proves |
| --- | --- |
| `tests/unit` | day counts, NSS identities, schedules, pricing, elasticity, validators, calendar |
| `tests/integration` | real CCIL ingestion into SQLite, Parquet exports, repository queries, pricing an ingested bond, FastAPI endpoints |
| `tests/property` | Hypothesis invariants: schedule partition, accrued bounds, price-YTM roundtrip, yield monotonicity, risk positivity, NSS discount identity, day-count additivity |
| `tests/regression` | QuantLib 1.44 parity for day counts, ACT/ACT ISMA, schedule dates (incl. month-end), bond dirty/clean/accrued prices and NSS discount factors |
| `tests/adversarial` | leap days, coupon-date settlement, near-maturity, extreme yields, NaN/Inf rejection, extreme taus, 900-period schedules, matured instruments, duplicate explicit dates |

## Invariants asserted

- Schedules are gapless partitions of the accrual timeline ending at maturity.
- `0 ≤ accrued < period coupon`.
- `clean = dirty − accrued` exactly (to 1e-9).
- `solve_ytm(price_from_yield(y)) = y` to 1e-9.
- Dirty price is strictly decreasing in yield; duration, convexity, DV01 > 0.
- Modified duration and convexity match central finite differences.
- Batch prices equal single prices to 1e-9.
- Rust and Python backends agree to machine precision.
- Ingestion is idempotent by content hash.
