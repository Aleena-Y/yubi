import type {
  CurveSnapshot,
  ElasticityReport,
  ExplainResult,
  InstrumentInput,
  NSSCurveParams,
  PricingResult,
} from "./types";

const BASE = import.meta.env.VITE_API_URL ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const message =
      (body as { message?: string; detail?: string }).message ??
      (body as { detail?: string }).detail ??
      response.statusText;
    throw new Error(`${response.status}: ${message}`);
  }
  return (await response.json()) as T;
}

const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  health: () => request<{ status: string; backend: string; version: string }>("/api/v1/health"),

  zeroRates: (curve: NSSCurveParams, maturities: number[]) =>
    post<{
      maturities: number[];
      zero_rates_pct: number[];
      discount_factors: number[];
    }>("/api/v1/curves/zero-rates", { curve, maturities }),

  curveDates: () => request<{ dates: string[] }>("/api/v1/curves/dates"),

  curveSnapshot: (date: string) => request<CurveSnapshot>(`/api/v1/curves/${date}`),

  price: (instrument: InstrumentInput, settlement: string, curve: NSSCurveParams) =>
    post<PricingResult>("/api/v1/price", {
      instrument,
      settlement_date: settlement,
      curve,
    }),

  explain: (instrument: InstrumentInput, settlement: string, curve: NSSCurveParams) =>
    post<ExplainResult>("/api/v1/price/explain", {
      instrument,
      settlement_date: settlement,
      curve,
    }),

  priceBatch: (instruments: InstrumentInput[], settlement: string, curve: NSSCurveParams) =>
    post<{ count: number; results: PricingResult[] }>("/api/v1/price/batch", {
      instruments,
      settlement_date: settlement,
      curve,
    }),

  demandFit: (points: { price: number; quantity: number; weight?: number; label?: string }[]) =>
    post<ElasticityReport>("/api/v1/demand/fit", { points }),

  demandFromMarket: () => request<ElasticityReport>("/api/v1/demand/elasticity"),
};
