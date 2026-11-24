"""V1: NLI cross-encoder (cross-encoder/nli-deberta-v3-xsmall, ONNX, CPU).

Support = softmax probability of the "entailment" label for (premise = evidence,
hypothesis = claim). The label index is read from the model's config.json (id2label), not
assumed. Evidence longer than WINDOW_WORDS is split into overlapping word windows
(WINDOW_WORDS words, stride WINDOW_WORDS - OVERLAP_WORDS); the claim's support is the highest
entailment probability
over its windows (as in SummaC-style zero-shot NLI). Each window plus the claim is truncated to
512 tokens, the model's limit. Short evidence is a single window.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from groundcheck.models import registry
from groundcheck.models.onnx import CrossEncoder, softmax

WINDOW_WORDS = 300
OVERLAP_WORDS = 50


def windows(text: str, size: int = WINDOW_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    words = text.split()
    if len(words) <= size:
        return [text]
    step = size - overlap
    out: list[str] = []
    for start in range(0, len(words), step):
        out.append(" ".join(words[start : start + size]))
        if start + size >= len(words):
            break
    return out


class NliVerifier:
    name = "V1-nli-deberta-v3-xsmall"
    version = "2"

    def __init__(self, model_dir: Path | None = None, threads: int | None = None) -> None:
        directory = model_dir or registry.ensure("nli-deberta-v3-xsmall")
        config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
        labels = {v.lower(): int(k) for k, v in config["id2label"].items()}
        self.entailment = labels["entailment"]
        self.encoder = CrossEncoder(directory, max_length=512, threads=threads)

    def support(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        if not pairs:
            return []
        flat: list[tuple[str, str]] = []
        owner: list[int] = []
        for index, (evidence, claim) in enumerate(pairs):
            for window in windows(evidence):
                flat.append((window, claim))
                owner.append(index)
        probabilities = softmax(self.encoder.logits(flat))[:, self.entailment]
        best = [0.0] * len(pairs)
        for index, value in zip(owner, probabilities, strict=True):
            best[index] = max(best[index], float(value))
        return best
