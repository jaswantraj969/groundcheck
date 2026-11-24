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


def test_context_per_task() -> None:
    from evals.data.ragtruth import context_and_question

    assert context_and_question({"task_type": "Summary", "source_info": "Article."}) == (
        "Article.",
        None,
    )
    qa = {"task_type": "QA", "source_info": {"question": "Why?", "passages": "P1 text"}}
    assert context_and_question(qa) == ("P1 text", "Why?")
    d2t = {"task_type": "Data2txt", "source_info": {"name": "Cafe", "city": "Reno"}}
    assert context_and_question(d2t) == ('{"city": "Reno", "name": "Cafe"}', None)


def test_claim_labels_follow_span_overlap() -> None:
    from evals.data.ragtruth import labelled_claims

    text = "Cafe Rio is in Reno. It opened in 1990. It serves tacos."
    start = text.index("1990")
    claims = labelled_claims({"response": text, "labels": [{"start": start, "end": start + 4}]})
    assert [(c[0], c[3]) for c in claims] == [
        ("Cafe Rio is in Reno.", False),
        ("It opened in 1990.", True),
        ("It serves tacos.", False),
    ]
    assert all(text[s:e] == piece for piece, s, e, _ in claims)


def test_one_per_source_is_deterministic_and_complete() -> None:
    from evals.data.ragtruth import one_per_source

    responses, _ = fixture(3)
    sources = sorted({r["source_id"] for r in responses if r["split"] == "test"})
    picked = one_per_source(responses, sources, seed=5)
    assert len(picked) == len(sources)
    owner = {r["id"]: r["source_id"] for r in responses}
    assert sorted(owner[p] for p in picked) == sources
    assert picked == one_per_source(responses, sources, seed=5)
