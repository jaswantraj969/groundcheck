"""Choose the LettuceDetect size for V3 (rule pre-registered in ADR-0007).

Rule: on ragtruth-cal (one response per source), take the claim-level ROC-AUC of each size;
choose the smallest size whose AUC is at least (best AUC - 0.02). Writes
evals/results/v3_choice.json and prints the chosen verifier id.

Usage: python -m evals.runners.choose_v3 --metrics evals/results/verifiers_ragtruth_cal.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from groundcheck.runtime.atomic import mark_done, write_text_atomic

ROOT = Path(__file__).resolve().parents[2]
SIZES = ("V3-17m", "V3-32m", "V3-68m")  # smallest first
MARGIN = 0.02


def choose(aucs: dict[str, float]) -> str:
    best = max(aucs.values())
    return next(size for size in SIZES if size in aucs and aucs[size] >= best - MARGIN)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--metrics", required=True)
    args = parser.parse_args(argv)
    metrics = json.loads(Path(args.metrics).read_text(encoding="utf-8"))["verifiers"]
    aucs = {
        s: float(metrics[s]["overall"]["claim_level"]["roc_auc"]) for s in SIZES if s in metrics
    }
    if not aucs:
        raise SystemExit("no V3 sizes in the metrics file")
    chosen = choose(aucs)
    out = ROOT / "evals" / "results" / "v3_choice.json"
    write_text_atomic(
        out,
        json.dumps(
            {"aucs": aucs, "margin": MARGIN, "chosen": chosen, "metrics_file": args.metrics},
            indent=1,
        )
        + "\n",
    )
    mark_done(out)
    print(chosen)
    return 0


if __name__ == "__main__":
    sys.exit(main())
