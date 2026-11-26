# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P6 v2 (ADR-0012): generation rebuilt under GENCFG-3; waiting for the owner to run scripts/run_calibration_v2.ps1 |
| Last verified commit | see `git log -1`; 97 unit + 3 frontend tests pass |
| Running now | nothing. Retrieval and generation (GENCFG-3) sealed; V4a/V4b 50 rows each; V1-V3 SQuAD stages to be rescored |
| Next | Owner runs `powershell -ExecutionPolicy Bypass -File scriptsun_calibration_v2.ps1` (about 75 min); then report the v2 frontier, thresholds, G3 choice; then STOP for review before P7 |

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
