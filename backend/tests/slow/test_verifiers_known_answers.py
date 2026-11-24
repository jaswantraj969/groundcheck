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
