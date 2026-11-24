"""Hybrid retrieval: pgvector cosine search plus Postgres full-text search, fused by RRF.

Lexical side: the question becomes an OR of its English lexemes
(plainto_tsquery, with '&' replaced by '|') and candidates are ranked by ts_rank_cd. This is
Postgres full-text ranking, not BM25.

Fusion: reciprocal rank fusion, score(d) = sum over rankers of 1 / (k + rank), k = 60, over the
top `pool` candidates of each ranker. Optional rerank: a cross-encoder scores the top
`rerank_pool` fused candidates; its logit then orders them.

Every query filters on tenant_id explicitly; row-level security (P7) is a second barrier.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from groundcheck.models.onnx import CrossEncoder, TextEmbedder

RRF_K = 60
RETRIEVAL_VERSION = "1"

_DENSE_SQL = text(
    """
    SELECT chunk_id, 1 - (embedding <=> CAST(:q AS vector)) AS score
    FROM chunks WHERE tenant_id = :tenant
    ORDER BY embedding <=> CAST(:q AS vector), chunk_id
    LIMIT :k
    """
)
_LEXICAL_SQL = text(
    """
    WITH query AS (
      SELECT CASE WHEN plainto_tsquery('english', :q)::text = '' THEN NULL
             ELSE to_tsquery('english',
                  replace(plainto_tsquery('english', :q)::text, ' & ', ' | ')) END AS tsq
    )
    SELECT c.chunk_id, ts_rank_cd(c.tsv, query.tsq) AS score
    FROM chunks c, query
    WHERE c.tenant_id = :tenant AND query.tsq IS NOT NULL AND c.tsv @@ query.tsq
    ORDER BY score DESC, c.chunk_id
    LIMIT :k
    """
)
_FETCH_SQL = text(
    """
    SELECT chunk_id, document_id, text, section_title, page, start_char, end_char
    FROM chunks WHERE tenant_id = :tenant AND chunk_id = ANY(:ids)
    """
)


@dataclass
class Retrieved:
    chunk_id: str
    document_id: uuid.UUID
    text: str
    section_title: str
    page: int | None
    start_char: int
    end_char: int
    scores: dict[str, float] = field(default_factory=dict)


def rrf_fuse(rankings: Sequence[Sequence[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Reciprocal rank fusion. Ties break by chunk id, so the order is deterministic."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


def vector_literal(vector: np.ndarray) -> str:
    return "[" + ",".join(f"{x:.7f}" for x in vector.tolist()) + "]"


class HybridRetriever:
    def __init__(
        self,
        embedder: TextEmbedder,
        reranker: CrossEncoder | None = None,
        pool: int = 50,
        rerank_pool: int = 20,
    ) -> None:
        self.embedder = embedder
        self.reranker = reranker
        self.pool = pool
        self.rerank_pool = rerank_pool

    def rankings(
        self,
        session: Session,
        tenant_id: uuid.UUID,
        question: str,
        query_vector: np.ndarray | None = None,
    ) -> tuple[list[tuple[str, float]], list[tuple[str, float]]]:
        """Dense and lexical candidate lists, each [(chunk_id, score)] best first."""
        vector = (
            query_vector if query_vector is not None else self.embedder.embed_queries([question])[0]
        )
        params = {"tenant": tenant_id, "k": self.pool}
        dense = session.execute(_DENSE_SQL, {**params, "q": vector_literal(vector)}).all()
        lexical = session.execute(_LEXICAL_SQL, {**params, "q": question}).all()
        return (
            [(str(r.chunk_id), float(r.score)) for r in dense],
            [(str(r.chunk_id), float(r.score)) for r in lexical],
        )

    def fetch(self, session: Session, tenant_id: uuid.UUID, ids: list[str]) -> dict[str, Retrieved]:
        rows = session.execute(_FETCH_SQL, {"tenant": tenant_id, "ids": ids}).all()
        return {
            str(r.chunk_id): Retrieved(
                chunk_id=str(r.chunk_id),
                document_id=r.document_id,
                text=r.text,
                section_title=r.section_title,
                page=r.page,
                start_char=r.start_char,
                end_char=r.end_char,
            )
            for r in rows
        }

    def rerank(self, question: str, results: list[Retrieved]) -> list[Retrieved]:
        if self.reranker is None or not results:
            return results
        logits = self.reranker.logits([(question, r.text) for r in results])[:, 0]
        for r, logit in zip(results, logits, strict=True):
            r.scores["rerank"] = float(logit)
        return sorted(results, key=lambda r: (-r.scores["rerank"], r.chunk_id))

    def retrieve(
        self,
        session: Session,
        tenant_id: uuid.UUID,
        question: str,
        top_k: int = 5,
        query_vector: np.ndarray | None = None,
    ) -> list[Retrieved]:
        dense, lexical = self.rankings(session, tenant_id, question, query_vector)
        dense_scores, lexical_scores = dict(dense), dict(lexical)
        fused = rrf_fuse([[c for c, _ in dense], [c for c, _ in lexical]])
        candidates = fused[: self.rerank_pool if self.reranker else top_k]
        rows = self.fetch(session, tenant_id, [cid for cid, _ in candidates])
        results: list[Retrieved] = []
        for cid, score in candidates:
            if cid in rows:
                item = rows[cid]
                item.scores = {
                    "rrf": score,
                    "dense": dense_scores.get(cid, float("nan")),
                    "lexical": lexical_scores.get(cid, 0.0),
                }
                results.append(item)
        return self.rerank(question, results)[:top_k]
