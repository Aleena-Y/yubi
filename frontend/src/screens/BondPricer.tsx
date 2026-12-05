import { useMemo, useState } from "react";
import Plot from "../Plot";
import { api } from "../api";
import type { ExplainResult, InstrumentInput, NSSCurveParams, PricingResult } from "../types";

const DEFAULT_CURVE: NSSCurveParams = {
  beta0: 7.4683,
  beta1: -1.9505,
  beta2: 4.1793,
  beta3: 2.8341,
  tau1: 17.8794,
  tau2: 2.0894,
  curve_date: "2026-12-04",
};

const DEFAULT_INSTRUMENT: InstrumentInput = {
  isin: "IN0020230085",
  name: "7.18% GOI 2033",
  instrument_type: "FIXED_RATE_GSEC",
  coupon_rate: 0.0718,
  issue_date: "2023-08-14",
  maturity_date: "2033-08-14",
  coupon_frequency: 2,
  day_count_convention: "30/360_BOND_BASIS",
  currency: "INR",
};

const pct = (v: number | null | undefined, digits = 4) =>
  v === null || v === undefined ? "–" : `${(v * 100).toFixed(digits)}%`;
const num = (v: number | null | undefined, digits = 4) =>
  v === null || v === undefined ? "–" : v.toFixed(digits);

export default function BondPricer() {
  const [instrument, setInstrument] = useState<InstrumentInput>(DEFAULT_INSTRUMENT);
  const [settlement, setSettlement] = useState("2026-12-04");
  const [curve, setCurve] = useState<NSSCurveParams>(DEFAULT_CURVE);
  const [result, setResult] = useState<PricingResult | null>(null);
  const [explain, setExplain] = useState<ExplainResult | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async () => {
    setLoading(true);
    setError("");
    try {
      const [priced, breakdown] = await Promise.all([
        api.price(instrument, settlement, curve),
        api.explain(instrument, settlement, curve),
      ]);
      setResult(priced);
      setExplain(breakdown);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const pvByYear = useMemo(() => {
    if (!explain) return { x: [], y: [] };
    const buckets = new Map<string, number>();
    for (const flow of explain.cashflows) {
      const year = flow.payment_date.slice(0, 4);
      buckets.set(year, (buckets.get(year) ?? 0) + flow.present_value);
    }
    return { x: [...buckets.keys()], y: [...buckets.values()] };
  }, [explain]);

  const set = <K extends keyof InstrumentInput>(key: K, value: InstrumentInput[K]) =>
    setInstrument((i) => ({ ...i, [key]: value }));

  return (
    <section>
      <header className="page-head">
        <div>
          <h1>Bond Pricer</h1>
          <p>Clean/dirty price, accrued interest, YTM, duration, convexity and DV01.</p>
        </div>
      </header>

      {error && <div className="alert">{error}</div>}

      <div className="panel-grid">
        <div className="panel">
          <h2>Term sheet</h2>
          <div className="form-grid">
            <label className="field">
              <span>ISIN</span>
              <input value={instrument.isin} onChange={(e) => set("isin", e.target.value)} />
            </label>
            <label className="field">
              <span>Name</span>
              <input value={instrument.name} onChange={(e) => set("name", e.target.value)} />
            </label>
            <label className="field">
              <span>Coupon (%)</span>
              <input
                type="number"
                step="0.01"
                value={(instrument.coupon_rate * 100).toFixed(2)}
                onChange={(e) => set("coupon_rate", Number(e.target.value) / 100)}
              />
            </label>
            <label className="field">
              <span>Frequency</span>
              <select
                value={instrument.coupon_frequency}
                onChange={(e) => set("coupon_frequency", Number(e.target.value))}
              >
                <option value={1}>Annual</option>
                <option value={2}>Semi-annual</option>
                <option value={4}>Quarterly</option>
                <option value={0}>Zero coupon</option>
              </select>
            </label>
            <label className="field">
              <span>Issue date</span>
              <input
                type="date"
                value={instrument.issue_date ?? ""}
                onChange={(e) => set("issue_date", e.target.value || null)}
              />
            </label>
            <label className="field">
              <span>Maturity date</span>
              <input
                type="date"
                value={instrument.maturity_date}
                onChange={(e) => set("maturity_date", e.target.value)}
              />
            </label>
            <label className="field">
              <span>Settlement</span>
              <input type="date" value={settlement} onChange={(e) => setSettlement(e.target.value)} />
            </label>
            <label className="field">
              <span>Day count</span>
              <select
                value={instrument.day_count_convention}
                onChange={(e) => set("day_count_convention", e.target.value)}
              >
                <option value="30/360_BOND_BASIS">30/360 Bond Basis</option>
                <option value="30E/360">30E/360</option>
                <option value="ACT/ACT_ISMA">ACT/ACT ISMA</option>
                <option value="ACT/365F">ACT/365F</option>
                <option value="ACT/360">ACT/360</option>
              </select>
            </label>
          </div>
        </div>

        <div className="panel">
          <h2>Curve (CCIL %)</h2>
          <div className="param-grid">
            {(["beta0", "beta1", "beta2", "beta3", "tau1", "tau2"] as const).map((key) => (
              <label className="field" key={key}>
                <span>{key}</span>
                <input
                  type="number"
                  step="0.0001"
                  value={curve[key]}
                  onChange={(e) => setCurve((c) => ({ ...c, [key]: Number(e.target.value) }))}
                />
              </label>
            ))}
          </div>
          <button className="primary" onClick={submit} disabled={loading}>
            {loading ? "Pricing…" : "Price bond"}
          </button>
        </div>
      </div>

      {result && (
        <>
          <div className="cards">
            <div className="card">
              <span>Clean price</span>
              <strong>{num(result.clean_price)}</strong>
              <small>per 100 face</small>
            </div>
            <div className="card">
              <span>Dirty price</span>
              <strong>{num(result.dirty_price)}</strong>
              <small>incl. accrued</small>
            </div>
            <div className="card">
              <span>Accrued interest</span>
              <strong>{num(result.accrued_interest)}</strong>
              <small>{result.cashflow_count} cash flows</small>
            </div>
            <div className="card accent">
              <span>YTM</span>
              <strong>{pct(result.ytm)}</strong>
              <small>semi-annual street</small>
            </div>
            <div className="card">
              <span>Modified duration</span>
              <strong>{num(result.modified_duration, 3)}</strong>
              <small>Macaulay {num(result.macaulay_duration, 3)}</small>
            </div>
            <div className="card">
              <span>Convexity</span>
              <strong>{num(result.convexity, 2)}</strong>
              <small>DV01 {num(result.dv01, 4)}</small>
            </div>
          </div>

          {explain && (
            <div className="panel-grid">
              <div className="panel">
                <h2>Present value by payment year</h2>
                <Plot
                  data={[
                    {
                      x: pvByYear.x,
                      y: pvByYear.y,
                      type: "bar",
                      marker: { color: "#38bdf8" },
                      name: "PV",
                    },
                  ]}
                  layout={{
                    xaxis: { title: { text: "Payment year" } },
                    yaxis: { title: { text: "PV" } },
                  }}
                />
              </div>
              <div className="panel">
                <h2>Cash-flow breakdown</h2>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Payment</th>
                        <th>Coupon</th>
                        <th>Redemption</th>
                        <th>Years</th>
                        <th>DF</th>
                        <th>PV</th>
                      </tr>
                    </thead>
                    <tbody>
                      {explain.cashflows.map((flow) => (
                        <tr key={`${flow.period_index}-${flow.payment_date}`}>
                          <td>{flow.payment_date}</td>
                          <td>{flow.coupon_amount.toFixed(4)}</td>
                          <td>{flow.redemption_amount.toFixed(2)}</td>
                          <td>{flow.years.toFixed(3)}</td>
                          <td>{flow.discount_factor.toFixed(6)}</td>
                          <td>{flow.present_value.toFixed(4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
