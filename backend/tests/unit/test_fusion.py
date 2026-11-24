import numpy as np
import pytest

from groundcheck.retrieval.hybrid import RRF_K, rrf_fuse, vector_literal


def test_rrf_known_values() -> None:
    fused = dict(rrf_fuse([["a", "b", "c"], ["b", "d"]]))
    assert fused["b"] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))
    assert fused["a"] == pytest.approx(1 / (RRF_K + 1))
    assert fused["d"] == pytest.approx(1 / (RRF_K + 2))
    assert next(cid for cid, _ in rrf_fuse([["a", "b", "c"], ["b", "d"]])) == "b"


def test_rrf_ties_are_deterministic() -> None:
    assert [c for c, _ in rrf_fuse([["y"], ["x"]])] == ["x", "y"]
    assert rrf_fuse([]) == []


def test_vector_literal() -> None:
    assert vector_literal(np.array([0.5, -1.0])) == "[0.5000000,-1.0000000]"
