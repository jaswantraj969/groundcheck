# Case study: GroundCheck

Research prototype evaluated on public datasets. Not validated for production use.

## The question

Retrieval-augmented assistants answer from documents, but they also answer when the documents
do not contain the answer. The plan was to check every claim of a draft answer against the
passages it cites, and to abstain often enough that the error rate among the answers given stays
below a target chosen by the client, with a statistical guarantee.

## What I built

- **Retrieval**: pgvector plus Postgres full-text search, fused by reciprocal rank, reranked by a
  small cross-encoder; top 5 passages.
- **Cited generation**: llama3.2:3b (4-bit, Ollama) answers in JSON, one citation per claim;
  retrieved text is treated as data, never as instructions.
- **Claim checking**: five verifiers, from a hallucination detector with 16.9M parameters to a
  question-aware NLI model and an in-domain reader.
- **Answer/abstain policy**: thresholds chosen on calibration data with a Clopper-Pearson bound
  and a Bonferroni correction.
- **Application**: FastAPI and React; workspaces isolated by Postgres row-level security;
  roles, rate limits, upload checks, traces per question, feedback, audit log; Docker Compose;
  a Playwright end-to-end test.
- **Evaluation discipline**: the protocol, systems and thresholds were committed before the test
  split was read; the test split was read once, by one script, and an integrity check passed.

## What the test showed

On 2000 SQuAD 2.0 test questions, 1002 of them unanswerable
([results tables](../evaluation/results-tables.md)):

- The detectors work on their own benchmark: claim-level ROC-AUC 0.8027 (HHEM-2.1-Open) and
  0.8143 (LettuceDetect 17m) on the RAGTruth test half.
- They did not predict answer correctness: every verifier-based system had between 43.5% and
  56.9% error at every coverage point, against 53.1% for answering everything. The reason is in
  the data: 839 of the 970 wrong answers of the answer-everything system answer an unanswerable
  question, with a claim that is supported by a relevant-looking passage.
- Retrieval confidence did better than every verifier: at its frozen 20% point it answered 24.2%
  of questions with 31.8% error, and its AURC was 0.3509 against 0.4626 to 0.4860 for the
  verifier-based systems.
- No deployable system met an error target of 5%, 10% or 20%. Only a reader trained on SQuAD 2.0
  itself (an in-domain upper bound, not used in the product) reached 13.5% error at 26.4%
  coverage.

## What changed because of it

The product no longer promises an error rate. It runs retrieval-confidence abstention at a frozen
operating point and shows what was measured for it: "24.2% answered, 31.8% of those wrong —
measured on SQuAD 2.0 test; may differ on your documents". Claim labels remain, worded as "found
in source" or "not found in source", with the note that source support is not correctness.

On the demo documents the thresholds turned out to sit high: the default point goes on to
generate for 1 of 11 covered, author-drafted questions, the 50% point for 7 of 11. This is
recorded as a limitation rather than tuned away, because the thresholds were fixed before the
test. The demo workspace therefore runs at the frozen 50% point, with its own measured banner
(54.0% answered, 42.9% of those wrong on SQuAD 2.0 test); the product default stays at 20%.

## Security results

- Cross-tenant leak test: 0 leaks in 304 attempts.
- Prompt injection (20 author-drafted attacks): 6 succeeded with no defences, 0 with the
  hardened prompt, 0 with the prompt and the injection screen.
- Dependency audits clean after one fix; no secrets in the history.

## Limitations

One answer-correctness dataset, one small generator, a small injection test, and thresholds
calibrated on SQuAD 2.0. The full list, with sources:
[docs/limitations.md](../limitations.md).

## What I would do next

Evaluate on documents closer to real use, with independently labelled questions; calibrate the
operating point per document collection; and test answerability models that do not depend on
SQuAD training data.
