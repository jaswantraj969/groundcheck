# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P5/P6: generation done (2000); run stopped at the first verifier step (timeout; wrong RAGTruth set); fixed (ADR-0011); waiting for the owner |
| Last verified commit | see `git log -1`; 97 unit + 3 frontend tests pass |
| Running now | nothing. Retrieval and generation sealed (2000); RAGTruth subsample and SQuAD verifier stages partly done (50+ rows each) |
| Next | Owner runs `powershell -ExecutionPolicy Bypass -File scripts\run_calibration.ps1`; then analyse evals/results/calibration_squad.json and verifiers_ragtruth_cal.json; then P7 |

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
