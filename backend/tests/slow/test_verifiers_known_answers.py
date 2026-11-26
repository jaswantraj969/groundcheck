"""Known-answer checks for each real verifier (needs the pinned model files; marked slow)."""

import pytest

from groundcheck.verify.factory import make_verifier

pytestmark = pytest.mark.slow

EVIDENCE = (
    "The Eiffel Tower is a wrought-iron lattice tower in Paris, France. It was completed in 1889 "
    "and is 330 metres tall."
)
SUPPORTED = "The Eiffel Tower was completed in 1889."
CONTRADICTED = "The Eiffel Tower was completed in 1925."
UNRELATED = "The tower is painted bright green every spring by volunteers."


@pytest.mark.parametrize("verifier_id", ["V1", "V2", "V3-17m"])
def test_supported_scores_above_contradicted(verifier_id: str) -> None:
    verifier = make_verifier(verifier_id)
    supported, contradicted, unrelated = verifier.support(
        [(EVIDENCE, SUPPORTED), (EVIDENCE, CONTRADICTED), (EVIDENCE, UNRELATED)]
    )
    assert 0.0 <= contradicted <= 1.0 and 0.0 <= supported <= 1.0
    assert supported > 0.5, (verifier_id, supported)
    assert contradicted < 0.5, (verifier_id, contradicted)
    assert unrelated < supported, (verifier_id, unrelated, supported)


def test_v4a_question_aware_nli() -> None:
    from groundcheck.verify.answerability import QuestionNliVerifier, hypothesis

    verifier = QuestionNliVerifier()
    question = "When was the Eiffel Tower completed?"
    fragment, wrong, sentence = verifier.support(
        [
            (EVIDENCE, hypothesis(question, "1889")),
            (EVIDENCE, hypothesis(question, "330 metres")),
            (EVIDENCE, hypothesis(question, "The Eiffel Tower was completed in 1889.")),
        ]
    )
    # The right answer ranks far above the wrong one. A bare one-word fragment scores lower than
    # a full sentence (0.41 vs 0.97 when checked on 2026-11-27), so only the sentence must pass 0.5.
    assert fragment > 10 * wrong, (fragment, wrong)
    assert sentence > 0.5 > wrong, (sentence, wrong)


def test_v4b_no_answer_score() -> None:
    from groundcheck.verify.answerability import NoAnswerScorer

    scorer = NoAnswerScorer()
    answerable = scorer.question_score("When was the Eiffel Tower completed?", [EVIDENCE])
    unanswerable = scorer.question_score("Who designed the Sydney Opera House?", [EVIDENCE])
    assert answerable > 0.5 > unanswerable, (answerable, unanswerable)
