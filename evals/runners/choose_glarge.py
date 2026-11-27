"""G-large selection (ADR-0013): the first candidate that loads 100% in VRAM.

For each candidate in order that is present in Ollama: load it with the GENCFG-3 options
(num_ctx 4096 and the rest), read /api/ps, record size, size in VRAM, the runner's resident
memory and the used VRAM, then unload. The first candidate fully in VRAM is written to
evals/results/dev/glarge_choice.json. Candidates not yet pulled are reported as such.

Usage: python -m evals.runners.choose_glarge
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from evals.provenance import provenance
from groundcheck.config import get_settings
from groundcheck.generation.ollama import GENERATION_OPTIONS
from groundcheck.runtime.atomic import write_text_atomic
from groundcheck.runtime.gpu import ollama_split, preload, runner_rss_gib, unload, vram_used_mib
from groundcheck.runtime.memory import FAILED_CHECK_EXIT_CODE, free_gib, run_guarded

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (
    "qwen2.5:7b-instruct-q4_K_M",
    "qwen2.5:7b-instruct-q4_0",
    "mistral:7b-instruct-v0.3-q4_0",
)


def installed(base: str) -> dict[str, str]:
    tags = httpx.get(f"{base}/api/tags", timeout=30).json()
    return {m["name"]: m["digest"] for m in tags.get("models", [])}


def licence_head(base: str, model: str) -> str:
    body = httpx.post(f"{base}/api/show", json={"model": model}, timeout=60).json()
    text = str(body.get("license") or "")
    return " ".join(text.split())[:120]


def main(argv: list[str] | None = None) -> int:
    base = get_settings().ollama_url
    present = installed(base)
    report: list[dict[str, Any]] = []
    chosen: dict[str, Any] | None = None
    for model in CANDIDATES:
        if model not in present:
            report.append({"model": model, "status": "not pulled"})
            continue
        unload(base, model)
        time.sleep(2)
        free_before = free_gib()
        preload(base, model, GENERATION_OPTIONS)
        split = ollama_split(base, model) or {}
        fraction = float(split.get("vram_fraction") or 0.0)
        entry: dict[str, Any] = {
            "model": model,
            "digest": present[model],
            "options": GENERATION_OPTIONS,
            "size_bytes": split.get("size_bytes"),
            "size_vram_bytes": split.get("size_vram_bytes"),
            "vram_fraction": split.get("vram_fraction"),
            "runner_rss_gib": round(runner_rss_gib(), 3),
            "vram_used_mib": vram_used_mib(),
            "free_ram_gib_before_load": round(free_before, 3),
            "free_ram_gib_after_load": round(free_gib(), 3),
            "licence_text_start": licence_head(base, model),
        }
        unload(base, model)
        fits = fraction >= 0.999
        entry["status"] = "fits 100% in VRAM" if fits else "does not fit fully in VRAM"
        report.append(entry)
        print(json.dumps(entry), flush=True)
        if fits:
            chosen = entry
            break
    out = ROOT / "evals/results/dev/glarge_choice.json"
    write_text_atomic(
        out,
        json.dumps({"candidates": report, "chosen": chosen, "provenance": provenance()}, indent=1)
        + "\n",
    )
    if chosen is None:
        print("no candidate fits fully in VRAM (or none pulled yet)", file=sys.stderr)
        return FAILED_CHECK_EXIT_CODE
    print(f"chosen: {chosen['model']}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
