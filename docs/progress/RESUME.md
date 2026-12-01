# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | All owner gates complete (G1 2026-11-30, G2 and G3 2026-12-01). GroundCheck published to the Upwork portfolio on 2026-12-01 |
| Last verified commit | see `git log -1`; tags v1.0.0 (1c2286e) and v1.0.1 (496e2b7); repository public at https://github.com/jaswantraj969/groundcheck |
| Running now | nothing (the local compose stack may be up: bash scripts/tasks.sh stack-down) |
| Next | Nothing scheduled; wait for the owner |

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
