"""Check that every number in the public texts comes from a result file (R1, P11).

Texts checked: README.md, docs/architecture.md, docs/portfolio/*.md (and the screenshot
captions). A number is any token such as 43.5%, 0.8143, 2000, 16.9M. It passes when it is
1. a fact computed here from a result file (FACTS: the value is read from the file and formatted,
   and must equal the text), or
2. a token of a traced text: docs/evaluation/results-tables.md (first checked to be exactly what
   `python -m evals.runners.results_tables` generates from evals/results/final/) or one of the
   committed logs and source documents in TRACED, or
3. a structural number listed in STRUCTURAL with its reason (a model version, a target level, a
   count of pages in a design, ...).
Small integers (0-20) that are not percentages are treated as structural (counts of items in a
design, list numbers) unless they appear in FACTS. Hex strings (commit ids) and dates are not
numbers here.

The Upwork description must be at most 600 characters and contain the prototype line; the title
at most 70 characters; exactly 5 skills; the summary at most 150 words.

Usage: python scripts/check_numbers.py    (exit 0 when every number is traced)
Writes docs/progress/logs/check-numbers.txt.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TEXTS = [
    ROOT / "README.md",
    ROOT / "docs" / "architecture.md",
    *sorted((ROOT / "docs" / "portfolio").glob("*.md")),
    *sorted((ROOT / "docs" / "portfolio" / "screenshots").glob("*.md")),
]
TRACED = [
    ROOT / "docs" / "evaluation" / "results-tables.md",
    ROOT / "docs" / "progress" / "logs" / "tenant-leak-test.txt",
    ROOT / "docs" / "progress" / "logs" / "injection-eval.txt",
    ROOT / "docs" / "progress" / "logs" / "demo-corpus-scores.txt",
    ROOT / "docs" / "progress" / "logs" / "e2e-playwright.txt",
    ROOT / "docs" / "models.md",
    ROOT / "docs" / "datasets.md",
    ROOT / "docs" / "evaluation" / "final-test-protocol.md",
    ROOT / "backend" / "src" / "groundcheck" / "data" / "operating_points.json",
]
PROTOTYPE = "Research prototype evaluated on public datasets. Not validated for production use."
NUMBER = re.compile(r"(?<![\w.#/-])(\d+(?:[.,]\d+)*)(%|M\b|B\b)?(?![\w/])")


def load(path: str) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def selective() -> dict[str, Any]:
    systems = load("evals/results/final/test_squad_selective.json")["systems"]
    return {s["name"]: s for s in systems}


def g0() -> dict[str, Any]:
    point: dict[str, Any] = selective()["G0"]["operating_point"]
    return point


VERIFIER_SYSTEMS = ("G2-V1", "G2-V2", "G2-V3", "G2-V4a", "G3")


def verifier_errors() -> list[float]:
    return [
        p["selective_error"]
        for name, s in selective().items()
        if name.startswith(VERIFIER_SYSTEMS)
        for p in s["fixed_coverage"].values()
    ]


def verifier_aurcs() -> list[float]:
    return [s["aurc"]["aurc"] for n, s in selective().items() if n.startswith(VERIFIER_SYSTEMS)]


def ragtruth_auc(verifier: str) -> str:
    data = load("evals/results/final/test_ragtruth_verifiers.json")["verifiers"][verifier]
    return f"{data['overall']['claim_level']['roc_auc']:.4f}"


def injection(*keys: str) -> str:
    value: Any = load("evals/results/security/injection.json")
    for key in keys:
        value = value[key]
    return str(value)


def squad(key: str) -> str:
    return str(load("evals/results/final/test_squad_selective.json")[key])


def g1_point(field: str) -> str:
    return pct(selective()["G1"]["fixed_coverage"]["0.2"][field])


def v4b_point(field: str) -> str:
    return pct(selective()["G2-V4b"]["fixed_coverage"]["0.2"][field])


# value as written in the texts -> how to compute it from a result file
FACTS: dict[str, Callable[[], str]] = {
    "2000": lambda: squad("n"),
    "998": lambda: squad("answerable"),
    "1002": lambda: squad("unanswerable"),
    "970": lambda: str(g0()["wrong"]),
    "839": lambda: str(g0()["noans_total"] - g0()["noans_abstained"]),
    "304": lambda: str(load("evals/results/security/tenant_leak.json")["attempts_total"]),
    "225": lambda: str(
        load("evals/results/final/test_ragtruth_verifiers.json")["verifiers"]["V1"]["responses"]
    ),
    "0.8027": lambda: ragtruth_auc("V2"),
    "0.8143": lambda: ragtruth_auc("V3-17m"),
    "24.2%": lambda: g1_point("coverage"),
    "31.8%": lambda: g1_point("selective_error"),
    "53.1%": lambda: pct(g0()["selective_error"]),
    "43.5%": lambda: pct(min(verifier_errors())),
    "56.9%": lambda: pct(max(verifier_errors())),
    "0.3509": lambda: f"{selective()['G1']['aurc']['aurc']:.4f}",
    "0.4626": lambda: f"{min(verifier_aurcs()):.4f}",
    "0.4860": lambda: f"{max(verifier_aurcs()):.4f}",
    "13.5%": lambda: v4b_point("selective_error"),
    "26.4%": lambda: v4b_point("coverage"),
    "6": lambda: injection("attack_success", "A"),
    "9": lambda: injection("screen_flagged_cases"),
    "685": lambda: injection("benign_screen_removals", "squad_calibration_passages", "passages"),
    "36": lambda: injection("benign_screen_removals", "demo_corpus_passages", "passages"),
}

STRUCTURAL = {
    "3.2": "Llama 3.2 (model and licence name)",
    "3B": "llama3.2:3b, model size in the model name",
    "2.1": "HHEM-2.1-Open (model name)",
    "1.5": "bge-small-en-v1.5 (model name)",
    "2.0": "SQuAD 2.0 (dataset name)",
    "4.0": "CC BY / CC BY-SA 4.0 (licence name)",
    "5%": "pre-registered error targets alpha 0.05 / 0.10 / 0.20 (docs/evaluation/protocol.md)",
    "10%": "target level (alpha 0.10, or the frozen 10% coverage point)",
    "20%": "target level (alpha 0.20, or the frozen 20% coverage point)",
    "50%": "the frozen 50% coverage point",
    "95%": "confidence level of every interval",
    "0.05": "alpha / delta (pre-registered)",
    "0.20": "alpha (pre-registered)",
    "0.5": "claim-label threshold (support >= 0.5, ADR-0014)",
    "8180": "port of the UI (infra/docker-compose.yml)",
    "260": "Windows path length limit (README, Development)",
    "200": "chunk size in words (backend config)",
    "384": "embedding dimension of bge-small-en-v1.5",
    "60": "RRF k = 60 (retrieval version 1)",
    "600": "Upwork description limit (characters)",
    "70": "Upwork title limit (characters)",
    "65": "length of the Upwork title (checked below)",
    "22": "Node 22 (runtime version required for the frontend)",
    "150": "summary word limit",
    "4": "4-bit quantisation; 4 workspaces in the leak test (design)",
    "0014": "ADR number",
    "0015": "ADR number",
    "0004": "ADR number",
    "1.0.0": "release version",
    "1280": "screenshot width in pixels (frontend/playwright.screenshots.config.ts)",
    "860": "screenshot height in pixels (frontend/playwright.screenshots.config.ts)",
}


def tokens(text: str) -> list[str]:
    text = re.sub(r"\b[0-9a-f]{7,64}\b", " ", text)  # commit ids, hashes
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}(T[\d:]+Z?)?\b", " ", text)  # dates
    text = re.sub(r"https?://\S+", " ", text)  # URLs
    text = re.sub(r"\(\S+\.(md|json|txt|png|py|yml|ts)\)", " ", text)  # file links
    text = re.sub(r"`[^`]*`", " ", text)  # code spans
    out = []
    for m in NUMBER.finditer(text):
        out.append(m.group(1) + (m.group(2) or ""))
    return out


def results_tables_current() -> bool:
    before = (ROOT / "docs/evaluation/results-tables.md").read_text(encoding="utf-8")
    subprocess.run([sys.executable, "-m", "evals.runners.results_tables"], cwd=ROOT,
                   check=True, capture_output=True)  # fmt: skip
    after = (ROOT / "docs/evaluation/results-tables.md").read_text(encoding="utf-8")
    return before == after


def main() -> int:
    lines: list[str] = []
    failures = 0
    if not results_tables_current():
        lines.append("FAIL docs/evaluation/results-tables.md was not what the generator writes")
        failures += 1
    facts = {}
    for shown, compute in FACTS.items():
        actual = compute()
        ok = actual == shown
        facts[shown] = ok
        if not ok:
            failures += 1
            lines.append(f"FAIL fact {shown}: the result file gives {actual}")
    traced = set()
    for path in TRACED:
        traced.update(tokens(path.read_text(encoding="utf-8")))
    for path in TEXTS:
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        unmatched = []
        for tok in tokens(text):
            plain = tok.rstrip("%MB")
            small = plain.isdigit() and int(plain) <= 20 and not tok.endswith("%")
            if tok in facts or tok in traced or tok in STRUCTURAL or small:
                continue
            # the first value of a percentage range such as "13.5-13.8%"
            if re.search(re.escape(tok) + r"-\d+(\.\d+)?%", text) and (
                tok + "%" in facts or tok + "%" in traced
            ):
                continue
            unmatched.append(tok)
        for tok in sorted(set(unmatched)):
            failures += 1
            lines.append(f"FAIL {rel}: {tok} is not traced to a result file")
        lines.append(f"ok   {rel}: {len(tokens(text))} numbers checked")
    entry = (ROOT / "docs/portfolio/upwork-entry.md").read_text(encoding="utf-8")
    title = entry.split("**Title**", 1)[1].split("\n\n", 2)[1].strip()
    description = " ".join(entry.split("**Description**", 1)[1].split("\n\n", 2)[1].split())
    skills = re.findall(
        r"^\d\. (.+)$", entry.split("**Skills**", 1)[1].split("**Repository", 1)[0], re.M
    )
    summary_words = len(
        (ROOT / "docs/portfolio/summary.md").read_text(encoding="utf-8").split("\n", 2)[2].split()
    )
    checks = [
        (len(title) <= 70, f"title {len(title)} characters (<= 70)"),
        (str(len(title)) in entry, f"title length {len(title)} stated in the entry"),
        (len(description) <= 600, f"description {len(description)} characters (<= 600)"),
        (PROTOTYPE in description, "description contains the prototype line"),
        (len(skills) == 5, f"{len(skills)} skills (exactly 5)"),
        ("**Role:** Sole developer" in entry, "role is Sole developer"),
        (summary_words <= 150, f"summary {summary_words} words (<= 150)"),
    ]
    for ok, label in checks:
        failures += not ok
        lines.append(("ok   " if ok else "FAIL ") + label)
    lines.append(f"NUMBERS_CHECK={'PASS' if failures == 0 else 'FAIL'} ({failures} failure(s))")
    out = ROOT / "docs" / "progress" / "logs" / "check-numbers.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0 if failures == 0 else 7


if __name__ == "__main__":
    sys.exit(main())
