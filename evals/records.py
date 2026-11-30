"""Load per-question records for selective answering from sealed stage files."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from evals.data.download import path_of
from evals.data.squad import iter_questions
from evals.selective import Record, reader_agreement
from evals.stages import check_split, read_rows, sealed_rows, stage_path
from groundcheck.policy.absence import is_absence_only


def _as_list(value: object, name: str) -> list[Any]:
    if not isinstance(value, list):
        raise SystemExit(f"stage field {name} is not a list")
    return value


def load_records(
    split: str,
    n: int,
    verifiers: Sequence[str],
    generation: str = "generation_gpu",
    absence_rule: bool = True,
    rule: str = "containment",
    verify_tag: str = "",
    reader: bool = False,
) -> list[Record]:
    """`absence_rule`: a draft whose claims are all absence statements becomes an empty draft
    (ADR-0012 4a). False reproduces the first calibration analysis. `rule`: correctness rule.
    `verify_tag`: suffix of the verifier stage files (e.g. "_glarge"). `reader`: take V4b from the
    reader stage and add V5 (reader agreement, ADR-0013); "V4b"/"V5" need not be in `verifiers`."""
    check_split(split)
    dev = json.loads(path_of("squad_v2_dev").read_text(encoding="utf-8"))
    questions = {q.qid: q for q in iter_questions(dev)}

    def stage(name: str) -> list[dict[str, object]]:
        path = stage_path(split, name)
        rows = sealed_rows(path, len(read_rows(path)))
        if len(rows) < n:
            raise SystemExit(f"{path}: {len(rows)} rows, {n} needed")
        return rows[:n]

    retrieval = stage("retrieval")
    generation_rows = stage(generation)
    verified = {v: stage(f"verify_{v}{verify_tag}") for v in verifiers}
    reader_rows = stage("reader_V4b") if reader else []
    order = [str(r["qid"]) for r in retrieval]
    for name, rows in [("generation", generation_rows), *verified.items()]:
        if [str(r["qid"]) for r in rows] != order:
            raise SystemExit(f"stage {name} is not in the same question order as retrieval")

    records: list[Record] = []
    for i, qid in enumerate(order):
        q = questions[qid]
        chunks = _as_list(retrieval[i]["chunks"], "chunks")
        top = float(chunks[0]["scores"]["rerank"]) if chunks else float("-inf")
        atoms = _as_list(generation_rows[i]["atomic_claims"], "atomic_claims")
        supports: dict[str, list[float]] = {}
        for v, rows in verified.items():
            values = _as_list(rows[i]["supports"], "supports")
            if len(values) != len(atoms):
                raise SystemExit(f"{qid}: {v} has {len(values)} scores for {len(atoms)} claims")
            supports[v] = [float(x) for x in values]
        claims = [str(a["text"]) for a in atoms]
        if reader:
            read = reader_rows[i]
            if str(read["qid"]) != qid:
                raise SystemExit("reader stage is not in the same question order as retrieval")
            supports["V4b"] = [float(str(read["question_score"]))] * len(atoms)
            supports["V5"] = reader_agreement(claims, str(read["span"]))
        absence = absence_rule and is_absence_only(claims)
        if absence:
            claims, supports = [], {v: [] for v in supports}
        records.append(
            Record(
                qid=qid,
                title=q.title,
                answerable=q.answerable,
                golds=list(q.answers),
                claims=claims,
                top_rerank=top,
                supports=supports,
                generation_failed=bool(generation_rows[i].get("generation_failed", False)),
                absence_only=absence,
                rule=rule,
            )
        )
    return records
