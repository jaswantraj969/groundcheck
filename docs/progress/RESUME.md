# Resume here

Any new session reads this file, then [PROGRESS.md](PROGRESS.md) and [TASKS.md](TASKS.md).

| Item | Value |
|---|---|
| Current phase | P3 (ingestion and hybrid retrieval) |
| Last verified commit | d161a8a (splits frozen; hooks passed) |
| Running now | nothing |
| Next | P3: Postgres + pgvector schema, chunker, embeddings, hybrid retrieval, recall@k/MRR on SQuAD calibration |

## Standing rules (short form; the full brief is the owner's prompt)

- Commit identity `jaswantraj969 <jaswantraj969@gmail.com>`; no tool-attribution trailers or
  strings anywhere (`bash scripts/check_attribution.sh`).
- Never push, create a remote, publish, or log in to anything. Gates: G1 test read, G2 push,
  G3 Upwork.
- The test split is read exactly once, by one script, at G1.
- Every number in docs comes from a file in this repo, with its path.
- Before each commit: `bash scripts/tasks.sh lint`, `typecheck`, `test`.
