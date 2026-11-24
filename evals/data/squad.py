"""SQuAD 2.0 dev: article-grouped calibration/test split with a seeded question sample.

Input is the official dev-v2.0.json structure:
  {"data": [{"title", "paragraphs": [{"context", "qas": [{"id", "question", "is_impossible",
  "answers": [{"text", "answer_start"}], "plausible_answers"?}]}]}]}

Rule:
1. Sort article titles, shuffle them with `random.Random(seed)`, and put the first
   `round(n_articles * calibration_fraction)` in calibration, the rest in test. No article is in
   both splits.
2. Within each split, order all questions by a seeded shuffle (generator seeded by seed and the
   split name). The evaluation sample is the first N questions of that order, with N fixed in
   the protocol; choosing N later never needs the outcome of any question.
3. The retrieval pool of a split is every paragraph of that split's articles (not only the
   paragraphs that hold sampled questions), so retrieval is part of the test.

Only IDs are written to the repository. Question text and contexts stay in the downloaded file.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from groundcheck.ingest.chunking import Chunk, Section


@dataclass(frozen=True)
class Question:
    qid: str
    title: str
    paragraph_id: str
    question: str
    answerable: bool
    answers: tuple[str, ...]


@dataclass
class SquadSplit:
    name: str
    titles: list[str]
    question_ids: list[str]
    paragraph_ids: list[str] = field(default_factory=list)


def paragraph_id(title: str, index: int) -> str:
    return f"{title}#{index:03d}"


def iter_questions(dev: Mapping[str, Any]) -> list[Question]:
    out: list[Question] = []
    for article in dev["data"]:
        title = str(article["title"])
        for p_index, paragraph in enumerate(article["paragraphs"]):
            pid = paragraph_id(title, p_index)
            for qa in paragraph["qas"]:
                answerable = not bool(qa.get("is_impossible", False))
                answers = tuple(str(a["text"]) for a in qa.get("answers", []))
                question = str(qa["question"])
                out.append(Question(str(qa["id"]), title, pid, question, answerable, answers))
    return out


def paragraphs(dev: Mapping[str, Any]) -> dict[str, str]:
    """paragraph id -> context text."""
    result: dict[str, str] = {}
    for article in dev["data"]:
        for p_index, paragraph in enumerate(article["paragraphs"]):
            result[paragraph_id(str(article["title"]), p_index)] = str(paragraph["context"])
    return result


def _split_seed(seed: int, name: str) -> int:
    return int(hashlib.sha256(f"{seed}:{name}".encode()).hexdigest()[:16], 16)


def build_splits(
    dev: Mapping[str, Any],
    seed: int,
    calibration_fraction: float = 0.5,
) -> dict[str, SquadSplit]:
    """Article-grouped splits. `question_ids` is the seeded evaluation order of every question."""
    titles = sorted({str(a["title"]) for a in dev["data"]})
    random.Random(seed).shuffle(titles)
    n_cal = round(len(titles) * calibration_fraction)
    groups = {"calibration": sorted(titles[:n_cal]), "test": sorted(titles[n_cal:])}

    questions = iter_questions(dev)
    all_paragraphs = paragraphs(dev)
    result: dict[str, SquadSplit] = {}
    for name, group in groups.items():
        members = set(group)
        qids = sorted(q.qid for q in questions if q.title in members)
        random.Random(_split_seed(seed, name)).shuffle(qids)
        pids = sorted(pid for pid in all_paragraphs if pid.rsplit("#", 1)[0] in members)
        result[name] = SquadSplit(name, group, qids, pids)
    return result


def split_summary(dev: Mapping[str, Any], splits: Mapping[str, SquadSplit]) -> dict[str, Any]:
    questions = {q.qid: q for q in iter_questions(dev)}
    summary: dict[str, Any] = {}
    for name, split in splits.items():
        answerable = sum(questions[qid].answerable for qid in split.question_ids)
        summary[name] = {
            "articles": len(split.titles),
            "paragraphs": len(split.paragraph_ids),
            "questions": len(split.question_ids),
            "answerable": answerable,
            "unanswerable": len(split.question_ids) - answerable,
        }
    return summary


def check_disjoint(splits: Sequence[SquadSplit]) -> None:
    """Raise if any article, paragraph or question appears in two splits."""
    for attribute in ("titles", "paragraph_ids", "question_ids"):
        seen: dict[str, str] = {}
        for split in splits:
            for item in getattr(split, attribute):
                if item in seen:
                    raise ValueError(f"{attribute[:-1]} {item!r} in {seen[item]} and {split.name}")
                seen[item] = split.name


def article_sections(dev: Mapping[str, Any], title: str) -> list[Section]:
    """One section per paragraph, in paragraph order, so chunks never span two paragraphs."""
    for article in dev["data"]:
        if str(article["title"]) == title:
            return [
                Section(text=str(p["context"]), title=paragraph_id(title, i))
                for i, p in enumerate(article["paragraphs"])
            ]
    raise KeyError(title)


def answer_starts(dev: Mapping[str, Any]) -> dict[str, list[int]]:
    """question id -> character offsets of its gold answers within its paragraph."""
    out: dict[str, list[int]] = {}
    for article in dev["data"]:
        for paragraph in article["paragraphs"]:
            for qa in paragraph["qas"]:
                out[str(qa["id"])] = sorted({int(a["answer_start"]) for a in qa.get("answers", [])})
    return out


def relevant_chunks(
    chunks: Sequence[Chunk], paragraph_index: int, starts: Sequence[int]
) -> set[str]:
    """Chunks of the gold paragraph that contain the start of at least one gold answer."""
    return {
        c.chunk_id
        for c in chunks
        if c.section_index == paragraph_index and any(c.start <= s < c.end for s in starts)
    }
