# Changelog

## v1.0.0 (2026-12-01)

First release. Research prototype evaluated on public datasets. Not validated for production
use.

### Evaluation

- Pre-registered final test protocol, frozen before the test split was read
  (docs/evaluation/final-test-protocol.md, commit 977bdfd); the test split was read once by
  scripts/run_final_test.ps1 and the integrity check passed.
- Results generated from the result files by `bash scripts/tasks.sh reproduce`
  (docs/evaluation/results-tables.md): no deployable system meets an error target of 5%, 10% or
  20%; retrieval confidence (G1) is the best deployable system; claim verifiers do not predict
  answer correctness on SQuAD 2.0.

### Application

- Answer policy: G1 at a frozen operating point (10%, 20% default, 50%) with the coverage and
  error measured on SQuAD 2.0 test shown in the UI, never promised (ADR-0014).
- Cited answers, claim labels for source support only, abstention with reasons, feedback.
- Workspaces isolated by Postgres row-level security; Argon2 passwords, hashed session tokens,
  admin and member roles, rate limits, upload checks, prompt-injection screen, audit log, traces.
- Admin pages: documents, operating point, traces, users, audit log, evaluation tables.
- Docker Compose stack with non-root containers; demo corpus The Twelve-Factor App (ADR-0015);
  Playwright end-to-end test.

### Security and release checks

- Security review (docs/security-review.md), pip-audit, npm audit, gitleaks; cross-tenant leak
  test and prompt-injection evaluation (evals/results/security/).
- Pre-push audit, fresh-clone check and local CI mirror (scripts/prepush_audit.py,
  scripts/fresh_clone_check.sh, scripts/ci_local.sh).
