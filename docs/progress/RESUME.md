# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P8 ready: final test protocol frozen (977bdfd), test-read script rehearsed on calibration. STOPPED at owner gate G1 |
| Last verified commit | see `git log -1`; 122 unit + 3 frontend tests pass |
| Running now | nothing |
| Next | Owner approves G1 and runs `powershell -ExecutionPolicy Bypass -File scripts\run_final_test.ps1` (about 8.3 h); then report the test results; then P7 |

P7 requirement (owner, 2026-11-27): the app's default policy is a fixed-coverage operating point
(not an alpha guarantee), and the UI shows the measured calibration coverage and selective error
for that point (evals/frozen/final_thresholds.json), never a promised error rate. Implemented
only after G1.

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
