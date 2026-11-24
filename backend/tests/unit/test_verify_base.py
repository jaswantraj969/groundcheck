from collections.abc import Sequence

from groundcheck.verify.base import evidence_for, score_claims


class Overlap:
    """Toy verifier: support = share of claim words found in the evidence."""

    name = "toy"
    version = "0"

    def __init__(self) -> None:
        self.calls: list[list[tuple[str, str]]] = []

    def support(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        self.calls.append(list(pairs))
        out = []
        for evidence, claim in pairs:
            words = claim.lower().split()
            out.append(sum(w in evidence.lower() for w in words) / len(words))
        return out


def test_evidence_joins_cited_chunks_in_order() -> None:
    assert evidence_for(["b", "a", "zz"], {"a": "A", "b": "B"}) == "B\n\nA"


def test_uncited_claims_score_zero_and_are_not_sent() -> None:
    verifier = Overlap()
    scores = score_claims(
        verifier,
        [("paris is big", ["c1"]), ("no citation here", []), ("bad ref", ["missing"])],
        {"c1": "Paris is big and old."},
    )
    assert [s.support for s in scores] == [1.0, 0.0, 0.0]
    assert verifier.calls == [[("Paris is big and old.", "paris is big")]]


def test_no_claims_no_call() -> None:
    verifier = Overlap()
    assert score_claims(verifier, [], {}) == []
    assert verifier.calls == []


def test_nli_windows_cover_long_text_with_overlap() -> None:
    from groundcheck.verify.nli import windows

    assert windows("short text") == ["short text"]
    words = [f"w{i}" for i in range(700)]
    parts = windows(" ".join(words), size=300, overlap=50)
    assert [p.split()[0] for p in parts] == ["w0", "w250", "w500"]
    assert parts[-1].split()[-1] == "w699"
    assert all(len(p.split()) <= 300 for p in parts)
