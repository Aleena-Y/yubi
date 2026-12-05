import { useMemo, useState } from "react";
import Plot from "../Plot";
import { api } from "../api";
import type { InstrumentInput, NSSCurveParams, PricingResult } from "../types";

const CURVE: NSSCurveParams = {
  beta0: 7.4683,
  beta1: -1.9505,
  beta2: 4.1793,
  beta3: 2.8341,
  tau1: 17.8794,
  tau2: 2.0894,
  curve_date: "2026-12-04",
};

const SAMPLE: InstrumentInput[] = [
  {
    isin: "IN0020230085",
    name: "7.18% GOI 2033",
    instrument_type: "FIXED_RATE_GSEC",
    coupon_rate: 0.0718,
    issue_date: "2023-08-14",
    maturity_date: "2033-08-14",
    coupon_frequency: 2,
    day_count_convention: "30/360_BOND_BASIS",
    currency: "INR",
  },
  {
    isin: "IN0020230085",
    name: "7.18% GOI 2033 (alt)",
    instrument_type: "FIXED_RATE_GSEC",
    coupon_rate: 0.0718,
    issue_date: "2023-08-14",
    maturity_date: "2031-03-12",
    coupon_frequency: 2,
    day_count_convention: "30/360_BOND_BASIS",
    currency: "INR",
  },
  {
    isin: "IN0020230085",
    name: "Zero coupon 2027",
    instrument_type: "ZERO_COUPON_TBILL",
    coupon_rate: 0.0,
    issue_date: "2026-06-01",
    maturity_date: "2027-06-01",
    coupon_frequency: 0,
    day_count_convention: "ACT/365F",
    currency: "INR",
  },
];

export default function BatchLab() {
  const [payload, setPayload] = useState(JSON.stringify(SAMPLE, null, 2));
  const [settlement, setSettlement] = useState("2026-12-04");
  const [results, setResults] = useState<PricingResult[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const run = async () => {
    setLoading(true);
    setError("");
    try {
      const instruments = JSON.parse(payload) as InstrumentInput[];
      const response = await api.priceBatch(instruments, settlement, CURVE);
      setResults(response.results);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const histogram = useMemo(() => {
    const yields = results
      .map((r) => r.ytm)
      .filter((v): v is number => v !== null)
      .map((v) => v * 100);
    return [{ x: yields, type: "histogram", marker: { color: "#a78bfa" }, name: "YTM" }];
  }, [results]);

  const downloadCsv = () => {
    const header = "isin,clean_price,dirty_price,accrued,ytm,modified_duration,convexity,dv01";
    const rows = results.map((r) =>
      [
        r.isin,
        r.clean_price,
        r.dirty_price,
        r.accrued_interest,
        r.ytm,
        r.modified_duration,
        r.convexity,
        r.dv01,
      ].join(","),
    );
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `batch_pricing_${settlement}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section>
      <header className="page-head">
        <div>
          <h1>Batch Lab</h1>
          <p>Price a portfolio on one curve through the Rust CSR batch kernel.</p>
        </div>
        <button className="ghost" onClick={downloadCsv} disabled={results.length === 0}>
          Export CSV
        </button>
      </header>

      {error && <div className="alert">{error}</div>}

      <div className="panel-grid">
        <div className="panel">
          <h2>Instruments (JSON)</h2>
          <label className="field">
            <span>Settlement</span>
            <input type="date" value={settlement} onChange={(e) => setSettlement(e.target.value)} />
          </label>
          <textarea rows={16} value={payload} onChange={(e) => setPayload(e.target.value)} />
          <button className="primary" onClick={run} disabled={loading}>
            {loading ? "Pricing…" : "Run batch"}
          </button>
        </div>
        <div className="panel">
          <h2>Yield distribution</h2>
          <Plot data={histogram} layout={{ xaxis: { title: { text: "YTM (%)" } }, yaxis: { title: { text: "Count" } } }} />
          <h2>Results</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ISIN</th>
                  <th>Clean</th>
                  <th>Dirty</th>
                  <th>AI</th>
                  <th>YTM</th>
                  <th>Mod. dur</th>
                  <th>Convexity</th>
                </tr>
              </thead>
              <tbody>
                {results.map((r, idx) => (
                  <tr key={`${r.isin}-${idx}`}>
                    <td>{r.isin}</td>
                    <td>{r.clean_price.toFixed(4)}</td>
                    <td>{r.dirty_price.toFixed(4)}</td>
                    <td>{r.accrued_interest.toFixed(4)}</td>
                    <td>{r.ytm === null ? "–" : `${(r.ytm * 100).toFixed(4)}%`}</td>
                    <td>{r.modified_duration?.toFixed(3) ?? "–"}</td>
                    <td>{r.convexity?.toFixed(2) ?? "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}
