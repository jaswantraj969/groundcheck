# Final test protocol (frozen)

Status: FROZEN before the test split is read. Committed with
`evals/frozen/final_thresholds.json` (sha256
6f9c87fb643f5397b0f7ce2a5359fe3a32fb7ef51229a8c04000f52bdf800718). Nothing in this file, in the
frozen thresholds, or in the metric definitions may change after the test read (R3, R11). The test
split is read exactly once, by `scripts/run_final_test.ps1` (owner gate G1). The design is frozen
per ADR-0013; this protocol adds no design change.

## 1. Data

| Data | Part | Items | Source |
|---|---|---|---|
| SQuAD 2.0 dev, test split (17 articles, by article, ADR-0005) | first 2000 questions of `question_order` in evals/splits/squad_v2/test.json | 2000 | dev-v2.0.json, sha256 80a5225e94905956a6446d296ca1093975c4d3b3260f1d6c8f68bc2ab77182d8 |
| RAGTruth official test split, test half (by source, ADR-0003) | one response per source, evals/splits/ragtruth/test_one_per_source.json (ADR-0007) | 225 responses | RAGTruth @ c103204b9ce28d6bbad859304bf30de72b8ed8fe |

Retrieval pool: every paragraph of the 17 test articles, ingested into its own tenant
(`eval-squad-test`). No calibration data is used on test except the frozen thresholds.

## 2. Pipeline, versions and systems

- Retrieval version 1 (bge-small-en-v1.5 @ 5c38ec7c, pgvector cosine + Postgres full-text, RRF
  k = 60, rerank of the top 20 with ms-marco-MiniLM-L6-v2 @ 233902d2, top 5 to the generator);
  chunker version 1.
- Generator: llama3.2:3b, digest a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72,
  generation settings **GENCFG-3**: prompt GEN-2, temperature 0, seed 42, num_ctx 4096,
  num_predict 256, one fresh model load per request, 100% in VRAM, 60 s request timeout, up to 2
  retries after an Ollama restart; a request that still fails is a generation failure.
- Claim splitter CS-1. Verifiers (revisions in docs/models.md): V1 nli-deberta-v3-xsmall @ a1508764
  (windowed, version 2); V2 HHEM-2.1-Open @ de9a5e6b (version 1, no remote code; parity with the
  official code checked, docs/progress/logs/hhem-parity-check.txt); V3-17m tinylettuce-ettin-17m-en
  @ 358bde44 (version 1); V4a nli-deberta-v3-small @ fa280487 (question-aware hypothesis,
  version 1); V4b roberta-base-squad2 @ adc3b06f (no-answer score, version 1).

| System | Definition | Label |
|---|---|---|
| G0 | answers whenever the draft has a claim; delivers every claim | |
| G1 | answers when the top rerank logit >= t | |
| G2-V1, G2-V2, G2-V3-17m, G2-V4a | drops claims with support < t; abstains if none remain | |
| G2-V4b | answers (all claims) when the V4b question score >= t | **in-domain upper bound**: V4b was trained on SQuAD 2.0 and will not transfer to real documents |
| G3 | V4a x V3-17m per claim; claims below t dropped | **chosen by the final tie-break of the G3 rule** (all candidates had coverage 0 at every alpha on calibration), not on merit |

Code: `evals/final.py` (`final_systems`).

## 3. Thresholds: frozen, never re-chosen on test

All thresholds are in `evals/frozen/final_thresholds.json`, computed on SQuAD calibration only by
`evals/runners/freeze_thresholds.py`.

**(a) alpha thresholds** (ADR-0004: Clopper-Pearson, Bonferroni over 20 coverage levels,
delta 0.05), alpha in {0.05, 0.10, 0.20}. On calibration every system has threshold inf (answers
nothing) at every alpha, except G2-V4b at alpha 0.20 (threshold 0.9999939917107799). On test, each
system is run at these thresholds and the achieved coverage and selective error are reported. A
threshold of inf gives coverage 0 by definition; it is reported as such.

**(b) fixed-coverage operating points** at 10%, 20% and 50%: for each system, the threshold is
the calibration score of the ceil(c x 2000)-th best calibration question, frozen now. On test the
realised coverage (with the article bootstrap interval) and selective error (with the exact
interval) at that frozen threshold are reported. Coverage on test will differ from the nominal
level; it is not adjusted.

**(c) AURC grid:** per system, the calibration scores at coverage j/200 (j = 1..200, unique),
frozen; used for AURC on test (section 4).

## 4. Metrics

Correctness (primary, ADR-0008): an answered question is wrong when it is unanswerable, or when
no gold answer occurs in the delivered claims after SQuAD normalisation (word boundaries).
Secondary, sensitivity table only (ADR-0012): token F1 >= 0.5 with the best gold answer.

Abstention rules: a draft whose every claim is an absence statement (evals/selective.py
`is_absence_statement`, ADR-0012) counts as empty; an empty draft and a generation failure are
abstentions for every system. Generation failures and absence-only drafts are counted.

For each system and each operating point (alpha and fixed coverage):
- coverage = answered / 2000, with a 95% article-grouped bootstrap interval (B = 2000, seed
  20261124);
- selective error = wrong / answered, with an exact two-sided 95% Clopper-Pearson interval;
- unanswerable questions: abstention rate = unanswerable not answered / unanswerable; wrong-answer
  rate = unanswerable answered / unanswerable.

**AURC** for every system: left Riemann sum of selective error over coverage on the frozen grid
(evals/metrics/aurc.py), from coverage 0 to the highest coverage reached (also reported), with a
95% article-grouped bootstrap interval (B = 2000, seed 20261124). G0: coverage x selective error.

The full coverage-error frontier (frozen grid points with exact intervals) is reported for every
system.

Sensitivity: the fixed-coverage operating points and AURC recomputed with the token-F1 rule.

**RAGTruth test half:** V1, V2 and V3-17m, each claim scored against the full source context
(same as calibration); claim-level and response-level ROC-AUC, ECE (10 equal-width bins), Brier,
precision, recall and F1 at support < 0.5, overall and per task (evals/metrics/verifier.py).

Cost: per-stage seconds per item and peak RAM, with the power state of every timing; latency is
quoted only if every timing of that stage is on AC; generation latency is GPU-assisted.

## 5. Output files (exact list)

Written by the final test run; committed after the run except the stage files (local, gitignored):

1. `evals/results/final/test_squad_selective.json` (+ `.done`): every system, alpha points,
   fixed-coverage points, AURC with intervals, frontier, unanswerable behaviour, counts of
   generation failures and absence-only drafts, the thresholds used.
2. `evals/results/final/test_squad_sensitivity_f1.json` (+ `.done`).
3. `evals/results/final/test_ragtruth_verifiers.json` (+ `.done`).
4. `evals/results/final/figures/test_frontier.png`.
5. `evals/results/final/integrity.json` (+ `.done`) and `docs/progress/logs/final-integrity.txt`.
6. `docs/progress/logs/run-final-test-<UTC stamp>.log`.
7. Stage files with sha256 done-markers (local): `evals/cache/stages/test/{retrieval,
   generation_gpu, verify_V1, verify_V2, verify_V3-17m, verify_V4a, verify_V4b}.jsonl` and
   `evals/cache/stages/ragtruth-test/verify_{V1,V2,V3-17m}.jsonl`.

## 6. Integrity check (`evals/runners/final_integrity.py`)

PASS requires all of:
1. every stage file above sealed, and its sha256 equal to its done-marker;
2. input order: SQuAD test stage rows exactly the first 2000 of the frozen test order; RAGTruth
   rows exactly the 225 frozen one-per-source responses;
3. one generation setting for all 2000 generation rows: GENCFG-3 with the digest above; one
   verifier name and version per verifier file, equal to section 2;
4. no threshold change: the sha256 of `evals/frozen/final_thresholds.json` equals the value at the
   top of this file, and every threshold recorded in `test_squad_selective.json` equals the frozen
   one;
5. every output file of section 5 present with a matching done-marker;
6. the test split was run by one run log (`run-final-test-*.log`) at a commit that contains this
   file unchanged.

AC power is reported per stage (rows on AC / battery / unknown). Rows timed off AC do not fail the
check; they make that stage's latency not quotable, and this is stated with the results.

## 7. How the run proceeds

`scripts/run_final_test.ps1` (orchestrator plan `final-test`): pre-flight (clean tree, AC, free
RAM >= 2 GiB, data and model files, Ollama digest); retrieval on test (Docker only for this step);
generation (GENCFG-3); unload; verifiers V1, V2, V3-17m, V4a, V4b on SQuAD test; V1, V2, V3-17m
on RAGTruth test; evaluation; integrity check. Every step is resumable and has a timeout from
measured throughput. Only this script sets GROUNDCHECK_FINAL_TEST_READ=1, without which every
runner refuses the test splits.
