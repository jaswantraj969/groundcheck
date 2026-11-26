# ADR-0011: RAGTruth runs on the pre-registered subsample; timeouts from measured throughput

Status: Accepted
Date: 2026-11-26. No test data has been read.

## Context

The calibration run stopped with a step timeout in ragtruth-cal-V3-17m at 850/1350
(run-calibration-20261126T101032Z.log). 1350 is the whole calibration half of RAGTruth, not the
225 responses (one per source) pre-registered in ADR-0007. An earlier edit that should have made
the runner read evals/splits/ragtruth/cal_one_per_source.json had not applied, so the runner read
cal.json while naming its output as the subsample. The unit was right (one item = one response,
with all of its CS-1 claims), the set was wrong.

## Decision

1. The runner reads the one-per-source file for the default subset. The 851 full-set rows are
   kept as `verify_V3-17m_all.jsonl` (their correct name; not a reported set). Rows for
   subsample responses that already exist there, from the same verifier and version, are copied
   instead of recomputed (141 of 225): a response's scores depend only on its own context and
   claims.
2. The dry run checks every stage file against the order it must follow (frozen SQuAD order,
   pre-registered RAGTruth subsample) and fails with exit 7 if any file holds other items.
3. Every verifier was measured on 50 items (all on AC; docs/progress/logs/verifier-throughput.txt).
   Step timeout = max(10 min, 2 x items x mean seconds per item + 5 min), over all items of the
   step: at least the 50% margin required, 100% used.
4. The memory guard's per-item check read free RAM and also scanned every process for the model
   runner (0.503 s per call with 268 processes), which roughly doubled verifier wall time. The
   check now reads free RAM only (0.031 ms); the process scan runs on the guard's thread at most
   every 5 s. The abort rule is unchanged.
5. LettuceDetect's tokenizer gets clean_up_tokenization_spaces = False explicitly (the value
   transformers already used for these BPE tokenizers). It affects decode() only; recomputed
   scores on 20 responses equal the saved ones, 170/170 claims, maximum difference 0.0
   (docs/progress/logs/tokenizer-cleanup-check.txt).

## Consequences

The remaining calibration run (RAGTruth verifiers, SQuAD verifiers, analysis) is about 2 h.
