# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P11 done (docs). Next: P12 release preparation, then STOP at G2 |
| Last verified commit | see `git log -1`; 131 unit + 13 integration + 5 frontend tests, e2e pass |
| Running now | compose stack may be up (`bash scripts/tasks.sh stack-down` to stop) |
| Next | P10: security-review.md, pip-audit, npm audit, gitleaks, tenant leak matrix, injection eval; then P11, P12, STOP at G2 |

Owner instructions (2026-12-01): continue P10-P12, report at the end of each phase, stop at G2
and wait for the private repo URL. Demo credentials are in the local .env (gitignored).

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
