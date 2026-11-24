# ADR-0003: RAGTruth calibration and test come from the official test split

Status: Accepted
Date: 2026-11-24

## Context

The brief asks for verifier metrics on RAGTruth train/calibration data, with the test split read
once at G1, and says to use official splits if they exist. RAGTruth has an official
`train`/`test` field. The licence check found that two of the three verifiers were trained on
RAGTruth train: the HHEM-2.1-Open card and the LettuceDetect cards say so. Any calibration or
development numbers measured on RAGTruth train would flatter those two verifiers and could not
be compared with V1 (NLI, never trained on RAGTruth).

## Decision

- RAGTruth `train` is not used to measure or calibrate any verifier.
- The official `test` split (450 sources, 2,700 responses) is divided by `source_id` into
  `ragtruth-cal` and `ragtruth-test`, 50/50 by source, seeded and stratified by task type
  (QA, Summary, Data2txt). All responses to one source stay in one part.
- `ragtruth-cal` is used in P5 and P6 for verifier metrics and score calibration.
- `ragtruth-test` is read once, at G1.
- The split IDs are committed; the text is not.

## Consequences

- Verifier metrics rest on 225 sources per side rather than thousands. Intervals will be wider;
  they are reported.
- The published LettuceDetect and HHEM numbers are on the whole official test split, so they are
  not directly comparable with ours on half of it.
- Disclosure (R3): during the licence check on 2026-11-24, the downloaded files were opened only
  to count rows per split and per task. No labels were analysed and no split existed yet. Those
  copies were deleted; P2 downloads a pinned copy afresh.
