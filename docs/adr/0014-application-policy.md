# ADR-0014: Application answer policy and claim labels

Status: Accepted (owner decision, 2026-11-30). Written after the final test read (G1). It changes
no threshold, rule or metric of the evaluation; it decides how the application uses the frozen
results.

## Context

The brief (section 7) asks for a policy target alpha configurable per tenant. The final test
(docs/evaluation/results-tables.md, from evals/results/final/) shows that no deployable system
meets alpha 0.05, 0.10 or 0.20: every deployable system got threshold inf on calibration. A
per-tenant alpha would therefore either answer nothing or promise an error rate that was not
achieved. Claim verifiers did not predict answer correctness on SQuAD 2.0 (43.5-56.9% error at
every fixed-coverage point), while G1 (top rerank score) was the best deployable system.

## Decision

1. **Default policy: G1 at the frozen 20% fixed-coverage threshold** (6.921546936035156, from
   evals/frozen/final_thresholds.json). The application answers when the rerank logit of the top
   retrieved passage is at least the threshold and the draft has at least one claim that is not
   an absence statement; it then delivers every claim. This is exactly the evaluated G1
   (evals/selective.py `g1`). Below the threshold it abstains before generating.
2. **Per-tenant setting: operating point**, one of the frozen 10%, 20% (default) and 50% points.
   It replaces the per-tenant alpha of the brief (the `tenants.alpha` column is dropped). No
   other threshold can be entered.
3. **What the UI states.** For the active point the UI shows the coverage and error measured on
   SQuAD 2.0 test, worded as "24.2% answered, 31.8% of those wrong — measured on SQuAD 2.0 test;
   may differ on your documents" (20% point; numbers from
   backend/src/groundcheck/data/operating_points.json, generated from
   evals/results/final/test_squad_selective.json by `python -m evals.runners.results_tables`).
   The UI never promises an error rate.
4. **Claim labels show faithfulness only.** Each claim is labelled "found in source" or "not
   found in source" (support >= 0.5 or < 0.5), never "supported", "correct" or similar. Claims
   are not dropped by the verifier: dropping was the G2 systems, which did not beat answering
   everything. The UI and README carry the line: "Source support is not the same as correctness:
   on SQuAD 2.0 these checks did not predict whether an answer was right."
5. **Labelling verifier: V3-17m (LettuceDetect tinylettuce-ettin-17m-en)**, the verifier with the
   best calibration on the RAGTruth test half (claim-level ECE 0.0831, ROC-AUC 0.8143;
   evals/results/final/test_ragtruth_verifiers.json) and the cheapest of the PyTorch verifiers.
   Configurable (`GROUNDCHECK_LABEL_VERIFIER`: V3-17m, V1 or none); with none, claims are shown
   as "not checked".
6. **Prompt-injection filter** (R14): passages are still wrapped and neutralised as in GEN-2,
   and sentences that match an instruction-injection pattern are removed from the passages sent
   to the generator and recorded in the trace (backend/src/groundcheck/security/injection.py).
   The evaluated pipeline had no such filter; on the SQuAD test passages it would only matter if
   a passage matched a pattern. Its effect is measured in P10.

## Consequences

- The application's guarantee language is gone; the measured numbers carry their source and
  caveat.
- The admin evaluation page serves the generated tables (backend/src/groundcheck/data/
  results_tables.json), not hand-written numbers.
- Claim verification remains in the product for transparency, at a measured cost, and is
  labelled so it cannot be read as correctness.
