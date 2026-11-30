"""Where the frozen G1 operating points fall on the demo corpus (P7 check, not an evaluation).

For a short list of AUTHOR-DRAFTED questions (not independently labelled), prints the top
retrieved page and its rerank score, and whether each frozen operating point would go on to
generate (score >= threshold) or abstain. It shows how the SQuAD-calibrated thresholds sit on
other documents; it measures no error rate. Needs the seeded demo workspace (python -m
groundcheck.demo seed). Writes docs/progress/logs/demo-corpus-scores.txt.

Usage: python scripts/demo_probe.py
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend" / "src")]

from sqlalchemy import select

from groundcheck.db.models import Tenant
from groundcheck.db.session import session_scope
from groundcheck.models import registry
from groundcheck.models.onnx import CrossEncoder, Embedder
from groundcheck.policy.operating import points
from groundcheck.retrieval.hybrid import HybridRetriever

# (question, covered by the corpus?) -- author-drafted, not independently labelled.
QUESTIONS = [
    ("Where should an app store its config?", True),
    ("Where does a twelve-factor app store config?", True),
    ("What does the twelve-factor app say about logs?", True),
    ("How should a twelve-factor app treat logs?", True),
    ("What is a backing service?", True),
    ("How are build, release and run stages separated?", True),
    ("What is port binding in a twelve-factor app?", True),
    ("Why should processes be stateless?", True),
    ("What does dev/prod parity mean?", True),
    ("How should admin processes be run?", True),
    ("What does disposability mean for processes?", True),
    ("What is the capital of Australia?", False),
    ("How do I bake sourdough bread?", False),
    ("Who won the 2018 football world cup?", False),
]


def main() -> int:
    retriever = HybridRetriever(
        Embedder(registry.ensure("bge-small-en-v1.5")),
        CrossEncoder(registry.ensure("ms-marco-MiniLM-L6-v2")),
    )
    ops = points()
    lines = [
        f"demo corpus probe, {datetime.now(UTC).isoformat(timespec='seconds')}",
        "questions: author-drafted, not independently labelled",
        "thresholds: " + ", ".join(f"{k}: {p.threshold:.4f}" for k, p in ops.items()),
        "",
        "score    covered  " + "  ".join(f"pt {k}" for k in ops) + "  question -> top page",
    ]
    passed = {k: [0, 0] for k in ops}
    with session_scope() as session:
        tenant = session.scalar(select(Tenant).where(Tenant.name == "demo"))
        if tenant is None:
            raise SystemExit("seed the demo workspace first: python -m groundcheck.demo seed")
        for question, covered in QUESTIONS:
            top = retriever.retrieve(session, tenant.id, question, top_k=1)[0]
            score = top.scores["rerank"]
            marks = []
            for k, p in ops.items():
                go = score >= p.threshold
                passed[k][0 if covered else 1] += go
                marks.append(" gen " if go else " abst")
            lines.append(
                f"{score:7.3f}  {'yes' if covered else 'no ':3}    {'  '.join(marks)}  "
                f"{question} -> {top.section_title[:45]!r}"
            )
    n_in = sum(c for _, c in QUESTIONS)
    n_out = len(QUESTIONS) - n_in
    lines.append("")
    for k, (inside, outside) in passed.items():
        lines.append(
            f"point {k}: goes on to generate for {inside}/{n_in} covered and "
            f"{outside}/{n_out} not-covered questions"
        )
    text = "\n".join(lines) + "\n"
    out = ROOT / "docs" / "progress" / "logs" / "demo-corpus-scores.txt"
    out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
