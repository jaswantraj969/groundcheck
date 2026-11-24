# Phase 2 report: data

Date: 2026-11-24

## Status

| Item | Status | Evidence |
|---|---|---|
| Download script with pinned URLs, resume and sha256 | VERIFIED | evals/data/download.py, evals/data/manifest.json, docs/progress/logs/download-record.log |
| SQuAD 2.0 splits by article, seeded question order | VERIFIED | evals/splits/squad_v2/, docs/adr/0005-squad-splits.md |
| RAGTruth cal/test from the official test split, by source | VERIFIED | evals/splits/ragtruth/, docs/adr/0003-ragtruth-splits.md |
| Cross-split duplicate check before any test read | VERIFIED | docs/progress/logs/cross-split-duplicates.txt, evals/splits/duplicates.json |
| docs/datasets.md with licences, checksums and split sizes | VERIFIED | docs/datasets.md |
| Demo corpus (Kubernetes docs subset) download | NOT STARTED | Planned with ingestion (P3/P7) |
| SQuAD sample size N | NOT STARTED | Set after the P4 cost measurement, before any test read (ADR-0005) |

## Commits

- 77ce565 fix: anchor data/ and models/ in .gitignore; add the evals/data modules
- d161a8a data: freeze SQuAD 2.0 and RAGTruth splits (IDs only) and check cross-split duplicates

## Results

From evals/splits/squad_v2/summary.json and docs/progress/logs/cross-split-duplicates.txt:

| Split | Articles / sources | Paragraphs | Questions / responses |
|---|---|---|---|
| SQuAD calibration | 18 articles | 644 | 6168 (3169 answerable, 2999 unanswerable) |
| SQuAD test | 17 articles | 560 | 5705 (2759 answerable, 2946 unanswerable) |
| RAGTruth cal | 225 sources | — | 1350 responses |
| RAGTruth test | 225 sources | — | 1350 responses |

Duplicates across splits:
- SQuAD paragraphs: 0 pairs at word 5-gram Jaccard >= 0.8, exact included.
- SQuAD questions: 1 exact pair. "What is the population of Los Angeles?" appears in
  Southern_California (calibration) and Fresno,_California (test). Kept, because each split has
  its own retrieval pool.
- RAGTruth sources across train, cal and test: 0 pairs at >= 0.8. Sensitivity: 0 at >= 0.5 and
  4 at >= 0.3 (Jaccard 0.4286, 0.4304, 0.4179, 0.3171), so the check does find partial overlap.

## Problems found and fixed

- **Files missing from a commit.** The `.gitignore` pattern `data/` also matched `evals/data/`.
  Commit 6b34a25 therefore holds split tests without the modules they import, so it fails on a
  clean checkout. Fixed in 77ce565 (patterns anchored to the root). The same ignore had hidden
  those files from ruff, which skips ignored files; the pre-commit hook found 5 lint errors once
  they were tracked, and they were fixed. The P12 fresh-clone check is the guard against this
  class of error.
- After the lint fixes the splits were rebuilt and compared with the committed ones: all IDs and
  counts identical; only a label string in the RAGTruth files changed.

## Deviations

ADR-0005 (SQuAD sample order; N set after P4). ADR-0003 applies to RAGTruth.

## Disclosure

Split building read SQuAD paragraph and question text and the `is_impossible` flag (for counts),
and RAGTruth source text, task type and split field. No labels, answers or model outputs were
examined. The test splits have not been run through any system.

## Next

P3: ingestion and hybrid retrieval (pgvector plus Postgres full-text), retrieval metrics on the
SQuAD calibration split only.
