"""Retrieval metrics over answerable questions.

For a question with relevant set R and ranked list L:
- recall@k = 1 if any of the first k items of L is in R, else 0 (averaged over questions);
- MRR@c = 1 / (rank of the first item of L in R) if that rank <= c, else 0.
Questions with an empty R are not scored (they cannot be retrieved correctly).
"""

from __future__ import annotations

from collections.abc import Sequence


def hit_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> int:
    return int(any(item in relevant for item in ranked[:k]))


def reciprocal_rank(ranked: Sequence[str], relevant: set[str], cutoff: int = 10) -> float:
    for rank, item in enumerate(ranked[:cutoff], start=1):
        if item in relevant:
            return 1.0 / rank
    return 0.0


def summarise(
    rankings: Sequence[Sequence[str]],
    relevant_sets: Sequence[set[str]],
    ks: Sequence[int] = (1, 3, 5, 10),
    cutoff: int = 10,
) -> dict[str, float | int]:
    pairs = [(r, rel) for r, rel in zip(rankings, relevant_sets, strict=True) if rel]
    n = len(pairs)
    if n == 0:
        return {"n": 0}
    out: dict[str, float | int] = {"n": n}
    for k in ks:
        out[f"recall@{k}"] = sum(hit_at_k(r, rel, k) for r, rel in pairs) / n
    out[f"mrr@{cutoff}"] = sum(reciprocal_rank(r, rel, cutoff) for r, rel in pairs) / n
    return out
