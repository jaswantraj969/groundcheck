# Phase 0 report: setup

Date: 2026-11-24

## Status

| Item | Status | Evidence |
|---|---|---|
| Repo skeleton, uv and npm setup | VERIFIED | backend/uv.lock, frontend/package-lock.json, docs/progress/logs/ci-local.txt |
| pre-commit hooks (ruff, mypy, gitleaks, large files, attribution check) | VERIFIED | hooks ran on every commit; docs/progress/logs/ci-local.txt |
| CI workflow (read-only permissions, SHA-pinned actions, no secrets or datasets) | IMPLEMENTED BUT UNVERIFIED | .github/workflows/ci.yml. The local mirror passes; a GitHub run is only possible after G2 |
| Runtime safeguards: memory guard, atomic writes, done-markers, output cache, power label | VERIFIED | backend/tests/unit/test_runtime.py (in the 36 passing tests, docs/progress/logs/ci-local.txt) |
| RESUME, PROGRESS, TASKS, ENVIRONMENT, ADR-0001 | VERIFIED | docs/progress/, docs/adr/0001-stack.md, docs/progress/logs/environment.txt |

## Commits

- 2a04be5 chore: repository skeleton, task runner, CI and runtime safeguards
- 2220da8 feat(frontend): React, TypeScript and Vite scaffold with Vitest and oxlint
- 5d7b42a, 6b34a25: early P6 and P2 logic (see the P1 report)

## Results

Local CI mirror (`bash scripts/tasks.sh ci`, log docs/progress/logs/ci-local.txt, commit 6b34a25):
lint, typecheck, tests, attribution, npm-lint, npm-typecheck, npm-build and gitleaks over the full
history all exit 0; `CI_LOCAL_EXIT=0`. Backend and evals: "36 passed". Frontend: 1 test file,
1 test passed. gitleaks: "4 commits scanned", "no leaks found".

## Problems and fixes

- uv took 11 minutes to resolve 43 packages and was then killed by my 15-minute timeout during
  downloads. Rerun without a timeout; it completed. The network measured about 23 KB/s from PyPI
  and about 386 KB/s from Hugging Face (one sample each).
- Ruff's per-file ignore for tests did not match `evals/tests` (outside the backend project
  root). Fixed with an explicit `../evals/tests/**` pattern.
- The first threshold rule failed its own known-answer test; see the P1 report and ADR-0004.

## Findings that differ from the brief

- The laptop has an NVIDIA RTX 3050 6 GB GPU; the brief says CPU only. Verifiers and embeddings
  will run on CPU. Whether the generator uses the GPU is decided by measurement in P4, with an
  ADR (docs/progress/ENVIRONMENT.md).
- Docker Desktop was not running. The machine was on battery during P0.

## Deviations

ADR-0001 (stack). No deviation from the brief.

## Next

P1 (done in the same session; see phase-1.md), then P2.
