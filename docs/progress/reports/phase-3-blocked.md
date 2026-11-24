# Stop report: P3 blocked on free RAM

Date: 2026-11-24

## Status

| Item | Status | Evidence |
|---|---|---|
| Postgres + pgvector + Redis in Compose (images pinned by digest) | VERIFIED | infra/docker-compose.yml; integration tests pass against it |
| Schema and Alembic migration 0001 (tenants, documents, chunks) | VERIFIED | backend/alembic/versions/0001_documents_and_chunks.py, backend/tests/integration/ |
| Chunker, parsers (PDF, HTML, Markdown, TXT by content) | VERIFIED | backend/tests/unit/test_chunking.py, test_parsers.py |
| Pinned ONNX models (bge-small, ms-marco MiniLM, nli-deberta-v3-xsmall), sha256-verified | VERIFIED | backend/src/groundcheck/models/registry.py, var/models-download.log (local) |
| Hybrid retrieval (pgvector + Postgres full-text, RRF, optional rerank) | IMPLEMENTED BUT UNVERIFIED on SQuAD | backend/tests/integration/test_retrieval_pg.py (fake embedder) |
| Retrieval metrics on SQuAD calibration (A4) | BLOCKED | docs/progress/logs/run-retrieval-smoke-abort.txt |
| P4 generator client, prompt GEN-1, claim splitter CS-1 | IMPLEMENTED BUT UNVERIFIED (unit tests only; no model call yet) | backend/tests/unit/test_generation.py, test_claims.py |

Tests at commit 191ec44: 62 unit tests passed, 2 integration tests passed, frontend 1 passed;
lint and mypy clean.

## Why it stopped

The memory guard refused, then aborted, the first retrieval run:
- "refusing to start: 0.506 GiB free, at least 2.000 GiB needed";
- after switching this short run to the 0.4 GiB step guard: "free RAM 0.318 GiB is below
  0.400 GiB" during ingestion. Nothing was written.

At the time: Docker VM (vmmemWSL) 2360 MB, "ollama app" 1472 MB with no model loaded, VS Code
about 1080 MB, free physical memory 523 MB. Ollama was not running when the session began; my
first `ollama --version` started it. I tried to stop that Ollama app to return the machine to its
starting state, and the permission check denied it. I did not try another way.

Every remaining measurement needs RAM: retrieval metrics (about 0.5 GB for ONNX models), the
generator (llama3.2:3b, about 2–3 GB) and the verifiers.

## What I need from you (one of)

1. Close the editors and other apps, quit the Ollama tray app (it can be started again from the
   Start menu; I need its server for P4), and tell me to continue; or
2. Allow me to stop and restart the Ollama app myself; or
3. Lower the Docker Desktop memory limit (Settings > Resources) if you prefer; Postgres and
   Redis need well under 1 GB.

## Also for your decision (not blocking yet)

- The laptop has an RTX 3050 6 GB, and the brief says CPU only. Ollama uses the GPU by default.
  Plan: in P4, measure llama3.2:3b on 20 calibration items with CPU only (`num_gpu: 0`) and with
  the GPU, then record the choice in an ADR. CPU-only generation may take tens of seconds per
  question, which sets how many SQuAD questions the evaluation can use.

## Problems found and fixed in this phase

- pgvector binding needed an array, not a string literal; the document row must be flushed before
  its chunks (foreign key). Both found by the integration tests.
- A splitter test used one-letter words that the initials rule (correctly, for names) does not
  split; the test now uses realistic sentences, and the limitation has its own test and an entry
  in docs/limitations.md.

## Next

When RAM allows: run `bash scripts/tasks.sh retrieval-eval` on SQuAD calibration (A4), then P4.
