from evals.data.duplicates import cross_split_duplicates
from evals.data.normalise import normalise, shingle_jaccard, text_hash


def test_normalise_ignores_case_space_punctuation() -> None:
    assert normalise("  The  Cat, sat!\n") == "the cat sat"
    assert text_hash("The cat sat.") == text_hash("the  CAT sat")


def test_jaccard_bounds() -> None:
    assert shingle_jaccard("a b c d e f", "a b c d e f") == 1.0
    assert shingle_jaccard("a b c d e f", "u v w x y z") == 0.0


def test_cross_split_exact_and_near() -> None:
    base = "one two three four five six seven eight nine ten eleven twelve"
    splits = {
        "cal": {"c1": base, "c2": "completely different text about rivers and mountains here"},
        "test": {
            "t1": base.upper() + "!",  # exact after normalisation
            "t2": base.replace("twelve", "thirteen"),  # near
            "t3": "nothing in common with anything else in the calibration split",
        },
    }
    pairs = cross_split_duplicates(splits, near_threshold=0.7)
    kinds = {(p.id_a, p.id_b, p.kind) for p in pairs}
    assert ("c1", "t1", "exact") in kinds
    assert ("c1", "t2", "near") in kinds
    assert not any("t3" in (p.id_a, p.id_b) for p in pairs)


def test_same_split_duplicates_are_not_reported() -> None:
    splits = {"cal": {"a": "x y z w v u", "b": "x y z w v u"}, "test": {"c": "other words only"}}
    assert cross_split_duplicates(splits) == []
