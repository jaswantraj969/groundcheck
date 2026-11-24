# ADR-0001: Application and evaluation stack

Status: Accepted
Date: 2026-11-24

## Decision

- Python 3.12 through uv, one project in `backend/` (package `groundcheck`). The evaluation code
  in `evals/` is type-checked and tested with it (`mypy --strict` over both).
- FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16 with pgvector, Postgres full-text
  search for the lexical half of hybrid retrieval, Redis and RQ for ingestion jobs.
- Generator: `llama3.2:3b` through the host's Ollama (0.40.15), temperature 0, fixed seed,
  JSON-schema output. Verifiers and embeddings run in-process with CPU inference.
- Frontend: React + TypeScript + Vite, Tailwind, Vitest, oxlint, Playwright for the e2e flow.
  The toolchain versions match the LedgerLens frontend, which ran on this machine and in CI.
- Task runner: `scripts/tasks.sh` (Git Bash). The Makefile only forwards to it, because `make`
  is not installed on this machine.
- CI: GitHub Actions with `contents: read`, actions pinned to full commit SHAs, no secrets, no
  datasets, no models. gitleaks over the full history.
- Runtime safeguards from day one (`backend/src/groundcheck/runtime/`): memory guard (0.4 GiB
  step abort, 2 GiB long-run minimum), atomic writes with sha256 done-markers, an output cache
  keyed by (model, model digest, prompt version, input hash), and an AC/battery power label.

## Why

The brief names this stack. Python 3.12 rather than the system 3.13 because ML wheels (torch,
onnxruntime) arrive there first. The safeguards come from LedgerLens, where a run without them
reached 0.25 GiB free RAM and a report was taken with no memory sample.

## Consequences

Docker supplies Postgres and Redis in development. Tests that need them are marked
`integration` and run where the services exist. The heavy ML dependencies (torch, transformers)
are added in the phase that needs them, as an optional extra, so the base install and CI stay
small.
