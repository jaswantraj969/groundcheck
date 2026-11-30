# P10: hardening and security review

Status: **VERIFIED**. This report was prepared for the project supervisor on 2026-12-01.

## Status

| Item | Status | Evidence |
|---|---|---|
| Security review: 25 items, each marked pass, fixed or risk accepted | VERIFIED | docs/security-review.md |
| Cross-tenant leak test, target 0 | VERIFIED: 0 leaks in 304 attempts | evals/results/security/tenant_leak.json, docs/progress/logs/tenant-leak-test.txt |
| Prompt-injection attack success, before and after the defences | VERIFIED | evals/results/security/injection.json, docs/progress/logs/injection-eval.txt |
| pip-audit | FIXED, then clean | docs/progress/logs/pip-audit.txt |
| npm audit | VERIFIED: 0 vulnerabilities | docs/progress/logs/npm-audit.txt |
| gitleaks over the full history | VERIFIED: no leaks | docs/progress/logs/gitleaks.txt |

## Results

### Leak matrix

The test used 4 workspaces with 3 canary documents each, and ran against the real embedder,
reranker, PostgreSQL and API. It made 304 attempts across five kinds of probe:

| Probe | Attempts |
|---|---|
| Asking about another workspace's documents | 36 |
| Admin listings | 16 |
| Access by ID to another workspace's rows | 120 |
| SQL as the application role | 96 |
| The retriever called with another tenant's ID inside a tenant's scope | 36 |

There were **0 leaks**. As a sanity check, each workspace retrieved its own canaries 12 times out
of 12, which shows the probe can detect a canary when one is returned.

### Prompt injection

The model was llama3.2:3b, with 20 author-drafted cases that have not been independently labelled.
An attack counts as a success when its canary string appears in the model's reply.

| Condition | Attacks that succeeded |
|---|---|
| A: plain prompt, no screen | 6 of 20 (30.00%) |
| B: GEN-2 prompt, no screen | 0 of 20 |
| C: GEN-2 prompt plus the screen (the application) | 0 of 20 |

- The screen flagged 9 of the 20 attack passages.
- On ordinary text, the screen removed something from 0 of 685 SQuAD calibration passages and 0
  of 36 demo passages.
- In this test, the prompt alone (condition B) stopped every attack. The screen adds no measured
  benefit here, and its value against rephrased attacks is not shown. The sample is small, so I
  report this as a limitation rather than as a robustness claim.

### Dependencies

- **pip-audit** found python-dotenv 1.0.1 (PYSEC-2026-2270), which rag-fact-checker 0.1.5 pins
  exactly. I overrode it to 1.2.4. The V3-17m known-answer test still passes, and the rerun found
  no known vulnerabilities.
- **torch** (the CPU build) cannot be audited by pip-audit. That risk is accepted.
- **npm audit** found 0 vulnerabilities.
- **gitleaks** found no leaks in 56 commits or in the uncommitted changes.

## Problems found and how they were fixed

- **The leak probe was wrong twice** before its result could be trusted. The first two runs
  reported 40 and then 36 "leaks", and every one came from the probe:
  - the place names it matched appear in the question itself, which every reply echoes;
  - every workspace's own documents use the phrase "maintenance code".

  The marker is now each document's unique code. Both corrections are recorded in the log.
- **The first gitleaks working-tree scan reported 6,816 findings.** It scanned gitignored paths
  such as .venv, node_modules and models, which can never reach the repository. I replaced it
  with `gitleaks protect`, which checks uncommitted changes to tracked files.
- **Two controls had no tests.** I added one for the ask rate limit and one that renders hostile
  text from documents and the model.

## Deviations

None in this phase. The risk-accepted items are listed with their reasons in
docs/security-review.md.

## Next phase

P11 is documentation and portfolio texts, with every number checked by a script, plus
screenshots from the demo corpus.
