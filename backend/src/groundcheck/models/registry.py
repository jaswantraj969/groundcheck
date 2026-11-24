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
