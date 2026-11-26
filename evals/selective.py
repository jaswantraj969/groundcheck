"""Selective answering on SQuAD 2.0: per-question records, systems, error labels.

Error definition (pre-registered, ADR-0008): an answered question is WRONG when
- the question is unanswerable (any answer to a SQuAD 2.0 NoAns question is wrong), or
- no gold answer occurs in the delivered text, after SQuAD normalisation (lower case, no
  punctuation, no articles a/an/the, single spaces), matched on word boundaries.
The delivered text is the claims the system keeps, joined by spaces.

Systems (score: higher = answer; -inf = cannot answer, e.g. the draft has no claims):
- G0  always answer: delivers every claim; answers whenever the draft has a claim.
- G1  retrieval-score abstention: score = rerank logit of the top chunk; delivers every claim.
- G2-x claim verification with verifier x at threshold t: claims with support < t are dropped,
  and the system abstains when none remain; score = the highest claim support.
- G3  combinations, listed in COMBINATIONS; the one used is chosen on calibration data only.
"""

from __future__ import annotations

import math
import re
import string
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

_ARTICLES = re.compile(r"\b(a|an|the)\b")
_PUNCT = set(string.punctuation)


def normalise_answer(text: str) -> str:
    """The official SQuAD evaluation normalisation."""
    text = text.lower()
    text = "".join(ch for ch in text if ch not in _PUNCT)
    text = _ARTICLES.sub(" ", text)
    return " ".join(text.split())


def contains_gold(delivered: str, golds: Sequence[str]) -> bool:
    answer = f" {normalise_answer(delivered)} "
    return any(normalise_answer(g) and f" {normalise_answer(g)} " in answer for g in golds)


@dataclass
class Record:
    qid: str
    title: str
    answerable: bool
    golds: list[str]
    claims: list[str]
    top_rerank: float
    supports: dict[str, list[float]] = field(default_factory=dict)
    # The generator failed on this question after its retries (no claims): every system
    # abstains on it, and it is counted separately (ADR-0010).
    generation_failed: bool = False

    def wrong(self, delivered: Sequence[str]) -> bool:
        """Error flag for an ANSWERED question delivering these claims."""
        if not self.answerable:
            return True
        return not contains_gold(" ".join(delivered), self.golds)


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


@dataclass(frozen=True)
class System:
    """scores[i] and errors_at(t)[i] for every record; fixed_errors when t does not matter."""

    name: str
    scores: np.ndarray
    errors_at: Callable[[float], np.ndarray]
    kept_at: Callable[[float], list[list[str]]]


def _fixed(name: str, records: Sequence[Record], scores: np.ndarray) -> System:
    errors = np.array([r.wrong(r.claims) for r in records], dtype=bool)
    return System(name, scores, lambda t: errors, lambda t: [list(r.claims) for r in records])


def g0(records: Sequence[Record]) -> System:
    scores = np.array([0.0 if r.claims else -np.inf for r in records])
    return _fixed("G0", records, scores)


def g1(records: Sequence[Record]) -> System:
    scores = np.array([r.top_rerank if r.claims else -np.inf for r in records])
    return _fixed("G1", records, scores)


def claim_level(
    name: str, records: Sequence[Record], support: Callable[[Record], list[float]]
) -> System:
    """Drop claims with support < t; abstain if none remain; score = highest support."""
    per_record = [np.asarray(support(r), dtype=float) for r in records]
    scores = np.array([s.max() if s.size else -np.inf for s in per_record])

    def kept_at(t: float) -> list[list[str]]:
        return [
            [c for c, v in zip(r.claims, s, strict=True) if v >= t]
            for r, s in zip(records, per_record, strict=True)
        ]

    def errors_at(t: float) -> np.ndarray:
        return np.array(
            [bool(k) and r.wrong(k) for r, k in zip(records, kept_at(t), strict=True)],
            dtype=bool,
        )

    return System(name, scores, errors_at, kept_at)


def g2(records: Sequence[Record], verifier: str) -> System:
    return claim_level(f"G2-{verifier}", records, lambda r: r.supports[verifier])


# G3 candidates (pre-registered): fixed formulas over verifier supports and the retrieval score.
COMBINATIONS: dict[str, Callable[[Record, Mapping[str, str]], list[float]]] = {
    # mean of two verifiers, per claim
    "mean(V2,V3)": lambda r, v: [
        (a + b) / 2 for a, b in zip(r.supports["V2"], r.supports[v["V3"]], strict=True)
    ],
    "mean(V1,V2,V3)": lambda r, v: [
        (a + b + c) / 3
        for a, b, c in zip(r.supports["V1"], r.supports["V2"], r.supports[v["V3"]], strict=True)
    ],
    # a claim counts only if both verifiers support it
    "min(V2,V3)": lambda r, v: [
        min(a, b) for a, b in zip(r.supports["V2"], r.supports[v["V3"]], strict=True)
    ],
    # verifier support scaled by retrieval confidence
    "V2*sigmoid(rerank)": lambda r, v: [a * sigmoid(r.top_rerank) for a in r.supports["V2"]],
    "V3*sigmoid(rerank)": lambda r, v: [a * sigmoid(r.top_rerank) for a in r.supports[v["V3"]]],
}


Formula = Callable[[Record, Mapping[str, str]], list[float]]


def _bind(formula: Formula, names: Mapping[str, str]) -> Callable[[Record], list[float]]:
    def support(record: Record) -> list[float]:
        return formula(record, names)

    return support


def g3_candidates(records: Sequence[Record], v3_id: str) -> list[System]:
    names = {"V3": v3_id}
    return [
        claim_level(f"G3:{label}", records, _bind(formula, names))
        for label, formula in COMBINATIONS.items()
    ]


def summarise_at(
    system: System, records: Sequence[Record], threshold: float
) -> dict[str, float | int | None]:
    """Coverage, selective error and unanswerable-question behaviour at a threshold.

    For claim-level systems a score >= t means at least one claim has support >= t, so the
    answered set and the kept claims agree. threshold = +inf answers nothing.
    """
    n = len(records)
    finite = np.isfinite(system.scores)
    if math.isinf(threshold) and threshold > 0:
        answered = np.zeros(n, dtype=bool)
        errors = np.zeros(n, dtype=bool)
    else:
        answered = finite & (system.scores >= threshold)
        errors = system.errors_at(threshold)
    n_answered = int(answered.sum())
    n_wrong = int((errors & answered).sum())
    noans = np.array([not r.answerable for r in records], dtype=bool)
    n_noans = int(noans.sum())
    return {
        "n": n,
        "answered": n_answered,
        "wrong": n_wrong,
        "coverage": n_answered / n if n else 0.0,
        "selective_error": n_wrong / n_answered if n_answered else None,
        "noans_total": n_noans,
        "noans_abstained": int((noans & ~answered).sum()),
        "noans_abstention_rate": float((noans & ~answered).sum() / n_noans) if n_noans else None,
        "noans_wrong_answer_rate": float((noans & answered).sum() / n_noans) if n_noans else None,
        "generation_failures": sum(r.generation_failed for r in records),
    }
