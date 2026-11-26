"""Check that generation on a freshly loaded model is reproducible (ADR-0010).

For the first N calibration questions: load the model fresh, generate; load it fresh again,
generate again; compare the two replies byte for byte. Optionally also compare with replies saved
in an older stage file (generated with prompt-cache reuse, before ADR-0010). Nothing is written
to any stage file or cache; a summary goes to docs/progress/logs/.

Usage: python -m evals.runners.check_generation_determinism --n 30 [--compare-with FILE]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from evals.stages import read_rows, sealed_rows, stage_path
from groundcheck.config import get_settings
from groundcheck.generation.ollama import GENERATION_OPTIONS, MODEL_DEFAULT
from groundcheck.generation.prompt import SCHEMA, build_messages
from groundcheck.runtime.gpu import ollama_split, preload, unload
from groundcheck.runtime.memory import run_guarded

ROOT = Path(__file__).resolve().parents[2]


def generate_fresh(base: str, question: str, passages: list[str]) -> tuple[str, dict[str, object]]:
    unload(base, MODEL_DEFAULT)
    preload(base, MODEL_DEFAULT, GENERATION_OPTIONS)
    split = ollama_split(base, MODEL_DEFAULT)
    if split is None or split["vram_fraction"] < 0.999:
        raise SystemExit(f"model not fully in VRAM: {split}")
    body = httpx.post(
        f"{base}/api/chat",
        json={
            "model": MODEL_DEFAULT,
            "messages": build_messages(question, passages),
            "format": SCHEMA,
            "stream": False,
            "options": GENERATION_OPTIONS,
        },
        timeout=120,
    ).json()
    return str(body["message"]["content"]), {
        "eval_count": body.get("eval_count"),
        "done_reason": body.get("done_reason"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=30)
    parser.add_argument("--compare-with", default="")
    args = parser.parse_args(argv)
    base = get_settings().ollama_url
    path = stage_path("calibration", "retrieval")
    retrieved = sealed_rows(path, len(read_rows(path)))[: args.n]
    saved: dict[str, str] = {}
    if args.compare_with:
        saved = {r["qid"]: r["raw"] for r in read_rows(Path(args.compare_with))}
    lines = [
        f"checked_utc={datetime.now(UTC).isoformat(timespec='seconds')}",
        f"options={json.dumps(GENERATION_OPTIONS, sort_keys=True)}",
    ]
    same = differs_from_saved = compared = 0
    seconds: list[float] = []
    for i, row in enumerate(retrieved, start=1):
        passages = [c["text"] for c in row["chunks"]]
        start = time.perf_counter()
        first, info = generate_fresh(base, row["question"], passages)
        seconds.append(time.perf_counter() - start)
        second, _ = generate_fresh(base, row["question"], passages)
        ok = first == second
        same += ok
        note = ""
        if row["qid"] in saved:
            compared += 1
            if saved[row["qid"]] != first:
                differs_from_saved += 1
                note = " differs-from-saved-reuse-reply"
        digest = hashlib.sha256(first.encode()).hexdigest()[:12]
        lines.append(
            f"{i} {row['qid']} {'identical' if ok else 'DIFFERENT'} sha={digest} "
            f"tokens={info['eval_count']} done={info['done_reason']}{note}"
        )
        print(lines[-1], flush=True)
    unload(base, MODEL_DEFAULT)
    lines.append(f"IDENTICAL_ACROSS_TWO_FRESH_LOADS={same}/{len(retrieved)}")
    if compared:
        lines.append(f"DIFFER_FROM_SAVED_REUSE_REPLIES={differs_from_saved}/{compared}")
    lines.append(
        f"SECONDS_PER_ROW_LOAD_PLUS_GENERATE median={sorted(seconds)[len(seconds) // 2]:.2f}"
    )
    out = ROOT / "docs" / "progress" / "logs" / "generation-determinism-check.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines[-3:]))
    return 0 if same == len(retrieved) else 1


if __name__ == "__main__":
    sys.exit(run_guarded(main))
