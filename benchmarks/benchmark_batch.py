"""Batch pricing throughput and discounting-kernel speed-up.

Two measurements are reported honestly:

1. Full engine: ``price_batch`` versus a sequential ``price_bond`` loop.
   Yield solving dominates and is per-bond, so the end-to-end gain is small.
2. Discounting kernel: Rust ``batch_cashflow_pv`` versus the pure-Python
   fallback over the same CSR cash-flow arrays, which isolates the part the
   compiled core actually accelerates.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from benchmark_pricing import build_instruments  # noqa: E402
from bond_engine import rust_backend
from bond_engine.curves.discount import DiscountCurve
from bond_engine.curves.nss import NSSCurve
from bond_engine.pricing.bond import price_batch, price_bond
from bond_engine.schedule.generator import generate_schedule


def main() -> None:
    instruments = build_instruments(2000)
    curve = DiscountCurve.from_nss(
        NSSCurve.from_percent_params(
            7.4683, -1.9505, 4.1793, 2.8341, 17.8794, 2.0894, curve_date=date(2026, 12, 4)
        )
    )
    settlement = date(2026, 12, 4)

    start = time.perf_counter()
    for instrument in instruments:
        price_bond(instrument, settlement, curve)
    sequential = time.perf_counter() - start

    start = time.perf_counter()
    results = price_batch(instruments, settlement, curve)
    batched = time.perf_counter() - start
    assert len(results) == len(instruments)

    offsets = [0]
    flat_times: list[float] = []
    flat_amounts: list[float] = []
    for instrument in instruments:
        flows = generate_schedule(instrument, from_date=settlement)
        times = [(f.payment_date - settlement).days / 365.0 for f in flows]
        flat_times.extend(times)
        flat_amounts.extend(f.total_amount for f in flows)
        offsets.append(len(flat_times))
    n = curve.nss
    params = (n.beta0, n.beta1, n.beta2, n.beta3, n.tau1, n.tau2)

    start = time.perf_counter()
    rust_pv = rust_backend.batch_cashflow_pv(offsets, flat_times, flat_amounts, params)
    rust_kernel = time.perf_counter() - start

    rust_backend._DISABLED = True
    try:
        start = time.perf_counter()
        python_pv = rust_backend.batch_cashflow_pv(offsets, flat_times, flat_amounts, params)
        python_kernel = time.perf_counter() - start
    finally:
        rust_backend._DISABLED = False
    assert len(rust_pv) == len(python_pv)
    max_diff = max(abs(a - b) for a, b in zip(rust_pv, python_pv))

    result = {
        "backend": rust_backend.backend_name(),
        "bonds": len(instruments),
        "full_engine": {
            "sequential_seconds": round(sequential, 4),
            "batch_seconds": round(batched, 4),
            "speedup": round(sequential / batched, 2),
            "batch_bonds_per_sec": round(len(instruments) / batched, 1),
        },
        "discounting_kernel": {
            "cashflows": len(flat_times),
            "rust_seconds": round(rust_kernel, 5),
            "python_seconds": round(python_kernel, 5),
            "speedup": round(python_kernel / rust_kernel, 1),
            "max_abs_parity_diff": max_diff,
        },
    }
    print(json.dumps(result, indent=2))
    out = ROOT / "benchmarks" / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "benchmark_batch.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
