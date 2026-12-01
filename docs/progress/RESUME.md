# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | G2 in progress, STOPPED: gh cannot find jaswantraj969/groundcheck (docs/progress/logs/release-g2-check.txt). Demo-at-50% change committed (31c0720), CI mirror 0 failures; v1.0.1 not tagged yet |
| Last verified commit | 31c0720 (CI_LOCAL_EXIT=0); v1.0.0 tag unchanged on 1c2286e |
| Running now | compose stack may be up (`bash scripts/tasks.sh stack-down`); Ollama started on the host |
| Next | Owner confirms the repository (name/account) or creates it; then gh repo view (PRIVATE, empty), add origin, URL in README and Upwork entry, tag v1.0.1, push main and tags (no force), watch CI (at most 3 fixes), record the run in docs/progress/logs/release-ci-github.txt |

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
