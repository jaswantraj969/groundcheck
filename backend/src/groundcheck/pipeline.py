"""Answer pipeline: retrieve -> decide on retrieval score -> generate with citations -> split
claims -> label claims -> answer or abstain (ADR-0014).

Decision rule = the evaluated system G1 at a frozen operating point (evals/selective.py `g1`):
- abstain when no passage is retrieved or the rerank logit of the top passage is below the
  operating point's threshold (before generating);
- otherwise generate; abstain when the draft has no claim, or only absence statements
  ("the passages do not say"), or generation failed;
- otherwise answer and deliver every claim.

Claim labels are faithfulness only: "found" when the labelling verifier's support for the claim
against its cited passages is >= 0.5, "not_found" below, "unchecked" without a verifier. Labels
never change the decision and never drop a claim. Source support is not the same as
correctness: on SQuAD 2.0 these checks did not predict whether an answer was right.

Retrieved passages are screened for injected instructions before generation (security/injection);
removed sentences are recorded in the trace. Every step is timed and RAM is sampled: one trace
per question.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol

from sqlalchemy.orm import Session

from groundcheck.claims import split_claims
from groundcheck.generation.ollama import Generation
from groundcheck.policy.absence import is_absence_only
from groundcheck.policy.operating import OperatingPoint
from groundcheck.retrieval.hybrid import Retrieved
from groundcheck.runtime.memory import free_gib
from groundcheck.security.injection import screen
from groundcheck.verify.base import Verifier, score_claims

Decision = Literal["answered", "abstained"]
ClaimStatus = Literal["found", "not_found", "unchecked"]
FOUND_THRESHOLD = 0.5
TOP_K = 5

REASONS = {
    "no_passages": "No passage in this workspace's documents matches the question.",
    "low_retrieval_score": (
        "The best matching passage is not a close enough match for this workspace's answer "
        "setting, so no answer is given."
    ),
    "no_answer_in_documents": "The draft answer said the documents do not contain the answer.",
    "generation_failed": "The answer could not be generated.",
    "answered": "Answered from the cited passages.",
}


class Retriever(Protocol):
    def retrieve(
        self, session: Session, tenant_id: uuid.UUID, question: str, top_k: int = 5
    ) -> list[Retrieved]: ...


class Generator(Protocol):
    def generate(self, question: str, passages: Sequence[tuple[str, str]]) -> Generation: ...


@dataclass
class ClaimResult:
    text: str
    cited_chunk_ids: list[str]
    support: float | None
    status: ClaimStatus


@dataclass
class Source:
    chunk_id: str
    document_id: str
    document_title: str
    section_title: str
    page: int | None
    start_char: int
    end_char: int
    text: str
    scores: dict[str, float]


@dataclass
class AnswerResult:
    question: str
    decision: Decision
    reason_code: str
    reason: str
    claims: list[ClaimResult]
    sources: list[Source]
    retrieval_score: float | None
    operating_point: dict[str, Any]
    trace: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def decide_on_retrieval(top_score: float | None, threshold: float) -> str | None:
    """The G1 gate. Returns an abstention reason code, or None to go on and generate."""
    if top_score is None:
        return "no_passages"
    if top_score < threshold:
        return "low_retrieval_score"
    return None


def decide_on_draft(claims: Sequence[str], generation_failed: bool) -> str | None:
    """After generation: abstain on failure, on an empty draft or on absence statements only."""
    if generation_failed:
        return "generation_failed"
    if not claims or is_absence_only(claims):
        return "no_answer_in_documents"
    return None


def label(support: float | None) -> ClaimStatus:
    if support is None:
        return "unchecked"
    return "found" if support >= FOUND_THRESHOLD else "not_found"


def answer(
    session: Session,
    tenant_id: uuid.UUID,
    question: str,
    retriever: Retriever,
    generator: Generator,
    point: OperatingPoint,
    verifier: Verifier | None = None,
    titles: dict[str, str] | None = None,
) -> AnswerResult:
    trace: dict[str, Any] = {"steps": [], "free_ram_gib_start": round(free_gib(), 3)}

    def step(name: str, start: float, **extra: Any) -> None:
        trace["steps"].append(
            {"step": name, "seconds": round(time.perf_counter() - start, 4),
             "free_ram_gib": round(free_gib(), 3), **extra}
        )  # fmt: skip

    t = time.perf_counter()
    retrieved = retriever.retrieve(session, tenant_id, question, top_k=TOP_K)
    top = retrieved[0].scores.get("rerank") if retrieved else None
    step("retrieval", t, chunks=len(retrieved), top_rerank=top)
    titles = titles or {}
    sources = [
        Source(
            chunk_id=r.chunk_id,
            document_id=str(r.document_id),
            document_title=titles.get(str(r.document_id), ""),
            section_title=r.section_title,
            page=r.page,
            start_char=r.start_char,
            end_char=r.end_char,
            text=r.text,
            scores=r.scores,
        )
        for r in retrieved
    ]

    def result(code: str, claims: list[ClaimResult]) -> AnswerResult:
        decision: Decision = "answered" if code == "answered" else "abstained"
        trace["decision"] = {"decision": decision, "reason_code": code}
        return AnswerResult(
            question, decision, code, REASONS[code], claims, sources, top, point.as_dict(), trace
        )

    gate = decide_on_retrieval(top, point.threshold)
    step("decision-retrieval", time.perf_counter(), threshold=point.threshold, gate=gate)
    if gate is not None:
        return result(gate, [])

    t = time.perf_counter()
    screened = [screen(r.text) for r in retrieved]
    removed = [
        {"chunk_id": r.chunk_id, "sentences": list(s.removed)}
        for r, s in zip(retrieved, screened, strict=True)
        if s.removed
    ]
    step("injection-screen", t, passages_with_removals=len(removed))
    if removed:
        trace["injection_removed"] = removed

    t = time.perf_counter()
    failed = False
    generation: Generation | None = None
    try:
        generation = generator.generate(
            question, [(r.chunk_id, s.text) for r, s in zip(retrieved, screened, strict=True)]
        )
    except Exception as exc:  # the request fails closed: abstain, record why
        failed = True
        trace["generation_error"] = f"{type(exc).__name__}: {exc}"[:500]
    step("generation", t, failed=failed,
         schema_valid=None if generation is None else generation.schema_valid)  # fmt: skip

    atoms = (
        split_claims([(c.text, c.cited_chunk_ids) for c in generation.claims]) if generation else []
    )
    gate = decide_on_draft([a.text for a in atoms], failed or generation is None)
    if gate is not None:
        return result(gate, [])

    t = time.perf_counter()
    chunk_text = {r.chunk_id: r.text for r in retrieved}
    supports: list[float | None]
    if verifier is None:
        supports = [None] * len(atoms)
    else:
        scored = score_claims(verifier, [(a.text, a.cited_chunk_ids) for a in atoms], chunk_text)
        supports = [s.support for s in scored]
    step("claim-labels", t, verifier=getattr(verifier, "name", None), claims=len(atoms))
    if generation is not None:
        trace["generation_stats"] = {k: v for k, v in generation.stats.items() if k != "cache_key"}
    claims = [
        ClaimResult(a.text, list(a.cited_chunk_ids), s, label(s))
        for a, s in zip(atoms, supports, strict=True)
    ]
    return result("answered", claims)
