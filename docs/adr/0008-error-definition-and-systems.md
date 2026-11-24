# ADR-0008: Error definition, systems and G3 selection rule

Status: Accepted (to be copied into the frozen protocol)
Date: 2026-11-25. Before any calibration result exists and before any test read.

## Error definition

An answered SQuAD 2.0 question is **wrong** when the question is unanswerable, or when no gold
answer occurs in the delivered text after the official SQuAD normalisation, matched on word
boundaries (evals/selective.py). The delivered text is the claims the system keeps.

**Deviation from the brief.** The brief counts an answer as wrong also when it "contains an
unsupported claim". SQuAD has no claim-level labels, and drafting such labels myself would not be
independent. So on SQuAD, an answer that contains the gold answer plus an extra unsupported claim
counts as correct. Claim-level support is measured separately on RAGTruth, which has human span
labels. This is stated in docs/limitations.md and next to every SQuAD result.

## Systems

- **G0** always answers when the draft has a claim; delivers all claims.
- **G1** answers when the rerank logit of the top retrieved chunk is at or above t.
- **G2-x** keeps claims whose support from verifier x is at or above t; abstains when none
  remain. One threshold serves for dropping claims and for abstaining; the answer score is the
  highest claim support. (The brief's two thresholds collapse to one: a separate answer-score
  threshold would add a second tuning knob and a second multiple-testing dimension.)
- **G3** one of five pre-registered combinations (evals/selective.py COMBINATIONS):
  mean(V2,V3), mean(V1,V2,V3), min(V2,V3), V2*sigmoid(rerank), V3*sigmoid(rerank).
  The one with the highest calibration coverage at alpha = 0.10 is chosen (ties: coverage at
  alpha = 0.05, then the listed order). Only that one is run on test.

A draft with no claims (the generator's own "not in the passages") is an abstention for every
system.

## Consequences

- G0 has one operating point, not a curve.
- Results on SQuAD measure answer correctness and abstention, not full claim faithfulness.
