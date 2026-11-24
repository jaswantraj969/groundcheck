"""Retrieval metrics on the SQuAD 2.0 calibration split (P3). Refuses the test split.

Ingests the split's articles into a dedicated tenant (one section per paragraph), then for every
answerable question in the split computes four rankings from the same candidate lists:
dense only, lexical only, hybrid (RRF) and hybrid plus cross-encoder rerank of the top 20.
A chunk is relevant when it belongs to the gold paragraph and contains the start of a gold
answer (evals/data/squad.py relevant_chunks).

Usage: python -m evals.runners.retrieval_squad [--limit N]
Needs Postgres with the schema (alembic upgrade head) and the pinned models.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import select

from evals.data.download import path_of
from evals.data.squad import (
    answer_starts,
    article_sections,
    iter_questions,
    relevant_chunks,
)
from evals.metrics.retrieval import summarise
from evals.provenance import provenance
from groundcheck.db.models import Tenant
from groundcheck.db.session import session_scope
from groundcheck.ingest.chunking import chunk_sections
from groundcheck.ingest.service import ingest_sections
from groundcheck.models import registry
from groundcheck.models.onnx import CrossEncoder, Embedder
from groundcheck.retrieval.hybrid import RETRIEVAL_VERSION, HybridRetriever, rrf_fuse
from groundcheck.runtime.atomic import mark_done, write_text_atomic
from groundcheck.runtime.memory import MemoryGuard, check_step, run_guarded
from groundcheck.runtime.power import PowerTracker

ROOT = Path(__file__).resolve().parents[2]
ALLOWED_SPLITS = ("calibration",)
OUT = ROOT / "evals" / "results" / "retrieval_squad_calibration.json"
MAX_WORDS = 200
TOP = 10


def corpus_sha(title: str) -> str:
    return hashlib.sha256(f"squad-v2-dev:{title}".encode()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="calibration")
    parser.add_argument("--limit", type=int, default=0, help="first N answerable questions")
    args = parser.parse_args(argv)
    if args.split not in ALLOWED_SPLITS:
        raise SystemExit(f"refusing split {args.split!r}: only {ALLOWED_SPLITS} before G1")
    # Short run (minutes, not the 20+ minutes of a long run), so the per-step guard applies:
    # it refuses to start, and aborts mid-run, below 0.4 GiB free.
    check_step()
    started = time.perf_counter()

    split = json.loads((ROOT / "evals/splits/squad_v2" / f"{args.split}.json").read_text())
    dev = json.loads(path_of("squad_v2_dev").read_text(encoding="utf-8"))
    questions = {q.qid: q for q in iter_questions(dev)}
    starts = answer_starts(dev)

    embedder = Embedder(registry.ensure("bge-small-en-v1.5"))
    reranker = CrossEncoder(registry.ensure("ms-marco-MiniLM-L6-v2"))
    retriever = HybridRetriever(embedder, reranker, pool=50, rerank_pool=20)

    guard = MemoryGuard()
    power = PowerTracker()
    with guard, session_scope() as session:
        tenant_name = f"eval-squad-{args.split}"
        tenant = session.scalar(select(Tenant).where(Tenant.name == tenant_name))
        if tenant is None:
            tenant = Tenant(id=uuid.uuid4(), name=tenant_name, alpha=0.10)
            session.add(tenant)
            session.flush()
        chunks_by_title: dict[str, list[Any]] = {}
        t0 = time.perf_counter()
        for title in split["titles"]:
            sections = article_sections(dev, title)
            sha = corpus_sha(title)
            ingest_sections(
                session,
                tenant.id,
                title,
                sections,
                sha256=sha,
                media_type="text/plain",
                size=sum(len(s.text) for s in sections),
                embedder=embedder,
                attribution="SQuAD 2.0 dev, CC BY-SA 4.0",
                max_words=MAX_WORDS,
            )
            chunks_by_title[title] = chunk_sections(sections, sha, max_words=MAX_WORDS)
            guard.check()
        session.commit()
        ingest_seconds = time.perf_counter() - t0
        n_chunks = sum(len(c) for c in chunks_by_title.values())

        order = [qid for qid in split["question_order"] if questions[qid].answerable]
        if args.limit:
            order = order[: args.limit]
        relevant: list[set[str]] = []
        for qid in order:
            q = questions[qid]
            p_index = int(q.paragraph_id.rsplit("#", 1)[1])
            relevant.append(relevant_chunks(chunks_by_title[q.title], p_index, starts[qid]))

        t0 = time.perf_counter()
        vectors = embedder.embed_queries([questions[qid].question for qid in order])
        embed_seconds = time.perf_counter() - t0

        systems: dict[str, list[list[str]]] = {
            "dense": [],
            "lexical": [],
            "hybrid": [],
            "hybrid_rerank": [],
        }
        latencies: list[float] = []
        for index, qid in enumerate(order):
            question = questions[qid].question
            power.sample()
            start = time.perf_counter()
            dense, lexical = retriever.rankings(session, tenant.id, question, vectors[index])
            fused = rrf_fuse([[c for c, _ in dense], [c for c, _ in lexical]])
            pool = retriever.fetch(session, tenant.id, [c for c, _ in fused[:20]])
            reranked = retriever.rerank(question, [pool[c] for c, _ in fused[:20] if c in pool])
            latencies.append(time.perf_counter() - start)
            systems["dense"].append([c for c, _ in dense[:TOP]])
            systems["lexical"].append([c for c, _ in lexical[:TOP]])
            systems["hybrid"].append([c for c, _ in fused[:TOP]])
            systems["hybrid_rerank"].append([r.chunk_id for r in reranked[:TOP]])
            if index % 200 == 0:
                guard.check()
                print(f"{index}/{len(order)}", flush=True)

    metrics = {name: summarise(rankings, relevant) for name, rankings in systems.items()}
    lat = np.array(latencies)
    result = {
        "split": args.split,
        "questions_answerable_scored": metrics["hybrid"].get("n", 0),
        "questions_without_relevant_chunk": sum(1 for r in relevant if not r),
        "chunks": n_chunks,
        "articles": len(split["titles"]),
        "metrics": metrics,
        "settings": {
            "retrieval_version": RETRIEVAL_VERSION,
            "chunk_max_words": MAX_WORDS,
            "pool_per_ranker": 50,
            "rerank_pool": 20,
            "rrf_k": 60,
            "embedding_model": registry.MODELS["bge-small-en-v1.5"].__dict__,
            "reranker_model": registry.MODELS["ms-marco-MiniLM-L6-v2"].__dict__,
        },
        "cost": {
            "run_seconds_total": round(time.perf_counter() - started, 2),
            "ingest_seconds": round(ingest_seconds, 2),
            "query_embedding_seconds_total": round(embed_seconds, 2),
            "per_question_seconds_excluding_embedding": {
                "median": round(float(np.median(lat)), 4),
                "p95": round(float(np.percentile(lat, 95)), 4),
            },
            "power": power.as_dict(),
            "memory": guard.report().as_dict(),
        },
        "provenance": provenance(limit=args.limit),
    }
    write_text_atomic(OUT, json.dumps(result, indent=1, default=str) + "\n")
    mark_done(OUT)
    print(json.dumps({"metrics": metrics, "cost": result["cost"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
