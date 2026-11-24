# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P4 (BLOCKED on free RAM during CPU generation) |
| Last verified commit | edccacb (70 unit tests pass; retrieval results 08a1273) |
| Running now | nothing. Docker Desktop stopped; Ollama running with llama3.2:3b loaded (keep-alive) |
| Next | Free RAM, then resume `python -m evals.runners.stage_generate --split calibration --n 20 --mode cpu` (1 of 20 rows done), then `--mode gpu`; GPU/CPU ADR; set SQuAD N |

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
