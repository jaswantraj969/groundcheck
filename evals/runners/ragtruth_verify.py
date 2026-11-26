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
from typing import Any

from evals.data.download import path_of
from evals.data.ragtruth import context_and_question, labelled_claims
from evals.stages import StageWriter, check_split, read_rows, seal, stage_path
from groundcheck.runtime.memory import MemoryGuard, check_step, run_guarded
from groundcheck.runtime.power import PowerTracker
from groundcheck.verify.factory import make_verifier

ROOT = Path(__file__).resolve().parents[2]
SPLIT_FILES = {"ragtruth-cal": "cal", "ragtruth-test": "test"}


def reusable_row(
    reusable: dict[str, dict[str, Any]], rid: str, name: str, version: str
) -> dict[str, Any] | None:
    """A finished full-set row for this response, made by the same verifier and version."""
    previous = reusable.get(rid)
    if previous is None or (previous["verifier"], previous["verifier_version"]) != (name, version):
        return None
    return previous


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="ragtruth-cal", choices=sorted(SPLIT_FILES))
    parser.add_argument("--verifier", required=True)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--subset", choices=["one_per_source", "all"], default="one_per_source")
    parser.add_argument(
        "--max-items", type=int, default=0, help="stop after this many new items (stays resumable)"
    )
    args = parser.parse_args(argv)
    check_split(args.split)
    check_step()

    # The unit is one response (all of its claims). ADR-0007 pre-registers one response per
    # source (225 per part); "all" (1350 per part) is available but is not the reported set.
    suffix = "_one_per_source" if args.subset == "one_per_source" else ""
    split_file = ROOT / "evals/splits/ragtruth" / f"{SPLIT_FILES[args.split]}{suffix}.json"
    order = json.loads(split_file.read_text())["response_ids"][: args.limit or None]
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
    # Rows already computed for the same responses in the full-set stage file are reused: a
    # response's scores depend only on its own context and claims, not on order or neighbours.
    reusable: dict[str, dict[str, Any]] = {}
    full_path = stage_path(args.split, f"verify_{args.verifier}_all")
    if args.subset == "one_per_source" and full_path.exists() and full_path != path:
        reusable = {str(r["qid"]): r for r in read_rows(full_path)}
    new_items = 0
    if writer.remaining:
        t0 = time.perf_counter()
        verifier = make_verifier(args.verifier)
        load_seconds = time.perf_counter() - t0
        power = PowerTracker()
        with MemoryGuard() as guard:
            for rid in writer.remaining:
                guard.check()
                previous = reusable_row(reusable, rid, verifier.name, verifier.version)
                if previous is not None:
                    writer.append(previous | {"reused_from": full_path.name})
                    continue
                if args.max_items and new_items >= args.max_items:
                    break
                new_items += 1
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
    if len(writer.rows) < len(order):
        print(
            f"stopped after {new_items} new items: {len(writer.rows)}/{len(order)} rows (resumable)"
        )
        return 0
    digest = seal(path, len(order))
    print(f"sealed {path} sha256={digest}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
