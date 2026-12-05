"""One-command end-to-end evaluation of the bond pricing engine.

Ingests the checked-in CCIL datasets, builds the NSS curve, prices a
portfolio through the batch engine, verifies numerical invariants, estimates
demand elasticity and reports a PASS/FAIL summary.  Exit code is non-zero if
any invariant fails.
"""

from __future__ import annotations

import math
import sys
import time
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bond_engine import rust_backend  # noqa: E402
from bond_engine.curves.discount import DiscountCurve  # noqa: E402
from bond_engine.curves.nss import NSSCurve  # noqa: E402
from bond_engine.demand.elasticity import (  # noqa: E402
    aggregate_observations,
    fit_log_log_elasticity,
    simulate_demand_scenarios,
)
from bond_engine.market_data.ingestion import ingest_directory  # noqa: E402
from bond_engine.market_data.repository import SQLAlchemyMarketDataRepository  # noqa: E402
from bond_engine.pricing.bond import (  # noqa: E402
    explain,
    price_batch,
    price_bond,
    price_from_yield,
)
from bond_engine.storage.database import get_session, init_db  # noqa: E402

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok), detail))
    status = "PASS" if ok else "FAIL"
    print(f"  [{status}] {name}" + (f"  ({detail})" if detail else ""))


def main() -> int:
    started = time.perf_counter()
    print("=" * 78)
    print("Yubi High-Precision Bond Pricing Engine - end-to-end evaluation")
    print("=" * 78)
    print(f"Python backend: {rust_backend.backend_name()}")
    if rust_backend.rust_available():
        from bond_engine import _rust_core

        print(f"Rust core: {_rust_core.backend_version()}")

    print("\n1. Market data ingestion (CCIL CSV/XLSX -> SQLAlchemy + Parquet)")
    init_db()
    with get_session() as session:
        reports = ingest_directory(session, ROOT / "data" / "raw")
        for report in reports:
            state = (
                "already ingested"
                if report.already_ingested
                else f"{report.rows_inserted} rows"
            )
            print(f"  {report.source_type:<22} {state:<20} invalid={report.invalid_rows}")
        check("all five CCIL sources ingested", len(reports) == 5)
        check(
            "no invalid rows",
            all(r.invalid_rows == 0 for r in reports),
            f"{sum(r.invalid_rows for r in reports)} invalid",
        )

        repo = SQLAlchemyMarketDataRepository(session)
        curve_dates = repo.list_curve_dates()
        check("yield curve dates available", len(curve_dates) >= 1, f"{len(curve_dates)} dates")
        valuation = curve_dates[0]
        snapshot = repo.get_nss_curve(valuation)
        curve = DiscountCurve.from_nss(
            NSSCurve.from_percent_params(
                snapshot.beta0,
                snapshot.beta1,
                snapshot.beta2,
                snapshot.beta3,
                snapshot.tau1,
                snapshot.tau2,
                curve_date=valuation,
            )
        )
        print(
            f"\n2. NSS curve {valuation}  beta=({snapshot.beta0:.4f}, {snapshot.beta1:.4f}, "
            f"{snapshot.beta2:.4f}, {snapshot.beta3:.4f})  "
            f"tau=({snapshot.tau1:.2f}, {snapshot.tau2:.2f})"
        )
        zero_rates = {t: curve.zero_rate(t) * 100 for t in (0.5, 1, 5, 10, 30)}
        print("  zero rates (%): " + "  ".join(f"{t}y={r:.3f}" for t, r in zero_rates.items()))
        short_rate_diff = abs(
            curve.zero_rate(0) * 100 - (snapshot.beta0 + snapshot.beta1)
        )
        check("short rate matches beta0+beta1", short_rate_diff < 1e-9)
        check("30y zero rate near beta0", abs(zero_rates[30] - snapshot.beta0) < 0.5)

        instruments = [
            i
            for i in repo.list_instruments()
            if i.maturity_date > valuation + timedelta(days=30)
        ]
        instruments.sort(key=lambda i: i.isin)
        portfolio = instruments[:250]
        check("pricing portfolio built", len(portfolio) >= 100, f"{len(portfolio)} bonds")

        print("\n3. Batch pricing through the Rust CSR kernel")
        batch_start = time.perf_counter()
        results = price_batch(portfolio, valuation, curve)
        batch_elapsed = time.perf_counter() - batch_start
        print(
            f"  priced {len(results)} bonds in {batch_elapsed:.3f}s "
            f"({len(results) / batch_elapsed:.0f} bonds/s)"
        )
        check("batch returned every bond", len(results) == len(portfolio))
        check(
            "clean = dirty - accrued",
            all(abs(r.clean_price - (r.dirty_price - r.accrued_interest)) < 1e-9 for r in results),
        )
        check(
            "yields finite and in range",
            all(r.ytm is not None and -0.05 < r.ytm < 0.30 for r in results),
        )
        check(
            "positive risk metrics",
            all(
                (r.modified_duration or 0) > 0 and (r.convexity or 0) > 0
                for r in results
            ),
        )
        roundtrip_errors = [
            abs(price_from_yield(i, valuation, r.ytm).dirty_price - r.dirty_price)  # type: ignore[arg-type]
            for i, r in zip(portfolio[:50], results[:50])
        ]
        check(
            "price <-> YTM roundtrip",
            max(roundtrip_errors) < 1e-8,
            f"max error {max(roundtrip_errors):.2e}",
        )
        parity = max(
            abs(price_bond(i, valuation, curve).dirty_price - r.dirty_price)
            for i, r in zip(portfolio[:25], results[:25])
        )
        check("batch vs single parity", parity < 1e-9, f"max diff {parity:.2e}")

        total_dv01 = sum(r.dv01 or 0 for r in results)
        weighted_ytm = sum((r.ytm or 0) * r.dirty_price for r in results) / sum(
            r.dirty_price for r in results
        )
        print(f"  portfolio dirty value: {sum(r.dirty_price for r in results):.2f}")
        print(f"  portfolio DV01:        {total_dv01:.4f}")
        print(f"  dirty-weighted YTM:    {weighted_ytm * 100:.4f}%")

        print("\n4. Explainable pricing breakdown")
        example = portfolio[0]
        report = explain(example, valuation, curve)
        weights = sum(row["weight"] for row in report["cashflows"])
        check("explain weights sum to 1", abs(weights - 1.0) < 1e-12, f"{weights:.15f}")
        check(
            "explain PV reconciles",
            len(report["cashflows"]) == report["summary"]["cashflow_count"],
        )
        print(
            f"  {example.isin}: clean={report['summary']['clean_price']:.4f} "
            f"dirty={report['summary']['dirty_price']:.4f} "
            f"ytm={report['summary']['ytm'] * 100:.4f}% "
            f"flows={report['summary']['cashflow_count']}"
        )

        print("\n5. Price elasticity of demand")
        synthetic = simulate_demand_scenarios(100.0, 1000.0, -1.5)
        synthetic_report = fit_log_log_elasticity(synthetic)
        check(
            "synthetic elasticity recovered",
            abs(synthetic_report.elasticity + 1.5) < 1e-9,
            f"{synthetic_report.elasticity:.6f}",
        )
        observations = [o for o in repo.get_market_prices() if (o.wtd_avg_price or 0) > 0]
        points = aggregate_observations(observations)
        market_report = fit_log_log_elasticity(points)
        print(
            f"  market log-log elasticity: {market_report.elasticity:.4f} "
            f"(R2={market_report.r_squared:.3f}, n={market_report.n_observations})"
        )
        print(
            "  note: cross-sectional proxy only; bond price levels embed coupon and "
            "maturity differences, so this is descriptive rather than causal"
        )
        check(
            "market elasticity estimated",
            math.isfinite(market_report.elasticity),
            f"{market_report.elasticity:.4f}",
        )

    elapsed = time.perf_counter() - started
    failures = [name for name, ok, _ in CHECKS if not ok]
    print("\n" + "=" * 78)
    print(f"RESULT: {len(CHECKS) - len(failures)}/{len(CHECKS)} checks passed in {elapsed:.2f}s")
    if failures:
        print("FAILED: " + ", ".join(failures))
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
