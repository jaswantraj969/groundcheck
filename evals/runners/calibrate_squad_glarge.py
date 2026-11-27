"""Calibration analysis for the G-large generator (ADR-0013), SQuAD calibration only.

Systems: G0, G1, G2-V2, G2-V3, G2-V4a, G2-V4b (in-domain), G2-V5 (in-domain), and the twelve
ADR-0013 G3 candidates. Same alphas (0.05, 0.10, 0.20), threshold rule, absence rule and
correctness rule as the 3B v2 analysis. G3 rule: highest coverage at alpha 0.10; ties by coverage
at 0.20, then 0.05, then the listed order. If every candidate has coverage 0 at all alphas, the
first listed candidate is returned and flagged "no candidate selected on merit". G3-deployable:
the same rule over the four V4a candidates (no V4b, no V5).

Also writes a side-by-side table: the 3B results (evals/results/calibration_squad_v2.json) next
to G-large, selective error at coverage 5-70% with exact intervals.

Usage: python -m evals.runners.calibrate_squad_glarge --n 2000 --v3 V3-17m
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from evals.provenance import provenance
from evals.records import load_records
from evals.runners.calibrate_squad import plot
from evals.runners.calibrate_squad_v2 import ALPHAS, DELTA, choose, evaluate
from evals.selective import DEPLOYABLE_V2, g0, g1, g2, g3_candidates_v3
from evals.stages import read_rows, stage_path
from groundcheck.runtime.atomic import mark_done, write_text_atomic
from groundcheck.runtime.memory import run_guarded

ROOT = Path(__file__).resolve().parents[2]
IN_DOMAIN = ("V4b", "V5")


def side_by_side(three_b: dict[str, Any], large: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_name_3b = {s["name"]: s for s in three_b["systems"] + three_b["g3_candidates"]}
    rows = []
    for system in large:
        name = system["name"]
        key = name.replace("G3v3:", "G3v2:")
        other = by_name_3b.get(key)
        rows.append({
            "system": name,
            "in_domain": any(v in name for v in IN_DOMAIN),
            "glarge": system.get("at_coverage") or system.get("operating_point"),
            "llama3.2_3b": (other.get("at_coverage") or other.get("operating_point"))
            if other else None,
        })  # fmt: skip
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--v3", required=True)
    parser.add_argument("--out", default="calibration_squad_glarge")
    args = parser.parse_args(argv)
    verifiers = ["V2", args.v3, "V4a"]
    records = load_records(
        "calibration", args.n, verifiers, generation="generation_glarge",
        verify_tag="_glarge", reader=True,
    )  # fmt: skip
    base = [g0(records), g1(records)]
    base += [g2(records, v) for v in ("V2", args.v3, "V4a", "V4b", "V5")]
    results = [evaluate(s, records) for s in base]
    candidates = [evaluate(s, records) for s in g3_candidates_v3(records, args.v3)]
    for c in candidates:
        if any(v in c["name"] for v in IN_DOMAIN):
            c["label"] = "in-domain (uses V4b or V5, both trained on SQuAD 2.0)"
    all_zero = all(c["per_alpha"][str(a)]["coverage"] == 0 for c in candidates for a in ALPHAS)
    g3 = choose(candidates)
    g3_deployable = choose(candidates, DEPLOYABLE_V2)
    reached = {
        str(alpha): sorted(
            d["name"] for d in [*results, *candidates]
            if d["name"] != "G0" and d["per_alpha"][str(alpha)]["coverage"] > 0
        )
        for alpha in ALPHAS
    }  # fmt: skip
    generation = read_rows(stage_path("calibration", "generation_glarge"))
    config = generation[0]["generation_config"]
    three_b = json.loads((ROOT / "evals/results/calibration_squad_v2.json").read_text())
    payload = {
        "split": "calibration",
        "generator": {"model": config["model"], "digest": config["model_digest"]},
        "n": len(records),
        "generation_failures": sum(r.generation_failed for r in records),
        "absence_only_drafts": sum(r.absence_only for r in records),
        "alphas": list(ALPHAS),
        "delta": DELTA,
        "systems": results,
        "g3_candidates": candidates,
        "g3_choice": g3,
        "g3_selected_on_merit": not all_zero,
        "g3_choice_in_domain": any(v in g3 for v in IN_DOMAIN),
        "g3_deployable_choice": g3_deployable,
        "systems_with_positive_coverage_per_alpha": reached,
        "side_by_side": side_by_side(three_b, [*results, *candidates]),
        "provenance": provenance(n=args.n, v3=args.v3, adr="ADR-0013"),
    }
    out_dir = ROOT / "evals" / "results"
    out = out_dir / f"{args.out}.json"
    write_text_atomic(out, json.dumps(payload, indent=1) + "\n")
    mark_done(out)
    chosen = [c for c in candidates if c["name"] in {g3, g3_deployable}]
    plot([*results, *chosen], out_dir / "figures" / f"{args.out}_frontier.png",
         f"SQuAD 2.0 calibration, G-large {config['model']}, n={len(records)}")  # fmt: skip
    for data in [*results, *candidates]:
        if data["name"] == "G0":
            p = data["operating_point"]
            print(f"G0: coverage={p['coverage']:.4f} error={p['selective_error']}")
            continue
        cells = [f"a={a}: t={p['threshold']} cov={p['coverage']:.4f}"
                 for a, p in data["per_alpha"].items()]  # fmt: skip
        print(data["name"], "; ".join(cells))
    merit = "on merit" if not all_zero else "NOT on merit (all candidates tie at coverage 0)"
    print(f"G3 choice: {g3} ({merit}); G3-deployable: {g3_deployable}")
    print(f"systems with coverage > 0 per alpha: {json.dumps(reached)}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
