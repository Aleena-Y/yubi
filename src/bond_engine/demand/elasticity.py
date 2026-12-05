"""Price elasticity of demand estimation.

Two estimators are provided:

* **Arc elasticity** for a discrete price move:
  ``((q2-q1)/((q2+q1)/2)) / ((p2-p1)/((p1+p2)/2))``.
* **Log-log OLS** (weighted): ``ln q = a + e ln p`` so the slope ``e`` is the
  constant elasticity.  Elastic demand satisfies ``e < -1``.

Market observations are aggregated per ISIN (volume-weighted price) before
fitting.  Scenario simulation generates deterministic price/quantity points
from a known elasticity for dashboard what-if analysis and for recovering the
parameter in evaluation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from bond_engine.exceptions import ValidationError


@dataclass(frozen=True)
class DemandPoint:
    price: float
    quantity: float
    weight: float = 1.0
    label: str = ""


@dataclass(frozen=True)
class ElasticityReport:
    elasticity: float
    intercept: float
    r_squared: float
    n_observations: int
    mean_price: float
    mean_quantity: float
    min_price: float
    max_price: float
    revenue_maximizing_price: float | None
    method: str
    is_elastic: bool

    def to_dict(self) -> dict:
        return {
            "elasticity": self.elasticity,
            "intercept": self.intercept,
            "r_squared": self.r_squared,
            "n_observations": self.n_observations,
            "mean_price": self.mean_price,
            "mean_quantity": self.mean_quantity,
            "min_price": self.min_price,
            "max_price": self.max_price,
            "revenue_maximizing_price": self.revenue_maximizing_price,
            "method": self.method,
            "is_elastic": self.is_elastic,
        }


def arc_elasticity(p1: float, q1: float, p2: float, q2: float) -> float:
    """Midpoint (arc) price elasticity between two observations."""
    if p1 <= 0 or p2 <= 0:
        raise ValidationError("Prices must be positive for elasticity")
    if q1 < 0 or q2 < 0:
        raise ValidationError("Quantities must be non-negative")
    dq = (q2 - q1) / ((q2 + q1) / 2) if (q2 + q1) else 0.0
    dp = (p2 - p1) / ((p1 + p2) / 2)
    if dp == 0:
        raise ValidationError("Cannot compute elasticity for identical prices")
    return dq / dp


def _validate_points(points: list[DemandPoint]) -> None:
    if len(points) < 2:
        raise ValidationError("At least two demand observations are required")
    for p in points:
        if not (math.isfinite(p.price) and p.price > 0):
            raise ValidationError(f"Price must be finite and positive, got {p.price}")
        if not (math.isfinite(p.quantity) and p.quantity >= 0):
            raise ValidationError(f"Quantity must be finite and non-negative, got {p.quantity}")
        if p.weight <= 0:
            raise ValidationError(f"Weight must be positive, got {p.weight}")


def fit_log_log_elasticity(points: list[DemandPoint]) -> ElasticityReport:
    """Weighted OLS of ln(quantity) on ln(price); slope is the elasticity."""
    _validate_points(points)
    usable = [p for p in points if p.quantity > 0]
    if len(usable) < 2:
        raise ValidationError("At least two observations with positive quantity are required")
    xs = [math.log(p.price) for p in usable]
    ys = [math.log(p.quantity) for p in usable]
    ws = [p.weight for p in usable]
    wsum = math.fsum(ws)
    x_bar = math.fsum(w * x for w, x in zip(ws, xs)) / wsum
    y_bar = math.fsum(w * y for w, y in zip(ws, ys)) / wsum
    sxx = math.fsum(w * (x - x_bar) ** 2 for w, x in zip(ws, xs))
    if sxx == 0:
        raise ValidationError("Prices have zero variance; elasticity is unidentified")
    sxy = math.fsum(w * (x - x_bar) * (y - y_bar) for w, x, y in zip(ws, xs, ys))
    slope = sxy / sxx
    intercept = y_bar - slope * x_bar
    ss_res = math.fsum(w * (y - (intercept + slope * x)) ** 2 for w, x, y in zip(ws, xs, ys))
    ss_tot = math.fsum(w * (y - y_bar) ** 2 for w, y in zip(ws, ys))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    prices = [p.price for p in usable]
    return ElasticityReport(
        elasticity=slope,
        intercept=intercept,
        r_squared=r_squared,
        n_observations=len(usable),
        mean_price=math.exp(x_bar),
        mean_quantity=math.exp(y_bar),
        min_price=min(prices),
        max_price=max(prices),
        revenue_maximizing_price=None,
        method="log_log_ols",
        is_elastic=slope < -1.0,
    )


def fit_linear_demand(points: list[DemandPoint]) -> tuple[float, float]:
    """Weighted OLS fit of ``q = a + b p``; returns ``(a, b)``."""
    _validate_points(points)
    ws = [p.weight for p in points]
    wsum = math.fsum(ws)
    p_bar = math.fsum(w * p.price for w, p in zip(ws, points)) / wsum
    q_bar = math.fsum(w * p.quantity for w, p in zip(ws, points)) / wsum
    sxx = math.fsum(w * (p.price - p_bar) ** 2 for w, p in zip(ws, points))
    if sxx == 0:
        raise ValidationError("Prices have zero variance; demand slope is unidentified")
    sxy = math.fsum(w * (p.price - p_bar) * (p.quantity - q_bar) for w, p in zip(ws, points))
    slope = sxy / sxx
    intercept = q_bar - slope * p_bar
    return intercept, slope


def aggregate_observations(observations) -> list[DemandPoint]:
    """Aggregate market observations per ISIN into demand points.

    ``observations`` is an iterable of objects exposing ``isin``, ``platform``,
    ``volume_cr`` and ``wtd_avg_price`` (see ``MarketPriceObservation``).
    Aggregate platform rows only when present, else sum all rows.
    """
    grouped: dict[str, dict[str, float]] = {}
    for obs in observations:
        price = getattr(obs, "wtd_avg_price", None)
        volume = getattr(obs, "volume_cr", 0.0) or 0.0
        if price is None or price <= 0:
            continue
        bucket = grouped.setdefault(obs.isin, {"volume": 0.0, "notional": 0.0})
        bucket["volume"] += volume
        bucket["notional"] += volume * price
    points = []
    for isin, bucket in grouped.items():
        if bucket["volume"] > 0:
            points.append(
                DemandPoint(
                    price=bucket["notional"] / bucket["volume"],
                    quantity=bucket["volume"],
                    label=isin,
                )
            )
        else:
            points.append(DemandPoint(price=bucket["notional"] or 1.0, quantity=0.0, label=isin))
    return points


def analyze_market_observations(observations) -> ElasticityReport:
    """Estimate elasticity from ingested market price/volume observations."""
    points = aggregate_observations(observations)
    return fit_log_log_elasticity(points)


def simulate_demand_scenarios(
    reference_price: float,
    reference_quantity: float,
    elasticity: float,
    *,
    price_shocks: tuple[float, ...] = (-0.10, -0.05, -0.02, 0.0, 0.02, 0.05, 0.10),
    scenario_label: str = "SYNTHETIC",
) -> list[DemandPoint]:
    """Deterministic constant-elasticity demand scenarios around a reference."""
    if reference_price <= 0 or reference_quantity <= 0:
        raise ValidationError("Reference price and quantity must be positive")
    if elasticity >= 0:
        raise ValidationError("Demand elasticity must be negative")
    points = []
    for shock in price_shocks:
        price = reference_price * (1.0 + shock)
        quantity = reference_quantity * (price / reference_price) ** elasticity
        points.append(
            DemandPoint(
                price=price,
                quantity=quantity,
                label=f"{scenario_label}:{shock:+.0%}",
            )
        )
    return points
