"""Score RAGTruth responses with one verifier, claim by claim (P5).

For each response of the split (sorted response ids), the response is split into claims (CS-1)
and every claim is scored against the full source context: (evidence = context, claim). The
question (QA tasks) is not given to the verifiers, so all of them see identical pairs. Rows are
appended to a resumable stage file; the metrics are computed by evals.runners.verifier_metrics.

Only the calibration part (ragtruth-cal) is allowed before G1.

Usage: python -m evals.runners.ragtruth_verify --verifier V1 [--limit 20]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from evals.data.download import path_of
from evals.data.ragtruth import context_and_question, labelled_claims
from evals.stages import StageWriter, check_split, seal, stage_path
from groundcheck.runtime.memory import MemoryGuard, check_step, run_guarded
from groundcheck.runtime.power import PowerTracker
from groundcheck.verify.factory import make_verifier

ROOT = Path(__file__).resolve().parents[2]
SPLIT_FILES = {"ragtruth-cal": "cal", "ragtruth-test": "test"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="ragtruth-cal", choices=sorted(SPLIT_FILES))
    parser.add_argument("--verifier", required=True)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--subset", choices=["one_per_source", "all"], default="one_per_source")
    args = parser.parse_args(argv)
    check_split(args.split)
    check_step()

    split = json.loads(
        (ROOT / "evals/splits/ragtruth" / f"{SPLIT_FILES[args.split]}.json").read_text()
    )
    order = split["response_ids"][: args.limit or None]
    wanted = set(order)
    responses = {}
    with path_of("ragtruth_response").open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if str(row["id"]) in wanted:
                responses[str(row["id"])] = row
    needed_sources = {str(r["source_id"]) for r in responses.values()}
    sources = {}
    with path_of("ragtruth_source").open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if str(row["source_id"]) in needed_sources:
                sources[str(row["source_id"])] = row

    name = f"verify_{args.verifier}" + (
        f"_{args.subset}" if args.subset != "one_per_source" else ""
    )
    name += f"_first{args.limit}" if args.limit else ""
    path = stage_path(args.split, name)
    writer = StageWriter(path, order)
    if writer.remaining:
        t0 = time.perf_counter()
        verifier = make_verifier(args.verifier)
        load_seconds = time.perf_counter() - t0
        power = PowerTracker()
        with MemoryGuard() as guard:
            for rid in writer.remaining:
                guard.check()
                response = responses[rid]
                source = sources[str(response["source_id"])]
                context, _question = context_and_question(source)
                claims = labelled_claims(response)
                state = power.sample()
                start = time.perf_counter()
                supports = verifier.support([(context, c[0]) for c in claims]) if claims else []
                seconds = time.perf_counter() - start
                writer.append(
                    {
                        "qid": rid,
                        "task": source["task_type"],
                        "verifier": verifier.name,
                        "verifier_version": verifier.version,
                        "power": state,
                        "seconds": round(seconds, 4),
                        "claims": [
                            {"start": c[1], "end": c[2], "hallucinated": c[3], "support": s}
                            for c, s in zip(claims, supports, strict=True)
                        ],
                    }
                )
                if len(writer.rows) % 50 == 0:
                    print(f"{len(writer.rows)}/{len(order)}", flush=True)
            memory = guard.report().as_dict()
        print(json.dumps({"load_seconds": round(load_seconds, 2), "memory": memory,
                          "power": power.as_dict()}))  # fmt: skip
    digest = seal(path, len(order))
    print(f"sealed {path} sha256={digest}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
