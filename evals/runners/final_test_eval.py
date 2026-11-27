"""Final evaluation of the frozen systems (docs/evaluation/final-test-protocol.md, sections 3-5).

Uses only the thresholds frozen in evals/frozen/final_thresholds.json; nothing is chosen here.
For every system: the alpha operating points and the fixed-coverage operating points at their
frozen thresholds (coverage with an article-bootstrap interval, selective error with an exact
interval, unanswerable-question behaviour), AURC on the frozen grid with an article-bootstrap
interval, and the frontier on the grid. The token-F1 sensitivity (fixed-coverage points and AURC)
is written separately.

--split test is allowed only inside the final test run (GROUNDCHECK_FINAL_TEST_READ=1); the dry
run uses --split calibration with --out-dir evals/results/dryrun.

Usage: python -m evals.runners.final_test_eval --split test --out-dir evals/results/final
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

from evals.final import FIXED_COVERAGES, LABELS, VERIFIERS, final_systems
from evals.metrics.aurc import aurc_with_ci, matrices
from evals.metrics.bootstrap import grouped_bootstrap_mean
from evals.provenance import provenance
from evals.records import load_records
from evals.runners.calibrate_squad import plot
from evals.selective import Record, System, summarise_at
from groundcheck.policy.stats import cp_interval
from groundcheck.runtime.atomic import mark_done, write_text_atomic
from groundcheck.runtime.memory import run_guarded

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "evals" / "frozen" / "final_thresholds.json"
N = 2000


def threshold_value(t: float | str) -> float:
    return math.inf if t == "inf" else float(t)


def point(system: System, records: list[Record], threshold: float) -> dict[str, Any]:
    out = summarise_at(system, records, threshold)
    low, high = cp_interval(int(out["wrong"] or 0), int(out["answered"] or 0), 0.05)
    if math.isinf(threshold) and threshold > 0:
        answered = np.zeros(len(records))
    else:
        answered = (np.isfinite(system.scores) & (system.scores >= threshold)).astype(float)
    groups = [r.title for r in records]
    return out | {
        "threshold": "inf" if math.isinf(threshold) else threshold,
        "error_ci95": [low, high],
        "coverage_ci95_by_article": grouped_bootstrap_mean(answered, groups),
    }


def evaluate(
    system: System, records: list[Record], frozen: dict[str, Any], with_alpha: bool = True
) -> dict[str, Any]:
    groups = [r.title for r in records]
    result: dict[str, Any] = {"name": system.name, "label": LABELS.get(system.name, "")}
    if system.name == "G0":
        p = point(system, records, -math.inf)
        p["threshold"] = None
        result["operating_point"] = p
        err = p["selective_error"] or 0.0
        result["aurc"] = {"aurc": p["coverage"] * err, "max_coverage": p["coverage"],
                          "note": "single point: coverage x selective error"}  # fmt: skip
        return result
    if with_alpha:
        result["alpha"] = {
            a: point(system, records, threshold_value(v["threshold"]))
            for a, v in frozen["alpha"].items()
        }
    result["fixed_coverage"] = {
        c: point(system, records, float(v["threshold"]))
        | {"calibration_coverage": v["calibration_coverage"],
           "calibration_error": v["calibration_error"]}
        for c, v in frozen["fixed_coverage"].items()
    }  # fmt: skip
    grid = frozen["aurc_grid"]
    answered, wrong = matrices(system.scores, system.errors_at, grid)
    result["aurc"] = aurc_with_ci(answered, wrong, groups)
    frontier = []
    n = len(records)
    for k, t in enumerate(grid):
        a, w = int(answered[:, k].sum()), int(wrong[:, k].sum())
        low, high = cp_interval(w, a, 0.05)
        frontier.append(
            {
                "threshold": t,
                "answered": a,
                "wrong": w,
                "coverage": a / n,
                "selective_error": w / a if a else None,
                "error_ci95": [low, high],
            }
        )
    result["frontier"] = frontier
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args(argv)
    out_dir = ROOT / args.out_dir
    frozen_text = FROZEN.read_text(encoding="utf-8")
    frozen = json.loads(frozen_text)["systems"]
    frozen_sha = hashlib.sha256(frozen_text.encode()).hexdigest()

    records = load_records(args.split, N, list(VERIFIERS))
    systems = final_systems(records)
    results = [evaluate(s, records, frozen.get(s.name, {})) for s in systems]
    noans = sum(not r.answerable for r in records)
    payload = {
        "split": args.split,
        "n": len(records),
        "answerable": len(records) - noans,
        "unanswerable": noans,
        "generation_failures": sum(r.generation_failed for r in records),
        "absence_only_drafts": sum(r.absence_only for r in records),
        "frozen_thresholds_sha256": frozen_sha,
        "fixed_coverages": list(FIXED_COVERAGES),
        "systems": results,
        "provenance": provenance(split=args.split),
    }
    main_out = out_dir / f"{args.split}_squad_selective.json"
    write_text_atomic(main_out, json.dumps(payload, indent=1) + "\n")
    mark_done(main_out)

    records_f1 = load_records(args.split, N, list(VERIFIERS), rule="f1")
    sensitivity = [
        evaluate(s, records_f1, frozen.get(s.name, {}), with_alpha=False)
        for s in final_systems(records_f1)
    ]
    for entry in sensitivity:
        entry.pop("frontier", None)
    sens_out = out_dir / f"{args.split}_squad_sensitivity_f1.json"
    write_text_atomic(
        sens_out,
        json.dumps({"split": args.split, "rule": "token F1 >= 0.5 (sensitivity only)",
                    "frozen_thresholds_sha256": frozen_sha, "systems": sensitivity,
                    "provenance": provenance(split=args.split)}, indent=1) + "\n",
    )  # fmt: skip
    mark_done(sens_out)
    plot(results, out_dir / "figures" / f"{args.split}_frontier.png",
         f"SQuAD 2.0 {args.split}, n={len(records)}, frozen thresholds")  # fmt: skip

    for r in results:
        if r["name"] == "G0":
            p = r["operating_point"]
            print(f"G0: coverage {p['coverage']:.4f} error {p['selective_error']}")
            continue
        fc = {c: (round(v["coverage"], 4), v["selective_error"] and round(v["selective_error"], 4))
              for c, v in r["fixed_coverage"].items()}  # fmt: skip
        print(f"{r['name']}: fixed (coverage, error) {fc}; AURC {r['aurc']['aurc']:.4f}")
    print(f"wrote {main_out} and {sens_out}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
