"""Price elasticity of demand estimators."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from bond_engine.demand.elasticity import (
    DemandPoint,
    aggregate_observations,
    analyze_market_observations,
    arc_elasticity,
    fit_linear_demand,
    fit_log_log_elasticity,
    simulate_demand_scenarios,
)
from bond_engine.exceptions import ValidationError


def test_arc_elasticity_known_value() -> None:
    # 20% quantity drop for a 10% price rise (midpoint method).
    value = arc_elasticity(100.0, 1000.0, 110.0, 800.0)
    assert value < 0
    assert value == pytest.approx(((800 - 1000) / 900) / ((110 - 100) / 105))


def test_arc_elasticity_validation() -> None:
    with pytest.raises(ValidationError):
        arc_elasticity(0.0, 1, 10, 2)
    with pytest.raises(ValidationError):
        arc_elasticity(10, 1, 10, 2)
    with pytest.raises(ValidationError):
        arc_elasticity(10, -1, 12, 2)


def test_log_log_recovers_elasticity() -> None:
    points = simulate_demand_scenarios(100.0, 500.0, -1.7)
    report = fit_log_log_elasticity(points)
    assert report.elasticity == pytest.approx(-1.7, rel=1e-12)
    assert report.r_squared == pytest.approx(1.0)
    assert report.is_elastic
    assert report.n_observations == len(points)


def test_weighted_log_log_regression() -> None:
    points = [
        DemandPoint(price=100, quantity=100, weight=3.0),
        DemandPoint(price=110, quantity=80, weight=3.0),
        DemandPoint(price=121, quantity=64, weight=3.0),
    ]
    report = fit_log_log_elasticity(points)
    assert report.elasticity < 0
    assert report.mean_price > 0


def test_linear_demand_fit() -> None:
    points = [DemandPoint(price=p, quantity=1000 - 5 * p) for p in (80, 90, 100, 110)]
    intercept, slope = fit_linear_demand(points)
    assert intercept == pytest.approx(1000)
    assert slope == pytest.approx(-5)


def test_aggregate_observations() -> None:
    @dataclass
    class Obs:
        isin: str
        platform: str
        volume_cr: float
        wtd_avg_price: float | None

    observations = [
        Obs("IN0020230085", "ALL", 10, 100.0),
        Obs("IN0020230085", "ALL", 30, 102.0),
        Obs("IN0020230006", "ALL", 5, 98.0),
        Obs("IN0020230006", "ALL", 5, None),
    ]
    points = {p.label: p for p in aggregate_observations(observations)}
    assert points["IN0020230085"].quantity == 40
    assert points["IN0020230085"].price == pytest.approx((10 * 100 + 30 * 102) / 40)
    assert points["IN0020230006"].quantity == 5


def test_analyze_market_observations_needs_positive_quantities() -> None:
    @dataclass
    class Obs:
        isin: str
        platform: str
        volume_cr: float
        wtd_avg_price: float | None

    observations = [
        Obs("AAA", "ALL", 1, 100.0),
        Obs("BBB", "ALL", 1, 101.0),
    ]
    report = analyze_market_observations(observations)
    assert report.n_observations == 2


def test_simulated_quantities_fall_when_price_rises() -> None:
    points = simulate_demand_scenarios(100.0, 1000.0, -1.2)
    ordered = sorted(points, key=lambda p: p.price)
    assert all(a.quantity >= b.quantity for a, b in zip(ordered, ordered[1:]))


def test_simulation_validation() -> None:
    with pytest.raises(ValidationError):
        simulate_demand_scenarios(0.0, 10.0, -1.0)
    with pytest.raises(ValidationError):
        simulate_demand_scenarios(100.0, 10.0, 1.0)


def test_log_log_requires_variation() -> None:
    with pytest.raises(ValidationError):
        fit_log_log_elasticity([DemandPoint(100, 10), DemandPoint(100, 20)])
