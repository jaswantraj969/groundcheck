"""Calibration analysis after the diagnosis (ADR-0012), SQuAD calibration only.

Differences from evals.runners.calibrate_squad (whose result is kept unchanged):
- alpha in {0.05, 0.10, 0.20};
- drafts whose claims are all absence statements count as abstentions (all systems);
- systems: G0, G1, G2-V1, G2-V2, G2-V3, G2-V4a, G2-V4b (in-domain upper bound), the five earlier
  G3 candidates, and the eight ADR-0012 G3 candidates;
- G3 rule (ADR-0012): highest coverage at alpha 0.10; ties by coverage at 0.20, then 0.05, then
  the listed order. G3-deployable: the same rule over the candidates without V4b;
- every system's full frontier (score quantiles) and its selective error at coverage 5, 10, 20,
  30, 50, 70% with exact 95% intervals;
- a sensitivity table with the secondary correctness rule (token F1 >= 0.5). Thresholds are
  chosen with the primary rule only.

Usage: python -m evals.runners.calibrate_squad_v2 --n 2000 --v3 V3-17m
Writes evals/results/calibration_squad_v2.json and figures/calibration_squad_v2_frontier.png.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

from evals.metrics.bootstrap import grouped_bootstrap_mean
from evals.provenance import provenance
from evals.records import load_records
from evals.runners.calibrate_squad import frontier, plot, threshold_json
from evals.runners.diagnose_calibration import COVERAGES, at_coverage
from evals.selective import (
    DEPLOYABLE_V2,
    Record,
    System,
    g0,
    g1,
    g2,
    g3_candidates,
    g3_candidates_v2,
    summarise_at,
)
from groundcheck.policy.selection import select_threshold
from groundcheck.policy.stats import cp_interval
from groundcheck.runtime.atomic import mark_done, write_text_atomic
from groundcheck.runtime.memory import run_guarded

ROOT = Path(__file__).resolve().parents[2]
ALPHAS = (0.05, 0.10, 0.20)
DELTA = 0.05
UPPER_BOUND_NOTE = "in-domain upper bound: V4b was trained on SQuAD 2.0 (ADR-0012)"


def systems_for(records: list[Record], v3: str) -> tuple[list[System], list[System], list[System]]:
    base = [g0(records), g1(records)]
    base += [g2(records, v) for v in ("V1", "V2", v3, "V4a", "V4b")]
    return base, g3_candidates(records, v3), g3_candidates_v2(records, v3)


def evaluate(system: System, records: list[Record]) -> dict[str, Any]:
    groups = [r.title for r in records]
    result: dict[str, Any] = {"name": system.name}
    if "V4b" in system.name:
        result["label"] = UPPER_BOUND_NOTE
    if system.name == "G0":
        point = summarise_at(system, records, -math.inf)
        low, high = cp_interval(int(point["wrong"] or 0), int(point["answered"] or 0), 0.05)
        answered = np.isfinite(system.scores)
        result["operating_point"] = point | {
            "error_ci95": [low, high],
            "coverage_ci95_by_article": grouped_bootstrap_mean(answered.astype(float), groups),
        }
        return result
    result["per_alpha"] = {}
    for alpha in ALPHAS:
        selection = select_threshold(system.scores, system.errors_at, alpha, DELTA)
        point = summarise_at(system, records, selection.threshold)
        answered = np.isfinite(system.scores) & (system.scores >= selection.threshold)
        result["per_alpha"][str(alpha)] = {
            "threshold": threshold_json(selection.threshold),
            "upper_bound_at_selection": selection.upper_bound,
            "levels_passing": sum(c.passed for c in selection.candidates),
            **point,
            "coverage_ci95_by_article": grouped_bootstrap_mean(answered.astype(float), groups),
        }
    result["frontier"] = frontier(system, records)
    result["at_coverage"] = [at_coverage(system, records, c) for c in COVERAGES]
    return result


def choose(candidates: list[dict[str, Any]], allowed: tuple[str, ...] | None = None) -> str:
    pool = [
        (i, c)
        for i, c in enumerate(candidates)
        if allowed is None or c["name"].split(":", 1)[1] in allowed
    ]

    def key(item: tuple[int, dict[str, Any]]) -> tuple[float, float, float, int]:
        index, data = item
        pa = data["per_alpha"]
        return (pa["0.1"]["coverage"], pa["0.2"]["coverage"], pa["0.05"]["coverage"], -index)

    return str(max(pool, key=key)[1]["name"])


def sensitivity(records_f1: list[Record], v3: str) -> list[dict[str, Any]]:
    """Selective error with the token-F1 rule at fixed coverage (no threshold selection)."""
    base, old_g3, new_g3 = systems_for(records_f1, v3)
    out: list[dict[str, Any]] = []
    for system in [*base, *old_g3, *new_g3]:
        if system.name == "G0":
            point = summarise_at(system, records_f1, -math.inf)
            out.append({"name": "G0", "coverage": point["coverage"],
                        "selective_error": point["selective_error"]})  # fmt: skip
            continue
        rows = [at_coverage(system, records_f1, c) for c in COVERAGES]
        out.append({"name": system.name, "at_coverage": rows})
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--v3", required=True)
    parser.add_argument("--out", default="calibration_squad_v2")
    args = parser.parse_args(argv)
    verifiers = ["V1", "V2", args.v3, "V4a", "V4b"]
    records = load_records("calibration", args.n, verifiers)
    base, old_g3, new_g3 = systems_for(records, args.v3)
    results = [evaluate(s, records) for s in base]
    old = [evaluate(s, records) for s in old_g3]
    new = [evaluate(s, records) for s in new_g3]
    g3 = choose(new)
    g3_deployable = choose(new, DEPLOYABLE_V2)
    reached = {
        str(alpha): sorted(
            d["name"] for d in [*results, *old, *new]
            if d["name"] != "G0" and d["per_alpha"][str(alpha)]["coverage"] > 0
        )
        for alpha in ALPHAS
    }  # fmt: skip
    records_f1 = load_records("calibration", args.n, verifiers, rule="f1")
    payload = {
        "split": "calibration",
        "n": len(records),
        "answerable": sum(r.answerable for r in records),
        "unanswerable": sum(not r.answerable for r in records),
        "generation_failures": sum(r.generation_failed for r in records),
        "absence_only_drafts": sum(r.absence_only for r in records),
        "alphas": list(ALPHAS),
        "delta": DELTA,
        "verifiers": verifiers,
        "systems": results,
        "g3_candidates_earlier": old,
        "g3_candidates": new,
        "g3_choice": g3,
        "g3_choice_uses_upper_bound": "V4b" in g3,
        "g3_deployable_choice": g3_deployable,
        "g3_rule": "highest coverage at alpha 0.10; ties: alpha 0.20, then 0.05, then listed order",
        "systems_with_positive_coverage_per_alpha": reached,
        "sensitivity_token_f1": sensitivity(records_f1, args.v3),
        "provenance": provenance(n=args.n, v3=args.v3, adr="ADR-0012"),
    }
    out_dir = ROOT / "evals" / "results"
    out = out_dir / f"{args.out}.json"
    write_text_atomic(out, json.dumps(payload, indent=1) + "\n")
    mark_done(out)
    chosen = [c for c in new if c["name"] in {g3, g3_deployable}]
    plot([*results, *chosen], out_dir / "figures" / f"{args.out}_frontier.png",
         f"SQuAD 2.0 calibration v2, n={len(records)} (ADR-0012)")  # fmt: skip
    for data in [*results, *new]:
        if data["name"] == "G0":
            p = data["operating_point"]
            print(f"G0: coverage={p['coverage']:.4f} error={p['selective_error']}")
            continue
        cells = [f"a={a}: t={p['threshold']} cov={p['coverage']:.4f}"
                 for a, p in data["per_alpha"].items()]  # fmt: skip
        print(data["name"], "; ".join(cells))
    print(f"G3 choice: {g3} (uses V4b: {'V4b' in g3}); G3-deployable: {g3_deployable}")
    print(f"systems with coverage > 0 per alpha: {json.dumps(reached)}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
