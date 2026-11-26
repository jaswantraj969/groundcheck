# Evaluation protocol (draft; frozen as docs/evaluation/final-test-protocol.md in P8)

Status: DRAFT, written before any calibration result of the full run and before any test read.
No test data has been read. Changes before the freeze are recorded in ADRs.

## 1. Data and splits

| Data | Part used | Size | Rule |
|---|---|---|---|
| SQuAD 2.0 dev | calibration / test, split by article | first N = 2000 questions of each frozen order | ADR-0005, ADR-0007 |
| RAGTruth official test split | ragtruth-cal / ragtruth-test, split by source, stratified by task | one response per source: 225 each | ADR-0003, ADR-0007 |

Splits: evals/splits/. Cross-split duplicates checked before any test read
(docs/progress/logs/cross-split-duplicates.txt).

## 2. Pipeline and versions

Retrieval version 1: bge-small-en-v1.5 (pgvector cosine) and Postgres full-text (ts_rank_cd, OR of
English lexemes; not BM25), RRF k = 60 over the top 50 of each, rerank of the top 20 with
ms-marco-MiniLM-L6-v2, top 5 passed to the generator. Chunker version 1, at most 200 words.
Generator: llama3.2:3b (digest a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72),
prompt GEN-1, generation settings GENCFG-2: temperature 0, seed 42, num_ctx 4096, num_predict 256,
one fresh model load per request, 100% in VRAM, 60 s request timeout with up to 2 retries after an
Ollama restart (ADR-0006, ADR-0010). A request that still fails is a generation failure: an
abstention for every system, counted and reported. Claim splitter CS-1.
Verifiers (pinned revisions in docs/models.md): V1 nli-deberta-v3-xsmall (windowed, version 2),
V2 HHEM-2.1-Open (version 1, no remote code), V3 TinyLettuce, size chosen on ragtruth-cal by the
ADR-0007 rule. V4 dropped (ADR-0007).

## 3. Metrics

### Retrieval (answerable questions only)
A chunk is relevant when it belongs to the question's gold paragraph and contains the start of a
gold answer. recall@k (k = 1, 3, 5, 10) = share of scored questions with a relevant chunk in the
top k. MRR@10 = mean of 1 / rank of the first relevant chunk in the top 10, else 0.

### Verifier quality (RAGTruth)
Claims are the CS-1 sentences of a response; a claim is hallucinated when it overlaps an
annotated span. Each verifier scores (full source context, claim). Claim level: precision,
recall and F1 of hallucination detection at support < 0.5, ROC-AUC (Mann-Whitney, ties one
half), Brier and ECE (10 equal-width bins) of support as P(supported). Response level: a response
is hallucinated when it has any span; its score is its lowest claim support; same metrics.
Reported overall and per task. Code: evals/metrics/verifier.py.

### Selective answering (SQuAD, headline)
Error (ADR-0008): an answered question is wrong when it is unanswerable or when no gold answer
occurs (SQuAD normalisation, word boundaries) in the delivered claims.
- coverage = answered / N;
- selective error = wrong / answered;
- abstention rate on unanswerable questions = unanswerable not answered / unanswerable;
- wrong-answer rate on unanswerable questions = unanswerable answered / unanswerable.

Systems: G0, G1, G2-V1, G2-V2, G2-V3, G3 (ADR-0008). G3 is chosen on calibration only.

### Threshold selection (ADR-0004)
For alpha in {0.05, 0.10}, delta = 0.05: Clopper-Pearson upper bound at confidence
1 - delta / 20 over 20 coverage levels (5% to 100%); the passing level with the most answered
questions is chosen; none passing means abstain on everything. Errors may depend on the
threshold (G2 and G3 drop claims below it). Code: backend/src/groundcheck/policy/selection.py.

### Intervals on test
Selective error: exact two-sided 95% Clopper-Pearson interval. Coverage: 95% percentile interval
from a bootstrap that resamples SQuAD articles (B = 2000, seed 20261124;
evals/metrics/bootstrap.py).

### Cost
Per-question seconds per stage and peak RAM, with the power state of every timing. Latency is
quoted only from AC-only runs and labelled GPU-assisted for generation.

## 4. Still to add before the freeze (P7/P8)

Robustness tests (prompt injection, cross-tenant leak), the exact list of output files, the
thresholds chosen on calibration, and the integrity check.
