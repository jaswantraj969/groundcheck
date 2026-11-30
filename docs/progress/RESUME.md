# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P9 done: final test read (G1) complete, integrity PASS, results written. Next: P7 application |
| Last verified commit | see `git log -1`; 124 unit + 3 frontend tests pass |
| Running now | nothing |
| Next | P7: default policy G1 at the frozen 20% fixed-coverage threshold; UI shows measured test coverage and error |

P7 requirement (owner, 2026-11-30): the default answer policy is G1 at the frozen 20%
fixed-coverage threshold (evals/frozen/final_thresholds.json). The UI shows the measured test
coverage and error for that policy (evals/results/final/test_squad_selective.json), labelled
"measured on SQuAD 2.0 test; may differ on your documents", and never promises an error rate.
Optional admin setting: the frozen 10% or 50% point, each with its measured numbers. No
threshold or rule changes: the test split has been read.

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
