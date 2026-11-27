# P8: final test run ready; stopped at owner gate G1

Status: READY FOR G1. The test split has not been read: no file exists under
`evals/cache/stages/test/` or `evals/cache/stages/ragtruth-test/`
(docs/progress/logs/run-check-final-test-20261127T111806Z.log).

## What is frozen

- Protocol: docs/evaluation/final-test-protocol.md, commit
  977bdfd1778328efcc1fc197a52e7d14db6d9ee2 at 2026-11-27T16:02:23+05:00.
- Thresholds: evals/frozen/final_thresholds.json, sha256
  6f9c87fb643f5397b0f7ce2a5359fe3a32fb7ef51229a8c04000f52bdf800718 (stated in the protocol and
  checked by the integrity check).

## The script

`scripts/run_final_test.ps1` runs orchestrator plan `final-test`, the only code that sets
`GROUNDCHECK_FINAL_TEST_READ=1`. The steps are:

1. pre-flight;
2. SQuAD test retrieval (Docker only for this step);
3. the RAM gate and the Ollama digest check, then generation with GENCFG-3, then unload;
4. V1, V2, V3-17m, V4a and V4b on SQuAD test;
5. V1, V2 and V3-17m on the 225 RAGTruth test responses;
6. RAGTruth metrics;
7. evaluation at the frozen thresholds;
8. the integrity check.

Sealed stages are skipped, and a stopped step resumes from its last finished row. The plan keeps one
run log across resumes (integrity check 6) and refuses to start again once
`evals/results/final/integrity.json` exists. The `-DryRun` switch runs only the pre-flight and the
plan check: it writes a separate `run-check-final-test-*.log` and reads no test data.

### Step timeouts

Each timeout is twice the measured time plus 5 minutes, with a minimum of 10 minutes
(`scripts/orchestrate.py`, `final_step_minutes`). The measured rates come from these sources:

- **Retrieval:** 81.5 min for 1980 questions (docs/progress/logs/run-calibration-20261124T192243Z.log).
- **Generation:** 268.5 min for 2000 questions (docs/progress/logs/run-calibration-20261126T101032Z.log).
- **Verifiers:** `MEAN_SECONDS` (docs/progress/logs/verifier-throughput.txt and docs/progress/logs/verifier-throughput-v4.txt).

| Step | Timeout (min) |
|---|---|
| retrieve | 170 |
| generate | 542 |
| verify V1 / V2 / V3-17m / V4a / V4b | 11 / 41 / 10 / 15 / 92 |
| RAGTruth V1 / V2 / V3-17m | 34 / 105 / 13 |
| RAGTruth metrics / evaluate / integrity | 10 / 30 / 10 |

The step timeouts add up to 18.1 h, and the total timeout is 19 h.

**Expected run time:** about 8.3 h. That is 8.2 h at the measured rates without margin, plus about
4 min for the evaluation, which is how long it took in the rehearsal.

## Rehearsal on calibration (plan dryrun-final-test)

- Exit code 0.
- The integrity check passed every check, including:
  - stage files sealed and in the frozen order;
  - one setting, GENCFG-3, with the pinned digest;
  - one verifier name and version per file;
  - the frozen sha256;
  - the thresholds used equal to the frozen ones;
  - all outputs present with done-markers.

  Evidence: docs/progress/logs/run-dryrun-final-test-20261127T111339Z.log and
  docs/progress/logs/dryrun-integrity-calibration.txt.
- The outputs are in evals/results/dryrun/. On calibration, every fixed-coverage point reproduces
  the frozen calibration coverage and error. For example, G2-V4b at 10/20/50% has errors
  0.125 / 0.18 / 0.296, and G2-V4b at alpha 0.20 has coverage 0.05 and error 0.09, as in
  evals/results/calibration_squad_v2.json.
- Without the variable, the test split is refused before anything is read: running
  `final_test_eval --split test` raised a StageError and the run stopped with exit 5.

## G1 checklist (owner)

1. Approve G1: the test split will be read once and the results reported as they come out.
2. Plug in to AC power and close editors, browsers and other heavy applications. Pre-flight needs
   at least 2 GiB of free RAM; 3.96 GiB was free at the check, with the editor open.
3. Make sure Docker Desktop and Ollama are installed. The script starts them when it needs them and
   stops Docker after retrieval.
4. Optional: run `powershell -ExecutionPolicy Bypass -File scripts\run_final_test.ps1 -DryRun`.
   It runs the pre-flight and the plan check only.
5. Run, from Windows Terminal:
   `cd C:\Users\jknm6\Desktop\GroundCheck` then
   `powershell -ExecutionPolicy Bypass -File scripts\run_final_test.ps1`
6. If the run stops (exit codes in docs/evaluation/exit-codes.md: 3 RAM abort, 4 timeout, 7 failed
   check), rerun the same command. It resumes in the same log. Thresholds and the protocol do not
   change.

## After G1 (P7)

The app's default policy will be a fixed-coverage operating point, not an alpha guarantee. The UI
will show that point's measured calibration coverage and selective error from
evals/frozen/final_thresholds.json, never a promised error rate.
