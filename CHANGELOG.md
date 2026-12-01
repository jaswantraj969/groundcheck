# Changelog

## v1.0.1 (2026-12-01)

Changes after v1.0.0 (the v1.0.0 tag is unchanged). No threshold, rule or result changed.

- The demo workspace is seeded at the frozen 50% operating point, with its measured SQuAD 2.0
  banner ("54.0% answered, 42.9% of those wrong — measured on SQuAD 2.0 test; may differ on
  your documents"); new workspaces still start at the product default, the 20% point. Reason: on
  the demo pages the 20% point goes on to generation for 1 of 11 author-drafted covered
  questions, the 50% point for 7 of 11 (docs/progress/logs/demo-corpus-scores.txt).
- Screenshots retaken with the demo at the 50% point; captions, README quickstart and case
  study updated.
- README: future work, including per-workspace recalibration from user feedback.
- The repository link (https://github.com/jaswantraj969/groundcheck) in the README and the
  Upwork entry, added at gate G2.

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
