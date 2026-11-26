import math

import numpy as np
import pytest

from evals.selective import Record, contains_gold, g0, g1, g2, normalise_answer, summarise_at


def rec(
    qid: str, answerable: bool, claims: list[str], v1: list[float], rerank: float = 1.0
) -> Record:
    golds = ["Paris"] if answerable else []
    return Record(qid, "T", answerable, golds, claims, rerank, {"V1": v1})


def test_squad_normalisation_and_containment() -> None:
    assert normalise_answer("The  Eiffel-Tower!") == "eiffeltower"
    assert contains_gold("It is in Paris, France.", ["paris"])
    assert not contains_gold("It is in Parisville.", ["Paris"])  # word boundary
    assert not contains_gold("anything", [""])


def test_wrong_definition() -> None:
    r = rec("q", True, ["It is in Paris."], [0.9])
    assert not r.wrong(["It is in Paris."])
    assert r.wrong(["It is in Rome."])
    assert rec("u", False, ["x"], [0.9]).wrong(["Paris"])  # any answer to NoAns is wrong


def test_g0_g1_and_g2_drop_claims() -> None:
    records = [
        rec("a", True, ["Rome is big.", "It is in Paris."], [0.2, 0.9], rerank=3.0),
        rec("b", False, ["It is in Paris."], [0.3], rerank=-2.0),
        rec("c", True, [], [], rerank=5.0),
    ]
    s0 = g0(records)
    assert math.isinf(s0.scores[2])
    out0 = summarise_at(s0, records, -math.inf)
    assert (out0["answered"], out0["wrong"]) == (2, 1)
    assert out0["noans_wrong_answer_rate"] == 1.0

    s1 = g1(records)
    out1 = summarise_at(s1, records, 0.0)  # b has rerank -2: abstains
    assert (out1["answered"], out1["wrong"], out1["noans_abstention_rate"]) == (1, 0, 1.0)

    s2 = g2(records, "V1")
    assert s2.kept_at(0.5)[0] == ["It is in Paris."]
    out2 = summarise_at(s2, records, 0.5)
    assert (out2["answered"], out2["wrong"]) == (1, 0)
    assert summarise_at(s2, records, float("inf"))["answered"] == 0
    # At a threshold of 0.25, b's claim (0.3) is kept and the NoAns question is answered wrongly.
    out_low = summarise_at(s2, records, 0.25)
    assert (out_low["answered"], out_low["wrong"]) == (2, 1)
    assert np.array_equal(s2.errors_at(0.25), np.array([False, True, False]))


def test_selective_error_none_when_nothing_answered() -> None:
    records = [rec("a", True, [], [])]
    assert summarise_at(g0(records), records, -math.inf)["selective_error"] is None
    with pytest.raises(KeyError):
        g2(records, "V9")


def test_v3_choice_rule() -> None:
    from evals.runners.choose_v3 import choose

    assert choose({"V3-17m": 0.80, "V3-32m": 0.81, "V3-68m": 0.83}) == "V3-32m"
    assert choose({"V3-17m": 0.82, "V3-32m": 0.80, "V3-68m": 0.83}) == "V3-17m"
    assert choose({"V3-17m": 0.70, "V3-68m": 0.90}) == "V3-68m"


def _synthetic(correct_supports: list[float], noans_supports: list[float]) -> list[Record]:
    records = [Record(f"c{i}", "T", True, ["Paris"], ["It is Paris."], 1.0, {"V1": [s]})
               for i, s in enumerate(correct_supports)]  # fmt: skip
    records += [Record(f"u{i}", "T", False, [], ["It is Paris."], 1.0, {"V1": [s]})
                for i, s in enumerate(noans_supports)]  # fmt: skip
    return records


def test_threshold_search_end_to_end_known_answer() -> None:
    from groundcheck.policy.selection import select_threshold

    rng = np.random.default_rng(3)
    # Separable: 600 correct answers with support in [0.9, 1.0], 400 answers to unanswerable
    # questions (always wrong) with support in [0, 0.5]. The 60% level answers exactly the 600
    # correct ones (bound 1 - 0.0025 ** (1 / 600) < 0.05); 65% adds 50 wrong (7.7%) and fails.
    records = _synthetic(list(rng.uniform(0.9, 1.0, 600)), list(rng.uniform(0.0, 0.5, 400)))
    system = g2(records, "V1")
    sel = select_threshold(system.scores, system.errors_at, alpha=0.05)
    assert sel.coverage == 0.6 and sel.n_errors == 0
    assert summarise_at(system, records, sel.threshold)["wrong"] == 0

    # Inverted: the verifier is most confident on the wrong answers; nothing may be answered.
    inverted = _synthetic(list(rng.uniform(0.0, 0.5, 600)), list(rng.uniform(0.9, 1.0, 400)))
    system = g2(inverted, "V1")
    assert math.isinf(select_threshold(system.scores, system.errors_at, alpha=0.10).threshold)

    # Uninformative: support unrelated to errors at a 50% base error; nothing may be answered.
    noise = _synthetic(list(rng.uniform(0, 1, 500)), list(rng.uniform(0, 1, 500)))
    system = g2(noise, "V1")
    assert math.isinf(select_threshold(system.scores, system.errors_at, alpha=0.10).threshold)
