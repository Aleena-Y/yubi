"""NSS curve and discount-factor invariants."""

from __future__ import annotations

import math
from datetime import date

import pytest

from bond_engine import rust_backend
from bond_engine.curves.discount import DiscountCurve
from bond_engine.curves.nss import NSSCurve
from bond_engine.exceptions import ValidationError


def test_short_rate_equals_beta0_plus_beta1(nss_curve: NSSCurve) -> None:
    assert nss_curve.zero_rate(0.0) == pytest.approx(nss_curve.beta0 + nss_curve.beta1)
    assert nss_curve.zero_rate(-1.0) == pytest.approx(nss_curve.beta0 + nss_curve.beta1)


def test_long_rate_tends_to_beta0(nss_curve: NSSCurve) -> None:
    assert nss_curve.zero_rate(10_000.0) == pytest.approx(nss_curve.beta0, abs=1e-4)


def test_from_percent_scales_rates_not_taus() -> None:
    curve = NSSCurve.from_percent_params(7.0, -1.0, 2.0, 1.0, 5.0, 2.0)
    assert curve.beta0 == pytest.approx(0.07)
    assert curve.beta1 == pytest.approx(-0.01)
    assert curve.tau1 == 5.0


def test_discount_factors_are_positive_and_monotone(nss_curve: NSSCurve) -> None:
    dfs = [nss_curve.discount_factor(t) for t in [0.0, 0.5, 1, 2, 5, 10, 30]]
    assert dfs[0] == 1.0
    assert all(0 < df <= 1.0 for df in dfs)
    assert all(a >= b for a, b in zip(dfs, dfs[1:]))


def test_discount_factor_matches_zero_rate(nss_curve: NSSCurve) -> None:
    t = 7.3
    assert nss_curve.discount_factor(t) == pytest.approx(
        math.exp(-nss_curve.zero_rate(t) * t), rel=1e-15
    )


def test_short_maturity_is_numerically_stable(nss_curve: NSSCurve) -> None:
    tiny = nss_curve.zero_rate(1e-9)
    assert math.isfinite(tiny)
    assert tiny == pytest.approx(nss_curve.beta0 + nss_curve.beta1, abs=1e-6)


def test_forward_rate_is_finite(nss_curve: NSSCurve) -> None:
    for t in (0.25, 1.0, 5.0, 20.0):
        assert math.isfinite(nss_curve.instantaneous_forward(t))


@pytest.mark.parametrize("tau1,tau2", [(0.0, 2.0), (5.0, -1.0)])
def test_non_positive_tau_rejected(tau1: float, tau2: float) -> None:
    with pytest.raises(ValidationError):
        NSSCurve(0.07, -0.01, 0.02, 0.01, tau1, tau2)


def test_non_finite_parameter_rejected() -> None:
    with pytest.raises(ValidationError):
        NSSCurve(float("nan"), 0, 0, 0, 1, 1)


def test_zero_rate_curve_interpolation() -> None:
    curve = DiscountCurve.from_zero_rates([0.5, 1.0, 2.0], [0.06, 0.065, 0.07])
    assert curve.zero_rate(0.1) == pytest.approx(0.06)
    assert curve.zero_rate(1.5) == pytest.approx(0.0675)
    assert curve.zero_rate(10) == pytest.approx(0.07)
    assert curve.discount_factor(0.0) == 1.0


def test_zero_rate_curve_validation() -> None:
    with pytest.raises(ValidationError):
        DiscountCurve()
    with pytest.raises(ValidationError):
        DiscountCurve.from_zero_rates([1.0, 1.0], [0.06, 0.07])
    with pytest.raises(ValidationError):
        DiscountCurve.from_zero_rates([1.0, 2.0], [0.06, float("nan")])


def test_zero_rate_curve_sorts_knots() -> None:
    curve = DiscountCurve.from_zero_rates([1.0, 0.5], [0.06, 0.07])
    assert curve.times == (0.5, 1.0)
    assert curve.zero_rate(0.5) == pytest.approx(0.07)
    assert curve.zero_rate(1.0) == pytest.approx(0.06)


def test_rust_and_python_backends_agree(nss_curve: NSSCurve, monkeypatch) -> None:
    times = [0.0, 0.1, 0.5, 1, 2.5, 7, 15, 30]
    params = (
        nss_curve.beta0,
        nss_curve.beta1,
        nss_curve.beta2,
        nss_curve.beta3,
        nss_curve.tau1,
        nss_curve.tau2,
    )
    rust = rust_backend.nss_zero_rates(times, params)
    monkeypatch.setattr(rust_backend, "_RUST", None)
    python = rust_backend.nss_zero_rates(times, params)
    for a, b in zip(rust, python):
        assert a == pytest.approx(b, abs=1e-15)


def test_curve_date_metadata(nss_curve: NSSCurve) -> None:
    assert nss_curve.curve_date == date(2026, 12, 4)
    assert nss_curve.to_dict()["curve_date"] == "2026-12-04"
