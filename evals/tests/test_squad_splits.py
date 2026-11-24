from typing import Any

import pytest

from evals.data.squad import (
    SquadSplit,
    build_splits,
    check_disjoint,
    iter_questions,
    split_summary,
)


def synthetic_dev(n_articles: int = 10, paragraphs: int = 3, qas: int = 4) -> dict[str, Any]:
    data = []
    for a in range(n_articles):
        paras = []
        for p in range(paragraphs):
            qa_list = []
            for q in range(qas):
                impossible = q % 2 == 1
                qa_list.append(
                    {
                        "id": f"a{a}p{p}q{q}",
                        "question": f"question {a} {p} {q}?",
                        "is_impossible": impossible,
                        "answers": [] if impossible else [{"text": f"ans{q}", "answer_start": 0}],
                    }
                )
            paras.append({"context": f"context of article {a} paragraph {p}", "qas": qa_list})
        data.append({"title": f"Article_{a}", "paragraphs": paras})
    return {"version": "v2.0", "data": data}


def test_splits_are_disjoint_by_article() -> None:
    dev = synthetic_dev()
    splits = build_splits(dev, seed=13, questions_per_article=5)
    check_disjoint(list(splits.values()))
    assert len(splits["calibration"].titles) == 5
    assert len(splits["test"].titles) == 5
    titles_of = {q.qid: q.title for q in iter_questions(dev)}
    for name, split in splits.items():
        assert {titles_of[qid] for qid in split.question_ids} <= set(split.titles), name


def test_retrieval_pool_is_every_paragraph_of_the_split() -> None:
    splits = build_splits(synthetic_dev(), seed=13, questions_per_article=2)
    assert len(splits["calibration"].paragraph_ids) == 5 * 3


def test_same_seed_same_split_and_different_seed_differs() -> None:
    dev = synthetic_dev(n_articles=20)
    a = build_splits(dev, seed=1, questions_per_article=3)
    b = build_splits(dev, seed=1, questions_per_article=3)
    c = build_splits(dev, seed=2, questions_per_article=3)
    assert a["test"].question_ids == b["test"].question_ids
    assert a["test"].titles != c["test"].titles


def test_per_article_sample_is_independent_of_other_articles() -> None:
    dev = synthetic_dev(n_articles=10)
    full = build_splits(dev, seed=5, questions_per_article=3)
    title = full["calibration"].titles[0]
    picked = [
        q
        for q in full["calibration"].question_ids
        if q.startswith(title.replace("Article_", "a") + "p")
    ]
    assert len(picked) == 3


def test_summary_counts() -> None:
    dev = synthetic_dev()
    splits = build_splits(dev, seed=13, questions_per_article=12)  # all questions
    summary = split_summary(dev, splits)
    assert summary["calibration"]["questions"] == 5 * 12
    assert summary["calibration"]["answerable"] == summary["calibration"]["unanswerable"]


def test_check_disjoint_detects_overlap() -> None:
    with pytest.raises(ValueError):
        check_disjoint([SquadSplit("a", ["T"], ["q1"]), SquadSplit("b", ["T"], ["q2"])])
