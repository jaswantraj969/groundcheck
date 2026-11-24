"""Verifier interface and the claim-level support rule shared by every verifier.

A claim's evidence is the text of the chunks it cites, in citation order, joined by blank lines.
A claim with no valid citation has no evidence and scores 0 (it cannot be checked, so it is
treated as unsupported). Verifiers see evidence as data only; nothing in it is executed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol


class Verifier(Protocol):
    name: str
    version: str

    def support(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        """For (evidence, claim) pairs, P(claim supported by evidence), each in [0, 1]."""
        ...


@dataclass(frozen=True)
class ClaimScore:
    text: str
    cited_chunk_ids: tuple[str, ...]
    support: float


def evidence_for(cited: Sequence[str], chunk_text: Mapping[str, str]) -> str:
    return "\n\n".join(chunk_text[c] for c in cited if c in chunk_text)


def score_claims(
    verifier: Verifier,
    claims: Sequence[tuple[str, Sequence[str]]],
    chunk_text: Mapping[str, str],
) -> list[ClaimScore]:
    pairs: list[tuple[str, str]] = []
    index: list[int] = []
    for i, (text, cited) in enumerate(claims):
        evidence = evidence_for(cited, chunk_text)
        if evidence:
            pairs.append((evidence, text))
            index.append(i)
    scores = [0.0] * len(claims)
    for i, value in zip(index, verifier.support(pairs) if pairs else [], strict=True):
        scores[i] = float(value)
    return [ClaimScore(text, tuple(cited), scores[i]) for i, (text, cited) in enumerate(claims)]
