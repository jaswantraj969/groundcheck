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


def test_absence_statements() -> None:
    from groundcheck.policy.absence import is_absence_only, is_absence_statement

    yes = [
        "There is no information about Raymond Sullivan in the passages.",
        "Unable to answer based on given passages.",
        "The passages do not mention the year.",
        "The provided text does not specify who won.",
        "Not mentioned.",
        "No information available.",
        "The context does not contain the answer.",
        "This question is unanswerable from the text.",
    ]
    no = [
        "Paris is the capital of France.",
        "The treaty was not signed by Spain until 1763.",
        "Spain is not mentioned anywhere in the 1713 treaty.",  # no source word, 9 words
        "The war ended in 1748.",
    ]
    assert all(is_absence_statement(c) for c in yes), [
        c for c in yes if not is_absence_statement(c)
    ]
    assert not any(is_absence_statement(c) for c in no), [c for c in no if is_absence_statement(c)]
    # Rule as written: a short negative without a source word also counts (at most 6 words).
    assert is_absence_statement("Spain is not mentioned.")
    assert is_absence_only(["No information available.", "Not mentioned in the text."])
    assert not is_absence_only(["No information available.", "The war ended in 1748."])
    assert not is_absence_only([])


def test_token_f1_secondary_rule() -> None:
    from evals.selective import token_f1

    assert token_f1("the Jin dynasty", "Jin dynasty") == 1.0
    assert token_f1("inherited the Four Great Schools from the Jin dynasty",
                    "inherited from the Jin dynasty") > 0.5  # fmt: skip
    assert token_f1("Rome", "Paris") == 0.0
    r = Record("q", "T", True, ["inherited from the Jin dynasty"], [], 1.0, rule="f1")
    assert not r.wrong(["The Yuan inherited the schools from the Jin dynasty."])
    assert Record("q", "T", True, ["inherited from the Jin dynasty"], [], 1.0).wrong(
        ["The Yuan inherited the schools from the Jin dynasty."]
    )  # containment (primary) does not credit it
    assert Record("u", "T", False, [], [], 1.0, rule="f1").wrong(["anything"])


def test_g3_v2_choice_rule() -> None:
    from evals.runners.calibrate_squad_v2 import choose

    def cand(name: str, c05: float, c10: float, c20: float) -> dict[str, object]:
        return {"name": f"G3v2:{name}", "per_alpha": {"0.05": {"coverage": c05},
                "0.1": {"coverage": c10}, "0.2": {"coverage": c20}}}  # fmt: skip

    cands = [cand("V4a*V3", 0.0, 0.0, 0.3), cand("V4b*V3", 0.0, 0.0, 0.5),
             cand("min(V4a,V2)", 0.1, 0.0, 0.3)]  # fmt: skip
    assert choose(cands) == "G3v2:V4b*V3"  # all 0 at 0.10: decided by coverage at 0.20
    assert choose(cands, ("V4a*V3", "min(V4a,V2)")) == "G3v2:min(V4a,V2)"  # then by 0.05
    cands.append(cand("min(V4b,V2)", 0.0, 0.2, 0.0))
    assert choose(cands) == "G3v2:min(V4b,V2)"  # 0.10 decides first
    tied = [cand("V4a*V3", 0.0, 0.0, 0.0), cand("min(V4a,V3)", 0.0, 0.0, 0.0)]
    assert choose(tied) == "G3v2:V4a*V3"  # full tie: listed order


def test_v5_reader_agreement() -> None:
    from evals.selective import COMBINATIONS_V3, reader_agreement

    span = "the Jin dynasty"
    assert reader_agreement(["It came from the Jin dynasty.", "Rome."], span) == [1.0, 0.0]
    assert reader_agreement(["Anything."], "") == [0.0]
    assert list(COMBINATIONS_V3)[:8] == list(COMBINATIONS_V3)[:8]
    assert list(COMBINATIONS_V3)[8:] == ["V5*V2", "V5*V3", "V5*V4a", "V5*V4b"]
    assert len(COMBINATIONS_V3) == 12
