# Report: calibration run stopped by a step timeout in the first verifier step

Date: 2026-11-26

## Status

| Item | Status | Evidence |
|---|---|---|
| SQuAD calibration generation, 2000 rows, GENCFG-2 | VERIFIED (sealed) | evals/results/dev/generation_gpu_calibration_2000.json: 0 failed, 3 truncated at 256 tokens, 1997 schema-valid, 2000 rows on AC, 100% VRAM, runner peak 0.732 GiB |
| Wrong RAGTruth item set found and fixed | VERIFIED | docs/adr/0011-ragtruth-unit-and-step-timeouts.md; dry run checks every stage against its expected order |
| 851 finished full-set rows kept; 141 reused for the subsample | VERIFIED | evals/cache/stages/ragtruth-cal/verify_V3-17m_all.jsonl (local); evals/tests/test_stage_generate.py |
| Every verifier measured on 50 items | VERIFIED | docs/progress/logs/verifier-throughput.txt, run-verifier-throughput-50.log |
| Timeouts from measured throughput (100% margin) | VERIFIED | scripts/orchestrate.py MEAN_SECONDS, step_minutes |
| Memory-guard overhead removed | VERIFIED | backend/tests/unit/test_runtime.py; 0.503 s -> 0.031 ms per check |
| Tokenizer clean-up option | VERIFIED: set explicitly; scores unchanged 170/170 | docs/progress/logs/tokenizer-cleanup-check.txt |

## Answers

1. **1350 vs 225.** One item is one RAGTruth response, scored claim by claim (its CS-1 sentences
   against the full source context). That is the pre-registered unit. 1350 is every response of
   ragtruth-cal; ADR-0007 pre-registered one response per source, 225. The runner read the wrong
   file (an edit had not applied). Fixed; the run now uses the 225.
2. **Resume.** Yes, per item: each response is appended and fsynced as one row. The 851 rows of
   the full set are kept; the 141 subsample responses among them are copied, not recomputed.
3. **Throughput** (mean seconds per item, 50 items each, all on AC):

| Verifier | RAGTruth (per response) | SQuAD (per question) |
|---|---|---|
| V1 | 3.832 | 0.084 |
| V2 HHEM | 13.3437 | 0.5352 |
| V3-17m | 1.1142 | 0.0558 |
| V3-32m | 1.8671 | 0.1593 |
| V3-68m | 4.9792 | 0.4145 |

   Wall time per item was about 1 s higher than these means because the memory guard scanned
   all processes on every item (0.503 s per check); fixed. Remaining time: RAGTruth about 71 min,
   SQuAD verifiers at most about 34 min, analysis a few minutes: about 2 h in total.
4. **Tokenizer warning.** It concerns decode() only; LettuceDetect uses decode() for the display
   text of tokens, not for the probabilities. Set explicitly to False; scores identical on 170
   claims.

## Next

The owner restarts the run (about 2 h).
