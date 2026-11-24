"""Exact binomial (Clopper-Pearson) bounds.

For x errors in n trials:
- one-sided upper bound at confidence 1 - delta: the p with P(Bin(n, p) <= x) = delta,
  which is Beta.ppf(1 - delta, x + 1, n - x); it is 1 when x = n.
- one-sided lower bound: Beta.ppf(delta, x, n - x + 1); it is 0 when x = 0.
- two-sided interval at confidence 1 - delta: the one-sided bounds at delta / 2.
n = 0 gives the vacuous interval [0, 1].
"""

from __future__ import annotations

from scipy.stats import beta


def _check(x: int, n: int, delta: float) -> None:
    if n < 0 or x < 0 or x > n:
        raise ValueError(f"need 0 <= x <= n, got x={x}, n={n}")
    if not 0 < delta < 1:
        raise ValueError(f"delta must be in (0, 1), got {delta}")


def cp_upper(x: int, n: int, delta: float = 0.05) -> float:
    _check(x, n, delta)
    if n == 0 or x == n:
        return 1.0
    return float(beta.ppf(1 - delta, x + 1, n - x))


def cp_lower(x: int, n: int, delta: float = 0.05) -> float:
    _check(x, n, delta)
    if n == 0 or x == 0:
        return 0.0
    return float(beta.ppf(delta, x, n - x + 1))


def cp_interval(x: int, n: int, delta: float = 0.05) -> tuple[float, float]:
    """Two-sided exact interval with coverage at least 1 - delta."""
    return cp_lower(x, n, delta / 2), cp_upper(x, n, delta / 2)
