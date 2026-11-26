"""Ollama client for cited generation, with schema validation and a replay cache.

Every call is deterministic in its settings (temperature 0, fixed seed, fixed context size) and
is cached under (model, model digest, prompt version, input hash), so a resumed run reuses the
recorded reply and never calls the model twice for the same input.
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from groundcheck.generation.prompt import PROMPT_VERSION, SCHEMA, alias, build_messages
from groundcheck.runtime.cache import OutputCache, cache_key, input_hash
from groundcheck.runtime.memory import check_step

SEED = 42
NUM_CTX = 4096
# Hard cap on output tokens. The schema asks for one to three short sentences; the longest of
# the first 412 calibration replies was 124 tokens (median 25). Without a cap one reply ran for
# 27053 tokens (docs/progress/logs/diagnose-runaway-generation.txt).
NUM_PREDICT = 256
# Version of the generation settings: model options, output cap, isolation (ADR-0010).
GENERATION_CONFIG_VERSION = "GENCFG-3"  # GENCFG-2 with prompt GEN-2 (ADR-0012)
GENERATION_OPTIONS: dict[str, Any] = {
    "temperature": 0,
    "seed": SEED,
    "num_ctx": NUM_CTX,
    "num_predict": NUM_PREDICT,
}
MODEL_DEFAULT = "llama3.2:3b"
# Per-request timeout: 256 tokens at about 45 tokens/s take about 6 s, plus prompt processing.
REQUEST_TIMEOUT_SECONDS = 60.0


class ClaimOut(BaseModel):
    text: str
    citations: list[str]


class AnswerOut(BaseModel):
    claims: list[ClaimOut]


@dataclass
class Claim:
    text: str
    cited_chunk_ids: list[str]
    invalid_citations: list[str] = field(default_factory=list)


@dataclass
class Generation:
    claims: list[Claim]
    schema_valid: bool
    raw: str
    cached: bool
    stats: dict[str, Any]


def model_digest(base_url: str, model: str) -> str:
    tags = httpx.get(f"{base_url}/api/tags", timeout=30).json()
    for entry in tags.get("models", []):
        if entry.get("name") == model or entry.get("model") == model:
            return str(entry["digest"])
    raise RuntimeError(f"model {model} is not available in Ollama at {base_url}")


def parse_reply(raw: str, chunk_ids: Sequence[str]) -> tuple[list[Claim], bool]:
    """Validate the reply against the schema and map aliases back to chunk ids."""
    try:
        answer = AnswerOut.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError):
        return [], False
    lookup = {alias(i): cid for i, cid in enumerate(chunk_ids)}
    claims: list[Claim] = []
    for item in answer.claims:
        text = " ".join(item.text.split())
        if not text:
            continue
        cited: list[str] = []
        invalid: list[str] = []
        for ref in item.citations:
            key = ref.strip().strip("[]").upper()
            if key in lookup and lookup[key] not in cited:
                cited.append(lookup[key])
            elif key not in lookup:
                invalid.append(ref)
        claims.append(Claim(text, cited, invalid))
    return claims, True


class OllamaGenerator:
    def __init__(
        self,
        base_url: str,
        model: str,
        cache: OutputCache | None = None,
        num_gpu: int | None = None,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.cache = cache
        self.num_gpu = num_gpu
        self.timeout = timeout
        self.digest = model_digest(self.base_url, model)

    def options(self) -> dict[str, Any]:
        options: dict[str, Any] = dict(GENERATION_OPTIONS)
        if self.num_gpu is not None:
            options["num_gpu"] = self.num_gpu
        return options

    def _payload(self, question: str, passages: Sequence[tuple[str, str]]) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": build_messages(question, [text for _, text in passages]),
            "format": SCHEMA,
            "stream": False,
            "options": self.options(),
        }

    def _key(self, payload: dict[str, Any]) -> str:
        # The settings version is part of the key, so replies made under another isolation or
        # options policy are never reused.
        version = f"{PROMPT_VERSION}+{GENERATION_CONFIG_VERSION}"
        return cache_key(self.model, self.digest, version, input_hash(payload))

    def cached(self, question: str, passages: Sequence[tuple[str, str]]) -> dict[str, Any] | None:
        """The cached reply for this request, without calling the model."""
        if self.cache is None:
            return None
        return self.cache.get(self._key(self._payload(question, passages)))

    def generate(self, question: str, passages: Sequence[tuple[str, str]]) -> Generation:
        """`passages` is [(chunk_id, text)] in rank order."""
        chunk_ids = [cid for cid, _ in passages]
        payload = self._payload(question, passages)
        key = self._key(payload)
        entry = self.cache.get(key) if self.cache else None
        cached = entry is not None
        if entry is None:
            check_step()
            start = time.perf_counter()
            response = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
            response.raise_for_status()
            body = response.json()
            entry = {
                "raw": body["message"]["content"],
                "wall_seconds": time.perf_counter() - start,
                "prompt_eval_count": body.get("prompt_eval_count"),
                "eval_count": body.get("eval_count"),
                "done_reason": body.get("done_reason"),
                "total_duration_ns": body.get("total_duration"),
                "load_duration_ns": body.get("load_duration"),
                "model": self.model,
                "digest": self.digest,
                "prompt_version": PROMPT_VERSION,
                "generation_config_version": GENERATION_CONFIG_VERSION,
                "options": self.options(),
                "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            if self.cache:
                self.cache.put(key, entry)
        raw = str(entry["raw"])
        claims, valid = parse_reply(raw, chunk_ids)
        stats = {k: v for k, v in entry.items() if k != "raw"} | {"cache_key": key}
        return Generation(claims, valid, raw, cached, stats)
