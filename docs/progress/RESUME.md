# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | G2 done: pushed main, v1.0.0, v1.0.1 to the private repository; GitHub CI success. Next gate: G3 (Upwork), only when the owner says "publish GroundCheck to Upwork" |
| Last verified commit | v1.0.1 (496e2b7); GitHub CI run 46595783565 success on c4ba6b5 |
| Running now | nothing (the local compose stack may be up: bash scripts/tasks.sh stack-down) |
| Next | Wait for the owner. G3 rules: visible browser with a dedicated profile outside the repo, the owner logs in, fill docs/portfolio/upwork-entry.md, frontier image first, publish only after the owner types "publish" |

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
