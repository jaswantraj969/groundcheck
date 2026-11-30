"""Results tables of the final test run, generated only from evals/results/final/ (P9).

Reads the files written by the final test run (and, for the RAGTruth comparison, the calibration
verifier metrics) and writes docs/evaluation/results-tables.md. Nothing is recomputed or chosen
here: every number is copied from a result file, rounded for display. The sha256 of every input
file is written into the output so a reader can check which files it came from.

It also writes the application's copies (backend/src/groundcheck/data/):
- results_tables.json: the same tables, parsed from the Markdown just written (admin evaluation
  page), so the two cannot differ;
- operating_points.json: G1 at the frozen 10/20/50% thresholds with the coverage and error
  measured on SQuAD 2.0 test and on calibration (the application's answer policy, ADR-0014).

Coverage drift rule (stated in the output): a fixed-coverage point is marked "drifted" when its
nominal target lies outside the 95% article-bootstrap interval of the realised test coverage.

Usage: python -m evals.runners.results_tables
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
FINAL = ROOT / "evals" / "results" / "final"
INPUTS = {
    "selective": FINAL / "test_squad_selective.json",
    "sensitivity": FINAL / "test_squad_sensitivity_f1.json",
    "ragtruth_test": FINAL / "test_ragtruth_verifiers.json",
    "ragtruth_cal": ROOT / "evals" / "results" / "verifiers_ragtruth_cal.json",
    "integrity": FINAL / "integrity.json",
    "frozen": ROOT / "evals" / "frozen" / "final_thresholds.json",
}
OUT = ROOT / "docs" / "evaluation" / "results-tables.md"
APP_DATA = ROOT / "backend" / "src" / "groundcheck" / "data"
POLICY_SYSTEM = "G1"


def to_sections(lines: list[str]) -> list[dict[str, Any]]:
    """Parse the generated Markdown into sections of notes and tables (for the admin page)."""
    sections: list[dict[str, Any]] = [{"title": "", "notes": [], "tables": []}]
    rows: list[list[str]] = []
    paragraph: list[str] = []

    def plain(text: str) -> str:
        """Markdown links become their text; code marks are dropped."""
        return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text).replace("`", "")

    def cells(line: str) -> list[str]:
        return [plain(c.strip()) for c in line.strip().strip("|").split("|")]

    def flush() -> None:
        if rows:
            sections[-1]["tables"].append({"header": rows[0], "rows": rows[2:]})
            rows.clear()
        if paragraph:
            sections[-1]["notes"].append(plain(" ".join(paragraph)))
            paragraph.clear()

    for line in lines:
        text = line.strip()
        if line.startswith("|"):
            if paragraph:
                flush()
            rows.append(cells(line))
            continue
        if rows or not text or text.startswith(("- ", "## ", "# ")):
            flush()
        if text.startswith("## "):
            sections.append({"title": text[3:], "notes": [], "tables": []})
        elif text.startswith("- "):
            paragraph.append(text)
            flush()
        elif text and not text.startswith("# "):
            paragraph.append(text)
    flush()
    return [s for s in sections if s["title"] or s["notes"] or s["tables"]]


def operating_points(selective: dict[str, Any], frozen: dict[str, Any]) -> dict[str, Any]:
    """G1 at its frozen fixed-coverage thresholds, with measured test and calibration numbers."""
    system = next(s for s in selective["systems"] if s["name"] == POLICY_SYSTEM)
    frozen_points = frozen["systems"][POLICY_SYSTEM]["fixed_coverage"]
    points = {}
    for level, p in system["fixed_coverage"].items():
        f = frozen_points[level]
        if f["threshold"] != p["threshold"]:
            raise SystemExit(f"{POLICY_SYSTEM} {level}: test threshold differs from the frozen one")
        points[level] = {
            "threshold": f["threshold"],
            "test_n": p["n"],
            "test_answered": p["answered"],
            "test_wrong": p["wrong"],
            "test_coverage": p["coverage"],
            "test_coverage_ci95": p["coverage_ci95_by_article"],
            "test_error": p["selective_error"],
            "test_error_ci95": p["error_ci95"],
            "calibration_coverage": f["calibration_coverage"],
            "calibration_error": f["calibration_error"],
        }
    return {
        "system": POLICY_SYSTEM,
        "score": "rerank logit of the top retrieved passage (ms-marco-MiniLM-L6-v2)",
        "default": "0.2",
        "measured_on": "SQuAD 2.0 test",
        "caveat": "may differ on your documents",
        "points": points,
    }


def pct(x: float | None, digits: int = 1) -> str:
    return "n/a" if x is None else f"{100 * x:.{digits}f}%"


def ci(pair: list[float] | None, digits: int = 1) -> str:
    if not pair:
        return "n/a"
    return f"[{100 * pair[0]:.{digits}f}, {100 * pair[1]:.{digits}f}]"


def f4(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.4f}"


def thr(t: Any) -> str:
    if t == "inf":
        return "inf"
    return "none" if t is None else f"{float(t):.6g}"


def drifted(target: float, point: dict[str, Any]) -> bool:
    low, high = point["coverage_ci95_by_article"]
    return bool(not (low <= target <= high))


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return [*out, ""]


def main() -> int:
    data = {k: json.loads(p.read_text(encoding="utf-8")) for k, p in INPUTS.items()}
    if not data["integrity"]["pass"]:
        print("STOPPED: integrity.json does not record PASS")
        return 7
    sel = data["selective"]
    systems = sel["systems"]
    sens = {s["name"]: s for s in data["sensitivity"]["systems"]}
    lines = [
        "# Final test results (generated)",
        "",
        "Generated by `python -m evals.runners.results_tables`; do not edit by hand. Every number",
        "is copied from the files below (rounded for display). Protocol:",
        "[final-test-protocol.md](final-test-protocol.md). Thresholds were frozen on calibration",
        "and not changed.",
        "",
    ]
    lines += table(
        ["Input", "sha256"],
        [[str(p.relative_to(ROOT).as_posix()), hashlib.sha256(p.read_bytes()).hexdigest()]
         for p in INPUTS.values()],
    )  # fmt: skip
    lines += [
        f"SQuAD 2.0 test: {sel['n']} questions ({sel['answerable']} answerable, "
        f"{sel['unanswerable']} unanswerable); generation failures {sel['generation_failures']}; "
        f"absence-only drafts (counted as abstentions) {sel['absence_only_drafts']}.",
        "",
        "Error = selective error (wrong / answered), primary correctness rule (containment).",
        "Intervals: coverage, 95% article-grouped bootstrap; error, exact 95% Clopper-Pearson.",
        "",
        "## 1. Fixed-coverage operating points (frozen thresholds)",
        "",
        '"drifted": the target lies outside the 95% interval of the realised test coverage.',
        "",
    ]
    rows = []
    drift_notes = []
    for s in systems:
        if s["name"] == "G0":
            continue
        for c, p in s["fixed_coverage"].items():
            target = float(c)
            d = drifted(target, p)
            if d:
                direction = "above" if p["coverage"] > target else "below"
                drift_notes.append(
                    f"{s['name']} at {pct(target, 0)}: realised {pct(p['coverage'])} "
                    f"({direction} target)"
                )
            rows.append([
                s["name"], pct(target, 0), thr(p["threshold"]), pct(p["coverage"]),
                ci(p["coverage_ci95_by_article"]), "drifted" if d else "within",
                pct(p["selective_error"]), ci(p["error_ci95"]), pct(p["calibration_error"]),
            ])  # fmt: skip
    lines += table(
        ["System", "Target coverage", "Threshold", "Test coverage", "95% CI", "Drift",
         "Test error", "95% CI", "Calibration error"],
        rows,
    )  # fmt: skip
    lines += ["Coverage drift on test:", ""]
    lines += [f"- {n}" for n in drift_notes] or ["- none"]
    lines.append("")
    g0 = next(s for s in systems if s["name"] == "G0")["operating_point"]
    lines += [
        f"G0 (no threshold, answers whenever the draft has a claim): coverage {pct(g0['coverage'])}"
        f" {ci(g0['coverage_ci95_by_article'])}, error {pct(g0['selective_error'])} "
        f"{ci(g0['error_ci95'])}.",
        "",
        "## 2. Alpha targets (ADR-0004 thresholds, frozen on calibration)",
        "",
        '"Met on test": the system answered at least one question and its test selective error',
        'is at most alpha; "upper bound <= alpha" also requires the exact 95% upper bound to be',
        "at most alpha. A threshold of inf answers nothing.",
        "",
    ]
    rows = []
    for s in systems:
        if s["name"] == "G0":
            continue
        for a, p in s["alpha"].items():
            alpha = float(a)
            answered = int(p["answered"] or 0)
            err = p["selective_error"]
            met = answered > 0 and err is not None and err <= alpha
            upper_ok = answered > 0 and p["error_ci95"][1] <= alpha
            rows.append([
                s["name"], a, thr(p["threshold"]), pct(p["coverage"]), str(answered),
                pct(err), ci(p["error_ci95"]) if answered else "n/a",
                "yes" if met else "no", "yes" if upper_ok else "no",
            ])  # fmt: skip
    lines += table(
        ["System", "Alpha", "Threshold", "Test coverage", "Answered", "Test error", "95% CI",
         "Met on test", "Upper bound <= alpha"],
        rows,
    )  # fmt: skip
    lines += [
        "## 3. AURC (lower is better)",
        "",
        "Left Riemann sum of selective error over coverage on the frozen grid, from 0 to the",
        "highest coverage reached; 95% article-grouped bootstrap interval. G0: coverage x error.",
        "",
    ]
    rows = []
    for s in systems:
        a = s["aurc"]
        band = a.get("aurc_ci95")
        interval = f"[{band[0]:.4f}, {band[1]:.4f}]" if band else "n/a (single point)"
        rows.append([s["name"], f4(a["aurc"]), interval, pct(a["max_coverage"])])
    lines += table(["System", "AURC", "95% CI", "Highest coverage"], rows)
    lines += [
        "## 4. Unanswerable questions",
        "",
        f"{sel['unanswerable']} of {sel['n']} test questions are unanswerable. Abstention rate =",
        "unanswerable questions not answered / unanswerable; wrong-answer rate = unanswerable",
        "questions answered / unanswerable.",
        "",
    ]
    rows = [["G0", "-", pct(g0["noans_abstention_rate"]), pct(g0["noans_wrong_answer_rate"])]]
    for s in systems:
        if s["name"] == "G0":
            continue
        for c, p in s["fixed_coverage"].items():
            rows.append([s["name"], pct(float(c), 0), pct(p["noans_abstention_rate"]),
                         pct(p["noans_wrong_answer_rate"])])  # fmt: skip
    lines += table(["System", "Target coverage", "Abstention rate", "Wrong-answer rate"], rows)
    lines += [
        "## 5. Sensitivity: token F1 >= 0.5 instead of containment",
        "",
        "Same frozen thresholds; only the correctness rule changes (ADR-0012). Sensitivity only.",
        "",
    ]
    rows = []
    for s in systems:
        f = sens[s["name"]]
        if s["name"] == "G0":
            rows.append(["G0", "-", pct(s["operating_point"]["selective_error"]),
                         pct(f["operating_point"]["selective_error"]), f4(s["aurc"]["aurc"]),
                         f4(f["aurc"]["aurc"])])  # fmt: skip
            continue
        for c, p in s["fixed_coverage"].items():
            q = f["fixed_coverage"][c]
            rows.append([s["name"], pct(float(c), 0), pct(p["selective_error"]),
                         pct(q["selective_error"]), f4(s["aurc"]["aurc"]),
                         f4(f["aurc"]["aurc"])])  # fmt: skip
    lines += table(
        ["System", "Target coverage", "Error (containment)", "Error (token F1)",
         "AURC (containment)", "AURC (token F1)"],
        rows,
    )  # fmt: skip
    lines += [
        "## 6. RAGTruth verifier metrics: test half next to calibration half",
        "",
        "225 responses per half, one per source (ADR-0007). Claim level and response level;",
        "hallucination detected when support < 0.5. ECE uses 10 equal-width bins.",
        "",
    ]
    rows = []
    test_v = data["ragtruth_test"]["verifiers"]
    cal_v = data["ragtruth_cal"]["verifiers"]
    for v in test_v:
        for level in ("claim_level", "response_level"):
            t, c = test_v[v]["overall"][level], cal_v[v]["overall"][level]
            rows.append([
                v, level.replace("_level", ""), f4(t["roc_auc"]), f4(c["roc_auc"]), f4(t["ece"]),
                f4(c["ece"]), f4(t["brier"]), f4(c["brier"]), f4(t["f1"]), f4(c["f1"]),
            ])  # fmt: skip
    lines += table(
        ["Verifier", "Level", "ROC-AUC test", "ROC-AUC cal", "ECE test", "ECE cal",
         "Brier test", "Brier cal", "F1 test", "F1 cal"],
        rows,
    )  # fmt: skip
    rows = []
    for v in test_v:
        for task, m in test_v[v]["by_task"].items():
            t = m["claim_level"]
            rows.append([v, task, str(t["n"]), f4(t["roc_auc"]), f4(t["ece"]), f4(t["f1"])])
    lines += ["Test half, claim level, per task:", ""]
    lines += table(["Verifier", "Task", "Claims", "ROC-AUC", "ECE", "F1"], rows)
    OUT.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT).as_posix()}")
    sources = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in INPUTS.values()
    }
    APP_DATA.mkdir(parents=True, exist_ok=True)
    app_files = {
        "results_tables.json": {"sources": sources, "sections": to_sections(lines)},
        "operating_points.json": {"sources": sources} | operating_points(sel, data["frozen"]),
    }
    for name, payload in app_files.items():
        text = json.dumps(payload, indent=1, sort_keys=True) + "\n"
        (APP_DATA / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {(APP_DATA / name).relative_to(ROOT).as_posix()}")
    print("drift:", "; ".join(drift_notes) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
