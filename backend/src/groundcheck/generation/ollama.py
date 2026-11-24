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
        timeout: float = 600.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.cache = cache
        self.num_gpu = num_gpu
        self.timeout = timeout
        self.digest = model_digest(self.base_url, model)

    def options(self) -> dict[str, Any]:
        options: dict[str, Any] = {"temperature": 0, "seed": SEED, "num_ctx": NUM_CTX}
        if self.num_gpu is not None:
            options["num_gpu"] = self.num_gpu
        return options

    def generate(self, question: str, passages: Sequence[tuple[str, str]]) -> Generation:
        """`passages` is [(chunk_id, text)] in rank order."""
        chunk_ids = [cid for cid, _ in passages]
        messages = build_messages(question, [text for _, text in passages])
        payload = {
            "model": self.model,
            "messages": messages,
            "format": SCHEMA,
            "stream": False,
            "options": self.options(),
        }
        key = cache_key(self.model, self.digest, PROMPT_VERSION, input_hash(payload))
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
                "total_duration_ns": body.get("total_duration"),
                "load_duration_ns": body.get("load_duration"),
                "model": self.model,
                "digest": self.digest,
                "prompt_version": PROMPT_VERSION,
                "options": self.options(),
                "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            if self.cache:
                self.cache.put(key, entry)
        raw = str(entry["raw"])
        claims, valid = parse_reply(raw, chunk_ids)
        stats = {k: v for k, v in entry.items() if k != "raw"} | {"cache_key": key}
        return Generation(claims, valid, raw, cached, stats)
