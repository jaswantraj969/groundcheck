import numpy as np
import pytest

from evals.metrics.aurc import aurc_from, aurc_with_ci, grid_from_calibration, matrices


def test_aurc_known_value() -> None:
    # 4 questions, scores 4 > 3 > 2 > 1; wrong are the 2nd and 4th.
    scores = np.array([4.0, 3.0, 2.0, 1.0])
    wrong_flags = np.array([False, True, False, True])
    answered, wrong = matrices(scores, lambda t: wrong_flags, [4.0, 3.0, 2.0, 1.0])
    area, top = aurc_from(answered, wrong, np.ones(4))
    # coverage 0.25 risk 0; 0.5 risk 0.5; 0.75 risk 1/3; 1.0 risk 0.5:
    # 0 * 0.25 + 0.5 * 0.25 + (1/3) * 0.25 + 0.5 * 0.25 = 0.3333...
    assert area == pytest.approx(0.25 * (0.5 + 1 / 3 + 0.5))
    assert top == 1.0


def test_perfect_ranking_beats_reversed() -> None:
    scores = np.arange(10, 0, -1, dtype=float)
    good = np.array([False] * 5 + [True] * 5)  # errors at the low scores
    bad = good[::-1].copy()  # errors at the high scores
    grid = list(scores)
    a_good = aurc_from(*matrices(scores, lambda t: good, grid), np.ones(10))[0]
    a_bad = aurc_from(*matrices(scores, lambda t: bad, grid), np.ones(10))[0]
    assert a_good < a_bad


def test_never_answered_and_ci() -> None:
    scores = np.array([2.0, 1.0, -np.inf, -np.inf])
    answered, wrong = matrices(scores, lambda t: np.array([False, True, True, True]), [2.0, 1.0])
    out = aurc_with_ci(answered, wrong, ["a", "a", "b", "b"], b=200, seed=1)
    assert out["max_coverage"] == 0.5  # the two -inf questions are never answered
    low, high = out["aurc_ci95"]  # type: ignore[misc]
    assert low <= out["aurc"] <= high  # type: ignore[operator]


def test_grid_from_calibration() -> None:
    scores = np.array([0.9, 0.8, 0.7, 0.6, -np.inf])
    grid = grid_from_calibration(scores, levels=5)
    assert grid == [0.9, 0.8, 0.7, 0.6]  # level 5/5 falls back to the lowest finite score
