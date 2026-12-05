import { useMemo, useState } from "react";
import Plot from "../Plot";
import { api } from "../api";
import type { ElasticityReport } from "../types";

export default function DemandLab() {
  const [referencePrice, setReferencePrice] = useState(100);
  const [referenceQuantity, setReferenceQuantity] = useState(1000);
  const [elasticity, setElasticity] = useState(-1.5);
  const [report, setReport] = useState<ElasticityReport | null>(null);
  const [error, setError] = useState("");
  const [source, setSource] = useState("synthetic");

  const points = useMemo(
    () =>
      [-0.15, -0.1, -0.05, -0.02, 0, 0.02, 0.05, 0.1, 0.15].map((shock) => {
        const price = referencePrice * (1 + shock);
        return {
          price,
          quantity: referenceQuantity * Math.pow(price / referencePrice, elasticity),
          label: `${shock >= 0 ? "+" : ""}${(shock * 100).toFixed(0)}%`,
        };
      }),
    [referencePrice, referenceQuantity, elasticity],
  );

  const fit = async () => {
    setError("");
    try {
      const result = await api.demandFit(points);
      setReport(result);
      setSource("synthetic");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const loadMarket = async () => {
    setError("");
    try {
      const result = await api.demandFromMarket();
      setReport(result);
      setSource("market");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const fittedCurve = useMemo(() => {
    if (!report) return [];
    const xs = Array.from({ length: 60 }, (_, i) =>
      report.min_price * 0.9 + ((report.max_price * 1.2 - report.min_price * 0.9) * i) / 59,
    );
    return [
      {
        x: xs,
        y: xs.map((x) => Math.exp(report.intercept) * Math.pow(x, report.elasticity)),
        type: "scatter",
        mode: "lines",
        name: "Fitted q = A·p^e",
        line: { color: "#f59e0b", width: 2 },
      },
    ];
  }, [report]);

  const revenueCurve = useMemo(() => {
    if (!report) return [];
    const xs = Array.from({ length: 60 }, (_, i) =>
      report.min_price * 0.9 + ((report.max_price * 1.2 - report.min_price * 0.9) * i) / 59,
    );
    return [
      {
        x: xs,
        y: xs.map((x) => x * Math.exp(report.intercept) * Math.pow(x, report.elasticity)),
        type: "scatter",
        mode: "lines",
        name: "Revenue",
        line: { color: "#34d399", width: 2 },
        fill: "tozeroy",
        fillcolor: "rgba(52,211,153,0.08)",
      },
    ];
  }, [report]);

  return (
    <section>
      <header className="page-head">
        <div>
          <h1>Demand Elasticity</h1>
          <p>Log-log OLS on price/quantity points, with revenue implications.</p>
        </div>
        <button className="ghost" onClick={loadMarket}>
          Use ingested market data
        </button>
      </header>

      {error && <div className="alert">{error}</div>}

      <div className="panel-grid">
        <div className="panel">
          <h2>Scenario inputs</h2>
          <div className="form-grid">
            <label className="field">
              <span>Reference price</span>
              <input
                type="number"
                value={referencePrice}
                onChange={(e) => setReferencePrice(Number(e.target.value))}
              />
            </label>
            <label className="field">
              <span>Reference quantity</span>
              <input
                type="number"
                value={referenceQuantity}
                onChange={(e) => setReferenceQuantity(Number(e.target.value))}
              />
            </label>
            <label className="field">
              <span>Elasticity ({elasticity.toFixed(2)})</span>
              <input
                type="range"
                min={-3}
                max={-0.3}
                step={0.05}
                value={elasticity}
                onChange={(e) => setElasticity(Number(e.target.value))}
              />
            </label>
          </div>
          <button className="primary" onClick={fit}>
            Fit elasticity
          </button>
        </div>

        <div className="panel">
          <h2>Report {report ? `(${source})` : ""}</h2>
          {report ? (
            <div className="cards compact">
              <div className="card accent">
                <span>Elasticity</span>
                <strong>{report.elasticity.toFixed(4)}</strong>
                <small>{report.is_elastic ? "elastic" : "inelastic"}</small>
              </div>
              <div className="card">
                <span>R²</span>
                <strong>{report.r_squared.toFixed(4)}</strong>
                <small>{report.n_observations} observations</small>
              </div>
              <div className="card">
                <span>Mean price</span>
                <strong>{report.mean_price.toFixed(2)}</strong>
                <small>
                  range {report.min_price.toFixed(1)}–{report.max_price.toFixed(1)}
                </small>
              </div>
              <div className="card">
                <span>Revenue max price</span>
                <strong>
                  {report.revenue_maximizing_price?.toFixed(2) ?? "unbounded"}
                </strong>
                <small>{report.method}</small>
              </div>
            </div>
          ) : (
            <p className="muted">Run a fit to populate the report.</p>
          )}
        </div>
      </div>

      <div className="panel-grid">
        <div className="panel">
          <h2>Demand points and fit</h2>
          <Plot
            data={[
              {
                x: points.map((p) => p.price),
                y: points.map((p) => p.quantity),
                type: "scatter",
                mode: "markers",
                name: "Observed",
                marker: { color: "#38bdf8", size: 9 },
              },
              ...fittedCurve,
            ]}
            layout={{
              xaxis: { title: { text: "Price" } },
              yaxis: { title: { text: "Quantity" } },
            }}
          />
        </div>
        <div className="panel">
          <h2>Revenue curve</h2>
          <Plot
            data={revenueCurve}
            layout={{
              xaxis: { title: { text: "Price" } },
              yaxis: { title: { text: "Revenue" } },
            }}
          />
        </div>
      </div>
    </section>
  );
}
