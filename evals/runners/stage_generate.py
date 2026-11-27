"""Stage 2: cited generation with llama3.2:3b through Ollama (no database needed).

Reads the sealed retrieval stage and appends one row per question: the schema-validated claims
with their cited chunk ids, the atomic claims after splitting, the call statistics, and the full
generation settings of the row.

Settings (GENCFG-2, ADR-0010):
- options temperature 0, seed 42, num_ctx 4096, num_predict 256 (hard output cap);
- isolation: every fresh request runs on a freshly loaded model. Ollama's runner reuses cached
  prompt prefixes from earlier requests and that changed some replies, so a reply would depend
  on what was asked before it; a fresh load makes each reply depend only on its own request;
- GPU mode requires the whole model in VRAM, checked after every load;
- request timeout 60 s. On a timeout or an HTTP error Ollama is restarted (VRAM checked again)
  and the same row is retried, at most MAX_RETRIES times. If it still fails, the row is written
  as an explicit generation failure (no claims, generation_failed true, reason recorded): it
  counts as an abstention in every system and is reported separately, never dropped.

Resuming checks that every existing row has exactly the current settings; any difference stops
the run with SETTINGS_MISMATCH_EXIT_CODE. Replies are cached by (model, digest, prompt version,
input hash including the options), so a resumed run never repeats a finished call.

--mode cpu sets num_gpu = 0 (CPU fallback, README only); --mode gpu uses full GPU offload.

Usage: python -m evals.runners.stage_generate --split calibration --n 20 --mode gpu
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from evals.provenance import provenance
from evals.stages import StageWriter, check_split, read_rows, seal, sealed_rows, stage_path
from groundcheck.claims import SPLITTER_VERSION, split_claims
from groundcheck.config import get_settings
from groundcheck.generation.ollama import GENERATION_CONFIG_VERSION, OllamaGenerator
from groundcheck.generation.prompt import PROMPT_VERSION, build_messages, build_messages_gen1
from groundcheck.runtime import ollama_control
from groundcheck.runtime.atomic import mark_done, write_text_atomic
from groundcheck.runtime.cache import OutputCache
from groundcheck.runtime.gpu import ollama_split, preload, runner_rss_gib, unload, vram_used_mib
from groundcheck.runtime.memory import MemoryGuard, check_step, run_guarded
from groundcheck.runtime.power import PowerTracker

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "evals" / "cache" / "generation"
DEFAULT_MODEL = "llama3.2:3b"
MODEL = DEFAULT_MODEL  # --model sets it for the whole process (ADR-0013 G-large)
FULL_GPU = 0.999
ISOLATION = "fresh-load-per-request"
MAX_RETRIES = 2
SETTINGS_MISMATCH_EXIT_CODE = 6


def generation_config(generator: OllamaGenerator, mode: str) -> dict[str, Any]:
    """Everything that determines a reply; identical for every row of a stage file."""
    return {
        "version": GENERATION_CONFIG_VERSION,
        "model": MODEL,
        "model_digest": generator.digest,
        "prompt_version": PROMPT_VERSION,
        "claim_splitter": SPLITTER_VERSION,
        "options": generator.options(),
        "mode": mode,
        "isolation": ISOLATION,
        "request_timeout_seconds": generator.timeout,
        "max_retries": MAX_RETRIES,
    }


# Fields of the generation settings that may differ between a carried-over row and the current
# settings: only the version labels. Everything else (model digest, options, mode, isolation,
# timeout, retries) must be identical (ADR-0012 section 4b).
CARRY_LABELS = ("version", "prompt_version")


def request_sha(messages: list[dict[str, str]]) -> str:
    text = json.dumps(messages, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def carry_over(
    source: dict[str, Any] | None, row: dict[str, Any], config: dict[str, Any]
) -> dict[str, Any] | None:
    """The source row, relabelled with the current settings, if its GEN-1 request is
    byte-identical to the current GEN-2 request and all other settings are equal; else None."""
    if source is None or source.get("generation_failed"):
        return None
    old_cfg = source.get("generation_config") or {}
    if {k: v for k, v in old_cfg.items() if k not in CARRY_LABELS} != {
        k: v for k, v in config.items() if k not in CARRY_LABELS
    }:
        return None
    passages = [c["text"] for c in row["chunks"]]
    old = request_sha(build_messages_gen1(row["question"], passages))
    new = request_sha(build_messages(row["question"], passages))
    if old != new:
        return None
    return source | {
        "generation_config": config,
        "carried_over": {
            "from_version": old_cfg.get("version"),
            "from_prompt_version": old_cfg.get("prompt_version"),
            "request_sha256": new,
            "reason": "request byte-identical under both prompt versions (ADR-0012)",
        },
    }


def load_checked(base_url: str, options: dict[str, Any], mode: str) -> dict[str, Any]:
    """Load the model and check where it sits (ollama ps). GPU mode needs it fully in VRAM."""
    preload(base_url, MODEL, options)
    split = ollama_split(base_url, MODEL)
    if split is None:
        raise RuntimeError("model did not load")
    if mode == "gpu" and split["vram_fraction"] < FULL_GPU:
        raise RuntimeError(
            f"{split['vram_fraction']:.1%} of the model is in VRAM; GPU mode needs 100%"
        )
    return split


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [r for r in rows if not r.get("generation_failed")]
    fresh = [r for r in ok if not r["cached"]]
    walls = [float(r["stats"]["wall_seconds"]) for r in fresh]
    return {
        "n": len(rows),
        "generation_failed": sum(bool(r.get("generation_failed")) for r in rows),
        "truncated_at_num_predict": sum(r.get("done_reason") == "length" for r in rows),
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
        "generate_wall_seconds": {
            "n": len(walls),
            "median": round(statistics.median(walls), 2) if walls else None,
            "max": round(max(walls), 2) if walls else None,
        },
        "output_tokens_max": max((r["stats"].get("eval_count") or 0 for r in ok), default=0),
    }


def generate_with_retries(
    generator: OllamaGenerator,
    base_url: str,
    mode: str,
    question: str,
    passages: list[tuple[str, str]],
    log: list[str],
) -> tuple[Any | None, int, str | None]:
    """Returns (generation or None, attempts, failure reason)."""
    reason: str | None = None
    for attempt in range(1, MAX_RETRIES + 2):
        try:
            if generator.cache is None or generator.cached(question, passages) is None:
                unload(base_url, MODEL)
                load_checked(base_url, generator.options(), mode)
            return generator.generate(question, passages), attempt, None
        except (httpx.HTTPError, RuntimeError) as exc:
            reason = f"{type(exc).__name__}: {exc}"
            log.append(f"attempt {attempt} failed: {reason}")
            print(f"attempt {attempt} failed: {reason}; restarting Ollama", flush=True)
            if attempt <= MAX_RETRIES:
                stopped = ollama_control.restart(base_url)
                print(f"restarted Ollama (stopped: {stopped})", flush=True)
    return None, MAX_RETRIES + 1, reason


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True)
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--mode", choices=["cpu", "gpu"], required=True)
    parser.add_argument(
        "--carry-from", default="", help="earlier stage file whose byte-identical rows are kept"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Ollama model tag (ADR-0013)")
    parser.add_argument("--stage", default="", help="stage name (default generation_<mode>)")
    args = parser.parse_args(argv)
    global MODEL
    MODEL = args.model
    check_split(args.split)
    check_step()

    retrieval_path = stage_path(args.split, "retrieval")
    retrieved = sealed_rows(retrieval_path, len(read_rows(retrieval_path)))[: args.n]
    if len(retrieved) < args.n:
        raise SystemExit(f"retrieval stage has {len(retrieved)} rows; {args.n} needed")
    order = [r["qid"] for r in retrieved]
    path = stage_path(args.split, args.stage or f"generation_{args.mode}")
    base_url = get_settings().ollama_url
    ollama_control.start(base_url)
    generator = OllamaGenerator(
        base_url,
        MODEL,
        cache=OutputCache(CACHE),
        num_gpu=0 if args.mode == "cpu" else None,
    )
    config = generation_config(generator, args.mode)
    writer = StageWriter(path, order)
    mismatched = [r["qid"] for r in writer.rows if r.get("generation_config") != config]
    if mismatched:
        print(
            f"SETTINGS MISMATCH: {len(mismatched)} existing rows in {path} were generated with "
            f"other settings (first: {mismatched[0]}). All rows must use identical settings; "
            "archive the file (evals.runners.check_stage_settings --archive) and rerun.",
            file=sys.stderr,
            flush=True,
        )
        return SETTINGS_MISMATCH_EXIT_CODE

    sources: dict[str, dict[str, Any]] = {}
    if args.carry_from:
        sources = {str(r["qid"]): r for r in read_rows(Path(args.carry_from))}
    carried_count = 0
    split_at_start = load_checked(base_url, generator.options(), args.mode)
    print(f"ollama split at start: {split_at_start}", flush=True)
    vram_peak = vram_used_mib()
    runner_peak = runner_rss_gib()
    failures_this_session = 0
    power = PowerTracker()
    by_qid = {r["qid"]: r for r in retrieved}
    with MemoryGuard() as guard:
        for qid in writer.remaining:
            carried = carry_over(sources.get(qid), by_qid[qid], config)
            if carried is not None:
                writer.append(carried)
                carried_count += 1
                continue
            guard.check()
            row = by_qid[qid]
            passages = [(c["chunk_id"], c["text"]) for c in row["chunks"]]
            state = power.sample()
            attempt_log: list[str] = []
            started = time.perf_counter()
            g, attempts, reason = generate_with_retries(
                generator, base_url, args.mode, row["question"], passages, attempt_log
            )
            split_now = ollama_split(base_url, MODEL)
            runner = runner_rss_gib()
            runner_peak = max(runner_peak, runner)
            vram = vram_used_mib()
            if vram is not None:
                vram_peak = max(vram_peak or 0, vram)
            common = {
                "qid": qid,
                "answerable": row["answerable"],
                "power": state,
                "generation_config": config,
                "attempts": attempts,
                "attempt_log": attempt_log,
                "row_seconds": round(time.perf_counter() - started, 3),
                "ollama_vram_fraction": split_now["vram_fraction"] if split_now else None,
                "vram_used_mib": vram,
                "runner_rss_gib": round(runner, 3),
            }
            if g is None:
                failures_this_session += 1
                writer.append(
                    common
                    | {
                        "generation_failed": True,
                        "failure_reason": reason,
                        "cached": False,
                        "schema_valid": False,
                        "done_reason": None,
                        "raw": "",
                        "claims": [],
                        "atomic_claims": [],
                        "stats": {},
                    }
                )
                print(f"{len(writer.rows)}/{len(order)} GENERATION FAILED: {reason}", flush=True)
                continue
            atoms = split_claims([(c.text, c.cited_chunk_ids) for c in g.claims])
            writer.append(
                common
                | {
                    "generation_failed": False,
                    "failure_reason": None,
                    "cached": g.cached,
                    "schema_valid": g.schema_valid,
                    "done_reason": g.stats.get("done_reason"),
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
                }
            )
            print(
                f"{len(writer.rows)}/{len(order)} {g.stats.get('wall_seconds', 0):.1f}s "
                f"claims={len(g.claims)} valid={g.schema_valid} cached={g.cached} "
                f"done={g.stats.get('done_reason')}",
                flush=True,
            )
        memory = guard.report().as_dict()
    unload(base_url, MODEL)
    seal(path, len(order))
    rows = writer.rows
    result = {
        "split": args.split,
        "mode": args.mode,
        "generation_config": config,
        "latency_label": "GPU-assisted" if args.mode == "gpu" else "CPU only",
        "ollama_split_at_start": split_at_start,
        "ollama_vram_fraction_per_row": sorted(
            {r.get("ollama_vram_fraction") for r in rows}, key=lambda v: (v is None, v)
        ),
        "vram_peak_mib_this_session": vram_peak,
        "runner_rss_peak_gib_this_session": round(runner_peak, 3),
        "generation_failures_this_session": failures_this_session,
        "rows_carried_over_this_session": carried_count,
        "rows_carried_over_total": sum("carried_over" in r for r in rows),
        "summary": summarise(rows),
        "power_this_session": power.as_dict(),
        "power_per_row": {
            s: sum(r["power"] == s for r in rows) for s in ("ac", "battery", "unknown")
        },
        "memory_this_session": memory,
        "provenance": provenance(n=args.n),
    }
    stage_name = args.stage or f"generation_{args.mode}"
    out = ROOT / "evals/results/dev" / f"{stage_name}_{args.split}_{args.n}.json"
    write_text_atomic(out, json.dumps(result, indent=1) + "\n")
    mark_done(out)
    print(json.dumps(result["summary"] | {"memory": memory}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
