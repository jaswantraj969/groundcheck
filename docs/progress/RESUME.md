# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P12 done: v1.0.0 tagged on a verified commit. STOPPED at owner gate G2 |
| Last verified commit | the commit tagged v1.0.0 (docs/progress/logs/release-tag.txt); later commits add logs only |
| Running now | nothing |
| Next | Owner gives the private GitHub repository URL (G2): gh repo view (private, empty), add origin, push main and v1.0.0 (no force), watch CI (at most 3 fixes), record the CI run in docs/progress/logs/release-ci-github.txt; fill the repository link in docs/portfolio/upwork-entry.md |

Owner instructions (2026-12-01): stop at G2 and wait for the private repo URL; never guess a
URL. G3 (Upwork) only when the owner says "publish GroundCheck to Upwork". Demo credentials are
in the local .env (gitignored).

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
