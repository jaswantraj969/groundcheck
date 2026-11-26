"""Pinned model files (R2, R8).

Each model is a Hugging Face repository at a fixed commit. Weight files are checked against the
sha256 that Hugging Face stores as the LFS object id; small text files come from the same
immutable commit URL. Files land in <models dir>/<repo>/<revision>/ (gitignored).

Usage: python -m groundcheck.models.registry [name ...]
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from groundcheck.runtime.download import fetch_verified


@dataclass(frozen=True)
class ModelSpec:
    repo: str
    revision: str
    licence: str
    weights: dict[str, str]  # path in repo -> sha256
    files: tuple[str, ...] = field(default=("config.json", "tokenizer.json"))

    def url(self, path: str) -> str:
        return f"https://huggingface.co/{self.repo}/resolve/{self.revision}/{path}"


MODELS: dict[str, ModelSpec] = {
    "bge-small-en-v1.5": ModelSpec(
        repo="BAAI/bge-small-en-v1.5",
        revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        licence="mit",
        weights={
            "onnx/model.onnx": "828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35"
        },
    ),
    "ms-marco-MiniLM-L6-v2": ModelSpec(
        repo="cross-encoder/ms-marco-MiniLM-L6-v2",
        revision="233902d25c440f23af6f7d6e94d2946bac0bee0a",
        licence="apache-2.0",
        weights={
            "onnx/model.onnx": "5d3e70fd0c9ff14b9b5169a51e957b7a9c74897afd0a35ce4bd318150c1d4d4a"
        },
    ),
    "nli-deberta-v3-xsmall": ModelSpec(
        repo="cross-encoder/nli-deberta-v3-xsmall",
        revision="a150876415327c80daeff35ca6f68f5ed8cf5c24",
        licence="apache-2.0",
        weights={
            "onnx/model.onnx": "7105da41f625c42eca24e9465ec99150d02a80e644659d7a1daa93a6357155d4"
        },
    ),
    # V2: HHEM-2.1-Open weights. Loaded without trust_remote_code: the inference code is
    # reimplemented in groundcheck/verify/hhem.py, with config and tokenizer from the pinned
    # flan-t5-base files below (the remote code would fetch them unpinned).
    "hhem-2.1-open": ModelSpec(
        repo="vectara/hallucination_evaluation_model",
        revision="de9a5e6ba9ba49531a022dba17e35ffeb2a6fad8",
        licence="apache-2.0",
        weights={
            "model.safetensors": "634de18a38cf1e991c1acd0f7a9e0d30f7ea187fba42bb4798f862d3edd31e72"
        },
        files=("config.json", "configuration_hhem_v2.py", "modeling_hhem_v2.py"),
    ),
    "flan-t5-base-tokenizer": ModelSpec(
        repo="google/flan-t5-base",
        revision="7bcac572ce56db69c1ea7c8af255c5d7c9672fc2",
        licence="apache-2.0",
        weights={
            "spiece.model": "d60acb128cf7b7f2536e8f38a5b18a05535c9e14c7a355904270e15b0945ea86"
        },
        files=("config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json"),
    ),
    # V4a (ADR-0012): question-aware NLI.
    "nli-deberta-v3-small": ModelSpec(
        repo="cross-encoder/nli-deberta-v3-small",
        revision="fa2804872c3b4bd748f38c0185cc85775361e735",
        licence="apache-2.0",
        weights={
            "onnx/model.onnx": "59fd8dd78926e15907ab419303179e4196bdedd710e888773e2f0143fe430897"
        },
    ),
    # V4b (ADR-0012): extractive QA no-answer score; in-domain upper bound (trained on SQuAD 2.0).
    "roberta-base-squad2": ModelSpec(
        repo="deepset/roberta-base-squad2",
        revision="adc3b06f79f797d1c575d5479d6f5efe54a9e3b4",
        licence="cc-by-4.0",
        weights={
            "model.safetensors": "ac5db66fdcfecb400345d09787b71009d60805ef9883451071669cf951b5e2c7"
        },
        files=(
            "config.json",
            "vocab.json",
            "merges.txt",
            "tokenizer_config.json",
            "special_tokens_map.json",
        ),
    ),
    **{
        f"tinylettuce-ettin-{size}-en": ModelSpec(
            repo=f"KRLabsOrg/tinylettuce-ettin-{size}-en",
            revision=revision,
            licence="mit",
            weights={"model.safetensors": sha},
            files=(
                "config.json",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
            ),
        )
        for size, revision, sha in (
            (
                "17m",
                "358bde44e672cc11d838f1de1c1bda140109385b",
                "a156b63146bc0d297d83872a94d936968490569e2afe62c820990b3cf1c074e2",
            ),
            (
                "32m",
                "6de4fce44172c405f661093726700a43055ee94e",
                "b85752f1f51a1b3fc25270302dc73f93417e4653dea42f12c9ac487a9b7533bb",
            ),
            (
                "68m",
                "b4600806974fd5ad5808972f611e7f0a130bbde0",
                "12f2d22bb4b4ec31e11e8cb85cfafa874b961f9a7cfec30fdd8eaa5c25710c2b",
            ),
        )
    },
}


def models_dir() -> Path:
    default = Path(__file__).resolve().parents[4] / "models"
    return Path(os.environ.get("GROUNDCHECK_MODELS_DIR", default))


def local_dir(name: str) -> Path:
    spec = MODELS[name]
    return models_dir() / spec.repo.replace("/", "__") / spec.revision


def ensure(name: str) -> Path:
    """Download any missing file of a model and verify weights. Returns the model directory."""
    spec = MODELS[name]
    root = local_dir(name)
    for path in spec.files:
        fetch_verified(spec.url(path), root / path, None)
    for path, sha in spec.weights.items():
        fetch_verified(spec.url(path), root / path, sha)
    return root


def main(argv: list[str]) -> int:
    for name in argv or list(MODELS):
        print(f"{name}: {ensure(name)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
