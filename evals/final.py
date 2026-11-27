"""The systems of the final test protocol (docs/evaluation/final-test-protocol.md), defined once.

Used both to freeze thresholds on calibration data and to evaluate the test split, so the two
cannot drift apart.
"""

from __future__ import annotations

from collections.abc import Sequence

from evals.selective import COMBINATIONS_V2, Record, System, _bind, claim_level, g0, g1, g2

V3 = "V3-17m"
VERIFIERS = ("V1", "V2", V3, "V4a", "V4b")
ALPHAS = (0.05, 0.10, 0.20)
FIXED_COVERAGES = (0.10, 0.20, 0.50)
DELTA = 0.05
G3_NAME = "G3:V4a*V3"
LABELS = {
    "G2-V4b": "in-domain upper bound: V4b was trained on SQuAD 2.0 (ADR-0012)",
    G3_NAME: "chosen by the final tie-break of the G3 rule, not on merit (ADR-0013)",
}


def final_systems(records: Sequence[Record]) -> list[System]:
    systems = [g0(records), g1(records)]
    systems += [g2(records, v) for v in VERIFIERS]
    g3 = claim_level(G3_NAME, records, _bind(COMBINATIONS_V2["V4a*V3"], {"V3": V3}))
    return [*systems, g3]
