from typing import Any

import pytest

from evals.data.ragtruth import response_is_hallucinated, split_official_test


def fixture(n_sources_per_task: int = 10) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    sources: dict[str, dict[str, Any]] = {}
    responses: list[dict[str, Any]] = []
    rid = 0
    for task in ("QA", "Summary", "Data2txt"):
        for s in range(n_sources_per_task):
            for split in ("train", "test"):
                source_id = f"{task}-{split}-{s}"
                sources[source_id] = {"source_id": source_id, "task_type": task}
                for _ in range(6):
                    responses.append(
                        {"id": str(rid), "source_id": source_id, "split": split, "labels": []}
                    )
                    rid += 1
    return responses, sources


def test_only_official_test_is_used_and_grouped_by_source() -> None:
    responses, sources = fixture()
    parts = split_official_test(responses, sources, seed=7)
    by_id = {r["id"]: r for r in responses}
    for part in parts.values():
        assert all(by_id[rid]["split"] == "test" for rid in part["response_ids"])
    assert not set(parts["cal"]["source_ids"]) & set(parts["test"]["source_ids"])
    cal_sources = set(parts["cal"]["source_ids"])
    for rid in parts["cal"]["response_ids"]:
        assert by_id[rid]["source_id"] in cal_sources
    total = len(parts["cal"]["response_ids"]) + len(parts["test"]["response_ids"])
    assert total == sum(r["split"] == "test" for r in responses)


def test_stratified_by_task_and_deterministic() -> None:
    responses, sources = fixture()
    a = split_official_test(responses, sources, seed=7)
    b = split_official_test(responses, sources, seed=7)
    assert a == b
    for task in ("QA", "Summary", "Data2txt"):
        assert sum(s.startswith(task) for s in a["cal"]["source_ids"]) == 5


def test_unknown_task_rejected() -> None:
    responses, sources = fixture(1)
    sources[responses[-1]["source_id"]]["task_type"] = "Other"
    with pytest.raises(ValueError):
        split_official_test(responses, sources, seed=1)


def test_example_label() -> None:
    assert response_is_hallucinated({"labels": [{"start": 0, "end": 3}]})
    assert not response_is_hallucinated({"labels": []})
