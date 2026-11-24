# Phase 1 report: research check

Date: 2026-11-24

## Status

| Item | Status | Evidence |
|---|---|---|
| Licences and sources of datasets and models | VERIFIED | docs/datasets.md, docs/models.md, docs/progress/logs/sources-check.txt |
| Related work since 2025, every citation opened | VERIFIED, with one entry UNVERIFIED (OpenReview served a bot check) | docs/related-work.md, docs/progress/logs/sources-check.txt (`FAILURES=0 UNVERIFIED=1`) |
| Contribution statement adjusted | VERIFIED | docs/adr/0002-contribution-statement.md |
| Threshold rule fixed before any data read | VERIFIED | docs/adr/0004-threshold-rule.md, backend/tests/unit/test_policy_stats.py |

## Results

Licences (docs/progress/logs/sources-check.txt):
- RAGTruth: MIT. SQuAD 2.0: CC BY-SA 4.0. Kubernetes docs (demo corpus): CC BY 4.0.
- HHEM-2.1-Open: apache-2.0. TinyLettuce 17m/32m/68m and LettuceDetect base: mit.
  nli-deberta-v3-xsmall/small: apache-2.0. bge-small-en-v1.5: mit. ms-marco-MiniLM-L6-v2:
  apache-2.0. None is gated.
- Llama 3.2: Llama 3.2 Community License. Obligations ("Built with Llama", licence copy, notice)
  are met by NOTICE and the README.

Related work: work published since 2025 already covers calibrated claim filtering for RAG
(Feng et al., SIGIR 2025; CiteGuard, ICML 2026; Rehman and Yeh 2026) and comparing verifiers
inside a conformal factuality policy with compute cost (Chen et al. 2026, arXiv:2603.16817).
None of the pages found places HHEM or LettuceDetect inside a calibrated selective policy, or
uses SQuAD 2.0 for it.

## Problems found and decisions

1. **The contribution is narrower than "new".** ADR-0002: GroundCheck is described as an
   end-to-end application plus a pre-registered, CPU-measured comparison of off-the-shelf
   verifiers inside one policy. It does not call the policy or the comparison new.
2. **Contamination.** HHEM-2.1-Open and LettuceDetect were trained on RAGTruth train. ADR-0003:
   RAGTruth calibration and test both come from the official test split (450 sources), split by
   source and stratified by task. RAGTruth train is not used to measure any verifier.
3. **Threshold rule.** The first implementation (fixed-sequence walk from the strictest
   threshold) failed its known-answer test: it can never answer anything. ADR-0004 replaces it
   with Clopper-Pearson plus a Bonferroni correction over 20 coverage levels. Consequence: a
   coverage level needs at least 117 answered questions with no errors to pass at alpha = 0.05,
   so the calibration split must be large enough.
4. **Disclosure (R3).** The licence-check agent downloaded the RAGTruth and SQuAD files and
   counted rows per split (counts only, no labels analysed, before any split existed). Those
   copies were deleted. Recorded in ADR-0003 and docs/datasets.md.

## Deviations

ADR-0002 (contribution statement), ADR-0003 (RAGTruth splits from the official test split),
ADR-0004 (threshold rule).

## Next

P2: download scripts with pinned revisions and checksums; build the SQuAD and RAGTruth splits;
cross-split duplicate check before any test read; sample size for SQuAD set with ADR-0004's
minimum in mind.
