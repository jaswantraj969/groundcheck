# Datasets

Every fact below was read from the official source on 2026-11-24 (rule R2). No dataset file is
committed (R8). Download scripts pin the revision and check sha256 (added in P2).

| ID | Dataset | Use | Licence (as stated) | Source |
|---|---|---|---|---|
| D1 | RAGTruth v1.1 | Verifier evaluation | MIT ("MIT License / Copyright (c) 2023 Particle Media", repository LICENSE file, covers `dataset/`) | https://github.com/ParticleMedia/RAGTruth |
| D2 | SQuAD 2.0 dev | End-to-end answer/abstain evaluation | CC BY-SA 4.0 ("distributed under the CC BY-SA 4.0 license", official site) | https://rajpurkar.github.io/SQuAD-explorer/ |
| D3 | Kubernetes documentation (subset) | Demo corpus for the app and screenshots | CC BY 4.0 ("Documentation Distributed under CC BY 4.0", kubernetes.io footer; LICENSE in kubernetes/website) | https://github.com/kubernetes/website |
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
