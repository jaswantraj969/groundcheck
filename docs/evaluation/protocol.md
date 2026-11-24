# Evaluation protocol (draft, grows until it is frozen in P8)

Status: DRAFT. The frozen version is docs/evaluation/final-test-protocol.md (P8), committed before
the test split is read. Nothing here has been changed after any test data was read; no test data
has been read.

## 1. Data and splits

- SQuAD 2.0 dev, article-grouped calibration/test split with a seeded question order
  (ADR-0005, evals/splits/squad_v2/). Sample size N per split: to be fixed after the P4 cost
  measurement.
- RAGTruth official test split, divided by source into cal/test, stratified by task (ADR-0003,
  evals/splits/ragtruth/).

## 2. Retrieval metrics (answerable questions only)

Corpus of a split: every paragraph of its articles, ingested into its own tenant, one section per
paragraph, chunked at most 200 words (chunker version 1). A chunk is **relevant** to a question
when it belongs to the question's gold paragraph and contains the character offset where at least
one gold answer starts (`evals/data/squad.py relevant_chunks`). Questions with no relevant chunk
are excluded and counted.

- recall@k = share of scored questions with at least one relevant chunk in the top k
  (k = 1, 3, 5, 10).
- MRR@10 = mean over scored questions of 1 / rank of the first relevant chunk within the top 10,
  0 if none.

Rankers: dense (bge-small-en-v1.5 cosine, pgvector), lexical (Postgres full-text, OR of English
lexemes, ts_rank_cd), hybrid (RRF, k = 60, top 50 of each), hybrid + rerank
(ms-marco-MiniLM-L6-v2 on the top 20 fused).

## 3. Threshold selection

ADR-0004: Clopper-Pearson with a Bonferroni correction over 20 coverage levels; delta = 0.05;
alpha in {0.05, 0.10}.

## 4. To be completed

Selective-answering metrics, error definition, verifier metrics, systems, bootstrap rule,
robustness tests and output files are added in P4 to P6 and frozen in P8.
