# Related work

Checked on 2026-11-24. Each entry was opened at the URL given; title, authors and date are as
shown on that page. Entries marked UNVERIFIED could not be opened.

## What this project builds on

**Claim-level conformal filtering.** Mohri and Hashimoto, "Language Models with Conformal
Factuality Guarantees", ICML 2024 (arXiv:2402.10978, https://arxiv.org/abs/2402.10978), split an
output into sub-claims, score them, and drop claims below a conformally chosen threshold.
GroundCheck's "drop unsupported claims" step follows the same pattern.

**Risk control and selective answering.**
- Angelopoulos, Bates, Candès, Jordan, Lei, "Learn then Test: Calibrating Predictive Algorithms
  to Achieve Risk Control" (arXiv:2110.01052, https://arxiv.org/abs/2110.01052). GroundCheck's
  threshold rule is a fixed-sequence test in this framework with a Clopper–Pearson bound.
- Angelopoulos, Bates, Fisch, Lei, Schuster, "Conformal Risk Control", ICLR 2024
  (arXiv:2208.02814, https://arxiv.org/abs/2208.02814).
- Quach et al., "Conformal Language Modeling", ICLR 2024 (arXiv:2306.10193,
  https://arxiv.org/abs/2306.10193).
- Kamath, Jia, Liang, "Selective Question Answering under Domain Shift", ACL 2020
  (https://aclanthology.org/2020.acl-main.503).
- Abbasi Yadkori et al., "Mitigating LLM Hallucinations via Conformal Abstention", 2024
  (arXiv:2405.01563, https://arxiv.org/abs/2405.01563).
- Cherian, Gibbs, Candès, "Large language model validity via enhanced conformal prediction
  methods", NeurIPS 2024 (arXiv:2406.09714, https://arxiv.org/abs/2406.09714).

**Conformal methods for RAG.** Li, Park, Lee, Bastani, "TRAQ", NAACL 2024
(https://aclanthology.org/2024.naacl-long.210); Kang et al., "C-RAG: Certified Generation Risks
for Retrieval-Augmented Language Models", ICML 2024 (arXiv:2402.03181,
https://arxiv.org/abs/2402.03181).

**Claim decomposition and detectors.** FActScore (Min et al., EMNLP 2023,
https://aclanthology.org/2023.emnlp-main.741); SelfCheckGPT (Manakul, Liusie, Gales, EMNLP 2023,
https://aclanthology.org/2023.emnlp-main.557); RAGTruth (Niu et al., ACL 2024,
https://aclanthology.org/2024.acl-long.585/); HHEM-2.1-Open (model card only, no paper,
https://huggingface.co/vectara/hallucination_evaluation_model); LettuceDetect (Kovács and
Recski, 2025, arXiv:2502.17125, https://arxiv.org/abs/2502.17125). Ragas
(https://github.com/explodinggradients/ragas) computes faithfulness as supported claims over all
claims and offers an HHEM-based variant; it scores answers but does not choose an abstention
threshold with a guarantee.

## Work since 2025 that overlaps directly

| Work | What it does | Overlap with GroundCheck |
|---|---|---|
| Feng, Sui, Hou, Cresswell, Wu, "Response Quality Assessment for Retrieval-Augmented Generation via Conditional Conformal Factuality", SIGIR 2025 short paper (arXiv:2506.20978) | Conformal sub-claim filtering for RAG using retrieval signals | Claim filtering for RAG with a guarantee |
| Chen, Yin, Chikodikar, Vinayak, "On the Scoring Functions for RAG-based Conformal Factuality", ICML 2025 workshop (https://openreview.net/forum?id=BYVo4s8AcE) — UNVERIFIED: the page returned only a browser check | Compares scoring functions inside RAG conformal factuality | Comparing scorers inside the policy |
| Chen, Chen, Chikodikar, Yin, Vinayak, "Is Conformal Factuality for RAG-based LLMs Robust? Novel Metrics and Systematic Insights", 2026 (arXiv:2603.16817) | Reliability and usefulness of conformal factuality for RAG; informativeness-aware metrics; lightweight entailment verifiers | Closest prior work: verifier comparison inside a conformal policy, with cost |
| Rehman and Yeh, "Conformal Factuality Control for Multi-Hop Retrieval-Augmented Generation", 2026 (arXiv:2609.38222) | Split-conformal claim filtering on HotpotQA, NQ, TriviaQA | Claim filtering; empty outputs act as abstentions |
| Rehman and Yeh, "Adaptive Retrieval, Selective Answers: Evaluating Conformal Factuality in Agentic RAG", 2026 (arXiv:2610.34872) | The same in agentic RAG | Same |
| Jiang, "CiteGuard: Conformal False-Discovery Control for Faithful Retrieval-Augmented Generation", ICML 2026, PMLR 306:52157–52187 (https://proceedings.mlr.press/v306/jiang26f.html) | Sentence-level factuality as multiple testing; conformal calibration with FDR control | Claim-level keep/drop with a risk budget, with citations |
| Sinha, "The Semantic Illusion: Certified Limits of Embedding-Based Hallucination Detection in RAG Systems", 2025 (arXiv:2512.15068) | Conformal guardrails around several detectors, including on RAGTruth | Cross-detector comparison under a conformal constraint |
| Jia et al., "BalanceRAG: Joint Risk Calibration for Cascaded Retrieval-Augmented Generation", 2026 (arXiv:2605.20084) | Bounds the error rate of a cascade with abstention | Question-level selective risk for RAG |
| Badshah, Emami, Sajjad, "Judge, Retrieve, or Abstain", COLM 2026 (arXiv:2608.17994) | Calibrated thresholds keep FDR of accepted judge verdicts below a level | Same statistical tool, different target |
| Wang, Fan, Wang, "SAFER: Risk-Constrained Sample-then-Filter in Large Language Models", 2025 (arXiv:2510.10193) | Calibrated sampling budget, then conformal filtering | Risk-controlled filtering |
| Wagner, "Two Axes of LLM Abstention: Answer Correctness and Question Answerability", 2026 (arXiv:2607.08456) | Separates correctness from answerability in a calibrated abstention policy | Relevant to SQuAD 2.0 unanswerable questions |
| Goswami and Kurra, "HALT-RAG", 2025 (arXiv:2509.07475) | Calibrated NLI ensemble with abstention, on HaluEval | Smaller overlap |
| Chakraborty et al., "Principled Context Engineering for RAG", ECIR 2026 (arXiv:2511.17908) | Conformal filtering of retrieved context | Smaller overlap (filters context, not claims) |

## What GroundCheck does and does not claim

It does not claim as new: claim-level conformal filtering for RAG; abstention with a
finite-sample bound on selective risk; comparing verifiers inside such a policy; or the finding
that strict targets produce empty answers. All of these appear above.

What it offers is narrower (ADR-0002):
1. A pre-registered, CPU-measured comparison of specific off-the-shelf verifiers (an NLI
   cross-encoder, HHEM-2.1-Open, LettuceDetect, optionally an LLM judge) inside one fixed
   answer/abstain policy, reporting coverage at fixed α together with latency and RAM. In the
   search above, no paper placed HHEM or LettuceDetect inside a calibrated selective policy.
2. Question-level selective risk combined with claim dropping in one pipeline, evaluated on
   SQuAD 2.0 dev, whose unanswerable questions give a direct abstention test.
3. A working multi-tenant application around the policy, with the evaluation reproducible from
   the repository.
