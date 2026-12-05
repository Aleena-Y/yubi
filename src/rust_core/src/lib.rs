//! Rust computational core for the bond pricing engine.
//!
//! Hot numerical kernels (NSS zero rates, discount factors, cash-flow
//! present values and batch pricing) are implemented here and exposed to
//! Python through PyO3.  The Python package keeps an equivalent pure-Python
//! reference implementation so the engine remains runnable without a wheel.

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// (1 - exp(-x)) / x evaluated without cancellation for small x.
#[inline]
fn loading(x: f64) -> f64 {
    if x == 0.0 {
        1.0
    } else {
        -(-x).exp_m1() / x
    }
}

#[inline]
fn check_params(params: &[f64]) -> PyResult<()> {
    if params.len() != 6 {
        return Err(PyValueError::new_err(
            "NSS curve requires 6 parameters: beta0, beta1, beta2, beta3, tau1, tau2",
        ));
    }
    if params[4] <= 0.0 || params[5] <= 0.0 {
        return Err(PyValueError::new_err("NSS tau parameters must be positive"));
    }
    Ok(())
}

#[inline]
fn zero_rate(t: f64, p: &[f64]) -> f64 {
    if t <= 0.0 {
        return p[0] + p[1];
    }
    let x1 = t / p[4];
    let x2 = t / p[5];
    let l1 = loading(x1);
    let l2 = loading(x2);
    p[0] + p[1] * l1 + p[2] * (l1 - (-x1).exp()) + p[3] * (l2 - (-x2).exp())
}

#[inline]
fn discount(t: f64, p: &[f64]) -> f64 {
    if t <= 0.0 {
        1.0
    } else {
        (-zero_rate(t, p) * t).exp()
    }
}

/// Continuously-compounded NSS zero rate at maturity `t` (decimal).
#[pyfunction]
fn nss_zero_rate(
    t: f64,
    beta0: f64,
    beta1: f64,
    beta2: f64,
    beta3: f64,
    tau1: f64,
    tau2: f64,
) -> PyResult<f64> {
    let p = [beta0, beta1, beta2, beta3, tau1, tau2];
    check_params(&p)?;
    Ok(zero_rate(t, &p))
}

/// Vectorized NSS zero rates.
#[pyfunction]
fn nss_zero_rates(times: Vec<f64>, params: Vec<f64>) -> PyResult<Vec<f64>> {
    check_params(&params)?;
    Ok(times.into_iter().map(|t| zero_rate(t, &params)).collect())
}

/// Vectorized discount factors exp(-z(t) * t).
#[pyfunction]
fn discount_factors(times: Vec<f64>, params: Vec<f64>) -> PyResult<Vec<f64>> {
    check_params(&params)?;
    Ok(times.into_iter().map(|t| discount(t, &params)).collect())
}

/// Present value of one cash-flow vector under an NSS curve.
#[pyfunction]
fn cashflow_pv(times: Vec<f64>, amounts: Vec<f64>, params: Vec<f64>) -> PyResult<f64> {
    check_params(&params)?;
    if times.len() != amounts.len() {
        return Err(PyValueError::new_err(
            "times and amounts must have equal length",
        ));
    }
    Ok(times
        .iter()
        .zip(amounts.iter())
        .map(|(t, a)| a * discount(*t, &params))
        .sum())
}

/// Present value of many cash-flow vectors sharing one curve.
///
/// `offsets` has n + 1 entries delimiting n bonds inside the flat
/// `times`/`amounts` arrays (CSR-style layout).
#[pyfunction]
fn batch_cashflow_pv(
    offsets: Vec<usize>,
    times: Vec<f64>,
    amounts: Vec<f64>,
    params: Vec<f64>,
) -> PyResult<Vec<f64>> {
    check_params(&params)?;
    if times.len() != amounts.len() {
        return Err(PyValueError::new_err(
            "times and amounts must have equal length",
        ));
    }
    if offsets.is_empty() || *offsets.last().unwrap() != times.len() {
        return Err(PyValueError::new_err(
            "offsets must be non-empty and end at times.len()",
        ));
    }
    if offsets.windows(2).any(|w| w[0] > w[1]) {
        return Err(PyValueError::new_err("offsets must be non-decreasing"));
    }
    let mut out = Vec::with_capacity(offsets.len() - 1);
    for pair in offsets.windows(2) {
        let (lo, hi) = (pair[0], pair[1]);
        let mut pv = 0.0;
        for i in lo..hi {
            pv += amounts[i] * discount(times[i], &params);
        }
        out.push(pv);
    }
    Ok(out)
}

/// Backend identifier for diagnostics.
#[pyfunction]
fn backend_version() -> &'static str {
    "rust-core-0.1.0"
}

#[pymodule]
fn _rust_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(nss_zero_rate, m)?)?;
    m.add_function(wrap_pyfunction!(nss_zero_rates, m)?)?;
    m.add_function(wrap_pyfunction!(discount_factors, m)?)?;
    m.add_function(wrap_pyfunction!(cashflow_pv, m)?)?;
    m.add_function(wrap_pyfunction!(batch_cashflow_pv, m)?)?;
    m.add_function(wrap_pyfunction!(backend_version, m)?)?;
    Ok(())
}
