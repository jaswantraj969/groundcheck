"""Parity check: our HHEM-2.1-Open inference versus the official remote code (diagnostic).

Runs the official implementation (modeling_hhem_v2.py at the pinned weights' revision, loaded
with trust_remote_code from the local pinned model folder) and groundcheck.verify.hhem on the
same pairs, one pair per call and also as one batch, and compares the scores. Pairs: SQuAD
calibration claims with their cited evidence, and RAGTruth calibration claims with their full
source context (most over 512 tokens). The official code fetches the google/flan-t5-base config
and tokenizer from the Hub by name; the revision it used is printed.

Usage: python -m evals.runners.check_hhem_parity --squad 30 --ragtruth 30
Writes docs/progress/logs/hhem-parity-check.txt.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from evals.data.download import path_of
from evals.data.ragtruth import context_and_question, labelled_claims
from evals.stages import read_rows, stage_path
from groundcheck.models import registry
from groundcheck.runtime.memory import run_guarded
from groundcheck.verify.base import evidence_for
from groundcheck.verify.hhem import HhemVerifier

ROOT = Path(__file__).resolve().parents[2]


def squad_pairs(n: int) -> list[tuple[str, str]]:
    retrieval = read_rows(stage_path("calibration", "retrieval"))
    generation = read_rows(stage_path("calibration", "generation_gpu"))
    pairs: list[tuple[str, str]] = []
    for r, g in zip(retrieval, generation, strict=True):
        chunks = {c["chunk_id"]: c["text"] for c in r["chunks"]}
        for atom in g["atomic_claims"]:
            evidence = evidence_for(atom["cited_chunk_ids"], chunks)
            if evidence:
                pairs.append((evidence, atom["text"]))
        if len(pairs) >= n:
            break
    return pairs[:n]


def ragtruth_pairs(n: int) -> list[tuple[str, str]]:
    ids = json.loads((ROOT / "evals/splits/ragtruth/cal_one_per_source.json").read_text())[
        "response_ids"
    ]
    wanted = set(ids)
    responses = [
        json.loads(line)
        for line in path_of("ragtruth_response").open(encoding="utf-8")
        if json.loads(line)["id"] in wanted
    ]
    sources = {
        s["source_id"]: s
        for s in (json.loads(line) for line in path_of("ragtruth_source").open(encoding="utf-8"))
    }
    pairs: list[tuple[str, str]] = []
    # Take the longest contexts first, so inputs over 512 tokens are well represented.
    responses.sort(key=lambda r: -len(context_and_question(sources[r["source_id"]])[0]))
    for response in responses:
        context, _ = context_and_question(sources[response["source_id"]])
        claims = labelled_claims(response)
        if claims:
            pairs.append((context, claims[0][0]))
        if len(pairs) >= n:
            break
    return pairs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--squad", type=int, default=30)
    parser.add_argument("--ragtruth", type=int, default=30)
    args = parser.parse_args(argv)
    import torch
    from transformers import AutoModelForSequenceClassification

    pairs = squad_pairs(args.squad) + ragtruth_pairs(args.ragtruth)
    ours = HhemVerifier(batch_size=1)
    official: Any = AutoModelForSequenceClassification.from_pretrained(
        str(registry.local_dir("hhem-2.1-open")), trust_remote_code=True
    )
    official.eval()
    tokenizer = official.tokenzier  # (sic) attribute name in the official code
    lengths = [
        len(tokenizer(official.prompt.format(text1=p, text2=h))["input_ids"]) for p, h in pairs
    ]
    with torch.no_grad():
        official_single = [float(official.predict([pair])[0]) for pair in pairs]
        # Batches of 4 (our production batch size), not one batch of everything: a T5 encoder
        # on 60 inputs of up to ~2000 tokens would need several GB for attention alone.
        official_batch = [
            float(x) for i in range(0, len(pairs), 4) for x in official.predict(pairs[i : i + 4])
        ]
    ours_single = ours.support(pairs)
    ours.batch_size = 4
    ours_batch = ours.support(pairs)

    lines = [
        f"pairs={len(pairs)} (squad {args.squad}, ragtruth {args.ragtruth}); "
        f"tokens over 512: {sum(n > 512 for n in lengths)}; max tokens {max(lengths)}",
        "official tokenizer source: "
        + str(getattr(tokenizer, "name_or_path", "?"))
        + "; official foundation: "
        + str(official.config.foundation),
        "inputs are not truncated in either implementation (official predict: tokenizer(..., "
        "padding=True), no truncation; T5 uses relative position buckets, so long inputs run "
        "at full length and the 512-token warning is informational)",
    ]
    worst_single = max(abs(a - b) for a, b in zip(ours_single, official_single, strict=True))
    worst_batch = max(abs(a - b) for a, b in zip(ours_batch, official_batch, strict=True))
    worst_cross = max(abs(a - b) for a, b in zip(ours_single, official_batch, strict=True))
    same_side = sum(
        (a >= 0.5) == (b >= 0.5) for a, b in zip(ours_single, official_single, strict=True)
    )
    for i, (n, a, b) in enumerate(zip(lengths, ours_single, official_single, strict=True), 1):
        lines.append(f"{i:3d} tokens={n:5d} ours={a:.6f} official={b:.6f} diff={abs(a - b):.2e}")
    lines += [
        f"MAX_ABS_DIFF one pair per call: {worst_single:.3e}",
        f"MAX_ABS_DIFF batches of 4: {worst_batch:.3e}",
        f"MAX_ABS_DIFF ours single vs official batch: {worst_cross:.3e}",
        f"SAME_SIDE_OF_0.5: {same_side}/{len(pairs)}",
    ]
    out = ROOT / "docs/progress/logs/hhem-parity-check.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines[:3] + lines[-4:]))
    return 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
