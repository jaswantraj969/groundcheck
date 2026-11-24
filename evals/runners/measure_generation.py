"""Generator feasibility on SQuAD calibration questions (P4): latency, RAM, schema validity.

Takes the first N questions of the calibration order (answerable and unanswerable alike),
retrieves the top 5 chunks with hybrid retrieval plus rerank from the calibration tenant (built
by evals.runners.retrieval_squad), and generates a cited answer with llama3.2:3b through Ollama.

--mode cpu sets num_gpu = 0 (all layers on CPU); --mode gpu leaves Ollama's default offload.
Replies are cached by (model, digest, prompt version, input hash); the options are part of the
input, so CPU and GPU replies are cached separately. Refuses the test split.

Usage: python -m evals.runners.measure_generation --mode cpu [--n 20]
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from sqlalchemy import select

from evals.data.download import path_of
from evals.data.squad import iter_questions
from evals.provenance import provenance
from groundcheck.claims import SPLITTER_VERSION, split_claims
from groundcheck.config import get_settings
from groundcheck.db.models import Tenant
from groundcheck.db.session import session_scope
from groundcheck.generation.ollama import NUM_CTX, SEED, OllamaGenerator
from groundcheck.generation.prompt import PROMPT_VERSION
from groundcheck.models import registry
from groundcheck.models.onnx import CrossEncoder, Embedder
from groundcheck.retrieval.hybrid import HybridRetriever
from groundcheck.runtime.atomic import mark_done, write_text_atomic
from groundcheck.runtime.cache import OutputCache
from groundcheck.runtime.memory import MemoryGuard, check_step
from groundcheck.runtime.power import PowerTracker

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "evals" / "cache" / "generation"
MODEL = "llama3.2:3b"
TOP_K = 5


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["cpu", "gpu"], required=True)
    parser.add_argument("--n", type=int, default=20)
    args = parser.parse_args(argv)
    check_step()

    split = json.loads((ROOT / "evals/splits/squad_v2/calibration.json").read_text())
    dev = json.loads(path_of("squad_v2_dev").read_text(encoding="utf-8"))
    questions = {q.qid: q for q in iter_questions(dev)}
    order = split["question_order"][: args.n]

    embedder = Embedder(registry.ensure("bge-small-en-v1.5"))
    reranker = CrossEncoder(registry.ensure("ms-marco-MiniLM-L6-v2"))
    retriever = HybridRetriever(embedder, reranker)
    generator = OllamaGenerator(
        get_settings().ollama_url,
        MODEL,
        cache=OutputCache(CACHE),
        num_gpu=0 if args.mode == "cpu" else None,
    )

    items: list[dict[str, Any]] = []
    guard = MemoryGuard()
    power = PowerTracker()
    with guard, session_scope() as session:
        tenant = session.scalar(select(Tenant).where(Tenant.name == "eval-squad-calibration"))
        if tenant is None:
            raise SystemExit("calibration tenant missing: run evals.runners.retrieval_squad first")
        for qid in order:
            q = questions[qid]
            guard.check()
            retrieved = retriever.retrieve(session, tenant.id, q.question, top_k=TOP_K)
            state = power.sample()
            generation = generator.generate(q.question, [(r.chunk_id, r.text) for r in retrieved])
            atoms = split_claims([(c.text, c.cited_chunk_ids) for c in generation.claims])
            items.append(
                {
                    "qid": qid,
                    "answerable": q.answerable,
                    "cached": generation.cached,
                    "power": state,
                    "schema_valid": generation.schema_valid,
                    "claims": len(generation.claims),
                    "atomic_claims": len(atoms),
                    "claims_without_valid_citation": sum(
                        1 for c in generation.claims if not c.cited_chunk_ids
                    ),
                    "invalid_citation_refs": sum(
                        len(c.invalid_citations) for c in generation.claims
                    ),
                    "wall_seconds": generation.stats.get("wall_seconds"),
                    "prompt_tokens": generation.stats.get("prompt_eval_count"),
                    "output_tokens": generation.stats.get("eval_count"),
                    "load_seconds": (generation.stats.get("load_duration_ns") or 0) / 1e9,
                }
            )
            print(
                f"{len(items)}/{len(order)} {qid} {items[-1]['wall_seconds']:.1f}s "
                f"claims={items[-1]['claims']} valid={items[-1]['schema_valid']}",
                flush=True,
            )

    fresh = [i for i in items if not i["cached"]]
    walls = [float(i["wall_seconds"]) for i in fresh[1:]]  # first call includes model load
    result = {
        "mode": args.mode,
        "n": len(items),
        "model": MODEL,
        "model_digest": generator.digest,
        "prompt_version": PROMPT_VERSION,
        "claim_splitter": SPLITTER_VERSION,
        "options": generator.options() | {"seed": SEED, "num_ctx": NUM_CTX},
        "summary": {
            "schema_valid": sum(i["schema_valid"] for i in items),
            "empty_answers": sum(i["claims"] == 0 for i in items),
            "claims_total": sum(i["claims"] for i in items),
            "claims_without_valid_citation": sum(i["claims_without_valid_citation"] for i in items),
            "fresh_calls": len(fresh),
            "wall_seconds_excluding_first_call": {
                "n": len(walls),
                "median": round(statistics.median(walls), 2) if walls else None,
                "max": round(max(walls), 2) if walls else None,
            },
            "first_call_load_seconds": round(fresh[0]["load_seconds"], 2) if fresh else None,
        },
        "power": power.as_dict(),
        "memory": guard.report().as_dict(),
        "items": items,
        "provenance": provenance(),
    }
    out = ROOT / "evals" / "results" / "dev" / f"generation_cost_{args.mode}.json"
    write_text_atomic(out, json.dumps(result, indent=1) + "\n")
    mark_done(out)
    print(json.dumps({k: result[k] for k in ("summary", "power", "memory")}, indent=1))
    return 0


if __name__ == "__main__":
    t0 = time.perf_counter()
    code = main()
    print(f"elapsed {time.perf_counter() - t0:.1f}s")
    sys.exit(code)
