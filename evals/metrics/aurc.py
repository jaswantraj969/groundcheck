"""AURC, the area under the risk-coverage curve (pre-registered in the final test protocol).

The curve is evaluated on a threshold grid frozen from calibration data (200 thresholds: the
calibration score at coverage j/200, j = 1..200; duplicates removed). For each grid threshold t:
coverage(t) = share of questions answered at t, risk(t) = selective error at t (errors may depend
on t: claims below t are dropped). With the grid points ordered by increasing coverage and
c_0 = 0:

    AURC = sum_k risk_k * (c_k - c_{k-1})     (left Riemann sum; points with no answer skipped)

It is the area from coverage 0 to the highest coverage reached (also reported). Lower is better.
A single-point system (G0) has AURC = coverage x selective error.

Confidence interval: resample SQuAD articles with replacement (B = 2000, seed 20261124), weight
each question by how often its article is drawn, recompute AURC, take the 2.5 and 97.5 percentiles.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np

B_DEFAULT = 2000
SEED_DEFAULT = 20261124


def matrices(
    scores: np.ndarray, errors_at: Callable[[float], np.ndarray], grid: Sequence[float]
) -> tuple[np.ndarray, np.ndarray]:
    """answered[i, k] and wrong[i, k] for question i at grid threshold k."""
    finite = np.isfinite(scores)
    answered = np.zeros((scores.size, len(grid)), dtype=bool)
    wrong = np.zeros_like(answered)
    for k, t in enumerate(grid):
        a = finite & (scores >= t)
        answered[:, k] = a
        wrong[:, k] = a & np.asarray(errors_at(float(t)), dtype=bool)
    return answered, wrong


def aurc_from(answered: np.ndarray, wrong: np.ndarray, weights: np.ndarray) -> tuple[float, float]:
    """(AURC, highest coverage reached) for question weights (1 each without resampling)."""
    total = weights.sum()
    n_answered = weights @ answered
    n_wrong = weights @ wrong
    coverage = n_answered / total
    order = np.argsort(coverage, kind="stable")
    area, previous, top = 0.0, 0.0, 0.0
    for k in order:
        if n_answered[k] <= 0:
            continue
        area += (n_wrong[k] / n_answered[k]) * (coverage[k] - previous)
        previous = coverage[k]
        top = max(top, coverage[k])
    return float(area), float(top)


def aurc_with_ci(
    answered: np.ndarray,
    wrong: np.ndarray,
    groups: Sequence[str],
    b: int = B_DEFAULT,
    seed: int = SEED_DEFAULT,
) -> dict[str, float | list[float]]:
    point, top = aurc_from(answered, wrong, np.ones(answered.shape[0]))
    names = sorted(set(groups))
    index = np.array([names.index(g) for g in groups])
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(names), size=(b, len(names)))
    values = []
    for draw in draws:
        counts = np.bincount(draw, minlength=len(names)).astype(float)
        values.append(aurc_from(answered, wrong, counts[index])[0])
    low, high = np.percentile(values, [2.5, 97.5])
    return {"aurc": point, "max_coverage": top, "aurc_ci95": [float(low), float(high)]}


def grid_from_calibration(scores: np.ndarray, levels: int = 200) -> list[float]:
    """The calibration score at coverage j/levels, j = 1..levels (finite scores; unique)."""
    finite = np.sort(scores[np.isfinite(scores)])[::-1]
    if finite.size == 0:
        return []
    n = scores.size
    out: list[float] = []
    for j in range(1, levels + 1):
        k = max(1, int(np.ceil(j / levels * n - 1e-9)))
        out.append(float(finite[min(k, finite.size) - 1]))
    return sorted(set(out), reverse=True)
