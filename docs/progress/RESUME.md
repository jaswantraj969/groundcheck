# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P5/P6: calibration run stopped at generation row 413 (runaway output); fixed (ADR-0010); waiting for the owner to restart |
| Last verified commit | see `git log -1`; 97 unit + 3 frontend tests pass |
| Running now | nothing. Stage files: retrieval 2000/2000 sealed; generation_gpu 30/2000 under GENCFG-2 (older rows archived) |
| Next | Owner runs `powershell -ExecutionPolicy Bypass -File scripts\run_calibration.ps1`; then analyse evals/results/calibration_squad.json and verifiers_ragtruth_cal.json; then P7 |

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
