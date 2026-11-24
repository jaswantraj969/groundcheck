"""Build and freeze the evaluation splits, then check them for cross-split duplicates.

Writes only IDs and counts (no dataset text) to evals/splits/, and the duplicate report to
evals/splits/duplicates.json and docs/progress/logs/cross-split-duplicates.txt.

What this reads: SQuAD 2.0 dev (titles, paragraph and question text, the is_impossible flag for
the answerable/unanswerable counts) and RAGTruth (source text, task type, split field). It does
not read RAGTruth labels or any answer, and runs no model. Text is read only to hash and compare.

Usage: python -m evals.runners.make_splits
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from evals.data.download import path_of
from evals.data.duplicates import DuplicatePair, cross_split_duplicates
from evals.data.ragtruth import TASKS, one_per_source, split_official_test
from evals.data.squad import build_splits, check_disjoint, iter_questions, paragraphs, split_summary

ROOT = Path(__file__).resolve().parents[2]
SPLITS = ROOT / "evals" / "splits"
LOG = ROOT / "docs" / "progress" / "logs" / "cross-split-duplicates.txt"
SEED = 20261124
NEAR = 0.8


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def source_text(source: dict[str, Any]) -> str:
    info = source.get("source_info")
    return info if isinstance(info, str) else json.dumps(info, sort_keys=True, ensure_ascii=False)


def summarise_pairs(pairs: list[DuplicatePair]) -> dict[str, int]:
    return dict(Counter(f"{p.split_a}~{p.split_b}:{p.kind}" for p in pairs))


def main() -> int:
    report: dict[str, Any] = {"seed": SEED, "near_threshold": NEAR, "shingle_words": 5}
    lines: list[str] = []

    # SQuAD 2.0 dev
    dev = json.loads(path_of("squad_v2_dev").read_text(encoding="utf-8"))
    squad = build_splits(dev, seed=SEED)
    check_disjoint(list(squad.values()))
    for name, split in squad.items():
        write_json(
            SPLITS / "squad_v2" / f"{name}.json",
            {
                "dataset": "SQuAD 2.0 dev (dev-v2.0.json)",
                "seed": SEED,
                "rule": "evals/data/squad.py build_splits",
                "titles": split.titles,
                "question_order": split.question_ids,
                "paragraph_ids": split.paragraph_ids,
            },
        )
    squad_counts = split_summary(dev, squad)
    write_json(SPLITS / "squad_v2" / "summary.json", squad_counts)

    texts = paragraphs(dev)
    questions = {q.qid: q.question for q in iter_questions(dev)}
    para_pairs = cross_split_duplicates(
        {n: {pid: texts[pid] for pid in s.paragraph_ids} for n, s in squad.items()}, NEAR
    )
    question_pairs = [
        p
        for p in cross_split_duplicates(
            {n: {q: questions[q] for q in s.question_ids} for n, s in squad.items()}, 1.01
        )
        if p.kind == "exact"
    ]
    report["squad_paragraphs"] = [p.__dict__ for p in para_pairs]
    report["squad_questions_exact"] = [p.__dict__ for p in question_pairs]
    lines.append(f"SQuAD 2.0 split counts: {json.dumps(squad_counts)}")
    lines.append(
        f"SQuAD paragraphs, calibration vs test: {len(para_pairs)} pairs "
        f"{summarise_pairs(para_pairs)}"
    )
    lines.append(f"SQuAD questions, calibration vs test, exact: {len(question_pairs)} pairs")

    # RAGTruth
    responses = read_jsonl(path_of("ragtruth_response"))
    sources = {str(s["source_id"]): s for s in read_jsonl(path_of("ragtruth_source"))}
    parts = split_official_test(responses, sources, seed=SEED)
    for name, part in parts.items():
        tasks = Counter(str(sources[s]["task_type"]) for s in part["source_ids"])
        write_json(
            SPLITS / "ragtruth" / f"{name}.json",
            {
                "dataset": "RAGTruth @ c103204b9ce28d6bbad859304bf30de72b8ed8fe, official test",
                "seed": SEED,
                "rule": "evals/data/ragtruth.py split_official_test (ADR-0003)",
                "sources_per_task": {t: tasks.get(t, 0) for t in TASKS},
                "source_ids": part["source_ids"],
                "response_ids": part["response_ids"],
            },
        )
        write_json(
            SPLITS / "ragtruth" / f"{name}_one_per_source.json",
            {
                "rule": "evals/data/ragtruth.py one_per_source (ADR-0007)",
                "seed": SEED,
                "response_ids": one_per_source(
                    [r for r in responses if str(r["id"]) in set(part["response_ids"])],
                    part["source_ids"],
                    SEED,
                ),
            },
        )
    train_sources = sorted({str(r["source_id"]) for r in responses if r.get("split") == "train"})
    groups = {
        "rt-train": {s: source_text(sources[s]) for s in train_sources},
        "rt-cal": {s: source_text(sources[s]) for s in parts["cal"]["source_ids"]},
        "rt-test": {s: source_text(sources[s]) for s in parts["test"]["source_ids"]},
    }
    rt_pairs = cross_split_duplicates(groups, NEAR)
    report["ragtruth_sources"] = [p.__dict__ for p in rt_pairs]
    counts = {
        name: {"sources": len(p["source_ids"]), "responses": len(p["response_ids"])}
        for name, p in parts.items()
    }
    counts["train_sources"] = {"sources": len(train_sources), "responses": -1}
    lines.append(f"RAGTruth counts: {json.dumps(counts)}")
    lines.append(
        f"RAGTruth sources across train/cal/test: {len(rt_pairs)} pairs {summarise_pairs(rt_pairs)}"
    )

    write_json(SPLITS / "duplicates.json", report)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
