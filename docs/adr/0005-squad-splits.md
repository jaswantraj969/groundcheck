# ADR-0005: SQuAD 2.0 splits, sample order and sample size

Status: Accepted
Date: 2026-11-24

## Decision

- Source: the official dev-v2.0.json (sha256 in evals/data/manifest.json). The official test set
  is hidden, so dev is the evaluation source.
- Articles are split 50/50 by a seeded shuffle (seed 20261124): 18 calibration articles,
  17 test articles. No article, paragraph or question is in both (checked in
  `evals/runners/make_splits.py`).
- Each split stores a seeded order of all its questions (`question_order` in
  evals/splits/squad_v2/*.json). The evaluation sample of a split is the first N questions of
  that order. N is set from measured cost (P4, on calibration questions only) and fixed in the
  protocol before the test split is read. Choosing N needs no outcome from any test question.
- Retrieval pool of a split: every paragraph of its articles (644 calibration, 560 test), not
  only the paragraphs behind sampled questions.
- The one exact duplicate question across splits ("What is the population of Los Angeles?",
  articles Southern_California and Fresno,_California) is kept: it is asked against different
  retrieval pools, so nothing leaks.

## Why

Per-question generation with a 3B model is the main cost, and it is not measured yet. A fixed
order lets the sample size follow the measurement without touching the split. N must also be
large enough for ADR-0004: a coverage level needs at least 117 answered questions with no errors
to pass at alpha = 0.05.

## Disclosure

The P1 licence check counted the dev file's articles and questions (35 and 11,873, 5,945
unanswerable) before any split existed. Building the splits read paragraph and question text to
hash it, and the `is_impossible` flag to count answerable and unanswerable questions per split.
No answer, model output or label of any split was examined.
