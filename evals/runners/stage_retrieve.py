"""Stage 1 of the end-to-end evaluation: retrieve the top 5 chunks per question (needs Postgres).

Ingests the split's articles into the split's tenant (idempotent), then appends one row per
question in the frozen order: question, answerability flag, and the top 5 chunks after hybrid
retrieval and rerank, with their texts and scores. Gold answers are not written here.

Usage: python -m evals.runners.stage_retrieve --split calibration --n 20
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path

from sqlalchemy import select

from evals.data.download import path_of
from evals.data.squad import article_sections, iter_questions
from evals.runners.retrieval_squad import MAX_WORDS, corpus_sha
from evals.stages import StageWriter, check_split, seal, stage_path
from groundcheck.db.models import Tenant
from groundcheck.db.session import session_scope
from groundcheck.ingest.service import ingest_sections
from groundcheck.models import registry
from groundcheck.models.onnx import CrossEncoder, Embedder
from groundcheck.retrieval.hybrid import RETRIEVAL_VERSION, HybridRetriever
from groundcheck.runtime.memory import MemoryGuard, check_step, run_guarded
from groundcheck.runtime.power import power_state

ROOT = Path(__file__).resolve().parents[2]
TOP_K = 5


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True)
    parser.add_argument("--n", type=int, required=True)
    args = parser.parse_args(argv)
    check_split(args.split)
    check_step()

    split = json.loads((ROOT / "evals/splits/squad_v2" / f"{args.split}.json").read_text())
    order = split["question_order"][: args.n]
    path = stage_path(args.split, "retrieval")
    writer = StageWriter(path, order)
    if not writer.remaining:
        print(f"{path}: {len(order)} rows already present")
        seal(path, len(order))
        return 0

    dev = json.loads(path_of("squad_v2_dev").read_text(encoding="utf-8"))
    questions = {q.qid: q for q in iter_questions(dev)}
    embedder = Embedder(registry.ensure("bge-small-en-v1.5"))
    retriever = HybridRetriever(embedder, CrossEncoder(registry.ensure("ms-marco-MiniLM-L6-v2")))
    with MemoryGuard() as guard, session_scope() as session:
        name = f"eval-squad-{args.split}"
        tenant = session.scalar(select(Tenant).where(Tenant.name == name))
        if tenant is None:
            tenant = Tenant(id=uuid.uuid4(), name=name, alpha=0.10)
            session.add(tenant)
            session.flush()
        for title in split["titles"]:
            sections = article_sections(dev, title)
            ingest_sections(
                session, tenant.id, title, sections, sha256=corpus_sha(title),
                media_type="text/plain", size=sum(len(s.text) for s in sections),
                embedder=embedder, attribution="SQuAD 2.0 dev, CC BY-SA 4.0",
                max_words=MAX_WORDS,
            )  # fmt: skip
        session.commit()
        for qid in writer.remaining:
            guard.check()
            q = questions[qid]
            start = time.perf_counter()
            results = retriever.retrieve(session, tenant.id, q.question, top_k=TOP_K)
            writer.append(
                {
                    "qid": qid,
                    "question": q.question,
                    "answerable": q.answerable,
                    "retrieval_version": RETRIEVAL_VERSION,
                    "seconds": round(time.perf_counter() - start, 4),
                    "power": power_state(),
                    "chunks": [
                        {"chunk_id": r.chunk_id, "text": r.text, "scores": r.scores}
                        for r in results
                    ],
                }
            )
            if len(writer.rows) % 50 == 0:
                print(f"{len(writer.rows)}/{len(order)}", flush=True)
    digest = seal(path, len(order))
    print(f"sealed {path} ({len(order)} rows) sha256={digest}")
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
