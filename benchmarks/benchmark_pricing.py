"""Latency/throughput benchmark for single-bond pricing."""

from __future__ import annotations

import json
import random
import statistics
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bond_engine import rust_backend
from bond_engine.curves.discount import DiscountCurve
from bond_engine.curves.nss import NSSCurve
from bond_engine.instruments.enums import CouponFrequency, InstrumentType
from bond_engine.instruments.models import BondInstrument
from bond_engine.pricing.bond import price_bond
from bond_engine.schedule.generator import add_months_clamped


def build_instruments(count: int, seed: int = 42) -> list[BondInstrument]:
    rng = random.Random(seed)
    issue = date(2015, 1, 1)
    instruments = []
    while len(instruments) < count:
        years = rng.randint(2, 40)
        coupon = round(rng.uniform(0.04, 0.095), 4)
        issue_offset = rng.randint(0, 2000)
        issue_date = issue + timedelta(days=issue_offset)
        maturity = add_months_clamped(issue_date, years * 12)
        if maturity <= date(2028, 1, 1):
            continue
        instruments.append(
            BondInstrument(
                isin="IN0020230085",
                name="benchmark bond",
                instrument_type=InstrumentType.FIXED_RATE_GSEC,
                coupon_rate=coupon,
                issue_date=issue_date,
                maturity_date=maturity,
                coupon_frequency=CouponFrequency.SEMIANNUAL,
            )
        )
    return instruments


def main() -> None:
    instruments = build_instruments(2000)
    curve = DiscountCurve.from_nss(
        NSSCurve.from_percent_params(
            7.4683, -1.9505, 4.1793, 2.8341, 17.8794, 2.0894, curve_date=date(2026, 12, 4)
        )
    )
    settlement = date(2026, 12, 4)
    latencies: list[float] = []
    for instrument in instruments:
        start = time.perf_counter()
        price_bond(instrument, settlement, curve)
        latencies.append((time.perf_counter() - start) * 1e6)
    latencies.sort()

    def pct(p: float) -> float:
        return latencies[min(len(latencies) - 1, int(p * len(latencies)))]

    total = sum(latencies) / 1e6
    result = {
        "backend": rust_backend.backend_name(),
        "bonds": len(instruments),
        "total_seconds": round(total, 4),
        "throughput_bonds_per_sec": round(len(instruments) / total, 1),
        "latency_us": {
            "mean": round(statistics.fmean(latencies), 1),
            "p50": round(pct(0.50), 1),
            "p95": round(pct(0.95), 1),
            "p99": round(pct(0.99), 1),
            "max": round(latencies[-1], 1),
        },
    }
    print(json.dumps(result, indent=2))
    out = ROOT / "benchmarks" / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "benchmark_pricing.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
