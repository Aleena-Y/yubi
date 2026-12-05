# Methodology

## NSS zero-coupon curve

The Nelson-Siegel-Svensson zero rate, continuously compounded:

```
z(t) = b0 + b1·L(t/τ1) + b2·(L(t/τ1) − e^(−t/τ1)) + b3·(L(t/τ2) − e^(−t/τ2))
L(x) = (1 − e^(−x)) / x
```

`L` is evaluated as `−expm1(−x)/x` to avoid cancellation at short maturities.
CCIL publishes rates in percent; `NSSCurve.from_percent_params` converts them
to decimals while taus stay in years.  Discount factors are `exp(−z(t)·t)`.
At `t = 0` the curve equals `b0 + b1`, matching the published overnight rate.

## Day counts

| Convention | Formula |
| --- | --- |
| 30/360 Bond Basis | US rule: `d1=min(d1,30)`; if `d2=31 and d1≥30` then `d2=30` |
| 30E/360 | `d1=min(d1,30)`, `d2=min(d2,30)` |
| ACT/365F, ACT/360 | actual days / 365 or 360 |
| ACT/ACT ISMA | segment days divided by reference coupon period, weighted by frequency |

Coupon accrual uses the instrument's convention over the current coupon
period; the curve discounts with ACT/365F.

## Schedules

Coupon boundaries are anchored on maturity and stepped backwards (or forward
from `first_coupon_date`), preserving month-end and clamping otherwise.  Front
and back stubs are supported, as are explicit coupon dates and a penultimate
coupon date.  Accrual dates are unadjusted; payment dates are shifted by the
business-day convention against the RBI calendar (weekends plus a
data-driven holiday set).

## Pricing

For settlement `s` and cash flows `(tᵢ, CFᵢ)` (ACT/365F years):

```
dirty = Σ CFᵢ · DF(tᵢ)
AI    = period coupon · dcf(period_start, s) / dcf(period_start, period_end)
clean = dirty − AI
```

Zero-coupon instruments have `AI = 0`.

## Yield and risk

Street convention with frequency `f`:

```
P(y) = Σ CFᵢ · (1 + y/f)^(−f·tᵢ)
```

YTM solves `P(y) = dirty` with Newton's method (analytic derivative) and
Brent's method as a safeguarded fallback.

```
Macaulay   = Σ tᵢ·wᵢ,          wᵢ = PVᵢ / dirty
Modified   = Macaulay / (1 + y/f)
Convexity  = Σ tᵢ(tᵢ + 1/f)·wᵢ / (1 + y/f)²
DV01       = Modified · dirty · 1e−4
```

## Price elasticity of demand

Arc elasticity uses the midpoint formula.  Log-log OLS regresses
`ln q = a + e·ln p` with optional weights; `e < −1` is elastic.  Synthetic
scenarios use constant elasticity `q = q₀(p/p₀)^e`.  Cross-sectional market
data is aggregated per ISIN (volume-weighted price) and is descriptive only:
price levels embed coupon and maturity differences, so the estimate is not a
causal elasticity.

## Assumptions and limitations

- Settlement is the valuation date; no T+1 settlement lag is applied.
- Coupons are discounted from payment date (no ex-coupon adjustment).
- The RBI holiday set is data-driven; add `data/reference/rbi_holidays.csv`
  for the full annual calendar.
- NSS parameters are taken as published by CCIL; the engine does not refit
  the curve.
- YTM uses ACT/365F exponents rather than exact coupon fractions, matching
  common Indian market practice.
