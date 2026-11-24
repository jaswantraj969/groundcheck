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

import random
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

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
