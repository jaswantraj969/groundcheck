"""Answer pipeline: retrieve -> generate with citations -> split claims -> verify -> decide.

Decision rule (thresholds come from calibration, P6; the defaults here are placeholders):
- each atomic claim is kept when its support >= claim_threshold, otherwise dropped;
- the answer score is the mean support of the kept claims;
- answer when at least one claim is kept and the answer score >= answer_threshold;
  otherwise abstain and hand off to a person, with the reason.
Without a verifier (system G0) every claim is kept and nothing is checked.

Every step is timed and RAM is sampled, giving one trace per question.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from sqlalchemy.orm import Session

from groundcheck.claims import split_claims
from groundcheck.generation.ollama import OllamaGenerator
from groundcheck.retrieval.hybrid import HybridRetriever
from groundcheck.runtime.memory import free_gib
from groundcheck.verify.base import Verifier, score_claims

Decision = Literal["answered", "answered_with_drops", "abstained"]


@dataclass(frozen=True)
class Policy:
    claim_threshold: float = 0.5
    answer_threshold: float = 0.5
    top_k: int = 5


@dataclass
class ClaimResult:
    text: str
    cited_chunk_ids: list[str]
    support: float | None
    status: Literal["supported", "dropped", "unchecked"]


@dataclass
class Source:
    chunk_id: str
    document_id: str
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
    reason: str
    claims: list[ClaimResult]
    sources: list[Source]
    answer_score: float | None
    trace: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def decide(
    supports: list[float | None], policy: Policy
) -> tuple[Decision, str, list[bool], float | None]:
    """Pure decision step. Returns decision, reason, kept flags and the answer score."""
    if not supports:
        return "abstained", "The documents do not contain an answer to this question.", [], None
    if all(s is None for s in supports):
        return "answered", "Answered without verification.", [True] * len(supports), None
    kept = [s is not None and s >= policy.claim_threshold for s in supports]
    if not any(kept):
        return (
            "abstained",
            "No statement in the draft answer is supported by the cited passages.",
            kept,
            None,
        )
    score = sum(s for s, k in zip(supports, kept, strict=True) if k and s is not None) / sum(kept)
    if score < policy.answer_threshold:
        return (
            "abstained",
            "The support for the answer is below this workspace's threshold.",
            kept,
            score,
        )
    if all(kept):
        return "answered", "All statements are supported by the cited passages.", kept, score
    dropped = len(kept) - sum(kept)
    return "answered_with_drops", f"{dropped} unsupported statement(s) removed.", kept, score


def answer(
    session: Session,
    tenant_id: uuid.UUID,
    question: str,
    retriever: HybridRetriever,
    generator: OllamaGenerator,
    verifier: Verifier | None = None,
    policy: Policy | None = None,
) -> AnswerResult:
    policy = policy or Policy()
    trace: dict[str, Any] = {"steps": [], "free_ram_gib_start": round(free_gib(), 3)}

    def step(name: str, start: float, **extra: Any) -> None:
        trace["steps"].append(
            {"step": name, "seconds": round(time.perf_counter() - start, 4),
             "free_ram_gib": round(free_gib(), 3), **extra}
        )  # fmt: skip

    t = time.perf_counter()
    retrieved = retriever.retrieve(session, tenant_id, question, top_k=policy.top_k)
    step("retrieval", t, chunks=len(retrieved))

    t = time.perf_counter()
    generation = generator.generate(question, [(r.chunk_id, r.text) for r in retrieved])
    step("generation", t, schema_valid=generation.schema_valid, cached=generation.cached)

    atoms = split_claims([(c.text, c.cited_chunk_ids) for c in generation.claims])
    chunk_text = {r.chunk_id: r.text for r in retrieved}
    supports: list[float | None]
    t = time.perf_counter()
    if verifier is None:
        supports = [None] * len(atoms)
    else:
        scored = score_claims(verifier, [(a.text, a.cited_chunk_ids) for a in atoms], chunk_text)
        supports = [s.support for s in scored]
    step("verification", t, verifier=getattr(verifier, "name", None), claims=len(atoms))

    t = time.perf_counter()
    decision, reason, kept, score = decide(supports, policy)
    step("decision", t, decision=decision)

    claims = [
        ClaimResult(
            text=a.text,
            cited_chunk_ids=list(a.cited_chunk_ids),
            support=s,
            status="unchecked" if s is None else ("supported" if k else "dropped"),
        )
        for a, s, k in zip(atoms, supports, kept or [True] * len(atoms), strict=True)
    ]
    sources = [
        Source(
            chunk_id=r.chunk_id,
            document_id=str(r.document_id),
            section_title=r.section_title,
            page=r.page,
            start_char=r.start_char,
            end_char=r.end_char,
            text=r.text,
            scores=r.scores,
        )
        for r in retrieved
    ]
    trace["generation_stats"] = {k: v for k, v in generation.stats.items() if k != "cache_key"}
    return AnswerResult(question, decision, reason, claims, sources, score, trace)
