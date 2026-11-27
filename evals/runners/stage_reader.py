"""Reader stage (ADR-0013): V4b question score and the reader's answer span, per question.

Question level and independent of the generator: input is the question and its 5 retrieved
chunks (in retrieval order, as for V4b). Each row: question score (V4b), the span V5 compares
claims with, and the index of the chunk it came from. Consistency check: when the V4b stage of
the 3B generator exists, every question score must equal its V4b score; any difference stops the
run with the failed-check exit code. IN-DOMAIN: the reader was trained on SQuAD 2.0.

Usage: python -m evals.runners.stage_reader --split calibration --n 2000 [--max-items 50]
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from evals.stages import StageWriter, check_split, read_rows, seal, sealed_rows, stage_path
from groundcheck.runtime.memory import (
    FAILED_CHECK_EXIT_CODE,
    MemoryGuard,
    check_step,
    run_guarded,
)
from groundcheck.runtime.power import PowerTracker
from groundcheck.verify.answerability import NoAnswerScorer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True)
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--max-items", type=int, default=0)
    args = parser.parse_args(argv)
    check_split(args.split)
    check_step()
    retrieval_path = stage_path(args.split, "retrieval")
    retrieved = sealed_rows(retrieval_path, len(read_rows(retrieval_path)))[: args.n]
    v4b_path = stage_path(args.split, "verify_V4b")
    v4b = {str(r["qid"]): r for r in read_rows(v4b_path)} if v4b_path.exists() else {}
    path = stage_path(args.split, "reader_V4b")
    writer = StageWriter(path, [r["qid"] for r in retrieved])
    by_qid = {r["qid"]: r for r in retrieved}
    mismatches = 0
    if writer.remaining:
        reader = NoAnswerScorer()
        power = PowerTracker()
        with MemoryGuard() as guard:
            for done, qid in enumerate(writer.remaining):
                if args.max_items and done >= args.max_items:
                    break
                guard.check()
                row = by_qid[qid]
                state = power.sample()
                start = time.perf_counter()
                score, span, chunk = reader.read(
                    row["question"], [c["text"] for c in row["chunks"]]
                )
                earlier = v4b.get(qid, {}).get("question_score")
                same = earlier is None or earlier == score
                mismatches += not same
                writer.append(
                    {
                        "qid": qid,
                        "reader": reader.name,
                        "reader_version": "1",
                        "power": state,
                        "seconds": round(time.perf_counter() - start, 4),
                        "question_score": score,
                        "span": span,
                        "span_chunk_index": chunk,
                        "matches_v4b_stage": None if earlier is None else same,
                        "label": "in-domain: reader trained on SQuAD 2.0",
                    }
                )
            memory = guard.report().as_dict()
        print(json.dumps({"memory": memory, "power": power.as_dict()}))
    rows = read_rows(path)
    checked = [r for r in rows if r["matches_v4b_stage"] is not None]
    bad = sum(not r["matches_v4b_stage"] for r in checked)
    print(f"V4b consistency: {len(checked) - bad}/{len(checked)} question scores equal")
    if bad or mismatches:
        print(f"STOPPED: {bad} reader scores differ from the V4b stage", file=sys.stderr)
        return FAILED_CHECK_EXIT_CODE
    if len(rows) < args.n:
        print(f"stopped early: {len(rows)}/{args.n} rows (resumable)")
        return 0
    print(f"sealed {path} sha256={seal(path, args.n)}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
