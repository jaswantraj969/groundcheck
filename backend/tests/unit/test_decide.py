import pytest

from groundcheck.pipeline import Policy, decide

POLICY = Policy(claim_threshold=0.5, answer_threshold=0.6)


def test_no_claims_abstains() -> None:
    decision, reason, kept, score = decide([], POLICY)
    assert decision == "abstained" and kept == [] and score is None
    assert "do not contain" in reason


def test_unverified_answers_everything() -> None:
    assert decide([None, None], POLICY)[0] == "answered"


def test_all_supported() -> None:
    decision, _, kept, score = decide([0.9, 0.7], POLICY)
    assert decision == "answered" and kept == [True, True]
    assert score == pytest.approx(0.8)


def test_drops_unsupported_claims() -> None:
    decision, reason, kept, score = decide([0.9, 0.2], POLICY)
    assert decision == "answered_with_drops" and kept == [True, False]
    assert score == pytest.approx(0.9)
    assert "1 unsupported" in reason


def test_abstains_when_nothing_is_supported() -> None:
    decision, _, kept, _ = decide([0.1, 0.4], POLICY)
    assert decision == "abstained" and kept == [False, False]


def test_abstains_below_answer_threshold() -> None:
    decision, reason, _, score = decide([0.55], POLICY)
    assert decision == "abstained" and score == pytest.approx(0.55)
    assert "threshold" in reason
