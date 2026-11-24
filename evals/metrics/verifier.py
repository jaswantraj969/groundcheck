"""Verifier quality metrics.

Inputs: `support` = predicted P(supported) per item, `hallucinated` = gold label (True when the
item contains a hallucination). The detection view treats "hallucinated" as the positive class
and predicts it when support < threshold (0.5 unless stated).

- precision, recall, F1 of hallucination detection at the threshold;
- ROC-AUC of (1 - support) against the hallucination label: the probability that a random
  hallucinated item gets lower support than a random clean one, ties counting one half
  (Mann-Whitney U / (n_pos * n_neg));
- calibration of support as a probability of "supported" (label 1 - hallucinated):
  Brier = mean (support - supported)^2; ECE = sum over 10 equal-width bins of
  (bin size / n) * |mean support - share supported|, bins [0, 0.1), ..., [0.9, 1.0].
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy.stats import rankdata


def detection(
    support: Sequence[float], hallucinated: Sequence[bool], threshold: float = 0.5
) -> dict[str, float | int | None]:
    s = np.asarray(support, dtype=float)
    y = np.asarray(hallucinated, dtype=bool)
    predicted = s < threshold
    tp = int((predicted & y).sum())
    fp = int((predicted & ~y).sum())
    fn = int((~predicted & y).sum())
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and precision + recall > 0
        else None
    )
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def roc_auc(support: Sequence[float], hallucinated: Sequence[bool]) -> float | None:
    risk = 1.0 - np.asarray(support, dtype=float)
    y = np.asarray(hallucinated, dtype=bool)
    n_pos, n_neg = int(y.sum()), int((~y).sum())
    if n_pos == 0 or n_neg == 0:
        return None
    ranks = rankdata(risk)  # average ranks for ties
    u = ranks[y].sum() - n_pos * (n_pos + 1) / 2
    return float(u / (n_pos * n_neg))


def brier(support: Sequence[float], hallucinated: Sequence[bool]) -> float:
    s = np.asarray(support, dtype=float)
    supported = 1.0 - np.asarray(hallucinated, dtype=float)
    return float(np.mean((s - supported) ** 2))


def ece(support: Sequence[float], hallucinated: Sequence[bool], bins: int = 10) -> float:
    s = np.asarray(support, dtype=float)
    supported = 1.0 - np.asarray(hallucinated, dtype=float)
    index = np.minimum((s * bins).astype(int), bins - 1)
    total = 0.0
    for b in range(bins):
        mask = index == b
        if mask.any():
            total += mask.mean() * abs(s[mask].mean() - supported[mask].mean())
    return float(total)


def all_metrics(
    support: Sequence[float], hallucinated: Sequence[bool], threshold: float = 0.5
) -> dict[str, object]:
    return {
        "n": len(support),
        "hallucinated": int(np.sum(hallucinated)),
        **detection(support, hallucinated, threshold),
        "roc_auc": roc_auc(support, hallucinated),
        "brier": brier(support, hallucinated),
        "ece": ece(support, hallucinated),
        "threshold": threshold,
    }
