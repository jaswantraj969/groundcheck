"""P6: thresholds, G3 choice and coverage-error frontier on the SQuAD calibration split.

For each system and each alpha in ALPHAS, the threshold is chosen with
groundcheck.policy.selection.select_threshold (ADR-0004). G0 has no threshold: it is one
operating point. G3 is the candidate in evals.selective.COMBINATIONS with the highest coverage
at alpha = 0.10 on calibration (ties: higher coverage at 0.05, then the order listed).

Frontier: every system is evaluated at its finite score quantiles (FRONTIER_POINTS), giving
coverage and selective error with an exact two-sided 95% Clopper-Pearson interval.

Usage: python -m evals.runners.calibrate_squad --n 2000 --v3 V3-17m [--out NAME]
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
from evals.selective import Record, System, g0, g1, g2, g3_candidates, summarise_at
from groundcheck.policy.selection import select_threshold
from groundcheck.policy.stats import cp_interval
from groundcheck.runtime.atomic import mark_done, write_text_atomic

ROOT = Path(__file__).resolve().parents[2]
ALPHAS = (0.05, 0.10)
DELTA = 0.05
FRONTIER_POINTS = 40


def threshold_json(t: float) -> float | str:
    return "inf" if math.isinf(t) and t > 0 else ("-inf" if math.isinf(t) else t)


def frontier(system: System, records: list[Record]) -> list[dict[str, Any]]:
    finite = system.scores[np.isfinite(system.scores)]
    if finite.size == 0:
        return []
    qs = np.unique(np.quantile(finite, np.linspace(0, 1, FRONTIER_POINTS)))
    points = []
    for t in sorted(qs, reverse=True):
        out = summarise_at(system, records, float(t))
        low, high = cp_interval(int(out["wrong"] or 0), int(out["answered"] or 0), 0.05)
        points.append({"threshold": float(t), **out, "error_ci95": [low, high]})
    return points


def evaluate(system: System, records: list[Record]) -> dict[str, Any]:
    groups = [r.title for r in records]
    result: dict[str, Any] = {"name": system.name, "per_alpha": {}}
    if system.name == "G0":
        point = summarise_at(system, records, -math.inf)
        answered = np.isfinite(system.scores)
        result["operating_point"] = point | {
            "coverage_ci95_by_article": grouped_bootstrap_mean(answered.astype(float), groups)
        }
        return result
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
    return result


def choose_g3(candidates: list[dict[str, Any]]) -> str:
    def key(item: tuple[int, dict[str, Any]]) -> tuple[float, float, int]:
        index, data = item
        return (
            data["per_alpha"]["0.1"]["coverage"],
            data["per_alpha"]["0.05"]["coverage"],
            -index,
        )

    return str(max(enumerate(candidates), key=key)[1]["name"])


def plot(results: list[dict[str, Any]], path: Path, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4.5), dpi=150)
    for data in results:
        if data["name"] == "G0":
            p = data["operating_point"]
            if p["selective_error"] is not None:
                ax.plot(p["coverage"], p["selective_error"], "k*", markersize=10, label="G0")
            continue
        pts = [p for p in data.get("frontier", []) if p["selective_error"] is not None]
        if not pts:
            continue
        cov = [p["coverage"] for p in pts]
        err = [p["selective_error"] for p in pts]
        low = [p["error_ci95"][0] for p in pts]
        high = [p["error_ci95"][1] for p in pts]
        (line,) = ax.plot(cov, err, marker=".", label=data["name"])
        ax.fill_between(cov, low, high, color=line.get_color(), alpha=0.12)
    for alpha in ALPHAS:
        ax.axhline(alpha, color="grey", linestyle="--", linewidth=0.8)
    ax.set_xlabel("coverage (share of questions answered)")
    ax.set_ylabel("selective error (share of answered that are wrong)")
    ax.set_title(title)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, None)
    ax.legend(fontsize=7, loc="upper left")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--v3", required=True)
    parser.add_argument("--out", default="calibration_squad")
    args = parser.parse_args(argv)
    verifiers = ["V1", "V2", args.v3]
    records = load_records("calibration", args.n, verifiers)

    systems = [g0(records), g1(records), *(g2(records, v) for v in verifiers)]
    results = [evaluate(s, records) for s in systems]
    candidates = [evaluate(s, records) for s in g3_candidates(records, args.v3)]
    g3_name = choose_g3(candidates)
    out_dir = ROOT / "evals" / "results"
    payload = {
        "split": "calibration",
        "n": len(records),
        "answerable": sum(r.answerable for r in records),
        "unanswerable": sum(not r.answerable for r in records),
        # Questions where generation failed after retries: abstentions in every system (ADR-0010).
        "generation_failures": sum(r.generation_failed for r in records),
        "alphas": list(ALPHAS),
        "delta": DELTA,
        "verifiers": verifiers,
        "systems": results,
        "g3_candidates": candidates,
        "g3_choice": g3_name,
        "g3_rule": (
            "highest coverage at alpha=0.10 on calibration; ties: coverage at 0.05, then order"
        ),
        "provenance": provenance(n=args.n, v3=args.v3),
    }
    out = out_dir / f"{args.out}.json"
    write_text_atomic(out, json.dumps(payload, indent=1) + "\n")
    mark_done(out)
    chosen = next(c for c in candidates if c["name"] == g3_name)
    plot([*results, chosen], out_dir / "figures" / f"{args.out}_frontier.png",
         f"SQuAD 2.0 calibration, n={len(records)} (thresholds chosen here)")  # fmt: skip
    for data in [*results, chosen]:
        if data["name"] == "G0":
            p = data["operating_point"]
            print(f"G0: coverage={p['coverage']:.3f} error={p['selective_error']}")
            continue
        for alpha, p in data["per_alpha"].items():
            print(
                f"{data['name']} a={alpha}: t={p['threshold']} coverage={p['coverage']:.3f} "
                f"error={p['selective_error']} noans_abstain={p['noans_abstention_rate']}"
            )
    print(f"G3 choice: {g3_name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
