# ADR-0004: Threshold-selection rule

Status: Accepted (to be copied unchanged into the pre-registered protocol)
Date: 2026-11-24. Decided before any calibration or test data was read.

## Context

The brief prefers "the largest-coverage threshold whose Clopper-Pearson upper bound on error is
<= alpha". Taking the maximum over every possible threshold without a correction tests many
hypotheses on the same data, so the bound no longer holds for the chosen one.

The first implementation used a fixed-sequence walk from the strictest threshold (Learn then
Test). Its unit test failed: the strictest candidates answer one or a few questions, whose
Clopper-Pearson bound is near 1, so the walk stops at the first step and never answers anything.
Starting the walk at the first count where a bound can pass (59 answered questions at
alpha = 0.05) still ends it at the first error, so it has almost no power at realistic error
rates.

## Decision

Clopper-Pearson with a Bonferroni correction over a fixed coverage grid
(`backend/src/groundcheck/policy/selection.py`):

- grid of K = 20 coverage levels, 5% to 100% in steps of 5%;
- for each level, the threshold is the score of the ceil(level * n)-th best calibration question;
- a level passes when the one-sided Clopper-Pearson upper bound on selective error, at
  confidence 1 - delta / K, is <= alpha;
- choose the passing level with the most answered questions; if none passes, abstain on
  everything;
- delta = 0.05, alpha in {0.05, 0.10}.

## Consequences

- With K = 20, a level needs at least 117 answered questions with no errors before it can pass
  at alpha = 0.05 (1 - 0.0025^(1/117) < 0.05), and fewer at alpha = 0.10. Calibration sets must
  be sized for this; P2 sets the SQuAD sample size with it in mind.
- Coverage is reported in steps of 5%, which is coarser than a continuous threshold.
- Unit tests: known answers for the bounds, the correction and ties, and a simulation of the
  guarantee (`backend/tests/unit/test_policy_stats.py`).
