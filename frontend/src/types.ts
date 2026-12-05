export interface NSSCurveParams {
  beta0: number;
  beta1: number;
  beta2: number;
  beta3: number;
  tau1: number;
  tau2: number;
  curve_date?: string | null;
  curve_name?: string;
}

export interface InstrumentInput {
  isin: string;
  name: string;
  instrument_type: string;
  coupon_rate: number;
  issue_date: string | null;
  maturity_date: string;
  coupon_frequency: number;
  day_count_convention: string;
  currency: string;
}

export interface PricingResult {
  isin: string;
  settlement_date: string;
  clean_price: number;
  dirty_price: number;
  accrued_interest: number;
  ytm: number | null;
  current_yield: number | null;
  macaulay_duration: number | null;
  modified_duration: number | null;
  convexity: number | null;
  dv01: number | null;
  cashflow_count: number;
  currency: string;
  curve_name: string | null;
  curve_date: string | null;
  backend: string;
}

export interface CashFlowRow {
  period_index: number;
  accrual_start: string;
  accrual_end: string;
  payment_date: string;
  coupon_amount: number;
  redemption_amount: number;
  total_amount: number;
  years: number;
  discount_factor: number;
  zero_rate: number;
  present_value: number;
  weight: number;
}

export interface ExplainResult {
  instrument: Record<string, unknown>;
  settlement_date: string;
  curve: Record<string, unknown>;
  summary: Record<string, number>;
  cashflows: CashFlowRow[];
}

export interface CurveSnapshot {
  snapshot: {
    curve_date: string;
    curve_name: string;
    version: number;
    beta0: number;
    beta1: number;
    beta2: number;
    beta3: number;
    tau1: number;
    tau2: number;
  };
  published_zero_rates: { maturity_years: number; zero_rate_pct: number }[];
}

export interface ElasticityReport {
  elasticity: number;
  intercept: number;
  r_squared: number;
  n_observations: number;
  mean_price: number;
  mean_quantity: number;
  min_price: number;
  max_price: number;
  revenue_maximizing_price: number | null;
  method: string;
  is_elastic: boolean;
}
