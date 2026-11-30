# P7: the application

Status: **VERIFIED** for P7. The fresh-clone check and the full cross-tenant leak matrix remain
open; they belong to P12 and P10 respectively. Prepared for the project supervisor, 2026-12-01.

## Status

| Item | Status | Evidence |
|---|---|---|
| Answer policy: G1 at the frozen 20% point; the admin may choose 10% or 50% | VERIFIED | backend/tests/unit/test_decide.py (the app makes the same decision as the evaluated g1 on 500 synthetic cases at every point), docs/adr/0014-application-policy.md |
| UI states the measured numbers, never a promise | VERIFIED | frontend/src/components/AnswerView.test.tsx (PolicyBanner test), docs/progress/logs/e2e-playwright.txt |
| Claim labels "found / not found in source" and the support note | VERIFIED | AnswerView.test.tsx, README.md |
| Auth (Argon2, hashed session tokens, admin/member), rate limits, upload checks | VERIFIED | backend/tests/integration/test_api.py |
| Row-level security, application role, isolation through the API | VERIFIED (integration tests); full leak matrix in P10 | test_api.py `test_tenants_cannot_reach_each_other`, `test_row_level_security_without_the_api` |
| Traces, feedback, audit log, admin pages, evaluation page | VERIFIED | test_api.py, docs/progress/logs/e2e-playwright.txt |
| Docker Compose stack (non-root containers) and Playwright e2e | VERIFIED on this machine; fresh clone in P12 | docs/progress/logs/e2e-playwright.txt (1 passed) |
| Demo corpus (The Twelve-Factor App, MIT, pinned) | VERIFIED | docs/datasets.md, docs/adr/0015-demo-corpus.md |

## What changed (commits)

- **5a8a9ef**, the policy and backend:
  - G1 operating-point policy (ADR-0014);
  - migration 0002: users, sessions, traces, feedback and audit tables, with FORCED row-level
    security and the application role `groundcheck_app`;
  - the API, the RQ worker and the command-line tool.
- **dab009e**, the demo corpus: download, seeding, and the operating-point probe.
- **4478e40**, the frontend: sign-in, chat, the policy banner, the claim labels, feedback and the
  admin pages.
- **c27b499 and 0f37fc1**, the stack:
  - Dockerfiles, the compose `app` profile and the Playwright flow;
  - P10 runners written but not yet run;
  - the architecture page;
  - the README note.

## How the application decides

The application decides exactly as the evaluated system G1. It abstains before generating when
the top passage's rerank score is below the active point's threshold. It also abstains when the
draft has no claims or only "not in the passages" statements. Otherwise it delivers every claim
with its citations.

Claims are labelled by LettuceDetect 17m for faithfulness only, and labels never change the
decision.

For the default point the banner reads: "24.2% answered, 31.8% of those wrong — measured on
SQuAD 2.0 test; may differ on your documents". The source is
backend/src/groundcheck/data/operating_points.json, generated from
evals/results/final/test_squad_selective.json by `bash scripts/tasks.sh reproduce`.

## Results

- **Tests:** 131 unit tests and 13 integration tests (PostgreSQL) pass, as do 5 frontend tests.
  The Playwright flow (upload, cited answer, abstention) passes against the compose stack: 1
  passed in 15.6 s on the logged run (docs/progress/logs/e2e-playwright.txt).
- **Demo corpus, checked with the probe** (docs/progress/logs/demo-corpus-scores.txt; 14
  author-drafted questions, not independently labelled, no error rate measured):
  - retrieval found the right page for each of the 11 covered questions;
  - the frozen thresholds sit high for these documents. Top rerank scores for covered questions
    ranged from 1.389 to 8.741. The default 20% point goes on to generate for 1 of 11 covered
    questions, the 50% point for 7 of 11, and no point for the 3 off-topic questions.
  - The application will therefore abstain much more often on these documents than the 24.2%
    coverage measured on SQuAD would suggest. No threshold was changed. This is recorded in
    docs/limitations.md, and the admin can choose the 50% point.

## Problems found and how they were fixed

- **FastAPI could not resolve the auth dependencies**, because string annotations were evaluated
  against module globals. Removing `from __future__ import annotations` from api/app.py fixed it.
- **Two of my test expectations were wrong:**
  - the screen drops the space before a removed sentence;
  - tenant B's trace list contains the question B itself asked.

  Neither was a code problem, and no isolation failure was found.
- **The backend image build failed twice on network errors**, a scipy download timeout and then
  DNS lookups. The host itself could not reach pypi.org at the time. I added a uv HTTP timeout
  and a BuildKit cache mount, and the next attempt succeeded.
- **Memory:**
  - after the build, the Docker VM held 5.18 GiB and free RAM fell to 0.30 GiB, so I restarted
    Docker Desktop (owner-approved);
  - the first leak-test attempt was stopped by the memory guard at 0.329 GiB free, as designed.
- **Port 8080 is used by another local server** (httpd). The UI now uses 127.0.0.1:8180, which
  can be changed with GROUNDCHECK_WEB_PORT.
- **Commits:** the first P7 commit failed a pre-commit hook and its files went into the next
  commit. I amended that local commit's message so it describes everything it contains.

## Deviations

- **ADR-0014:** a per-tenant operating point replaces the per-tenant alpha. The claim labels show
  faithfulness only, and the injection screen was added.
- **ADR-0015:** the demo corpus is The Twelve-Factor App instead of a Kubernetes documentation
  subset, because Hugo markup would have polluted the passages.

## Next phase

P10:
- the security review document;
- pip-audit and npm audit;
- gitleaks over the full history;
- the cross-tenant leak matrix (`python -m evals.runners.tenant_leak_test`, target 0);
- the prompt-injection attack success rate under three conditions (`python -m
  evals.runners.injection_eval`).
