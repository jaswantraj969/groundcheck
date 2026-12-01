# GroundCheck: final report (v1.0.0, v1.0.1)

Prepared for the project supervisor on 2026-12-01. **Status: all owner gates complete (G1, G2,
G3).** The repository is public at https://github.com/jaswantraj969/groundcheck, and GroundCheck
was published to the Upwork portfolio on 2026-12-01. Every number below is copied from a file in
this repository, and the file is named next to it.

Research prototype evaluated on public datasets. Not validated for production use.

## Outcome

GroundCheck was meant to keep the error rate of the answers it gives below a target the client
chooses. Under a pre-registered protocol, the final test showed that this cannot be promised with
the deployable verifiers, so the product was changed to match the evidence.

On the 2000 SQuAD 2.0 test questions (docs/evaluation/results-tables.md):
- **No deployable system met an error target of 5%, 10% or 20%.**
- **Claim verifiers did not predict answer correctness.** Every verifier-based system had between
  43.5% and 56.9% error at every coverage point; answering everything gave 53.1%. This is despite
  claim-level ROC-AUC of 0.8027 (HHEM-2.1-Open) and 0.8143 (LettuceDetect 17m) on the RAGTruth
  test half.
- **Retrieval confidence was the best deployable signal.** At its frozen 20% point it answered
  24.2% of questions with 31.8% error.

The application uses that policy (ADR-0014). The UI shows the measured numbers with their source
and the caveat that they may differ on other documents. Claim labels say only whether a claim was
found in its source.

## Acceptance criteria (docs/progress/TASKS.md)

| ID | Status | Evidence |
|---|---|---|
| A1 Repo, CI, progress files, ADRs | VERIFIED | docs/progress/logs/release-ci-github.txt (GitHub CI success), docs/adr/ |
| A2 Licences and sources | VERIFIED | docs/datasets.md, docs/models.md, docs/progress/logs/prepush-audit.txt |
| A3 Splits and duplicate check before the test read | VERIFIED | docs/progress/logs/cross-split-duplicates.txt |
| A4 Retrieval metrics (calibration) | VERIFIED | evals/results/retrieval_squad_calibration.json |
| A5 Cited generation, claim splitting | VERIFIED | evals/results/dev/generation_gpu_calibration_20.json, backend/tests/unit/test_claims.py |
| A6 Verifiers with RAM, latency, RAGTruth metrics | VERIFIED | evals/results/final/test_ragtruth_verifiers.json, docs/progress/logs/verifier-throughput.txt |
| A7 Threshold selection, frozen per alpha | VERIFIED | evals/frozen/final_thresholds.json |
| A8 Protocol committed before the test read | VERIFIED | commit 977bdfd, docs/evaluation/final-test-protocol.md |
| A9 Test read once, integrity check | VERIFIED | docs/progress/logs/final-integrity.txt |
| A10 Frontier with intervals, one command | VERIFIED | evals/results/final/, `bash scripts/tasks.sh reproduce` |
| A11 Unanswerable-question behaviour | VERIFIED | docs/evaluation/results-tables.md, section 4 |
| A12 Cross-tenant leak test = 0 | VERIFIED: 0 leaks in 304 attempts | evals/results/security/tenant_leak.json |
| A13 Injection success before and after defences | VERIFIED: 6/20, then 0/20, then 0/20 | evals/results/security/injection.json |
| A14 Chat UI, admin pages, traces | VERIFIED | docs/progress/logs/e2e-playwright.txt |
| A15 Fresh clone and e2e | VERIFIED | docs/progress/logs/fresh-clone-check.txt |
| A16 Security review and audits | VERIFIED | docs/security-review.md |
| A17 Docs and portfolio, numbers traced | VERIFIED | docs/progress/logs/check-numbers.txt |
| A18 Pre-push audit, fresh clone, v1.0.0 tag; GitHub CI after G2 | VERIFIED | docs/progress/logs/prepush-audit.txt, docs/progress/logs/release-tag.txt, docs/progress/logs/release-ci-github.txt |

## Release checks (P12)

All three checks ran on the tagged commit. After the tag, only log files were committed.

| Check | What it does | Log |
|---|---|---|
| Pre-push audit (scripts/prepush_audit.py) | identities and attribution; gitleaks over the full history; no file over 5 MB in the tree or history; no datasets, weights, caches or .env tracked; LICENSE and NOTICE present; every dataset and model documented; no GPL or AGPL dependencies; clean tree | docs/progress/logs/prepush-audit.txt |
| Fresh-clone check (scripts/fresh_clone_check.sh) | clones the commit to a short path and follows the README: .env, stack-up, seed-demo, npm ci, Playwright e2e, uv sync, lint, typecheck, unit tests, integration tests, then checks that no tracked file changed | docs/progress/logs/fresh-clone-check.txt |
| Local CI mirror (scripts/ci_local.sh) | the steps of .github/workflows/ci.yml on this machine, plus the number check | docs/progress/logs/ci-local.txt |

## Deviations from the brief (ADRs)

- **ADR-0006:** the generator runs with GPU offload. The brief assumed CPU only, and CPU fallback
  is still supported.
- **ADR-0012 and ADR-0013:** two additional verifiers (V4a, V4b) and a final bounded design
  iteration, both decided before the test read.
- **ADR-0014:** the application's policy is a frozen fixed-coverage operating point instead of a
  per-tenant alpha. Claim labels show faithfulness only.
- **ADR-0015:** the demo corpus is The Twelve-Factor App instead of a Kubernetes documentation
  subset.

## Main limitations (docs/limitations.md)

- **Narrow evaluation:**
  - one answer-correctness dataset (SQuAD 2.0), with 1002 of the 2000 test questions
    unanswerable;
  - one small generator;
  - the injection test has 20 author-drafted cases.
- **The operating points sit high for other documents.** On the demo pages the default point
  goes on to generate for 1 of 11 covered, author-drafted questions
  (docs/progress/logs/demo-corpus-scores.txt).

## Phase reports

docs/progress/reports/:
- phase-0 to phase-6: setup, data, retrieval, generation, verifiers and calibration;
- phase-8-g1-ready;
- phase-9-test-results;
- phase-7-application;
- phase-10-security;
- phase-11-docs.

## Owner gates

| Gate | Date | Status | Evidence |
|---|---|---|---|
| G1, final test read | 2026-11-30 | complete | docs/progress/logs/run-final-test-20261130T121906Z.log, docs/progress/logs/final-integrity.txt |
| G2, push | 2026-12-01 | complete: main, v1.0.0 and v1.0.1 pushed without force to a private repository (verified private and empty first); GitHub CI passed on the first run | docs/progress/logs/release-ci-github.txt |
| G3, Upwork | 2026-12-01 | complete: published to the Upwork portfolio by the owner, from the owner's own browser, using docs/portfolio/upwork-entry.md | owner confirmation, 2026-12-01 (docs/progress/PROGRESS.md) |

After G2 the owner made the repository public, and the README and Upwork entry link to
https://github.com/jaswantraj969/groundcheck. The demo workspace runs at the frozen 50%
operating point since v1.0.1; the product default stays at 20% (CHANGELOG.md).
