# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P6: calibration run finished; result diagnosed (no threshold passes at alpha 0.05 or 0.10); STOPPED for the owner's decision before P7 |
| Last verified commit | see `git log -1`; 97 unit + 3 frontend tests pass |
| Running now | nothing. All calibration stages sealed; test split not read |
| Next | Wait for the owner and supervisor (docs/progress/reports/phase-6-calibration-diagnosis.md). Do not change targets, verifiers or rules until then |

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
