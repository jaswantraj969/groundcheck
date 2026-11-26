"""Measured throughput of each verifier stage, for step timeouts and run-time estimates.

Reads the stage files (rows computed in this repository; rows copied from a full-set file are
excluded) and reports, per stage: items measured, mean and median seconds per item, power
state, and the projected time for the remaining items. Means are used for projections because a
few long items dominate the total.

Usage: python -m evals.runners.throughput
Writes docs/progress/logs/verifier-throughput.txt and evals/results/dev/verifier_throughput.json.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from evals.stages import read_rows, stage_path
from groundcheck.runtime.atomic import write_text_atomic
from groundcheck.runtime.memory import run_guarded

ROOT = Path(__file__).resolve().parents[2]
VERIFIERS = ("V1", "V2", "V3-17m", "V3-32m", "V3-68m")
TOTALS = {"ragtruth-cal": 225, "calibration": 2000}


def measure(split: str, name: str, total: int) -> dict[str, Any] | None:
    rows = read_rows(stage_path(split, name))
    timed = [r for r in rows if "reused_from" not in r]
    if not timed:
        return None
    seconds = [float(r["seconds"]) for r in timed]
    mean = statistics.fmean(seconds)
    remaining = total - len(rows)
    return {
        "split": split,
        "stage": name,
        "rows_present": len(rows),
        "items_timed": len(timed),
        "mean_seconds_per_item": round(mean, 4),
        "median_seconds_per_item": round(statistics.median(seconds), 4),
        "power": dict(Counter(r["power"] for r in timed)),
        "remaining_items": remaining,
        "projected_minutes_remaining": round(remaining * mean / 60, 1),
    }


def main(argv: list[str] | None = None) -> int:
    results = []
    for split, total in TOTALS.items():
        for v in VERIFIERS:
            out = measure(split, f"verify_{v}", total)
            if out:
                results.append(out)
        if split == "ragtruth-cal":
            out = measure(split, "verify_V3-17m_all", 1350)
            if out:
                results.append(out | {"note": "full set (not reported); source of reused rows"})
    lines = [
        f"{r['split']}/{r['stage']}: timed {r['items_timed']}, "
        f"mean {r['mean_seconds_per_item']} s, "
        f"median {r['median_seconds_per_item']} s, power {r['power']}, remaining "
        f"{r['remaining_items']} -> {r['projected_minutes_remaining']} min"
        for r in results
    ]
    text = "\n".join(lines) + "\n"
    (ROOT / "docs/progress/logs/verifier-throughput.txt").write_text(text, encoding="utf-8")
    write_text_atomic(
        ROOT / "evals/results/dev/verifier_throughput.json", json.dumps(results, indent=1) + "\n"
    )
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
