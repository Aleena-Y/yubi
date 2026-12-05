import { useEffect, useMemo, useState } from "react";
import Plot from "../Plot";
import { api } from "../api";
import type { CurveSnapshot, NSSCurveParams } from "../types";

const DEFAULT_CURVE: NSSCurveParams = {
  beta0: 7.4683,
  beta1: -1.9505,
  beta2: 4.1793,
  beta3: 2.8341,
  tau1: 17.8794,
  tau2: 2.0894,
  curve_date: "2026-12-04",
};

interface Grid {
  maturities: number[];
  zero_rates_pct: number[];
  discount_factors: number[];
}

export default function CurveDashboard() {
  const [curve, setCurve] = useState<NSSCurveParams>(DEFAULT_CURVE);
  const [dates, setDates] = useState<string[]>([]);
  const [selected, setSelected] = useState("");
  const [snapshot, setSnapshot] = useState<CurveSnapshot | null>(null);
  const [grid, setGrid] = useState<Grid>({ maturities: [], zero_rates_pct: [], discount_factors: [] });
  const [backend, setBackend] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api.health().then((h) => setBackend(h.backend)).catch(() => setBackend("offline"));
    api
      .curveDates()
      .then((d) => {
        setDates(d.dates);
        if (d.dates.length > 0) setSelected(d.dates[0]);
      })
      .catch(() => setDates([]));
  }, []);

  useEffect(() => {
    if (!selected) return;
    api
      .curveSnapshot(selected)
      .then((s) => {
        setSnapshot(s);
        setCurve({ ...s.snapshot, curve_date: s.snapshot.curve_date });
      })
      .catch((e: Error) => setError(e.message));
  }, [selected]);

  useEffect(() => {
    const maturities = Array.from({ length: 121 }, (_, i) => i * 0.25);
    api
      .zeroRates(curve, maturities)
      .then(setGrid)
      .catch((e: Error) => setError(e.message));
  }, [curve]);

  const at = (tenor: number) => {
    const idx = grid.maturities.findIndex((m) => m === tenor);
    return idx >= 0 ? grid.zero_rates_pct[idx] : undefined;
  };

  const zeroCurveData = useMemo(() => {
    const traces: unknown[] = [
      {
        x: grid.maturities,
        y: grid.zero_rates_pct,
        type: "scatter",
        mode: "lines",
        name: "NSS zero curve",
        line: { color: "#38bdf8", width: 2.5 },
      },
    ];
    if (snapshot) {
      traces.push({
        x: snapshot.published_zero_rates.map((r) => r.maturity_years),
        y: snapshot.published_zero_rates.map((r) => r.zero_rate_pct),
        type: "scatter",
        mode: "markers",
        name: "CCIL published",
        marker: { color: "#f59e0b", size: 4 },
      });
    }
    return traces;
  }, [grid, snapshot]);

  return (
    <section>
      <header className="page-head">
        <div>
          <h1>NSS Zero-Coupon Curve</h1>
          <p>Continuous-compounded Nelson-Siegel-Svensson curve from CCIL parameters.</p>
        </div>
        <div className="badge-row">
          <span className="badge">backend: {backend || "…"}</span>
          <span className="badge">{curve.curve_date ?? "parametric"}</span>
        </div>
      </header>

      {error && <div className="alert">{error}</div>}

      <div className="cards">
        <div className="card">
          <span>Overnight</span>
          <strong>{((curve.beta0 + curve.beta1) || 0).toFixed(3)}%</strong>
          <small>β0 + β1</small>
        </div>
        <div className="card">
          <span>10Y zero</span>
          <strong>{at(10)?.toFixed(3) ?? "–"}%</strong>
          <small>continuous</small>
        </div>
        <div className="card">
          <span>30Y zero</span>
          <strong>{at(30)?.toFixed(3) ?? "–"}%</strong>
          <small>long-end asymptote β0</small>
        </div>
        <div className="card">
          <span>Curve versions</span>
          <strong>{dates.length}</strong>
          <small>ingested curve dates</small>
        </div>
      </div>

      <div className="panel-grid">
        <div className="panel">
          <h2>Zero rates</h2>
          <Plot
            data={zeroCurveData}
            layout={{
              xaxis: { title: { text: "Maturity (years)" } },
              yaxis: { title: { text: "Zero rate (%)" } },
            }}
          />
        </div>
        <div className="panel">
          <h2>Discount factors</h2>
          <Plot
            data={[
              {
                x: grid.maturities,
                y: grid.discount_factors,
                type: "scatter",
                mode: "lines",
                name: "DF",
                line: { color: "#34d399", width: 2 },
                fill: "tozeroy",
                fillcolor: "rgba(52,211,153,0.08)",
              },
            ]}
            layout={{
              xaxis: { title: { text: "Maturity (years)" } },
              yaxis: { title: { text: "exp(-z·t)" } },
            }}
          />
        </div>
      </div>

      <div className="panel-grid">
        <div className="panel">
          <h2>Curve selector</h2>
          {dates.length === 0 ? (
            <p className="muted">No curves ingested yet. Run scripts/run_evaluation.py first.</p>
          ) : (
            <label className="field">
              <span>Curve date</span>
              <select value={selected} onChange={(e) => setSelected(e.target.value)}>
                {dates.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <div className="panel">
          <h2>NSS parameters (%)</h2>
          <div className="param-grid">
            {(Object.keys(curve) as (keyof NSSCurveParams)[])
              .filter((k) => !["curve_date", "curve_name"].includes(k))
              .map((key) => (
                <label className="field" key={key}>
                  <span>{key}</span>
                  <input
                    type="number"
                    step="0.0001"
                    value={Number(curve[key])}
                    onChange={(e) =>
                      setCurve((c) => ({ ...c, [key]: Number(e.target.value) }))
                    }
                  />
                </label>
              ))}
          </div>
        </div>
      </div>
    </section>
  );
}
