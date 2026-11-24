"""Cluster bootstrap for coverage (pre-registered: grouped by SQuAD article).

Resample articles with replacement (B resamples, fixed seed); for each resample take all
questions of the drawn articles and compute the statistic; report the 2.5th and 97.5th
percentiles (percentile interval, 95%).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

import numpy as np

B_DEFAULT = 2000
SEED_DEFAULT = 20261124


def grouped_bootstrap_mean(
    values: Sequence[float] | np.ndarray,
    groups: Sequence[str],
    b: int = B_DEFAULT,
    seed: int = SEED_DEFAULT,
    level: float = 0.95,
) -> tuple[float, float]:
    by_group: dict[str, list[float]] = defaultdict(list)
    for value, group in zip(values, groups, strict=True):
        by_group[group].append(float(value))
    names = sorted(by_group)
    sums = np.array([sum(by_group[g]) for g in names])
    counts = np.array([len(by_group[g]) for g in names])
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(names), size=(b, len(names)))
    stats = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    tail = (1 - level) / 2 * 100
    low, high = np.percentile(stats, [tail, 100 - tail])
    return float(low), float(high)
