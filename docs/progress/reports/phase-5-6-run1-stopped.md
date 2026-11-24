# Report: calibration run 1 stopped, cause and fix

Date: 2026-11-25

## Status

| Item | Status | Evidence |
|---|---|---|
| SQuAD calibration retrieval stage (2000 questions) | VERIFIED (sealed) | evals/cache/stages/calibration/retrieval.jsonl (local), run log sha256 1e93ee838e587645b06bbd766ab21b9cfb7d54ab20ed8e8f5ed7b3ab97a13d97 |
| SQuAD calibration generation stage | IN PROGRESS (100 of 2000 rows) | docs/progress/logs/run-generation-reload-check.log |
| Cause of the stop found | VERIFIED | docs/progress/logs/diagnose-runner-memory.txt |
| Fix: periodic model reload, full-GPU check | VERIFIED on 22 rows | docs/progress/logs/run-generation-reload-check.log, evals/results/dev/generation_gpu_calibration_100.json |
| RAM aborts exit with code 3 | VERIFIED | backend/tests/unit/test_runtime.py; orchestrator self-test (dummy step exit 3 reported as RAM ABORT) |
| Log lines no longer cut | VERIFIED | orchestrator self-test: 3000 child lines with a concurrent writer, none cut |
| Rest of the calibration run | NOT STARTED | waiting for the owner |

## What happened

From docs/progress/logs/run-calibration-20261124T192243Z.log:
- Retrieval: exit 0 in 81.5 min (estimate was 38 min).
- Docker Desktop stopped; free RAM 3.842 GiB right after.
- Generation: the model loaded 100% into VRAM (size 2561000078 bytes, size in VRAM 2561000078).
  The run stopped after 78 rows with
  "groundcheck.runtime.memory.MemoryAbort: free RAM 0.325 GiB fell below 0.400 GiB",
  which the orchestrator saw as exit 1.

## Cause

Ollama 0.40.15's model runner (llama-server) grows by about 120 MB per request and keeps it,
whether or not memory mapping or the JSON schema is used: 718 MB after loading, 4283 MB after 30
requests in one measurement. WSL had released its memory (no vmmem process after the run).
Details and all numbers: docs/progress/logs/diagnose-runner-memory.txt.

## Fixes

1. Reload the model after every 10 fresh calls, or when the runner holds more than 2.0 GiB;
   after each load, check that the model is 100% in VRAM (ADR-0009). Outputs after a reload were
   byte-identical on 5 of 5 questions checked.
2. All runners turn a RAM abort into exit code 3 with a "RAM ABORT" line; the orchestrator
   reports it as such.
3. One locked writer for the run log (heartbeats had cut step output lines).
4. After Docker Desktop stops, wait until vmmem has released memory (wsl --shutdown after
   180 s if not); check free RAM >= 2 GiB before generation and before the verifiers.
5. Retrieval and Docker are skipped when the retrieval stage is already sealed.
6. Appending to a sealed stage file removes its old done-marker.
7. Timeouts and estimates from the measured retrieval time (ADR-0007 addendum).

## Note on the generation rows

Rows 1-20 of the generation stage come from the 20-question measurement of 2026-11-24, rows
21-78 from run 1, rows 79-100 from the reload check. All used the same model digest, prompt
GEN-1 and options; every row records its own statistics and power state.

## Next

The owner restarts the calibration run. Expected about 4.5 hours: generation about 45 min for
the remaining 1900 questions, RAGTruth verifiers about 3 h, SQuAD verifiers about 35 min.
