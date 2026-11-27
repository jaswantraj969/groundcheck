"""Freeze every test-time threshold from SQuAD calibration data (final test protocol, section 3).

For each system of evals.final: the alpha thresholds (select_threshold, ADR-0004; checked equal to
evals/results/calibration_squad_v2.json), the fixed-coverage thresholds at 10, 20 and 50% (the
calibration score of the ceil(c x n)-th best question), the calibration coverage and selective
error at each of those, and the 200-threshold AURC grid. Reads calibration data only.

Usage: python -m evals.runners.freeze_thresholds
Writes evals/frozen/final_thresholds.json (committed with the protocol; its sha256 is in it).
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

from evals.final import ALPHAS, DELTA, FIXED_COVERAGES, LABELS, VERIFIERS, final_systems
from evals.metrics.aurc import grid_from_calibration
from evals.provenance import provenance
from evals.records import load_records
from evals.selective import summarise_at
from groundcheck.policy.selection import select_threshold
from groundcheck.policy.stats import cp_interval
from groundcheck.runtime.atomic import write_text_atomic
from groundcheck.runtime.memory import FAILED_CHECK_EXIT_CODE, run_guarded

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evals" / "frozen" / "final_thresholds.json"
N = 2000


def as_json(t: float) -> float | str:
    return "inf" if math.isinf(t) and t > 0 else t


def main(argv: list[str] | None = None) -> int:
    records = load_records("calibration", N, list(VERIFIERS))
    v2 = json.loads((ROOT / "evals/results/calibration_squad_v2.json").read_text())
    v2_thresholds = {
        s["name"]: {a: p["threshold"] for a, p in s["per_alpha"].items()}
        for s in v2["systems"] + v2["g3_candidates"]
        if "per_alpha" in s
    }
    frozen: dict[str, Any] = {}
    mismatches = []
    for system in final_systems(records):
        entry: dict[str, Any] = {"label": LABELS.get(system.name, "")}
        if system.name == "G0":
            entry["note"] = "always answers when the draft has a claim; no threshold"
            frozen[system.name] = entry
            continue
        entry["alpha"] = {}
        for alpha in ALPHAS:
            sel = select_threshold(system.scores, system.errors_at, alpha, DELTA)
            entry["alpha"][str(alpha)] = {
                "threshold": as_json(sel.threshold),
                "calibration_coverage": sel.coverage,
                "calibration_error": sel.empirical_error,
                "calibration_upper_bound": sel.upper_bound,
            }
            key = system.name.replace("G3:", "G3v2:")
            if key in v2_thresholds and v2_thresholds[key][str(alpha)] != as_json(sel.threshold):
                mismatches.append((system.name, alpha))
        finite = np.sort(system.scores[np.isfinite(system.scores)])[::-1]
        entry["fixed_coverage"] = {}
        for level in FIXED_COVERAGES:
            k = max(1, math.ceil(level * len(records) - 1e-9))
            t = float(finite[min(k, finite.size) - 1])
            out = summarise_at(system, records, t)
            low, high = cp_interval(int(out["wrong"] or 0), int(out["answered"] or 0), 0.05)
            entry["fixed_coverage"][str(level)] = {
                "threshold": t,
                "calibration_coverage": out["coverage"],
                "calibration_answered": out["answered"],
                "calibration_wrong": out["wrong"],
                "calibration_error": out["selective_error"],
                "calibration_error_ci95": [low, high],
            }
        entry["aurc_grid"] = grid_from_calibration(system.scores)
        frozen[system.name] = entry
    if mismatches:
        print(f"STOPPED: alpha thresholds differ from calibration_squad_v2.json: {mismatches}")
        return FAILED_CHECK_EXIT_CODE
    payload = {
        "protocol": "docs/evaluation/final-test-protocol.md",
        "source": "SQuAD 2.0 calibration split, first 2000 questions, GENCFG-3 generation",
        "alphas": list(ALPHAS),
        "delta": DELTA,
        "fixed_coverages": list(FIXED_COVERAGES),
        "systems": frozen,
        "provenance": provenance(),
    }
    text = json.dumps(payload, indent=1, sort_keys=True) + "\n"
    write_text_atomic(OUT, text)
    print(f"wrote {OUT} sha256={hashlib.sha256(text.encode()).hexdigest()}")
    for name, entry in frozen.items():
        if "fixed_coverage" in entry:
            fc = {
                k: (round(v["threshold"], 6), round(v["calibration_coverage"], 4),
                    round(v["calibration_error"], 4))
                for k, v in entry["fixed_coverage"].items()
            }  # fmt: skip
            al = {k: v["threshold"] for k, v in entry["alpha"].items()}
            grid = len(entry["aurc_grid"])
            print(f"{name}: alpha {al}; fixed coverage (t, cov, err) {fc}; grid {grid}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
