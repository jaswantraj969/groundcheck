import math

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from scipy.stats import binom

from groundcheck.policy.selection import apply_threshold, select_threshold
from groundcheck.policy.stats import cp_interval, cp_lower, cp_upper

# Known answers. Closed forms: with x = 0 the one-sided upper bound is 1 - delta ** (1 / n);
# with x = n the lower bound is delta ** (1 / n). The 5-of-10 interval is the textbook value
# (0.1871, 0.8129) for a two-sided 95% Clopper-Pearson interval.


def test_zero_errors_closed_form() -> None:
    for n in (1, 10, 59, 300):
        assert cp_upper(0, n, 0.05) == pytest.approx(1 - 0.05 ** (1 / n), abs=1e-12)


def test_rule_of_three_region() -> None:
    # 0 of 59: the one-sided 95% upper bound first drops below 5% at n = 59.
    assert cp_upper(0, 58, 0.05) > 0.05
    assert cp_upper(0, 59, 0.05) < 0.05


def test_all_errors_closed_form() -> None:
    for n in (1, 10, 40):
        assert cp_lower(n, n, 0.05) == pytest.approx(0.05 ** (1 / n), abs=1e-12)
        assert cp_upper(n, n) == 1.0


def test_textbook_two_sided_interval() -> None:
    low, high = cp_interval(5, 10, 0.05)
    assert low == pytest.approx(0.1871, abs=5e-5)
    assert high == pytest.approx(0.8129, abs=5e-5)
    low, high = cp_interval(0, 10, 0.05)
    assert low == 0.0
    assert high == pytest.approx(1 - 0.025**0.1, abs=1e-12)  # 0.3085


def test_empty_and_invalid() -> None:
    assert cp_interval(0, 0) == (0.0, 1.0)
    with pytest.raises(ValueError):
        cp_upper(3, 2)
    with pytest.raises(ValueError):
        cp_upper(0, 5, 1.5)


@given(st.integers(min_value=1, max_value=400), st.data())
def test_upper_bound_matches_binomial_tail(n: int, data: st.DataObject) -> None:
    x = data.draw(st.integers(min_value=0, max_value=n - 1))
    u = cp_upper(x, n, 0.05)
    # Defining property: P(Bin(n, u) <= x) = delta.
    assert binom.cdf(x, n, u) == pytest.approx(0.05, abs=1e-7)
    assert u > x / n


def test_selection_known_answer() -> None:
    # 400 correct answers with high scores, then 100 wrong ones with low scores; n = 500, so the
    # 20-level grid answers 25, 50, ..., 500. At 400 answered with 0 errors the bound at
    # confidence 1 - 0.05 / 20 is 1 - 0.0025 ** (1 / 400) = 0.0149 <= 0.05: pass. At 425 there
    # are 25 errors (5.9%), so every looser level fails.
    scores = [1.0 - i / 1000 for i in range(500)]
    errors = [False] * 400 + [True] * 100
    sel = select_threshold(scores, errors, alpha=0.05)
    assert sel.n_answered == 400
    assert sel.n_errors == 0
    assert sel.coverage == 0.8
    assert sel.threshold == pytest.approx(scores[399])
    assert sel.upper_bound == pytest.approx(1 - 0.0025 ** (1 / 400), abs=1e-12)
    assert apply_threshold(scores, sel.threshold).sum() == 400
    assert len(sel.candidates) == 20
    assert [c.n_answered for c in sel.candidates][:3] == [25, 50, 75]


def test_selection_abstains_when_nothing_passes() -> None:
    sel = select_threshold([0.9, 0.8, 0.7], [False, False, False], alpha=0.05)
    assert math.isinf(sel.threshold)
    assert sel.coverage == 0.0
    assert apply_threshold([0.99], sel.threshold).sum() == 0


def test_bonferroni_correction_is_applied() -> None:
    # 100 correct answers: uncorrected, cp_upper(0, 100, 0.05) = 0.0295 would pass alpha = 0.05,
    # but at 0.05 / 20 the bound is 1 - 0.0025 ** 0.01 = 0.0582, so nothing may be answered.
    assert cp_upper(0, 100, 0.05) < 0.05
    assert cp_upper(0, 100, 0.0025) > 0.05
    sel = select_threshold([1 - i / 1000 for i in range(100)], [False] * 100, alpha=0.05)
    assert math.isinf(sel.threshold)
    # With one level only the correction disappears and the same data passes.
    one = select_threshold([1 - i / 1000 for i in range(100)], [False] * 100, alpha=0.05, grid=1)
    assert one.n_answered == 100


def test_ties_are_answered_together() -> None:
    scores = [0.5] * 200
    errors = [False] * 200
    sel = select_threshold(scores, errors, alpha=0.05)
    assert sel.n_answered == 200
    assert all(c.n_answered == 200 for c in sel.candidates)


def test_selection_validates_input() -> None:
    with pytest.raises(ValueError):
        select_threshold([0.1, 0.2], [True], alpha=0.1)
    with pytest.raises(ValueError):
        select_threshold([float("nan")], [True], alpha=0.1)
    with pytest.raises(ValueError):
        select_threshold([0.1], [True], alpha=0.0)


def test_selection_risk_control_simulation() -> None:
    # Monte Carlo check of the guarantee: the test-time error of the selected threshold should
    # exceed alpha in at most about delta of repetitions (exchangeable data).
    rng = np.random.default_rng(0)
    alpha, delta, violations, reps = 0.10, 0.05, 0, 200
    for _ in range(reps):

        def draw(n: int) -> tuple[np.ndarray, np.ndarray]:
            s = rng.uniform(size=n)
            err = rng.uniform(size=n) < 0.4 * (1 - s)  # error rate falls as score rises
            return s, err

        cal_s, cal_e = draw(1000)
        sel = select_threshold(cal_s.tolist(), cal_e.tolist(), alpha, delta)
        if math.isinf(sel.threshold):
            continue
        # True selective error for threshold t: E[0.4 (1 - s) | s >= t] = 0.2 (1 - t).
        if 0.2 * (1 - sel.threshold) > alpha:
            violations += 1
    assert violations / reps <= delta + 0.03


def test_never_answerable_items_are_not_counted() -> None:
    # 300 correct answers, then 100 questions the system cannot answer at all (-inf).
    scores = [1.0 - i / 1000 for i in range(300)] + [float("-inf")] * 100
    sel = select_threshold(scores, [False] * 400, alpha=0.05)
    assert sel.n_answered == 300
    assert sel.coverage == 0.75
    assert all(c.n_answered <= 300 for c in sel.candidates)
    assert apply_threshold([float("-inf"), 0.5], -1e9).tolist() == [False, True]


def test_errors_can_depend_on_the_threshold() -> None:
    # Error flags that change with t: at t >= 0.5 nothing is wrong, below it everything is.
    scores = [0.9 - i / 1000 for i in range(400)] + [0.1] * 100

    def errors_at(t: float) -> np.ndarray:
        return np.full(500, t < 0.5)

    sel = select_threshold(scores, errors_at, alpha=0.05)
    assert sel.n_answered == 400 and sel.n_errors == 0
    with pytest.raises(ValueError):
        select_threshold([0.1, 0.2], lambda t: np.zeros(3, dtype=bool), alpha=0.1)
