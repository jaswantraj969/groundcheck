# ADR-0002: Contribution statement narrowed after the related-work check

Status: Accepted
Date: 2026-11-24

## Context

The brief already says the contribution is not a new detector but a calibrated answer/abstain
policy plus a coverage–error frontier for 3–4 verifiers. The P1 search (docs/related-work.md)
found published work since 2025 that covers calibrated claim filtering for RAG (Feng et al.
2025; CiteGuard, ICML 2026; Rehman and Yeh 2026) and verifier comparison inside a conformal
factuality policy with compute cost (Chen et al. 2026, arXiv:2603.16817).

## Decision

The README and portfolio texts describe GroundCheck as:

> An end-to-end RAG application with a calibrated answer/abstain policy, and a pre-registered,
> CPU-measured comparison of off-the-shelf verifiers (NLI, HHEM-2.1-Open, LettuceDetect) inside
> that policy on SQuAD 2.0 and RAGTruth.

They do not call the policy, the threshold rule or the verifier comparison new. The closest prior
work is cited in the README.

The positioning line "A RAG assistant that knows when not to answer" stays: it describes the
product, not a research claim.

## Consequences

The results section is framed as a measurement on this machine and these datasets, not as a
method contribution.
