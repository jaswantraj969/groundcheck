# Datasets

Every fact below was read from the official source on 2026-11-24 (rule R2). No dataset file is
committed (R8). `python -m evals.data.download` fetches each file from a pinned URL, resumes
interrupted downloads, and checks the sha256 recorded in `evals/data/manifest.json`
(first download log: docs/progress/logs/download-record.log).

| File | Pinned URL | sha256 | Bytes |
|---|---|---|---|
| RAGTruth response.jsonl | raw.githubusercontent.com/ParticleMedia/RAGTruth/c103204b9ce28d6bbad859304bf30de72b8ed8fe/dataset/response.jsonl | e4c2e4ac24fff676d8984cc61c35d791612fadc58015335d97dd632375e18073 | 21458735 |
| RAGTruth source_info.jsonl | raw.githubusercontent.com/ParticleMedia/RAGTruth/c103204b9ce28d6bbad859304bf30de72b8ed8fe/dataset/source_info.jsonl | 0dffc26ea9f3c1c3d7c7e8336b56ef1646e3cec876edffcca3c9c624d12d578b | 15117971 |
| SQuAD dev-v2.0.json | rajpurkar.github.io/SQuAD-explorer/dataset/dev-v2.0.json (no versioned URL; the sha256 pins it) | 80a5225e94905956a6446d296ca1093975c4d3b3260f1d6c8f68bc2ab77182d8 | 4370528 |

## Splits (IDs only, evals/splits/)

| Split | Unit | Size | Rule |
|---|---|---|---|
| squad_v2/calibration | article | 18 articles, 644 paragraphs, 6168 questions (3169 answerable, 2999 unanswerable) | ADR-0005 |
| squad_v2/test | article | 17 articles, 560 paragraphs, 5705 questions (2759 answerable, 2946 unanswerable) | ADR-0005 |
| ragtruth/cal | source | 225 sources, 1350 responses | ADR-0003 |
| ragtruth/test | source | 225 sources, 1350 responses | ADR-0003 |

Counts from evals/splits/squad_v2/summary.json and docs/progress/logs/cross-split-duplicates.txt.

Cross-split duplicates (checked before any test read; docs/progress/logs/cross-split-duplicates.txt):
SQuAD paragraphs 0 pairs; SQuAD questions 1 exact pair (kept, ADR-0005); RAGTruth sources across
train, cal and test 0 pairs at word 5-gram Jaccard >= 0.8 (4 pairs at >= 0.3, 0 at >= 0.5).

| ID | Dataset | Use | Licence (as stated) | Source |
|---|---|---|---|---|
| D1 | RAGTruth (commit c103204, after release v1.1) | Verifier evaluation | MIT ("MIT License / Copyright (c) 2023 Particle Media", repository LICENSE file, covers `dataset/`) | https://github.com/ParticleMedia/RAGTruth |
| D2 | SQuAD 2.0 dev | End-to-end answer/abstain evaluation | CC BY-SA 4.0 ("distributed under the CC BY-SA 4.0 license", official site) | https://rajpurkar.github.io/SQuAD-explorer/ |
| D3 | The Twelve-Factor App (15 pages; ADR-0015, replaces the Kubernetes documentation subset) | Demo corpus for the app and screenshots | MIT (LICENSE in heroku/12factor) | https://github.com/heroku/12factor |
| D4 | FinanceBench or an owner-reviewed set | Optional | Not checked; not planned | — |

## D1. RAGTruth

- Paper: Cheng Niu, Yuanhao Wu, Juno Zhu, Siliang Xu, KaShun Shum, Randy Zhong, Juntong Song,
  Tong Zhang. "RAGTruth: A Hallucination Corpus for Developing Trustworthy Retrieval-Augmented
  Language Models." ACL 2024 (Long Papers), pages 10862–10878.
  https://aclanthology.org/2024.acl-long.585/ (arXiv:2401.00396).
- Files: `dataset/response.jsonl` (responses with span labels and a `split` field, `train` or
  `test`) and `dataset/source_info.jsonl` (source passages and prompts), joined on `source_id`.
- Releases v1.0 and v1.1 (2024-02-04). The download script pins a commit hash.
- Official splits exist. Row counts per split were taken during the licence check:
  15,090 train and 2,700 test responses; 2,515 train and 450 test sources. These are file
  counts only; no labels were analysed. See ADR-0003 for how GroundCheck splits it.
- Licences of the underlying source material (MS MARCO, CNN/DM, Yelp, recent news): the
  repository does not state them. NOT CONFIRMED. Recorded in docs/limitations.md. GroundCheck
  uses RAGTruth only for evaluation and does not redistribute it.
- Contamination: HHEM-2.1-Open and the LettuceDetect models were trained on RAGTruth train
  (their model cards say so). See ADR-0003.

## D2. SQuAD 2.0

- Paper: Rajpurkar, Jia, Liang. "Know What You Don't Know: Unanswerable Questions for SQuAD."
  ACL 2018.
- File: https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v2.0.json (official test set is
  hidden, so the dev set is the evaluation source).
- The dev file has 35 articles and 11,873 questions, 5,945 marked `is_impossible` (counted during
  the licence check, before any split existed).
- ShareAlike: any redistributed derivative must be CC BY-SA 4.0. GroundCheck commits only
  question and paragraph IDs, never the text.

## D3. Demo corpus

- A fixed subset of the Kubernetes documentation (Markdown) from a pinned commit of
  kubernetes/website, CC BY 4.0. Attribution text used in the app and screenshots:
  "Kubernetes documentation, © The Kubernetes Authors, CC BY 4.0,
  https://github.com/kubernetes/website". Kubernetes is a trademark of The Linux Foundation;
  the demo uses the text only, not the logo.
- Alternative considered: GOV.UK content under the Open Government Licence v3.0. Kept as a
  fallback.

**Superseded by ADR-0015 (2026-12-01):** the demo corpus is The Twelve-Factor App instead.

- Source: https://github.com/heroku/12factor, pinned commit
  5d2c4da9b8886d5284000c273fac40cacc4f31a1 (2026-11-19), the 15 English pages in content/en
  (toc.md excluded). Files, URLs and sha256: backend/src/groundcheck/data/demo_corpus.json.
- Licence: MIT. LICENSE file at that commit: "Copyright (c) 2012 Adam Wiggins" followed by the
  standard MIT grant (checked 2026-12-01 from the repository's LICENSE file and README, which
  says "Released under the MIT License").
- Attribution used in the app and screenshots: "The Twelve-Factor App, by Adam Wiggins and
  contributors, MIT licence, https://github.com/heroku/12factor (commit 5d2c4da)".
- Downloaded by `python -m groundcheck.demo download` into data/demo/ (gitignored); never
  committed (R8).
