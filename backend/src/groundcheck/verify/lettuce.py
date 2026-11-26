"""V3: LettuceDetect TinyLettuce (Ettin encoder token classifier), CPU.

Uses the lettucedetect library (MIT, 0.2.3) with a pinned local model directory. For one
(evidence, claim) pair the evidence is the context (one passage) and the claim is the answer;
no question is passed, so every verifier sees the same pair. The library returns a
hallucination probability per answer token (long contexts are split into chunks and the
per-token maximum is taken). Support = 1 - the largest token probability in the claim.

This runs LettuceDetect one claim at a time rather than on a whole response, so its numbers are
not comparable with the published whole-response RAGTruth results (docs/limitations.md).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from groundcheck.models import registry
from groundcheck.runtime.memory import check_step


class LettuceVerifier:
    version = "1"

    def __init__(self, size: str = "17m", threads: int | None = None) -> None:
        import torch
        from lettucedetect.models.inference import HallucinationDetector

        if threads:
            torch.set_num_threads(threads)
        self.name = f"V3-tinylettuce-ettin-{size}-en"
        directory = registry.ensure(f"tinylettuce-ettin-{size}-en")
        self.detector: Any = HallucinationDetector(
            method="transformer", model_path=str(directory), max_length=4096, device="cpu"
        )
        # transformers ignores clean_up_tokenization_spaces=True for these BPE tokenizers and
        # warns; set the value it uses. It only affects decode(), which LettuceDetect uses for
        # the display text of each token, not for the probabilities that make the support score
        # (checked: docs/progress/logs/tokenizer-cleanup-check.txt).
        self.detector.detector.tokenizer.clean_up_tokenization_spaces = False

    def support(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        scores: list[float] = []
        for evidence, claim in pairs:
            check_step()
            tokens = self.detector.predict(
                context=[evidence], answer=claim, question=None, output_format="tokens"
            )
            worst = max((float(t["prob"]) for t in tokens), default=0.0)
            scores.append(1.0 - worst)
        return scores
