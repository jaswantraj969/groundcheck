"""Check that every row of a generation stage file was made with identical settings.

Rows written by the current code carry a `generation_config`. Older rows are described from what
they recorded: model digest, prompt version and options (from the call statistics), mode, and
the reload policy in force (rows with `runner_rss_gib` were written under ADR-0009's reload every
10 calls; rows without it had no reload rule). Rows are grouped by these settings and compared
with the current settings (GENCFG-2).

--archive moves a file whose rows differ (and the calibration verifier stages built on it) to
<stage dir>/archive/<UTC stamp>/, so they are regenerated rather than mixed. Nothing is deleted.

Usage: python -m evals.runners.check_stage_settings [--split calibration] [--archive]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evals.stages import read_rows, stage_path
from groundcheck.generation.ollama import GENERATION_CONFIG_VERSION, GENERATION_OPTIONS
from groundcheck.generation.prompt import PROMPT_VERSION
from groundcheck.runtime.atomic import marker_path
from groundcheck.runtime.memory import run_guarded

ROOT = Path(__file__).resolve().parents[2]
CURRENT = {
    "version": GENERATION_CONFIG_VERSION,
    "prompt_version": PROMPT_VERSION,
    "options": GENERATION_OPTIONS,
    "mode": "gpu",
    "isolation": "fresh-load-per-request",
}


def settings_of(row: dict[str, Any]) -> dict[str, Any]:
    if "generation_config" in row:
        cfg = row["generation_config"]
        return {
            "version": cfg["version"],
            "model_digest": cfg["model_digest"],
            "prompt_version": cfg["prompt_version"],
            "options": cfg["options"],
            "mode": cfg["mode"],
            "isolation": cfg["isolation"],
        }
    stats = row.get("stats") or {}
    return {
        "version": "GENCFG-1 (no settings record)",
        "model_digest": stats.get("digest"),
        "prompt_version": stats.get("prompt_version"),
        "options": stats.get("options"),
        "mode": row.get("mode", "gpu (not recorded)"),
        "isolation": (
            "prompt-cache reuse; reload every 10 calls (ADR-0009)"
            if "runner_rss_gib" in row
            else "prompt-cache reuse; no reload rule"
        ),
    }


def matches_current(settings: dict[str, Any]) -> bool:
    return all(settings.get(k) == v for k, v in CURRENT.items())


def groups(rows: list[dict[str, Any]]) -> list[tuple[dict[str, Any], list[int]]]:
    out: list[tuple[dict[str, Any], list[int]]] = []
    for index, row in enumerate(rows, start=1):
        settings = settings_of(row)
        for known, members in out:
            if known == settings:
                members.append(index)
                break
        else:
            out.append((settings, [index]))
    return out


def ranges(indices: list[int]) -> str:
    parts: list[str] = []
    start = prev = indices[0]
    for i in [*indices[1:], -1]:
        if i != prev + 1:
            parts.append(f"{start}-{prev}" if start != prev else str(start))
            start = i
        prev = i
    return ", ".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="calibration")
    parser.add_argument("--stage", default="generation_gpu")
    parser.add_argument("--archive", action="store_true")
    args = parser.parse_args(argv)
    path = stage_path(args.split, args.stage)
    rows = read_rows(path)
    print(f"{path}: {len(rows)} rows")
    print(f"current settings: {json.dumps(CURRENT, sort_keys=True)}")
    differing = 0
    for settings, members in groups(rows):
        same = matches_current(settings)
        differing += 0 if same else len(members)
        print(f"- rows {ranges(members)} ({len(members)}): "
              f"{'MATCHES current' if same else 'DIFFERS from current'}")  # fmt: skip
        print(f"    {json.dumps(settings, sort_keys=True)}")
    print(f"ROWS_DIFFERING_FROM_CURRENT={differing}/{len(rows)}")
    if differing and args.archive:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        target = path.parent / "archive" / stamp
        target.mkdir(parents=True, exist_ok=True)
        dependants = (
            sorted(path.parent.glob("verify_*.jsonl")) if args.split == "calibration" else []
        )
        for source in [path, *dependants]:
            for item in (source, marker_path(source)):
                if item.exists():
                    shutil.move(str(item), str(target / item.name))
                    print(f"archived {item.name} -> {target}")
    return 1 if differing and not args.archive else 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
