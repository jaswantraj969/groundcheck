"""Threshold selection for the answer/abstain policy (rule fixed in ADR-0004).

A system gives each question a support score s (higher = more trustworthy) and answers when
s >= t. On a calibration set with per-question error labels, `select_threshold` returns the
threshold for a target selective error rate alpha.

Rule (Clopper-Pearson with a Bonferroni correction over a fixed coverage grid):
1. The grid is K coverage levels c_j = j / K for j = 1..K (default K = 20: 5%, 10%, ..., 100%).
2. For level c_j, let k_j = ceil(c_j * n). The candidate threshold t_j is the k_j-th highest
   calibration score; it answers every question with s >= t_j (ties can make that more than k_j).
3. Candidate j passes when the one-sided Clopper-Pearson upper bound, at confidence
   1 - delta / K, on the error rate among its answered questions is <= alpha.
4. The selected threshold is the passing candidate with the most answered questions. If none
   passes, nothing is answered (threshold +inf).

The grid depends only on n and the scores, never on the error labels, and the Bonferroni
correction makes the chance that any accepted candidate has true selective error above alpha at
most delta, for calibration and test questions that are exchangeable.

A fixed-sequence walk from the strictest threshold (Learn-then-Test style) was rejected: its
first candidates answer very few questions, so their bounds cannot pass and the walk stops at
once (ADR-0004).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass

import numpy as np

from groundcheck.policy.stats import cp_upper

DEFAULT_GRID = 20


@dataclass(frozen=True)
class Candidate:
    coverage_level: float
    threshold: float
    n_answered: int
    n_errors: int
    upper_bound: float
    passed: bool


@dataclass(frozen=True)
class Selection:
    alpha: float
    delta: float
    grid: int
    threshold: float
    n_calibration: int
    n_answered: int
    n_errors: int
    coverage: float
    empirical_error: float | None
    upper_bound: float | None
    candidates: tuple[Candidate, ...]

    def as_dict(self) -> dict[str, object]:
        record = asdict(self)
        record["threshold"] = "inf" if math.isinf(self.threshold) else self.threshold
        return record


ErrorsAt = Callable[[float], np.ndarray]


def select_threshold(
    scores: Sequence[float] | np.ndarray,
    errors: Sequence[bool] | ErrorsAt,
    alpha: float,
    delta: float = 0.05,
    grid: int = DEFAULT_GRID,
) -> Selection:
    """`errors` is either fixed per question, or a function giving, for a threshold t, the
    error flag of every question when the system runs at t (G2 drops claims below t, so what it
    says, and whether that is wrong, depends on t). A score of -inf means "never answers"."""
    s = np.asarray(scores, dtype=float)
    if callable(errors):
        errors_at: ErrorsAt = errors
    else:
        fixed = np.asarray(errors, dtype=bool)
        if fixed.shape != s.shape:
            raise ValueError("scores and errors must be the same length")

        def errors_at(_: float) -> np.ndarray:
            return fixed

    if s.ndim != 1 or s.size == 0:
        raise ValueError("scores must be non-empty and 1-D")
    if np.isnan(s).any() or np.isposinf(s).any():
        raise ValueError("scores contain NaN or +inf")
    if not 0 < alpha < 1:
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")
    if grid < 1:
        raise ValueError("grid must be at least 1")
    n = int(s.size)
    per_test_delta = delta / grid

    finite = np.isfinite(s)
    descending = np.sort(s[finite])[::-1]
    candidates: list[Candidate] = []
    for j in range(1, grid + 1):
        level = j / grid
        k = max(1, math.ceil(level * n - 1e-9))
        if descending.size == 0:
            break
        # A level above the share of answerable questions falls back to the lowest finite score.
        t = float(descending[min(k, descending.size) - 1])
        answered_mask = finite & (s >= t)
        answered = int(answered_mask.sum())
        e = np.asarray(errors_at(t), dtype=bool)
        if e.shape != s.shape:
            raise ValueError("errors_at(t) must return one flag per question")
        wrong = int(e[answered_mask].sum())
        bound = cp_upper(wrong, answered, per_test_delta)
        candidates.append(Candidate(level, t, answered, wrong, bound, bound <= alpha))

    passing = [c for c in candidates if c.passed]
    if not passing:
        return Selection(alpha, delta, grid, math.inf, n, 0, 0, 0.0, None, None, tuple(candidates))
    best = max(passing, key=lambda c: (c.n_answered, -c.threshold))
    return Selection(
        alpha,
        delta,
        grid,
        best.threshold,
        n,
        best.n_answered,
        best.n_errors,
        best.n_answered / n,
        best.n_errors / best.n_answered,
        best.upper_bound,
        tuple(candidates),
    )


def apply_threshold(scores: Sequence[float], threshold: float) -> np.ndarray:
    """Boolean mask of answered items (a score of -inf is never answered)."""
    s = np.asarray(scores, dtype=float)
    return np.isfinite(s) & (s >= threshold)
