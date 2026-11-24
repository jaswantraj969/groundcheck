"""Verifier metrics on RAGTruth from sealed stage files (no model runs here).

Claim level: each claim (CS-1 split of a response) has a gold label (overlaps an annotated
span) and a support score. Response level: a response is hallucinated if it has any annotated
span; its score is the lowest support among its claims (a response with no claims is skipped).
Metrics per evals/metrics/verifier.py, overall and per task. Cost: seconds per claim (median
over responses of seconds / claims) and per response, labelled with the power state.

Usage: python -m evals.runners.verifier_metrics --stage-suffix _first20 --out NAME
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

from evals.metrics.verifier import all_metrics
from evals.provenance import provenance
from evals.stages import read_rows, sealed_rows, stage_path
from groundcheck.runtime.atomic import mark_done, write_text_atomic
from groundcheck.verify.factory import VERIFIER_IDS

ROOT = Path(__file__).resolve().parents[2]
TASKS = ("QA", "Summary", "Data2txt")


def metrics_for(rows: list[dict[str, Any]]) -> dict[str, Any]:
    claims = [c for r in rows for c in r["claims"]]
    responses = [r for r in rows if r["claims"]]
    claim_level = all_metrics([c["support"] for c in claims], [c["hallucinated"] for c in claims])
    response_level = all_metrics(
        [min(c["support"] for c in r["claims"]) for r in responses],
        [any(c["hallucinated"] for c in r["claims"]) for r in responses],
    )
    return {"claim_level": claim_level, "response_level": response_level}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="ragtruth-cal")
    parser.add_argument("--stage-suffix", default="")
    parser.add_argument("--out", required=True)
    parser.add_argument("--verifiers", nargs="*", default=list(VERIFIER_IDS))
    args = parser.parse_args(argv)

    result: dict[str, Any] = {"split": args.split, "verifiers": {}}
    for verifier_id in args.verifiers:
        path = stage_path(args.split, f"verify_{verifier_id}{args.stage_suffix}")
        if not path.exists():
            continue
        rows = sealed_rows(path, len(read_rows(path)))
        per_claim = [r["seconds"] / len(r["claims"]) for r in rows if r["claims"]]
        powers = {s: sum(r["power"] == s for r in rows) for s in ("ac", "battery", "unknown")}
        result["verifiers"][verifier_id] = {
            "name": rows[0]["verifier"],
            "version": rows[0]["verifier_version"],
            "responses": len(rows),
            "claims": sum(len(r["claims"]) for r in rows),
            "overall": metrics_for(rows),
            "by_task": {
                t: metrics_for([r for r in rows if r["task"] == t])
                for t in TASKS
                if any(r["task"] == t and r["claims"] for r in rows)
            },
            "cost": {
                "seconds_per_claim_median": round(statistics.median(per_claim), 4),
                "seconds_per_response_median": round(
                    statistics.median(r["seconds"] for r in rows), 4
                ),
                "power": powers,
                "latency_quotable": powers["ac"] == len(rows),
            },
            "stage_file": str(path.relative_to(ROOT)),
        }
    result["provenance"] = provenance(stage_suffix=args.stage_suffix)
    out = ROOT / "evals" / "results" / f"{args.out}.json"
    write_text_atomic(out, json.dumps(result, indent=1) + "\n")
    mark_done(out)
    for verifier_id, data in result["verifiers"].items():
        claim = data["overall"]["claim_level"]
        print(
            f"{verifier_id}: claims={data['claims']} auc={claim['roc_auc']} f1={claim['f1']} "
            f"brier={claim['brier']:.4f} s/claim={data['cost']['seconds_per_claim_median']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
