"""Nelson-Siegel-Svensson (NSS) zero-coupon yield curve.

Continuous-compounded zero rate for maturity ``t`` (years)::

    z(t) = b0
         + b1 * L(t / tau1)
         + b2 * (L(t / tau1) - exp(-t / tau1))
         + b3 * (L(t / tau2) - exp(-t / tau2))

    L(x) = (1 - exp(-x)) / x

The CCIL parameter files publish rates in percent and taus in years; the
domain object stores rate parameters as decimals so all downstream pricing
is unit-consistent.  ``L`` is evaluated with ``expm1`` to avoid cancellation
for short maturities.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from bond_engine import rust_backend
from bond_engine.exceptions import ValidationError


def _loading(x: float) -> float:
    if x == 0.0:
        return 1.0
    return -math.expm1(-x) / x


@dataclass(frozen=True)
class NSSCurve:
    """Immutable NSS curve with continuous-compounded decimal rates."""

    beta0: float
    beta1: float
    beta2: float
    beta3: float
    tau1: float
    tau2: float
    curve_date: date | None = None
    curve_name: str = "CCIL_NSS_ZCYC"
    version: int = 1

    def __post_init__(self) -> None:
        values = (self.beta0, self.beta1, self.beta2, self.beta3, self.tau1, self.tau2)
        if not all(math.isfinite(v) for v in values):
            raise ValidationError("NSS parameters must be finite")
        if self.tau1 <= 0 or self.tau2 <= 0:
            raise ValidationError(
                f"NSS tau parameters must be positive, got tau1={self.tau1}, tau2={self.tau2}"
            )

    @classmethod
    def from_percent_params(
        cls,
        beta0: float,
        beta1: float,
        beta2: float,
        beta3: float,
        tau1: float,
        tau2: float,
        **kwargs,
    ) -> NSSCurve:
        """Build from CCIL-published percent rates."""
        return cls(beta0 / 100, beta1 / 100, beta2 / 100, beta3 / 100, tau1, tau2, **kwargs)

    def zero_rate(self, t: float) -> float:
        """Continuously-compounded zero rate as a decimal for maturity ``t``."""
        if t <= 0:
            return self.beta0 + self.beta1
        if rust_backend.rust_available():
            return rust_backend.nss_zero_rate(
                t, self.beta0, self.beta1, self.beta2, self.beta3, self.tau1, self.tau2
            )
        x1 = t / self.tau1
        x2 = t / self.tau2
        e1 = math.exp(-x1)
        e2 = math.exp(-x2)
        l1 = _loading(x1)
        l2 = _loading(x2)
        return (
            self.beta0
            + self.beta1 * l1
            + self.beta2 * (l1 - e1)
            + self.beta3 * (l2 - e2)
        )

    def zero_rates(self, times: list[float] | tuple[float, ...]) -> list[float]:
        return [self.zero_rate(t) for t in times]

    def discount_factor(self, t: float) -> float:
        if t < 0:
            raise ValidationError(f"Maturity must be non-negative, got {t}")
        if t == 0:
            return 1.0
        return math.exp(-self.zero_rate(t) * t)

    def discount_factors(self, times: list[float] | tuple[float, ...]) -> list[float]:
        return [self.discount_factor(t) for t in times]

    def instantaneous_forward(self, t: float, dt: float = 1e-5) -> float:
        """Numerical instantaneous forward rate f(t)."""
        if t <= 0:
            t = dt
        p1 = self.discount_factor(max(0.0, t - dt))
        p2 = self.discount_factor(t + dt)
        return -(math.log(p2) - math.log(p1)) / (2 * dt)

    def to_dict(self) -> dict:
        return {
            "beta0": self.beta0,
            "beta1": self.beta1,
            "beta2": self.beta2,
            "beta3": self.beta3,
            "tau1": self.tau1,
            "tau2": self.tau2,
            "curve_date": self.curve_date.isoformat() if self.curve_date else None,
            "curve_name": self.curve_name,
            "version": self.version,
        }
