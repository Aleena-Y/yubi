"""Optional Rust acceleration with a pure-Python reference fallback.

The compiled extension lives in ``bond_engine._rust_core`` (PyO3/maturin).
Every accelerated routine has a bit-comparable Python implementation here;
set ``BOND_ENGINE_PURE_PYTHON=1`` to force the fallback (used by parity
tests and reproducible debugging).
"""

from __future__ import annotations

import math
import os

try:  # pragma: no cover - import depends on compiled wheel
    from bond_engine import _rust_core as _RUST
except Exception:  # pragma: no cover - fallback path
    _RUST = None


_DISABLED = os.getenv("BOND_ENGINE_PURE_PYTHON", "").lower() in {"1", "true", "yes"}


def rust_available() -> bool:
    return _RUST is not None and not _DISABLED


def backend_name() -> str:
    return "rust" if rust_available() else "python"


def _loading(x: float) -> float:
    if x == 0.0:
        return 1.0
    return -math.expm1(-x) / x


def nss_zero_rate(
    t: float, beta0: float, beta1: float, beta2: float, beta3: float, tau1: float, tau2: float
) -> float:
    """Continuously-compounded zero rate (decimal) at maturity ``t``."""
    if rust_available():
        return float(_RUST.nss_zero_rate(t, beta0, beta1, beta2, beta3, tau1, tau2))
    if t <= 0:
        return beta0 + beta1
    x1, x2 = t / tau1, t / tau2
    l1, l2 = _loading(x1), _loading(x2)
    return beta0 + beta1 * l1 + beta2 * (l1 - math.exp(-x1)) + beta3 * (l2 - math.exp(-x2))


def nss_zero_rates(times, params: tuple[float, ...]) -> list[float]:
    times = [float(t) for t in times]
    if rust_available():
        return [float(r) for r in _RUST.nss_zero_rates(times, list(params))]
    return [nss_zero_rate(t, *params) for t in times]


def discount_factors(times, params: tuple[float, ...]) -> list[float]:
    times = [float(t) for t in times]
    if rust_available():
        return [float(r) for r in _RUST.discount_factors(times, list(params))]
    return [math.exp(-nss_zero_rate(t, *params) * t) if t else 1.0 for t in times]


def cashflow_pv(times, amounts, params: tuple[float, ...]) -> float:
    times = [float(t) for t in times]
    amounts = [float(a) for a in amounts]
    if rust_available():
        return float(_RUST.cashflow_pv(times, amounts, list(params)))
    return math.fsum(
        a * (math.exp(-nss_zero_rate(t, *params) * t) if t else 1.0)
        for t, a in zip(times, amounts)
    )


def batch_cashflow_pv(offsets, times, amounts, params: tuple[float, ...]) -> list[float]:
    """Present value of many cash-flow vectors sharing one curve.

    ``offsets`` has ``n + 1`` entries delimiting ``n`` bonds inside the flat
    ``times``/``amounts`` arrays (CSR-style layout).
    """
    offsets = [int(o) for o in offsets]
    times = [float(t) for t in times]
    amounts = [float(a) for a in amounts]
    if rust_available():
        return [float(v) for v in _RUST.batch_cashflow_pv(offsets, times, amounts, list(params))]
    out: list[float] = []
    for i in range(len(offsets) - 1):
        lo, hi = offsets[i], offsets[i + 1]
        out.append(cashflow_pv(times[lo:hi], amounts[lo:hi], params))
    return out
