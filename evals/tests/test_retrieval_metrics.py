import pytest

from evals.metrics.retrieval import hit_at_k, reciprocal_rank, summarise


def test_known_values() -> None:
    assert hit_at_k(["a", "b", "c"], {"c"}, 2) == 0
    assert hit_at_k(["a", "b", "c"], {"c"}, 3) == 1
    assert reciprocal_rank(["a", "b", "c"], {"b", "c"}) == 0.5
    assert reciprocal_rank(["a"] * 20 + ["x"], {"x"}, cutoff=10) == 0.0


def test_summary_skips_questions_without_relevant_items() -> None:
    result = summarise([["a", "b"], ["c", "d"], ["e"]], [{"b"}, {"z"}, set()], ks=(1, 2))
    assert result["n"] == 2
    assert result["recall@1"] == 0.0
    assert result["recall@2"] == 0.5
    assert result["mrr@10"] == pytest.approx(0.25)
    assert summarise([], []) == {"n": 0}
