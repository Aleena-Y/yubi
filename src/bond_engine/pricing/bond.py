"""Deterministic bond pricing, yield solving and risk analytics.

Conventions
-----------
* Curve discounting uses ACT/365F year fractions from settlement to each
  payment date and continuous compounding through the NSS discount curve.
* Accrued interest is the period coupon prorated by the instrument's own
  day-count convention over the current coupon period.
* Yield-to-maturity uses street convention: semiannual (or coupon-frequency)
  compounding, ``DF = (1 + y/f)^(-f t)`` with ACT/365F ``t``, solved against
  the dirty price.
* Macaulay/modified duration, convexity and DV01 are derived analytically
  from the same yield function, never by finite differences in production
  code (tests do use finite differences as invariants).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields
from datetime import date

from scipy.optimize import brentq

from bond_engine import rust_backend
from bond_engine.curves.discount import DiscountCurve
from bond_engine.daycount.conventions import day_count_fraction, days_between
from bond_engine.exceptions import NumericalConvergenceError, ValidationError
from bond_engine.instruments.models import BondInstrument
from bond_engine.schedule.generator import CashFlow, current_period, generate_schedule


@dataclass(frozen=True)
class PricingResult:
    isin: str
    settlement_date: date
    clean_price: float
    dirty_price: float
    accrued_interest: float
    ytm: float | None
    current_yield: float | None
    macaulay_duration: float | None
    modified_duration: float | None
    convexity: float | None
    dv01: float | None
    cashflow_count: int
    currency: str = "INR"
    curve_name: str | None = None
    curve_date: date | None = None
    backend: str = "python"

    def to_dict(self) -> dict:
        out = {}
        for f in fields(self):
            value = getattr(self, f.name)
            out[f.name] = value.isoformat() if isinstance(value, date) else value
        return out


def _freq(instrument: BondInstrument) -> int:
    return max(1, int(instrument.coupon_frequency.value))


def _flows_from(instrument: BondInstrument, settlement: date) -> list[CashFlow]:
    return [
        f
        for f in generate_schedule(instrument, from_date=settlement)
        if f.payment_date > settlement and f.total_amount != 0.0
    ]


def _curve_times(flows: list[CashFlow], settlement: date) -> list[float]:
    return [days_between(settlement, f.payment_date) / 365.0 for f in flows]


def accrued_interest(
    instrument: BondInstrument,
    settlement: date,
    schedule: list[CashFlow] | None = None,
) -> float:
    """Accrued coupon interest at settlement, per face value."""
    if instrument.is_zero_coupon:
        return 0.0
    if settlement < (instrument.issue_date or date.min):
        raise ValidationError(
            f"Settlement {settlement} precedes issue date {instrument.issue_date}"
        )
    if settlement >= instrument.maturity_date:
        raise ValidationError(
            f"Settlement {settlement} must be before maturity {instrument.maturity_date}"
        )
    if schedule is None:
        schedule = generate_schedule(instrument, from_date=settlement)
    period = current_period(schedule, settlement)
    if period is None:
        return 0.0
    elapsed = day_count_fraction(
        period.accrual_start,
        settlement,
        instrument.day_count_convention,
        period_start=period.accrual_start,
        period_end=period.accrual_end,
        frequency=_freq(instrument),
    )
    total = day_count_fraction(
        period.accrual_start,
        period.accrual_end,
        instrument.day_count_convention,
        period_start=period.accrual_start,
        period_end=period.accrual_end,
        frequency=_freq(instrument),
    )
    if total <= 0:
        return 0.0
    return period.coupon_amount * (elapsed / total)


def _dirty_from_curve(
    flows: list[CashFlow], settlement: date, curve: DiscountCurve
) -> tuple[float, str]:
    times = _curve_times(flows, settlement)
    amounts = [f.total_amount for f in flows]
    if curve.nss is not None and rust_backend.rust_available():
        n = curve.nss
        pv = rust_backend.cashflow_pv(
            times, amounts, (n.beta0, n.beta1, n.beta2, n.beta3, n.tau1, n.tau2)
        )
        return pv, rust_backend.backend_name()
    pv = math.fsum(a * curve.discount_factor(t) for t, a in zip(times, amounts))
    return pv, "python"


def _dirty_from_yield(
    flows: list[CashFlow], settlement: date, ytm: float, freq: int
) -> float:
    times = _curve_times(flows, settlement)
    base = 1.0 + ytm / freq
    if base <= 0:
        raise ValidationError(f"Yield {ytm} is below the compounding floor")
    return math.fsum(f.total_amount * base ** (-freq * t) for f, t in zip(flows, times))


def solve_ytm(
    instrument: BondInstrument,
    settlement: date,
    dirty_price: float,
    *,
    flows: list[CashFlow] | None = None,
    low: float = -0.999,
    high: float = 10.0,
) -> float:
    """Solve street-convention YTM from a dirty price.

    A safeguarded Newton iteration (analytic derivative) handles the common
    case in a handful of evaluations; Brent's bracketing method is the
    fallback when Newton leaves the admissible domain or stalls.
    """
    if flows is None:
        flows = _flows_from(instrument, settlement)
    if not flows:
        raise ValidationError("No future cash flows to solve a yield")
    freq = _freq(instrument)
    times = _curve_times(flows, settlement)
    amounts = [f.total_amount for f in flows]

    def objective(y: float) -> float:
        base = 1.0 + y / freq
        if base <= 0:
            return math.inf
        return math.fsum(a * base ** (-freq * t) for a, t in zip(amounts, times)) - dirty_price

    def derivative(y: float) -> float:
        base = 1.0 + y / freq
        if base <= 0:
            return -math.inf
        return math.fsum(
            -t * a * base ** (-freq * t - 1.0) for a, t in zip(amounts, times)
        )

    y = 0.07
    for _ in range(60):
        f_val = objective(y)
        if abs(f_val) < 1e-11:
            return y
        d_val = derivative(y)
        if d_val == 0 or not math.isfinite(d_val):
            break
        candidate = y - f_val / d_val
        if not (low < candidate < high):
            break
        if abs(candidate - y) < 1e-15:
            return candidate
        y = candidate

    f_low, f_high = objective(low), objective(high)
    if f_low * f_high > 0:
        raise NumericalConvergenceError(
            f"YTM not bracketed for dirty price {dirty_price}: "
            f"f({low})={f_low:.6f}, f({high})={f_high:.6f}"
        )
    return float(brentq(objective, low, high, xtol=1e-14, rtol=1e-14, maxiter=200))


def _analytics(
    flows: list[CashFlow], settlement: date, ytm: float, freq: int
) -> tuple[float, float, float, float]:
    times = _curve_times(flows, settlement)
    base = 1.0 + ytm / freq
    pvs = [f.total_amount * base ** (-freq * t) for f, t in zip(flows, times)]
    dirty = math.fsum(pvs)
    if dirty <= 0:
        raise ValidationError("Non-positive dirty price in analytics")
    weights = [pv / dirty for pv in pvs]
    macaulay = math.fsum(w * t for w, t in zip(weights, times))
    modified = macaulay / base
    convexity = math.fsum(w * t * (t + 1.0 / freq) for w, t in zip(weights, times)) / (
        base * base
    )
    dv01 = modified * dirty * 1e-4
    return macaulay, modified, convexity, dv01


def price_from_yield(
    instrument: BondInstrument,
    settlement: date,
    ytm: float,
    *,
    include_analytics: bool = True,
) -> PricingResult:
    """Price a bond from a yield (inverse of :func:`solve_ytm`)."""
    schedule = generate_schedule(instrument, from_date=settlement)
    flows = [
        f for f in schedule if f.payment_date > settlement and f.total_amount != 0.0
    ]
    if not flows:
        raise ValidationError("No future cash flows to price")
    freq = _freq(instrument)
    dirty = _dirty_from_yield(flows, settlement, ytm, freq)
    ai = accrued_interest(instrument, settlement, schedule=schedule)
    clean = dirty - ai
    macaulay = modified = convexity = dv01 = None
    if include_analytics:
        macaulay, modified, convexity, dv01 = _analytics(flows, settlement, ytm, freq)
    current_yield = None
    if clean > 0 and instrument.coupon_rate > 0:
        current_yield = instrument.coupon_rate * instrument.face_value / clean
    return PricingResult(
        isin=instrument.isin,
        settlement_date=settlement,
        clean_price=clean,
        dirty_price=dirty,
        accrued_interest=ai,
        ytm=ytm,
        current_yield=current_yield,
        macaulay_duration=macaulay,
        modified_duration=modified,
        convexity=convexity,
        dv01=dv01,
        cashflow_count=len(flows),
        currency=instrument.currency,
    )


def price_bond(
    instrument: BondInstrument, settlement: date, curve: DiscountCurve
) -> PricingResult:
    """Full price/YTM/risk result at a settlement date on a discount curve."""
    schedule = generate_schedule(instrument, from_date=settlement)
    flows = [
        f for f in schedule if f.payment_date > settlement and f.total_amount != 0.0
    ]
    if not flows:
        raise ValidationError(
            f"Instrument {instrument.isin} has no cash flows after {settlement}"
        )
    dirty, backend = _dirty_from_curve(flows, settlement, curve)
    ai = accrued_interest(instrument, settlement, schedule=schedule)
    clean = dirty - ai
    ytm = solve_ytm(instrument, settlement, dirty, flows=flows)
    freq = _freq(instrument)
    macaulay, modified, convexity, dv01 = _analytics(flows, settlement, ytm, freq)
    current_yield = None
    if clean > 0 and instrument.coupon_rate > 0:
        current_yield = instrument.coupon_rate * instrument.face_value / clean
    return PricingResult(
        isin=instrument.isin,
        settlement_date=settlement,
        clean_price=clean,
        dirty_price=dirty,
        accrued_interest=ai,
        ytm=ytm,
        current_yield=current_yield,
        macaulay_duration=macaulay,
        modified_duration=modified,
        convexity=convexity,
        dv01=dv01,
        cashflow_count=len(flows),
        currency=instrument.currency,
        curve_name=curve.curve_name,
        curve_date=curve.curve_date,
        backend=backend,
    )


def price_batch(
    instruments: list[BondInstrument], settlement: date, curve: DiscountCurve
) -> list[PricingResult]:
    """Price many bonds on one curve; NSS discounting is batched in Rust."""
    if not instruments:
        return []
    schedules = [generate_schedule(inst, from_date=settlement) for inst in instruments]
    all_flows = [
        [f for f in schedule if f.payment_date > settlement and f.total_amount != 0.0]
        for schedule in schedules
    ]
    if curve.nss is not None and rust_backend.rust_available():
        offsets = [0]
        flat_times: list[float] = []
        flat_amounts: list[float] = []
        for flows in all_flows:
            flat_times.extend(_curve_times(flows, settlement))
            flat_amounts.extend(f.total_amount for f in flows)
            offsets.append(len(flat_times))
        n = curve.nss
        params = (n.beta0, n.beta1, n.beta2, n.beta3, n.tau1, n.tau2)
        dirty_prices = rust_backend.batch_cashflow_pv(
            offsets, flat_times, flat_amounts, params
        )
        results = []
        for inst, flows, schedule, dirty in zip(
            instruments, all_flows, schedules, dirty_prices
        ):
            results.append(
                _assemble(inst, settlement, curve, flows, dirty, "rust", schedule)
            )
        return results
    return [price_bond(inst, settlement, curve) for inst in instruments]


def _assemble(
    instrument: BondInstrument,
    settlement: date,
    curve: DiscountCurve,
    flows: list[CashFlow],
    dirty: float,
    backend: str,
    schedule: list[CashFlow] | None = None,
) -> PricingResult:
    ai = accrued_interest(instrument, settlement, schedule=schedule)
    clean = dirty - ai
    ytm = solve_ytm(instrument, settlement, dirty, flows=flows)
    macaulay, modified, convexity, dv01 = _analytics(flows, settlement, ytm, _freq(instrument))
    current_yield = (
        instrument.coupon_rate * instrument.face_value / clean
        if clean > 0 and instrument.coupon_rate > 0
        else None
    )
    return PricingResult(
        isin=instrument.isin,
        settlement_date=settlement,
        clean_price=clean,
        dirty_price=dirty,
        accrued_interest=ai,
        ytm=ytm,
        current_yield=current_yield,
        macaulay_duration=macaulay,
        modified_duration=modified,
        convexity=convexity,
        dv01=dv01,
        cashflow_count=len(flows),
        currency=instrument.currency,
        curve_name=curve.curve_name,
        curve_date=curve.curve_date,
        backend=backend,
    )


def explain(
    instrument: BondInstrument, settlement: date, curve: DiscountCurve
) -> dict:
    """Auditable per-cash-flow pricing breakdown."""
    schedule = generate_schedule(instrument, from_date=settlement)
    flows = [
        f for f in schedule if f.payment_date > settlement and f.total_amount != 0.0
    ]
    if not flows:
        raise ValidationError("No future cash flows to explain")
    times = _curve_times(flows, settlement)
    rows = []
    for flow, t in zip(flows, times):
        df = curve.discount_factor(t)
        pv = flow.total_amount * df
        rows.append(
            {
                **flow.to_dict(),
                "years": t,
                "discount_factor": df,
                "zero_rate": curve.zero_rate(t),
                "present_value": pv,
            }
        )
    dirty = math.fsum(r["present_value"] for r in rows)
    for r in rows:
        r["weight"] = r["present_value"] / dirty
    ai = accrued_interest(instrument, settlement, schedule=schedule)
    ytm = solve_ytm(instrument, settlement, dirty, flows=flows)
    macaulay, modified, convexity, dv01 = _analytics(flows, settlement, ytm, _freq(instrument))
    return {
        "instrument": instrument.to_dict(),
        "settlement_date": settlement.isoformat(),
        "curve": {
            "curve_name": curve.curve_name,
            "curve_date": curve.curve_date.isoformat() if curve.curve_date else None,
            "zero_rate_at_settlement": curve.zero_rate(0.0),
            "backend": (
                "rust"
                if curve.nss is not None and rust_backend.rust_available()
                else "python"
            ),
        },
        "summary": {
            "dirty_price": dirty,
            "accrued_interest": ai,
            "clean_price": dirty - ai,
            "ytm": ytm,
            "macaulay_duration": macaulay,
            "modified_duration": modified,
            "convexity": convexity,
            "dv01": dv01,
            "cashflow_count": len(rows),
        },
        "cashflows": rows,
    }
