"""Discount-curve abstraction used by the pricing engine.

A curve is either parametric (NSS) or a set of published zero-rate knots
linearly interpolated in continuous zero-rate space with flat extrapolation.
All rates are decimals and continuously compounded.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from datetime import date

from bond_engine.curves.nss import NSSCurve
from bond_engine.exceptions import ValidationError


@dataclass(frozen=True)
class DiscountCurve:
    """Continuous-compounding discount curve."""

    nss: NSSCurve | None = None
    times: tuple[float, ...] = ()
    zero_rates: tuple[float, ...] = ()
    curve_date: date | None = None
    curve_name: str = "CCIL_NSS_ZCYC"

    def __post_init__(self) -> None:
        if self.nss is None:
            if len(self.times) != len(self.zero_rates):
                raise ValidationError("Curve times and zero rates must have equal length")
            if len(self.times) == 0:
                raise ValidationError("Curve requires NSS parameters or zero-rate knots")
            if any(b <= a for a, b in zip(self.times, self.times[1:])):
                raise ValidationError("Curve knot times must be strictly increasing")
            if any(not math.isfinite(r) for r in self.zero_rates):
                raise ValidationError("Curve zero rates must be finite")

    @classmethod
    def from_nss(cls, nss: NSSCurve) -> DiscountCurve:
        return cls(nss=nss, curve_date=nss.curve_date, curve_name=nss.curve_name)

    @classmethod
    def from_zero_rates(
        cls,
        times: list[float] | tuple[float, ...],
        zero_rates: list[float] | tuple[float, ...],
        curve_date: date | None = None,
        curve_name: str = "PUBLISHED_ZERO",
    ) -> DiscountCurve:
        """Knots in continuous decimal zero rates (convert percent upstream)."""
        return cls(
            times=tuple(sorted(float(t) for t in times)),
            zero_rates=tuple(
                r for _, r in sorted(zip((float(t) for t in times), (float(r) for r in zero_rates)))
            ),
            curve_date=curve_date,
            curve_name=curve_name,
        )

    def zero_rate(self, t: float) -> float:
        if t < 0:
            raise ValidationError(f"Maturity must be non-negative, got {t}")
        if self.nss is not None:
            return self.nss.zero_rate(t)
        if t <= self.times[0]:
            return self.zero_rates[0]
        if t >= self.times[-1]:
            return self.zero_rates[-1]
        idx = bisect.bisect_right(self.times, t)
        t0, t1 = self.times[idx - 1], self.times[idx]
        r0, r1 = self.zero_rates[idx - 1], self.zero_rates[idx]
        weight = (t - t0) / (t1 - t0)
        return r0 + weight * (r1 - r0)

    def discount_factor(self, t: float) -> float:
        if t < 0:
            raise ValidationError(f"Maturity must be non-negative, got {t}")
        if t == 0:
            return 1.0
        return math.exp(-self.zero_rate(t) * t)

    def discount_factors(self, times: list[float] | tuple[float, ...]) -> list[float]:
        return [self.discount_factor(t) for t in times]
