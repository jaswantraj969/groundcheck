"""Count the calibration generation requests whose bytes differ between prompt GEN-1 and GEN-2.

The generation request is the chat messages built from the question and the 5 retrieved chunks;
the options are the same in both versions. Writes docs/progress/logs/prompt-gen2-changes.txt
with the count and the ids of the changed questions (ADR-0012 section 4b).

Usage: python -m evals.runners.count_prompt_changes
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from evals.stages import read_rows, sealed_rows, stage_path
from groundcheck.generation.prompt import build_messages, build_messages_gen1
from groundcheck.runtime.memory import run_guarded

ROOT = Path(__file__).resolve().parents[2]


def request_sha(messages: list[dict[str, str]]) -> str:
    text = json.dumps(messages, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def changed_rows(split: str = "calibration") -> list[str]:
    path = stage_path(split, "retrieval")
    rows = sealed_rows(path, len(read_rows(path)))
    changed = []
    for row in rows:
        passages = [c["text"] for c in row["chunks"]]
        old = build_messages_gen1(row["question"], passages)
        new = build_messages(row["question"], passages)
        if request_sha(old) != request_sha(new):
            changed.append(str(row["qid"]))
    return changed


def main(argv: list[str] | None = None) -> int:
    path = stage_path("calibration", "retrieval")
    total = len(read_rows(path))
    changed = changed_rows()
    lines = [
        f"calibration requests: {total}",
        f"CHANGED_BY_GEN2={len(changed)}",
        "changed question ids: " + ", ".join(changed),
    ]
    out = ROOT / "docs/progress/logs/prompt-gen2-changes.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines[:2]))
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
