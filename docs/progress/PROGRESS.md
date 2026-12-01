# Progress log

Newest entries at the bottom. Dates are local (UTC+05:00).

## 2026-11-24 — P0 setup started

- Repository initialised with the local commit identity. Environment captured in
  `docs/progress/logs/environment.txt`.
- Found: GPU present although the brief says CPU only; Docker Desktop stopped; machine on battery;
  about 2.5 to 3.4 GiB RAM free with the editor open. Recorded in ENVIRONMENT.md.

## 2026-11-24 — P0 and P1 done

- P0: skeleton, CI, hooks, runtime safeguards. Local CI mirror passes (docs/progress/logs/ci-local.txt).
- P1: licences checked and logged (docs/progress/logs/sources-check.txt); related work written;
  ADR-0002 (narrower contribution), ADR-0003 (RAGTruth contamination), ADR-0004 (threshold rule).
- Reports: docs/progress/reports/phase-0.md, phase-1.md.

## 2026-11-24 — P2 done

- Datasets downloaded with pinned URLs and sha256; splits frozen (IDs only) in d161a8a.
- Duplicate check before any test read: 0 SQuAD paragraph pairs, 1 exact SQuAD question (kept),
  0 RAGTruth source pairs at Jaccard >= 0.8.
- Found and fixed: `.gitignore` hid evals/data/ (commit 6b34a25 is incomplete). Report:
  docs/progress/reports/phase-2.md.

## 2026-11-24 — P3 code done; blocked on free RAM

- Ingestion, hybrid retrieval, Compose services, migration; generator client and claim splitter.
  Tests pass at 191ec44.
- The first retrieval run was refused and then aborted by the memory guard (0.318 GiB free).
  Stopped to ask the owner to free RAM. Report: docs/progress/reports/phase-3-blocked.md.

## 2026-11-24 — retrieval measured; generation blocked on RAM

- Owner allowed restarting Ollama and stopping Docker when not needed. Ollama stopped: 4446 MB free.
- Retrieval on 1000 SQuAD calibration questions (08a1273): recall@5 dense 0.938, lexical 0.753,
  hybrid 0.91, hybrid + rerank 0.979. RRF below dense alone; the reranker recovers it.
- Staged pipeline (retrieve with Docker, generate without). Docker stopped; Ollama started: 2432 MB free.
- CPU generation aborted after 1 of 20 items: free RAM fell to 0.328 GiB with llama-server at
  2507 MB and Chrome at 3453 MB. Stopped as instructed (docs/progress/logs/run-generation-cpu-cal20.log).

## 2026-11-24/25 — GPU offload, P4 done, verifiers ready, calibration run prepared

- Owner approved GPU offload (ADR-0006). Generator on 20 calibration questions: 100% in VRAM,
  median 1.39 s per question, 20/20 schema-valid.
- Minimal pipeline, API and chat UI (P4). V1, V2 (no remote code) and the V3 sizes implemented
  and measured on 20 items. ADR-0007 (N = 2000, RAGTruth one per source, V3 rule, V4 dropped),
  ADR-0008 (error definition, systems, G3 rule).
- Standalone calibration run ready (scripts/run_calibration.ps1). Reports: phase-4.md,
  phase-5-6-prep.md.

## 2026-11-25 — calibration run 1 stopped; cause found and fixed

- Retrieval finished (2000 rows, 81.5 min). Generation stopped at row 78:
  "MemoryAbort: free RAM 0.325 GiB fell below 0.400 GiB", reported as exit 1.
- Cause: Ollama's runner grows by about 120 MB per request even with the model 100% on the GPU;
  WSL had released its memory. Fix: reload the model every 10 calls (ADR-0009); verified on 22
  rows (runner peak 1.843 GiB, lowest free 3.166 GiB). RAM aborts now exit 3; log writer fixed;
  RAM gate after Docker stops; retrieval skipped when sealed.
  Report: docs/progress/reports/phase-5-6-run1-stopped.md.

## 2026-11-26 — calibration run stopped at row 413; cause found and fixed

- Row 413 generated 27053 tokens until the 600 s timeout (no output cap). Its reply depended on
  earlier requests through Ollama's prompt-cache reuse, which cannot be switched off.
- ADR-0010: num_predict 256; one fresh model load per request (30/30 replies identical across
  loads); 60 s timeout, Ollama restart and 2 retries, counted failures; settings recorded per row;
  documented exit codes. The 412 earlier rows (two reload policies, no cap) were archived and are
  regenerated. Report: docs/progress/reports/phase-5-6-run2-stopped.md.

## 2026-11-26 — generation finished; first verifier step timed out; fixed

- Generation 2000/2000 under GENCFG-2: 0 failed, 3 truncated (evals/results/dev/generation_gpu_calibration_2000.json).
- ragtruth-cal-V3-17m timed out at 850/1350: the runner used all 1350 responses instead of the
  pre-registered 225 (ADR-0011). Fixed; 851 rows kept, 141 reused. All verifiers measured on 50
  items; timeouts from throughput with 100% margin; memory-guard check 0.503 s -> 0.031 ms.
  Remaining run about 2 h. Report: docs/progress/reports/phase-5-6-run3-timeout.md.

## 2026-11-27 — calibration finished; result diagnosed; stopped

- Calibration run finished OK. V3 size chosen: 17m. Every system gets threshold = inf at alpha
  0.05 and 0.10; G0 coverage 0.9325, error 0.5534.
- Checks: HHEM parity exact on 60 pairs (30 over 512 tokens); all 10 inputs in the pre-registered
  order; score direction correct for all verifiers; threshold search finds known answers.
- Cause: 849 of G0's 1032 errors are answers to unanswerable questions, which V2 and V3 rate as
  supported (about 85%) about as often as correct answers. Lowest error at coverage >= 5% is
  G1's 0.2788. Report: docs/progress/reports/phase-6-calibration-diagnosis.md. Stopped for the
  owner's decision.

## 2026-11-27 — ADR-0012 implemented; v2 calibration run ready

- ADR-0012 committed (adbacf0) before any new computation: negative finding kept; V4a
  (question-aware NLI) and V4b (SQuAD 2.0 QA no-answer score, in-domain upper bound); new G3
  candidates and rule; absence rule; GEN-2 prompt; token-F1 sensitivity; alpha 0.20.
- GEN-2 changed 86 of 2000 requests; those were regenerated, 1914 carried over with
  byte-identical requests; settings check: one setting (GENCFG-3) for all 2000 rows.
- V4a 0.1434 s, V4b 1.3029 s per question (50 each, AC). Dry run OK; owner to start
  scripts/run_calibration_v2.ps1.

## 2026-11-27 — final design iteration ended; design frozen

- v2 calibration (ADR-0012) finished: only G2-V4b (in-domain upper bound) reaches alpha 0.20
  (coverage 0.05, error 0.09); nothing reaches 0.10 or 0.05; G3 picked by tie-break.
- ADR-0013 (last design change): none of the three 7B candidates fits 100% in VRAM (0.8151,
  0.8734, 0.8898), so there is no G-large and V5 was not computed. The 3B v2 results are final.
  Report: docs/progress/reports/phase-6-final-iteration.md. Next: final test protocol and G1.

## 2026-11-27 — final test protocol frozen; test-read script rehearsed; stopped at G1

- Three unused 7B models deleted from Ollama (owner approval, ec05100).
- docs/evaluation/final-test-protocol.md and evals/frozen/final_thresholds.json committed in
  977bdfd (2026-11-27T16:02:23+05:00) before any test-split access.
- Test-read pipeline: evals/runners/final_test_eval.py, evals/runners/final_integrity.py,
  orchestrator plans final-test and dryrun-final-test, scripts/run_final_test.ps1.
- Rehearsal on calibration only: exit 0, INTEGRITY=PASS
  (docs/progress/logs/run-dryrun-final-test-20261127T111339Z.log,
  docs/progress/logs/dryrun-integrity-calibration.txt); every calibration fixed-coverage point
  reproduces the frozen calibration coverage and error. Without GROUNDCHECK_FINAL_TEST_READ=1 the
  test split is refused (StageError). No test stage file exists.
- Report: docs/progress/reports/phase-8-g1-ready.md. STOPPED at owner gate G1.

## 2026-11-30 — final test read (G1) and results (P9)

- Owner ran scripts/run_final_test.ps1: RUN final-test FINISHED OK in one log
  (docs/progress/logs/run-final-test-20261130T121906Z.log), INTEGRITY=PASS (38 checks). Outputs
  committed unchanged (bfc2895).
- Results tables generated from evals/results/final/ (docs/evaluation/results-tables.md). No
  deployable system meets alpha 0.05/0.10/0.20; G1 is the best deployable system (AURC 0.3509);
  verifier-based systems 43.5-56.9% error; V4b (in-domain upper bound) 13.5-13.8% error.
- README results section, limitations and supervisor report
  (docs/progress/reports/phase-9-test-results.md) written. Next: P7 application.

## 2026-12-01 — P7 application

- Policy G1 at the frozen 20% point (ADR-0014), faithfulness-only claim labels, auth, row-level
  security, traces, feedback, audit, admin pages, compose stack; Playwright e2e passes
  (docs/progress/logs/e2e-playwright.txt). Demo corpus: The Twelve-Factor App (ADR-0015).
- Demo probe: the default point goes on to generate for 1 of 11 covered author-drafted questions
  (docs/progress/logs/demo-corpus-scores.txt). Report: docs/progress/reports/phase-7-application.md.

## 2026-12-01 — P10 security

- Leak matrix 0/304; injection A 6/20, B 0/20, C 0/20 (20 author-drafted cases); pip-audit
  fixed (python-dotenv override), npm audit 0, gitleaks clean. docs/security-review.md,
  docs/progress/reports/phase-10-security.md.

## 2026-12-01 — P11 documentation

- README, architecture, portfolio texts and 4 demo screenshots; every number traced
  (docs/progress/logs/check-numbers.txt). Report: docs/progress/reports/phase-11-docs.md.

## 2026-12-01 — P12 release preparation

- Pre-push audit, fresh-clone check and local CI mirror on the release commit; tag v1.0.0;
  CHANGELOG.md and docs/progress/final-report.md. STOPPED at G2.

## 2026-12-01 — G2 push

- Repository https://github.com/jaswantraj969/groundcheck verified PRIVATE and empty; main and
  tags v1.0.0, v1.0.1 pushed without force. GitHub CI success on the first run
  (docs/progress/logs/release-ci-github.txt). Demo workspace at the 50% point (v1.0.1).

## 2026-12-01 — G3

- GroundCheck published to the Upwork portfolio (by the owner, from the owner's own browser;
  confirmed by the owner on the profile).
