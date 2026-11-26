"""Stage 3 (SQuAD): score every atomic claim of the generated answers with one verifier.

Reads the sealed retrieval and generation stages; evidence for a claim is the text of the
chunks it cites (groundcheck.verify.base). Appends one row per question with the claim supports.
No database and no LLM needed; the generator should be unloaded first (ADR-0006).

Usage: python -m evals.runners.stage_verify --split calibration --n 20 --verifier V1
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from evals.stages import StageWriter, check_split, read_rows, seal, sealed_rows, stage_path
from groundcheck.runtime.memory import MemoryGuard, check_step, run_guarded
from groundcheck.runtime.power import PowerTracker
from groundcheck.verify.base import score_claims
from groundcheck.verify.factory import make_verifier


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True)
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--verifier", required=True)
    parser.add_argument("--generation", default="generation_gpu")
    parser.add_argument(
        "--max-items", type=int, default=0, help="stop after this many new items (stays resumable)"
    )
    args = parser.parse_args(argv)
    check_split(args.split)
    check_step()

    retrieval_path = stage_path(args.split, "retrieval")
    generation_path = stage_path(args.split, args.generation)
    retrieved = sealed_rows(retrieval_path, len(read_rows(retrieval_path)))[: args.n]
    generated = sealed_rows(generation_path, len(read_rows(generation_path)))[: args.n]
    if len(generated) < args.n or [r["qid"] for r in retrieved] != [g["qid"] for g in generated]:
        raise SystemExit("retrieval and generation stages do not cover the same first n questions")
    path = stage_path(args.split, f"verify_{args.verifier}")
    writer = StageWriter(path, [g["qid"] for g in generated])
    if writer.remaining:
        chunks = {r["qid"]: {c["chunk_id"]: c["text"] for c in r["chunks"]} for r in retrieved}
        by_qid = {g["qid"]: g for g in generated}
        t0 = time.perf_counter()
        verifier = make_verifier(args.verifier)
        load_seconds = time.perf_counter() - t0
        power = PowerTracker()
        with MemoryGuard() as guard:
            for done, qid in enumerate(writer.remaining):
                if args.max_items and done >= args.max_items:
                    break
                guard.check()
                atoms = by_qid[qid]["atomic_claims"]
                state = power.sample()
                start = time.perf_counter()
                scored = score_claims(
                    verifier, [(a["text"], a["cited_chunk_ids"]) for a in atoms], chunks[qid]
                )
                writer.append(
                    {
                        "qid": qid,
                        "verifier": verifier.name,
                        "verifier_version": verifier.version,
                        "power": state,
                        "seconds": round(time.perf_counter() - start, 4),
                        "supports": [s.support for s in scored],
                    }
                )
            memory = guard.report().as_dict()
        print(json.dumps({"load_seconds": round(load_seconds, 2), "memory": memory,
                          "power": power.as_dict()}))  # fmt: skip
    if len(writer.rows) < args.n:
        print(f"stopped early: {len(writer.rows)}/{args.n} rows (resumable)")
        return 0
    digest = seal(path, args.n)
    rows = read_rows(path)
    claims = sum(len(r["supports"]) for r in rows)
    seconds = sum(r["seconds"] for r in rows)
    print(f"sealed {path} sha256={digest} claims={claims} seconds_total={seconds:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
