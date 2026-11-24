"""Stage 2: cited generation with llama3.2:3b through Ollama (no database needed).

Reads the sealed retrieval stage and appends one row per question: the schema-validated claims
with their cited chunk ids, the atomic claims after splitting, and the call statistics. Replies
are also cached by (model, digest, prompt version, input hash), so a crash never repeats a call.

--mode cpu sets num_gpu = 0 (all layers on CPU); --mode gpu leaves Ollama's default offload.
Each mode has its own stage file. A summary of cost and validity is printed and written to
evals/results/dev/generation_<mode>_<split>_<n>.json.

Usage: python -m evals.runners.stage_generate --split calibration --n 20 --mode cpu
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

from evals.provenance import provenance
from evals.stages import StageWriter, check_split, read_rows, seal, sealed_rows, stage_path
from groundcheck.claims import SPLITTER_VERSION, split_claims
from groundcheck.config import get_settings
from groundcheck.generation.ollama import OllamaGenerator
from groundcheck.generation.prompt import PROMPT_VERSION
from groundcheck.runtime.atomic import mark_done, write_text_atomic
from groundcheck.runtime.cache import OutputCache
from groundcheck.runtime.gpu import ollama_split, preload, vram_used_mib
from groundcheck.runtime.memory import MemoryGuard, check_step
from groundcheck.runtime.power import PowerTracker

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "evals" / "cache" / "generation"
MODEL = "llama3.2:3b"
MIN_VRAM_FRACTION = 0.5  # ADR-0006: "loaded mostly on the GPU"


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    fresh = [r for r in rows if not r["cached"]]
    walls = [float(r["stats"]["wall_seconds"]) for r in fresh[1:]]  # first call loads the model
    return {
        "n": len(rows),
        "schema_valid": sum(r["schema_valid"] for r in rows),
        "empty_answers": sum(not r["claims"] for r in rows),
        "empty_answers_on_unanswerable": sum(not r["claims"] for r in rows if not r["answerable"]),
        "unanswerable": sum(not r["answerable"] for r in rows),
        "claims_total": sum(len(r["claims"]) for r in rows),
        "atomic_claims_total": sum(len(r["atomic_claims"]) for r in rows),
        "claims_without_valid_citation": sum(
            1 for r in rows for c in r["claims"] if not c["cited_chunk_ids"]
        ),
        "invalid_citation_refs": sum(
            len(c["invalid_citations"]) for r in rows for c in r["claims"]
        ),
        "fresh_calls": len(fresh),
        "wall_seconds_excluding_first_fresh_call": {
            "n": len(walls),
            "median": round(statistics.median(walls), 2) if walls else None,
            "p90": round(statistics.quantiles(walls, n=10)[-1], 2) if len(walls) >= 10 else None,
            "max": round(max(walls), 2) if walls else None,
        },
        "first_fresh_call_load_seconds": (
            round((fresh[0]["stats"].get("load_duration_ns") or 0) / 1e9, 2) if fresh else None
        ),
        "prompt_tokens_median": statistics.median(
            [r["stats"]["prompt_eval_count"] for r in rows if r["stats"].get("prompt_eval_count")]
            or [0]
        ),
        "output_tokens_median": statistics.median(
            [r["stats"]["eval_count"] for r in rows if r["stats"].get("eval_count")] or [0]
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True)
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--mode", choices=["cpu", "gpu"], required=True)
    args = parser.parse_args(argv)
    check_split(args.split)
    check_step()

    retrieval_path = stage_path(args.split, "retrieval")
    retrieved = sealed_rows(retrieval_path, len(read_rows(retrieval_path)))[: args.n]
    if len(retrieved) < args.n:
        raise SystemExit(f"retrieval stage has {len(retrieved)} rows; {args.n} needed")
    order = [r["qid"] for r in retrieved]
    path = stage_path(args.split, f"generation_{args.mode}")
    writer = StageWriter(path, order)
    generator = OllamaGenerator(
        get_settings().ollama_url,
        MODEL,
        cache=OutputCache(CACHE),
        num_gpu=0 if args.mode == "cpu" else None,
    )
    base_url = get_settings().ollama_url
    preload(base_url, MODEL, generator.options())
    split_at_start = ollama_split(base_url, MODEL)
    print(f"ollama split at start: {split_at_start}", flush=True)
    if split_at_start is None:
        raise SystemExit("model did not load")
    if args.mode == "gpu" and split_at_start["vram_fraction"] < MIN_VRAM_FRACTION:
        raise SystemExit(
            f"refusing: only {split_at_start['vram_fraction']:.0%} of the model is in VRAM "
            f"(ADR-0006 needs at least {MIN_VRAM_FRACTION:.0%})"
        )
    vram_peak = vram_used_mib()
    power = PowerTracker()
    by_qid = {r["qid"]: r for r in retrieved}
    with MemoryGuard() as guard:
        for qid in writer.remaining:
            guard.check()
            row = by_qid[qid]
            state = power.sample()
            g = generator.generate(
                row["question"], [(c["chunk_id"], c["text"]) for c in row["chunks"]]
            )
            atoms = split_claims([(c.text, c.cited_chunk_ids) for c in g.claims])
            vram = vram_used_mib()
            if vram is not None:
                vram_peak = max(vram_peak or 0, vram)
            split_now = ollama_split(base_url, MODEL)
            writer.append(
                {
                    "qid": qid,
                    "answerable": row["answerable"],
                    "power": state,
                    "cached": g.cached,
                    "schema_valid": g.schema_valid,
                    "raw": g.raw,
                    "claims": [c.__dict__ for c in g.claims],
                    "atomic_claims": [
                        {
                            "text": a.text,
                            "cited_chunk_ids": list(a.cited_chunk_ids),
                            "source_index": a.source_index,
                        }
                        for a in atoms
                    ],
                    "stats": g.stats,
                    "mode": args.mode,
                    "ollama_vram_fraction": split_now["vram_fraction"] if split_now else None,
                    "vram_used_mib": vram,
                }
            )
            print(
                f"{len(writer.rows)}/{len(order)} {g.stats.get('wall_seconds', 0):.1f}s "
                f"claims={len(g.claims)} valid={g.schema_valid} cached={g.cached}",
                flush=True,
            )
        memory = guard.report().as_dict()
    seal(path, len(order))
    rows = writer.rows
    result = {
        "split": args.split,
        "mode": args.mode,
        "model": MODEL,
        "model_digest": generator.digest,
        "prompt_version": PROMPT_VERSION,
        "claim_splitter": SPLITTER_VERSION,
        "options": generator.options(),
        "latency_label": "GPU-assisted" if args.mode == "gpu" else "CPU only",
        "ollama_split_at_start": split_at_start,
        "ollama_vram_fraction_per_row": sorted(
            {r.get("ollama_vram_fraction") for r in rows}, key=lambda v: (v is None, v)
        ),
        "vram_peak_mib_this_session": vram_peak,
        "summary": summarise(rows),
        "power_this_session": power.as_dict(),
        "power_per_row": {
            s: sum(r["power"] == s for r in rows) for s in ("ac", "battery", "unknown")
        },
        "memory_this_session": memory,
        "provenance": provenance(n=args.n),
    }
    out = ROOT / "evals/results/dev" / f"generation_{args.mode}_{args.split}_{args.n}.json"
    write_text_atomic(out, json.dumps(result, indent=1) + "\n")
    mark_done(out)
    print(json.dumps(result["summary"] | {"memory": memory}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
