# Phases 5 and 6 report (preparation): verifiers, decision layer, calibration run ready

Date: 2026-11-25

## Status

| Item | Status | Evidence |
|---|---|---|
| V1 NLI (ONNX), V2 HHEM-2.1-Open (no remote code), V3 TinyLettuce 17m/32m/68m | VERIFIED (known-answer tests) | backend/tests/slow/test_verifiers_known_answers.py (3 passed) |
| Feasibility: RAM and latency of each verifier on 20 items | VERIFIED | docs/progress/logs/run-verifier-feasibility-ragtruth20.log, run-verifier-feasibility-squad20.log |
| Verifier metrics on ragtruth-cal (A6) | NOT STARTED (part of the calibration run) | |
| Threshold selection with tested statistics (A7) | VERIFIED code; thresholds NOT chosen yet | backend/tests/unit/test_policy_stats.py (14 tests) |
| Selective-answering systems, error labels, bootstrap | VERIFIED (unit tests) | evals/tests/test_selective.py, test_bootstrap.py |
| Calibration analysis and frontier plot | IMPLEMENTED BUT UNVERIFIED on real data (dry run on 20 questions only) | evals/results/dev/calibration_squad_first20.json |
| Standalone calibration run (pre-flight, heartbeats, timeouts, resume) | IMPLEMENTED BUT UNVERIFIED (pre-flight checked) | scripts/run_calibration.ps1, scripts/orchestrate.py |

## Feasibility results (20 items each; not evaluation results)

RAGTruth calibration, 20 responses, 170 claims (evals/results/dev/verifiers_ragtruth_cal_first20.json):

| Verifier | Claim ROC-AUC | Claim F1 | Brier | Median s/claim | Peak process RSS (GiB) |
|---|---|---|---|---|---|
| V1 | 0.6207741303282704 | 0.15028901734104047 | 0.7840 | 1.1374 | 0.848 |
| V2 | 0.8407643312101911 | 0.25 | 0.2200 | 3.3218 | 1.649 |
| V3-17m | 0.8628123468887801 | 0.4242424242424242 | 0.0779 | 0.1441 | 0.472 |
| V3-32m | 0.8069573738363547 | 0.3333333333333333 | 0.1462 | 0.3675 | 0.539 |
| V3-68m | 0.8853503184713376 | 0.4000000000000001 | 0.0737 | 0.9433 | 0.679 |

All timings on AC. With 170 claims these differences are not reliable; they set the run time.

## Decisions

- ADR-0007: N = 2000 per SQuAD split; RAGTruth one response per source; V3 size rule; V4 dropped.
- ADR-0008: error definition (deviation: an extra unsupported claim is not counted as an error on
  SQuAD, which has no claim labels), systems, G3 rule.
- HHEM runs without trust_remote_code: its remote code was reviewed and its inference
  reimplemented with pinned weights and a pinned tokenizer.

## Next

The owner starts the calibration run (first estimate 5.3 hours; revised to about 6 hours from scratch after the measured retrieval time, see phase-5-6-run1-stopped.md). Then P6 results: thresholds per
alpha, frontier on calibration, verifier metrics, the V3 size and the G3 choice.
