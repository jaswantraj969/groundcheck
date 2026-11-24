"""CPU inference for encoder models exported to ONNX (embeddings and cross-encoders).

Single-threaded intra-op by default keeps RAM and CPU use predictable next to the LLM; the
thread count is configurable. Every call checks the memory guard first.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from groundcheck.runtime.memory import check_step

# From the bge-small-en-v1.5 model card: queries for retrieval get this instruction prefix;
# passages are encoded without it.
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def _session(model_dir: Path, threads: int | None) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads or int(os.environ.get("GROUNDCHECK_ORT_THREADS", "4"))
    options.inter_op_num_threads = 1
    return ort.InferenceSession(
        str(model_dir / "onnx" / "model.onnx"), options, providers=["CPUExecutionProvider"]
    )


class TextEmbedder(Protocol):
    def embed(self, texts: list[str], batch_size: int = 16) -> np.ndarray: ...

    def embed_queries(self, queries: list[str], batch_size: int = 16) -> np.ndarray: ...


class _Encoder:
    def __init__(self, model_dir: Path, max_length: int = 512, threads: int | None = None):
        self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=max_length)
        self.tokenizer.enable_padding()
        self.session = _session(model_dir, threads)
        self.input_names = {i.name for i in self.session.get_inputs()}

    def _feed(self, encodings: list[object]) -> dict[str, np.ndarray]:
        ids = np.array([e.ids for e in encodings], dtype=np.int64)  # type: ignore[attr-defined]
        mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)  # type: ignore[attr-defined]
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.input_names:
            feed["token_type_ids"] = np.array(
                [e.type_ids for e in encodings],  # type: ignore[attr-defined]
                dtype=np.int64,
            )
        return feed


class Embedder(_Encoder):
    """bge-style embedder: CLS pooling, L2-normalised."""

    def __init__(self, model_dir: Path, query_prefix: str = BGE_QUERY_PREFIX, **kwargs: int):
        super().__init__(model_dir, **kwargs)
        self.query_prefix = query_prefix

    def embed(self, texts: list[str], batch_size: int = 16) -> np.ndarray:
        out: list[np.ndarray] = []
        for i in range(0, len(texts), batch_size):
            check_step()
            batch = self.tokenizer.encode_batch(texts[i : i + batch_size])
            hidden = self.session.run(None, self._feed(list(batch)))[0]
            cls = hidden[:, 0, :]
            out.append(cls / np.linalg.norm(cls, axis=1, keepdims=True))
        if not out:
            return np.zeros((0, 0), dtype=np.float32)
        return np.vstack(out).astype(np.float32)

    def embed_queries(self, queries: list[str], batch_size: int = 16) -> np.ndarray:
        return self.embed([self.query_prefix + q for q in queries], batch_size)


class CrossEncoder(_Encoder):
    """Scores (first, second) text pairs; returns raw logits, shape (n, labels)."""

    def logits(self, pairs: list[tuple[str, str]], batch_size: int = 8) -> np.ndarray:
        out: list[np.ndarray] = []
        for i in range(0, len(pairs), batch_size):
            check_step()
            batch = self.tokenizer.encode_batch(list(pairs[i : i + batch_size]))
            logits = self.session.run(None, self._feed(list(batch)))[0]
            out.append(np.asarray(logits, dtype=np.float32).reshape(len(batch), -1))
        if not out:
            return np.zeros((0, 0), dtype=np.float32)
        return np.vstack(out)


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return np.asarray(exp / exp.sum(axis=1, keepdims=True))
