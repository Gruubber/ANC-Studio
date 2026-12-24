"""Causal adaptive FIR filters. x is the reference, d is the noisy mixture."""

import numpy as np


def _adapt(x, d, num_taps, step, epsilon, history):
    x, d = np.asarray(x, float), np.asarray(d, float)
    if x.ndim != 1 or not x.size or x.shape != d.shape:
        raise ValueError("Expected two equal-length mono signals.")
    if not np.isfinite(x).all() or not np.isfinite(d).all():
        raise ValueError("Signals must be finite.")
    if not 1 <= num_taps <= 512 or not np.isfinite(step) or step <= 0:
        raise ValueError("Use 1–512 taps and a positive finite step size.")
    if epsilon is not None and (step >= 2 or not np.isfinite(epsilon) or epsilon <= 0):
        raise ValueError("NLMS requires 0 < step < 2 and a positive finite epsilon.")

    weights = np.zeros(num_taps)
    # A view into a single padded buffer, newest sample first. No matrix copy.
    windows = np.lib.stride_tricks.sliding_window_view(
        np.pad(x, (num_taps - 1, 0)), num_taps
    )[:, ::-1]
    trace = np.empty((x.size, num_taps)) if history else None
    output = np.empty_like(d)
    for n, u in enumerate(windows):
        error = d[n] - weights @ u
        if not -1e6 < error < 1e6:
            method = "LMS" if epsilon is None else "NLMS"
            raise ValueError(
                f"{method} diverged. Reduce the step size or reset the filters."
            )
        output[n] = error
        gain = step if epsilon is None else step / (epsilon + u @ u)
        weights += (gain * error) * u
        if history:
            trace[n] = weights
    if not np.isfinite(weights).all():
        raise ValueError("Unstable coefficients. Reduce the step size.")
    return d - output, output, weights, trace


def lms_filter(x, d, num_taps, mu, *, history=False):
    """Return estimated noise, recovered signal, final weights and optional history."""
    return _adapt(x, d, num_taps, mu, None, history)


def nlms_filter(x, d, num_taps, mu_tilde, eps=1e-8, *, history=False):
    """LMS with a step normalized by the instantaneous reference energy."""
    return _adapt(x, d, num_taps, mu_tilde, eps, history)


def auto_step(reference, taps):
    """Conservative fixed LMS step, also bounded for sparse, high-energy spikes."""
    cumulative = np.cumsum(reference**2)
    energy = cumulative.copy()
    energy[taps:] -= cumulative[:-taps]
    return float(min(0.05 / (taps * np.mean(reference**2)), 0.9 / energy.max()))
