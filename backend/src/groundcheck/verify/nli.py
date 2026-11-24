"""V1: NLI cross-encoder (cross-encoder/nli-deberta-v3-xsmall, ONNX, CPU).

Support = softmax probability of the "entailment" label for (premise = evidence,
hypothesis = claim). The label index is read from the model's config.json (id2label), not
assumed. Inputs are truncated to 512 tokens (the model's limit), so very long evidence is cut;
the evidence for one claim is normally one to three chunks of at most 200 words each.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from groundcheck.models import registry
from groundcheck.models.onnx import CrossEncoder, softmax


class NliVerifier:
    name = "V1-nli-deberta-v3-xsmall"
    version = "1"

    def __init__(self, model_dir: Path | None = None, threads: int | None = None) -> None:
        directory = model_dir or registry.ensure("nli-deberta-v3-xsmall")
        config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
        labels = {v.lower(): int(k) for k, v in config["id2label"].items()}
        self.entailment = labels["entailment"]
        self.encoder = CrossEncoder(directory, max_length=512, threads=threads)

    def support(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        if not pairs:
            return []
        probabilities = softmax(self.encoder.logits(list(pairs)))
        return [float(p) for p in probabilities[:, self.entailment]]
