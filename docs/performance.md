# Performance

Measured on the development machine (Windows 11, CPython 3.11.9, release Rust
build via maturin).  Reproduce with `make benchmark`.

## Single-bond pricing (2,000 synthetic G-Secs)

| Metric | Value |
| --- | --- |
| Throughput | ~1,136 bonds/s |
| Mean latency | 880 µs |
| p50 | 865 µs |
| p95 | 1,608 µs |
| p99 | 2,028 µs |

Each bond includes schedule generation, NSS discounting, accrued interest,
YTM solving and duration/convexity analytics.

## Batch kernel

| Metric | Value |
| --- | --- |
| Full-engine batch | ~1,091 bonds/s |
| Discounting kernel (66,799 cash flows) | Rust 24 ms vs Python 195 ms |
| Kernel speed-up | ~8x |
| Max parity difference | 7.1e-14 |

The end-to-end batch gain is small because per-bond YTM solving dominates;
the compiled kernel accelerates the discounting stage that the assignment
specifies (NSS, discount factors, cash-flow PV, batch pricing).

## Evaluation

`python scripts/run_evaluation.py` ingests 1,109 market rows, builds the
curve and prices 203 ingested bonds in ~2 s (well within the 3-minute
one-command budget).

## Bottlenecks at 10x scale

- YTM root-finding is per bond and Python-bound.  Remediation: move the
  solver into the Rust core and parallelize across bonds with Rayon.
- SQLAlchemy row-by-row ingestion becomes I/O bound.  Remediation: bulk
  `COPY`/`executemany` batches and Parquet as the primary store.
- The dashboard ships the full Plotly bundle.  Remediation: lazy-load chart
  modules per screen.
