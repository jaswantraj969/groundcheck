# P9: final test results

Status: VERIFIED. Prepared for the project supervisor on 2026-11-30.

Every number in this report comes from one of these files:
- `evals/results/final/` (written by the final test run);
- `docs/evaluation/results-tables.md` (generated from those files by
  `python -m evals.runners.results_tables`);
- `docs/progress/logs/run-final-test-20261130T121906Z.log`.

No threshold, rule or metric was changed after the test read.

## Summary

GroundCheck set out to answer questions with cited claims, check each claim, and abstain often
enough to keep the error rate among the answers it gives below a chosen target. The test result
does not support that design.

- **No deployable configuration meets an error target of 5%, 10% or 20%.**
- **The hallucination detectors don't help decide whether to answer.** The detectors that work on
  RAGTruth perform near chance at deciding which SQuAD 2.0 answers to give.
- **Retrieval confidence (G1) is the best deployable signal.**
- **The only strong system is not deployable.** It uses a reader trained on SQuAD 2.0 itself, and
  is reported as an in-domain upper bound.

The application will therefore run G1 at a fixed-coverage operating point. It shows the error
measured for that point and does not promise an error rate.

## How the test was run

- The protocol was frozen and committed before any test data was read:
  [final-test-protocol.md](../../evaluation/final-test-protocol.md), commit 977bdfd, 2026-11-27.
  - The thresholds were frozen on calibration data only, in `evals/frozen/final_thresholds.json`
    (sha256 6f9c87fb…).
  - The protocol fixes the systems, metrics, intervals, output files and integrity check in
    advance.
- The test split was read once, by one script (`scripts/run_final_test.ps1`).
  - The run went from 2026-11-30 12:19 to 18:28 UTC and finished OK, with a single run log.
  - Every timing was on AC power.
- The integrity check passed all 38 checks (`docs/progress/logs/final-integrity.txt`). It
  confirmed:
  - stage files sealed and in the frozen input order;
  - one generation setting (GENCFG-3, pinned model digest);
  - one version per verifier;
  - the frozen-threshold hash;
  - thresholds used equal to the frozen ones;
  - all outputs present;
  - the protocol unchanged at the run's commit.
- **Data:**
  - SQuAD 2.0 dev, 17 held-out articles, 2000 questions: 998 answerable and 1002 unanswerable.
  - RAGTruth official test split, held-out half: 225 responses, one per source.
- **Pipeline:** hybrid retrieval of the top 5 passages, then llama3.2:3b at 4-bit as the
  generator. There were no generation failures, and 11 drafts said only "not in the passages"
  (counted as abstentions).
- **Correctness:** an answer is wrong if it contains no gold answer or answers an unanswerable
  question. A stricter token-F1 rule is reported as a sensitivity check.

## Results

The full tables are in [results-tables.md](../../evaluation/results-tables.md).

**Error at the frozen operating points (SQuAD 2.0 test).** Coverage is the share of questions
answered. Error is wrong / answered, with an exact 95% interval.

| System | Coverage at the 10% point | Error | Coverage at the 20% point | Error | AURC |
|---|---|---|---|---|---|
| G0: answer whenever possible | 91.4% | 53.1% | | | 0.4850 |
| G1: top retrieval rerank score | 12.9% | 27.1% [21.8, 33.0] | 24.2% | 31.8% [27.7, 36.2] | 0.3509 |
| G2-V1: NLI verifier | 9.6% | 48.7% | 17.4% | 46.8% | 0.4637 |
| G2-V2: HHEM-2.1-Open | 8.6% | 53.5% | 20.3% | 50.9% | 0.4638 |
| G2-V3-17m: LettuceDetect 17m | 8.7% | 56.9% | 19.9% | 51.6% | 0.4860 |
| G2-V4a: question-aware NLI | 7.3% | 43.5% | 16.8% | 48.2% | 0.4626 |
| G3: V4a x V3-17m | 7.5% | 45.7% | 17.3% | 49.3% | 0.4690 |
| G2-V4b: SQuAD 2.0 reader (upper bound) | 15.6% | 13.8% [10.2, 18.2] | 26.4% | 13.5% [10.7, 16.7] | 0.2411 |

1. **Detectors and answer correctness.** On the RAGTruth test half, HHEM (V2) and LettuceDetect
   (V3-17m) reach claim-level ROC-AUC 0.8027 and 0.8143. These are close to their calibration
   values of 0.8179 and 0.8185, so the detectors work as published.
   - Used to decide which SQuAD 2.0 answers to give, every verifier-based system has 43.5–56.9%
     error at every operating point, which is no better than answering everything (53.1%).
   - The reason: 839 of G0's 970 wrong answers answer an unanswerable question. The model's
     claim is often supported by a relevant-looking passage, but the passage does not answer the
     question. Support checking cannot see that.
2. **G1 is the best deployable system.** Its AURC is 0.3509, against 0.4626–0.4860 for the
   verifier-based systems, and it has the lowest error at every operating point.
3. **V4b reaches 13.5–13.8% error at 15.6–26.4% coverage.** It was trained on SQuAD 2.0, so this
   is an upper bound for in-domain data, not a deployable result.
4. **Error targets (α).**
   - On calibration, every deployable system received threshold "inf" at α = 0.05, 0.10 and
     0.20, so on test they answered nothing.
   - V4b alone had a finite threshold, at α = 0.20. On test it answered 8.8% of questions with
     10.9% error, and the upper bound of the interval (16.4%) is below the target.
5. **Unanswerable questions.** G0 answers 83.7% of the 1002 unanswerable questions. G1 at its 20%
   point answers 12.2% of them, and V4b at its 20% point answers 2.9%.
6. **Sensitivity (token F1 ≥ 0.5).** Every error is higher under this rule. V4b and G1 still have
   the two lowest AURCs (0.4143 and 0.5241). The verifier-based systems change order among
   themselves, but none comes close to G1.

### Coverage drift

The fixed-coverage thresholds were set on calibration so that each system would answer 10%, 20%
or 50% of calibration questions. I mark a point as drifted when the target lies outside the 95%
interval of its realised test coverage. On test, 8 of the 21 points drifted:

| System | Target | Realised on test | Direction |
|---|---|---|---|
| G1 | 10% | 12.9% | answered more |
| G1 | 20% | 24.2% | answered more |
| G2-V4b | 10% | 15.6% | answered more |
| G2-V4b | 20% | 26.4% | answered more |
| G2-V4b | 50% | 53.6% | answered more |
| G2-V1 | 20% | 17.4% | answered less |
| G2-V1 | 50% | 43.0% | answered less |
| G2-V4a | 10% | 7.3% | answered less |

G1's error was also lower on test than on calibration: 27.1% against 35.5% at the 10% point, and
31.8% against 40.2% at the 20% point. Both splits come from the same dataset, but they contain
different articles. The operating point a user sees will therefore move again on their own
documents, which is why the application labels its numbers "measured on SQuAD 2.0 test; may
differ on your documents".

## What this means for the project

- The original goal, a client-chosen error target with a statistical guarantee, is not met. It
  should not be claimed.
- The supportable claim is narrower:
  - claim-level hallucination detectors and answer correctness are different problems;
  - on this benchmark, retrieval confidence is the better abstention signal;
  - a pipeline can report honestly measured coverage and error instead of a guarantee.
- **Application (P7, next):** the default policy is G1 at the frozen 20% threshold. On SQuAD 2.0
  test that gave 24.2% coverage and 31.8% error, and the UI shows those numbers labelled as
  measured. An admin setting may choose the frozen 10% point (12.9% coverage, 27.1% error) or
  the 50% point (54.0% coverage, 42.9% error). Claim verification stays in the application to
  highlight claims, but it does not decide whether to answer.

## Limitations

These are recorded in [docs/limitations.md](../../limitations.md).

- **Narrow evaluation:**
  - one small generator (3B, 4-bit);
  - one answer-correctness dataset, SQuAD 2.0, whose questions are easier to retrieve for than
    real documents;
  - RAGTruth figures rest on 225 responses.
- **The test split has now been used.** Any further design change needs new held-out data to be
  evaluated.

## Cost

These are the step times from the run log, all on AC power:

| Step | Time |
|---|---|
| Retrieval | 28.3 min |
| Generation | 217.9 min (GPU-assisted, one fresh model load per question) |
| SQuAD verifiers | V1 3.6, V2 15.4, V3-17m 1.0, V4a 3.1 and V4b 40.6 min |
| RAGTruth verifiers | V1 16.2, V2 35.0 and V3-17m 3.7 min |
| Evaluation | 2.5 min |
| **Total** | **6 h 9 min** (the pre-run estimate was about 8.3 h) |
