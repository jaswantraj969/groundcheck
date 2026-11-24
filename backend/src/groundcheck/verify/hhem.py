"""V2: Vectara HHEM-2.1-Open, CPU, without trust_remote_code.

The published remote code (modeling_hhem_v2.py at revision de9a5e6, reviewed 2026-11-24) builds
a T5ForTokenClassification from the google/flan-t5-base config, formats each pair with a fixed
prompt, and scores softmax(logits[:, 0, :])[:, 1], the probability of label 1 ("consistent").
This module does the same with HHEM's pinned weights and the pinned flan-t5-base config and
tokenizer, so nothing is fetched unpinned and no downloaded code runs.

Support = that probability. Inputs are not truncated (the model card states HHEM-2.1-Open has
no context limit); evidence for one claim is at most a few hundred words here.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from groundcheck.models import registry
from groundcheck.runtime.memory import check_step

# Copied verbatim from configuration_hhem_v2.py at the pinned revision.
HHEM_PROMPT = (
    "<pad> Determine if the hypothesis is true given the premise?\n\n"
    "Premise: {text1}\n\nHypothesis: {text2}"
)


class HhemVerifier:
    name = "V2-hhem-2.1-open"
    version = "1"

    def __init__(
        self,
        weights_dir: Path | None = None,
        base_dir: Path | None = None,
        threads: int | None = None,
        batch_size: int = 4,
    ) -> None:
        import torch
        from safetensors.torch import load_file
        from transformers import AutoConfig, AutoTokenizer, T5ForTokenClassification

        if threads:
            torch.set_num_threads(threads)
        weights = weights_dir or registry.ensure("hhem-2.1-open")
        base = base_dir or registry.ensure("flan-t5-base-tokenizer")
        config = AutoConfig.from_pretrained(str(base))
        self.model: Any = cast(Any, T5ForTokenClassification(config))
        state = load_file(str(weights / "model.safetensors"))
        stripped = {k.removeprefix("t5."): v for k, v in state.items()}
        missing, unexpected = self.model.load_state_dict(stripped, strict=False)
        # Tied embeddings may be reported missing; anything else means the weights do not fit.
        real_missing = [m for m in missing if not m.endswith("embed_tokens.weight")]
        if real_missing or unexpected:
            raise RuntimeError(
                f"HHEM weights mismatch: missing={real_missing} unexpected={unexpected}"
            )
        self.model.eval()
        self.tokenizer: Any = AutoTokenizer.from_pretrained(str(base))
        self.batch_size = batch_size
        self.torch = torch

    def support(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        torch = self.torch
        scores: list[float] = []
        for i in range(0, len(pairs), self.batch_size):
            check_step()
            batch = pairs[i : i + self.batch_size]
            prompts = [HHEM_PROMPT.format(text1=premise, text2=claim) for premise, claim in batch]
            inputs = self.tokenizer(prompts, return_tensors="pt", padding=True)
            with torch.no_grad():
                logits = self.model(**inputs).logits[:, 0, :]
            probabilities = torch.softmax(logits, dim=-1)[:, 1]
            scores.extend(float(p) for p in probabilities)
        return scores
