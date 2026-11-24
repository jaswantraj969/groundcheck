"""RAGTruth: calibration/test split of the official test split, grouped by source (ADR-0003).

Files (from the pinned repository commit):
- response.jsonl: one response per line with `id`, `source_id`, `model`, `response`, `labels`
  (span annotations with `start`, `end`, `text`, `label_type`) and `split` (`train` or `test`).
- source_info.jsonl: one source per line with `source_id`, `task_type`, `source`,
  `source_info` and `prompt`.

Rule: take the responses with split == "test"; group their sources by task type; within each
task type sort the source IDs, shuffle them with random.Random(seed + task index), and put the
first half (rounded down) in `cal`, the rest in `test`. All responses to a source go with it.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from groundcheck.claims import split_text

TASKS = ("QA", "Summary", "Data2txt")


def split_official_test(
    responses: Iterable[Mapping[str, Any]],
    sources: Mapping[str, Mapping[str, Any]],
    seed: int,
) -> dict[str, dict[str, list[str]]]:
    """Returns {"cal": {"source_ids": [...], "response_ids": [...]}, "test": {...}}."""
    test_responses = [r for r in responses if r.get("split") == "test"]
    by_source: dict[str, list[str]] = defaultdict(list)
    for r in test_responses:
        by_source[str(r["source_id"])].append(str(r["id"]))

    by_task: dict[str, list[str]] = defaultdict(list)
    for source_id in by_source:
        task = str(sources[source_id]["task_type"])
        if task not in TASKS:
            raise ValueError(f"unknown task type {task!r} for source {source_id}")
        by_task[task].append(source_id)

    parts: dict[str, dict[str, list[str]]] = {
        "cal": {"source_ids": [], "response_ids": []},
        "test": {"source_ids": [], "response_ids": []},
    }
    for index, task in enumerate(TASKS):
        ids = sorted(by_task.get(task, []))
        random.Random(seed + index).shuffle(ids)
        half = len(ids) // 2
        for name, chunk in (("cal", ids[:half]), ("test", ids[half:])):
            parts[name]["source_ids"].extend(chunk)
            for source_id in chunk:
                parts[name]["response_ids"].extend(by_source[source_id])
    for part in parts.values():
        part["source_ids"].sort()
        part["response_ids"].sort()
    return parts


def response_is_hallucinated(response: Mapping[str, Any]) -> bool:
    """Example-level label: a response is hallucinated if it has at least one labelled span."""
    return len(response.get("labels") or []) > 0


def context_and_question(source: Mapping[str, Any]) -> tuple[str, str | None]:
    """The evidence text a verifier sees, and the question (QA only).

    Summary: the article text. QA: the passages, with the question returned separately.
    Data2txt: the structured record as JSON (sorted keys), which is what the writer saw.
    """
    info = source["source_info"]
    task = source["task_type"]
    if task == "QA" and isinstance(info, Mapping):
        return str(info.get("passages", "")), str(info.get("question", ""))
    if isinstance(info, str):
        return info, None
    return json.dumps(info, ensure_ascii=False, sort_keys=True), None


def labelled_claims(response: Mapping[str, Any]) -> list[tuple[str, int, int, bool]]:
    """Split a response with the claim splitter (CS-1) and label each claim.

    Returns (text, start, end, hallucinated): a claim is hallucinated when its character range
    overlaps any annotated span [start, end).
    """
    text = str(response["response"])
    spans = [(int(s["start"]), int(s["end"])) for s in response.get("labels") or []]
    out: list[tuple[str, int, int, bool]] = []
    cursor = 0
    for piece in split_text(text):
        start = text.find(piece, cursor)
        if start < 0:  # the splitter trims; fall back to a whitespace-insensitive search
            start = cursor
        end = start + len(piece)
        cursor = end
        hallucinated = any(a < end and start < b for a, b in spans)
        out.append((piece, start, end, hallucinated))
    return out


def one_per_source(
    responses: Iterable[Mapping[str, Any]], source_ids: Iterable[str], seed: int
) -> list[str]:
    """One response per source (ADR-0007): for each source, sorted by id, pick one of its
    responses (sorted by id) with random.Random(f"{seed}:{source_id}"). Returns sorted ids."""
    by_source: dict[str, list[str]] = defaultdict(list)
    for r in responses:
        by_source[str(r["source_id"])].append(str(r["id"]))
    picked = []
    for source_id in sorted(source_ids):
        options = sorted(by_source[source_id])
        if options:
            picked.append(random.Random(f"{seed}:{source_id}").choice(options))
    return sorted(picked)
