"""Diagnosis of the calibration result (no model runs; calibration data only).

1. Score direction, end to end: 10 hand-traceable RAGTruth calibration claims (5 labelled
   hallucinated, 5 not) with every verifier's support, plus 10 SQuAD calibration answers.
2. G0's errors split by answerable / unanswerable.
3. For unanswerable questions that G0 answered: how often each verifier gives the answer's best
   claim support >= 0.5 (G2 would keep it at t = 0.5).
4. A seeded sample of 20 answerable questions G0 got wrong, with the gold answers.
5. Every system's selective error at coverage 5, 10, 20, 30, 50, 70% (threshold = score of the
   ceil(c n)-th best question, as in the threshold rule) with exact 95% Clopper-Pearson
   intervals, and the lowest selective error at any threshold with coverage >= 5%.

Usage: python -m evals.runners.diagnose_calibration
Writes docs/progress/logs/calibration-diagnosis.txt and
evals/results/dev/calibration_diagnosis.json.
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path
from typing import Any

import numpy as np

from evals.data.download import path_of
from evals.data.ragtruth import context_and_question, labelled_claims
from evals.records import load_records
from evals.selective import System, g0, g1, g2, g3_candidates, summarise_at
from evals.stages import read_rows, stage_path
from groundcheck.policy.stats import cp_interval
from groundcheck.runtime.atomic import write_text_atomic
from groundcheck.runtime.memory import run_guarded

ROOT = Path(__file__).resolve().parents[2]
COVERAGES = (0.05, 0.10, 0.20, 0.30, 0.50, 0.70)
SEED = 20261127


def at_coverage(system: System, records: list[Any], level: float) -> dict[str, Any]:
    finite = np.sort(system.scores[np.isfinite(system.scores)])[::-1]
    k = max(1, math.ceil(level * len(records) - 1e-9))
    if finite.size == 0:
        return {"coverage_level": level, "reachable": False}
    t = float(finite[min(k, finite.size) - 1])
    out = summarise_at(system, records, t)
    low, high = cp_interval(int(out["wrong"] or 0), int(out["answered"] or 0), 0.05)
    return {
        "coverage_level": level,
        "reachable": k <= finite.size,
        "threshold": t,
        "answered": out["answered"],
        "wrong": out["wrong"],
        "coverage": out["coverage"],
        "selective_error": out["selective_error"],
        "error_ci95": [low, high],
    }


def lowest_error(system: System, records: list[Any], min_answered: int) -> dict[str, Any]:
    finite = np.unique(system.scores[np.isfinite(system.scores)])
    best: dict[str, Any] | None = None
    for t in finite:
        out = summarise_at(system, records, float(t))
        if int(out["answered"] or 0) < min_answered:
            continue
        err = float(out["selective_error"] or 0.0)
        if best is None or err < best["selective_error"]:
            low, high = cp_interval(int(out["wrong"] or 0), int(out["answered"] or 0), 0.05)
            best = {"threshold": float(t), "answered": out["answered"], "wrong": out["wrong"],
                    "coverage": out["coverage"], "selective_error": err,
                    "error_ci95": [low, high]}  # fmt: skip
    return best or {"note": "no threshold reaches the minimum coverage"}


def ragtruth_traces() -> list[dict[str, Any]]:
    verifiers = ("V1", "V2", "V3-17m")
    stages = {v: {r["qid"]: r for r in read_rows(stage_path("ragtruth-cal", f"verify_{v}"))}
              for v in verifiers}  # fmt: skip
    ids = list(stages["V1"])
    responses = {
        r["id"]: r
        for r in (json.loads(x) for x in path_of("ragtruth_response").open(encoding="utf-8"))
        if r["id"] in stages["V1"]
    }
    sources = {
        s["source_id"]: s
        for s in (json.loads(x) for x in path_of("ragtruth_source").open(encoding="utf-8"))
    }
    rng = random.Random(SEED)
    rng.shuffle(ids)
    picked: dict[bool, list[dict[str, Any]]] = {True: [], False: []}
    for rid in ids:
        response = responses[rid]
        context, _ = context_and_question(sources[response["source_id"]])
        if len(context.split()) > 220:  # short contexts, so the trace is readable by hand
            continue
        claims = labelled_claims(response)
        for index, (text, start, end, hallucinated) in enumerate(claims):
            if len(picked[hallucinated]) >= 5:
                continue
            spans = [s["text"] for s in response["labels"] if s["start"] < end and start < s["end"]]
            picked[hallucinated].append({
                "response_id": rid, "task": sources[response["source_id"]]["task_type"],
                "claim": text, "hallucinated_label": hallucinated, "labelled_spans": spans,
                "context_start": context[:300],
                **{f"support_{v}": stages[v][rid]["claims"][index]["support"] for v in verifiers},
            })  # fmt: skip
            break
        if all(len(v) >= 5 for v in picked.values()):
            break
    return picked[True] + picked[False]


def main(argv: list[str] | None = None) -> int:
    verifiers = ["V1", "V2", "V3-17m"]
    records = load_records("calibration", 2000, verifiers)
    n = len(records)
    report: dict[str, Any] = {"n": n}
    lines: list[str] = [f"SQuAD calibration n={n}"]

    # 2. G0 breakdown
    answered = [r for r in records if r.claims]
    groups = {
        "answerable": [r for r in answered if r.answerable],
        "unanswerable": [r for r in answered if not r.answerable],
    }
    breakdown = {
        name: {
            "questions": sum(1 for r in records if r.answerable == (name == "answerable")),
            "answered": len(rows),
            "wrong": sum(r.wrong(r.claims) for r in rows),
        }
        for name, rows in groups.items()
    }
    report["g0_breakdown"] = breakdown
    lines.append("G0 breakdown (answered = draft has a claim):")
    for name, b in breakdown.items():
        share = b["wrong"] / b["answered"]
        lines.append(f"  {name}: questions {b['questions']}, answered {b['answered']}, "
                     f"wrong {b['wrong']} ({share:.4f} of answered)")  # fmt: skip

    # 3. Unanswerable answered: verifier support
    supp: dict[str, Any] = {}
    for v in verifiers:
        top = [max(r.supports[v]) for r in groups["unanswerable"]]
        good = [max(r.supports[v]) for r in groups["answerable"] if not r.wrong(r.claims)]
        supp[v] = {
            "unanswerable_answered_n": len(top),
            "share_best_claim_support_ge_0.5": round(float(np.mean([b >= 0.5 for b in top])), 4),
            "median_best_support_unanswerable": round(float(np.median(top)), 4),
            "median_best_support_answerable_correct": round(float(np.median(good)), 4),
            "share_ge_0.5_answerable_correct": round(float(np.mean([b >= 0.5 for b in good])), 4),
        }
    report["unanswerable_support"] = supp
    lines.append("Unanswerable questions answered by G0: best-claim support per verifier")
    for v, s in supp.items():
        lines.append(f"  {v}: share >= 0.5: {s['share_best_claim_support_ge_0.5']} "
                     f"(median {s['median_best_support_unanswerable']}); answerable-correct: "
                     f"share >= 0.5 {s['share_ge_0.5_answerable_correct']} "
                     f"(median {s['median_best_support_answerable_correct']})")  # fmt: skip

    # 4. Sample of answerable questions marked wrong
    wrong = [r for r in groups["answerable"] if r.wrong(r.claims)]
    sample = random.Random(SEED).sample(wrong, min(20, len(wrong)))
    report["answerable_wrong_sample"] = [
        {"qid": r.qid, "golds": r.golds, "delivered": " ".join(r.claims)} for r in sample
    ]
    lines.append(f"Sample of 20 of the {len(wrong)} answerable questions G0 got wrong:")
    questions = {q.qid: q.question for q in _questions()}
    for i, r in enumerate(sample, 1):
        lines.append(f"  {i:2d}. Q: {questions[r.qid]}")
        lines.append(f"      gold: {sorted(set(r.golds))}")
        lines.append(f"      delivered: {' '.join(r.claims)}")
    report["answerable_wrong_sample"] = [
        d | {"question": questions[d["qid"]]} for d in report["answerable_wrong_sample"]
    ]

    # 5. Frontier at fixed coverage levels, and the lowest error at coverage >= 5%
    systems = [g1(records), *(g2(records, v) for v in verifiers), *g3_candidates(records, "V3-17m")]
    frontier: dict[str, Any] = {}
    lines.append("Selective error at fixed coverage (exact 95% interval):")
    for system in systems:
        rows = [at_coverage(system, records, c) for c in COVERAGES]
        best = lowest_error(system, records, min_answered=math.ceil(0.05 * n))
        frontier[system.name] = {"at_coverage": rows, "lowest_error_coverage_ge_5pct": best}
        cells = [
            f"{int(c['coverage_level'] * 100)}%: {c['selective_error']:.3f} "
            f"[{c['error_ci95'][0]:.3f}, {c['error_ci95'][1]:.3f}]"
            for c in rows
        ]
        lines.append(f"  {system.name}: " + "; ".join(cells))
        lines.append(f"      lowest error at coverage >= 5%: {best.get('selective_error'):.4f} "
                     f"[{best['error_ci95'][0]:.4f}, {best['error_ci95'][1]:.4f}] at coverage "
                     f"{best.get('coverage'):.4f} (answered {best.get('answered')}, "
                     f"wrong {best.get('wrong')})")  # fmt: skip
    g0_point = summarise_at(g0(records), records, -math.inf)
    low, high = cp_interval(int(g0_point["wrong"] or 0), int(g0_point["answered"] or 0), 0.05)
    frontier["G0"] = g0_point | {"error_ci95": [low, high]}
    lines.append(f"  G0: coverage {g0_point['coverage']:.4f}, error "
                 f"{g0_point['selective_error']:.4f} [{low:.4f}, {high:.4f}]")  # fmt: skip
    report["frontier"] = frontier

    # 1. Score direction traces
    traces = ragtruth_traces()
    report["ragtruth_traces"] = traces
    lines.append("RAGTruth calibration traces (support = P(supported); high should mean clean):")
    for t in traces:
        lines.append(f"  [{'HALLUCINATED' if t['hallucinated_label'] else 'clean'}] {t['task']} "
                     f"V1={t['support_V1']:.3f} V2={t['support_V2']:.3f} "
                     f"V3={t['support_V3-17m']:.3f} | claim: {t['claim'][:150]}")  # fmt: skip
        if t["labelled_spans"]:
            lines.append(f"      labelled span(s): {t['labelled_spans']}")
    squad_trace = random.Random(SEED + 1).sample(answered, 10)
    report["squad_traces"] = [
        {"qid": r.qid, "answerable": r.answerable, "wrong": r.wrong(r.claims),
         "claims": r.claims, **{f"supports_{v}": r.supports[v] for v in verifiers}}
        for r in squad_trace
    ]  # fmt: skip
    lines.append("SQuAD calibration traces (G0 answers; best-claim supports):")
    for r in squad_trace:
        label = (
            "unanswerable" if not r.answerable else ("wrong" if r.wrong(r.claims) else "correct")
        )
        lines.append(f"  [{label}] Q: {questions[r.qid]} | A: {' '.join(r.claims)[:120]} | "
                     + " ".join(f"{v}={max(r.supports[v]):.3f}" for v in verifiers))  # fmt: skip

    write_text_atomic(
        ROOT / "evals/results/dev/calibration_diagnosis.json", json.dumps(report, indent=1) + "\n"
    )
    out = ROOT / "docs/progress/logs/calibration-diagnosis.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0


def _questions() -> list[Any]:
    from evals.data.squad import iter_questions

    return iter_questions(json.loads(path_of("squad_v2_dev").read_text(encoding="utf-8")))


if __name__ == "__main__":
    sys.exit(run_guarded(main))
