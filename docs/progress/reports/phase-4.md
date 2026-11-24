# Phase 4 report: cited generation, claim splitting, minimal chat UI

Date: 2026-11-25

## Status

| Item | Status | Evidence |
|---|---|---|
| Generator client with JSON-schema output, citations mapped to chunk ids | VERIFIED | backend/tests/unit/test_generation.py; evals/results/dev/generation_gpu_calibration_20.json (20/20 schema-valid, 0 invalid citations) |
| Claim splitter CS-1 | VERIFIED | backend/tests/unit/test_claims.py |
| RAM and latency of the generator on 20 items | VERIFIED (GPU offload) | evals/results/dev/generation_gpu_calibration_20.json, docs/progress/logs/run-generation-gpu-cal20.log |
| CPU-mode measurement | BLOCKED earlier (RAM); optional, for the README only | docs/progress/logs/run-generation-cpu-cal20.log (1 of 20 done) |
| Answer pipeline (retrieve, generate, split, verify, decide) | IMPLEMENTED BUT UNVERIFIED end to end through the API | backend/tests/unit/test_decide.py |
| Minimal chat UI (claim status, source on click, abstention reason) | IMPLEMENTED BUT UNVERIFIED in a browser | frontend/src/components/AnswerView.test.tsx (2 tests pass) |

## Results (evals/results/dev/generation_gpu_calibration_20.json, n = 20, calibration)

- Ollama split: 100% of llama3.2:3b in VRAM (2561000078 of 2561000078 bytes); peak VRAM 2612 MiB.
- Latency, GPU-assisted, all 20 timings on AC: median 1.39 s, p90 2.6 s, max 3.05 s per
  question after the first call (the first call took 63.9 s).
- Peak runner RSS 3.053 GiB; lowest free RAM during the run 0.655 GiB.
- 2 of the 10 unanswerable questions got an empty answer; the other 8 were answered.

## Problems and fixes

- CPU-only generation pushed free RAM to 0.328 GiB and was stopped by the guard. The owner
  approved GPU offload (ADR-0006).
- Vitest failed every suite when started from a lower-case drive path (/c/...); the task
  scripts now normalise the drive letter.
- A truncated shell heredoc cut a test file; it was rewritten and checked.

## Deviations

ADR-0006 (GPU offload for the generator).
