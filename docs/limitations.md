# Limitations

Recorded as they are found (R13). Each entry says where it came from.

- The development machine has 16 GB of RAM shared with the desktop, and about 2.5 GiB was free
  when work started (docs/progress/ENVIRONMENT.md). Model choices are limited by free RAM, not
  only by total RAM.
- RAGTruth's underlying sources (MS MARCO, CNN/DM, Yelp, recent news) carry licences the
  RAGTruth repository does not state (docs/datasets.md). The data is used for evaluation only
  and is not redistributed.
- HHEM-2.1-Open and LettuceDetect were trained on RAGTruth train. GroundCheck therefore measures
  them only on the official RAGTruth test split (ADR-0003), which leaves 450 sources for
  calibration and test together.
- The reranker's training data (MS MARCO) has terms that were not checked (docs/models.md).
- The claim splitter (CS-1) is rule-based: it splits at sentence ends and semicolons, not into
  semantic atomic facts. A sentence ending in a one-letter word ("plan B.") is not split, because
  that pattern is treated as an initial (backend/tests/unit/test_claims.py).
- PDF pages without a text layer are reported but not OCR'd.
- The keyword arm of hybrid retrieval is Postgres full-text ranking (`ts_rank_cd` over an OR of
  English lexemes), not BM25. It is not called BM25 anywhere in this project.
- SQuAD retrieval is easier than retrieval over real enterprise documents: SQuAD questions were
  written by annotators looking at the paragraph, so they share its wording. The retrieval
  figures (evals/results/retrieval_squad_calibration.json) should not be read as what to expect
  on a client's documents.
- Generation runs with GPU offload on an RTX 3050 6 GB laptop GPU (ADR-0006). Latency figures are
  GPU-assisted; a CPU-only machine would be slower.
- On SQuAD, an answer counts as wrong only when it misses every gold answer or answers an
  unanswerable question. An answer that contains the gold answer plus an unsupported extra claim
  counts as correct, because SQuAD has no claim labels (ADR-0008). Claim support is measured on
  RAGTruth instead.
- RAGTruth verifier metrics use one response per source (225 per part), not every response,
  for run time (ADR-0007).
- LettuceDetect is run one claim at a time, the same way as the other verifiers, not on whole
  responses, so its numbers are not comparable with its published RAGTruth results.
- The NLI verifier scores long evidence in 300-word windows and takes the best window; it was
  trained on single sentences, and its support scores are poorly calibrated on long contexts
  (feasibility run: Brier 0.784 on 170 RAGTruth claims,
  evals/results/dev/verifiers_ragtruth_cal_first20.json).
- Ollama 0.40.15 reuses cached prompt prefixes between requests and offers no way to switch
  that off; the reuse changes some replies. Generation therefore loads the model afresh for every
  request (ADR-0010), which makes replies reproducible (30/30 checked) but costs about 7.5 s per
  question. A deployed app would normally not do this, so app replies can differ slightly from
  the evaluated ones.
- Generation output is capped at 256 tokens. Replies cut by the cap, and requests that fail after
  two retries, count as abstentions and are reported separately.
- RAGTruth verifier metrics use the pre-registered one-response-per-source subsample (225). A
  partial full-set file (851 of 1350 responses, V3-17m only) exists from a run that used the
  wrong file; it is not reported (ADR-0011).
- V4b (deepset/roberta-base-squad2) was trained on SQuAD 2.0. It is an in-domain upper bound and
  will not transfer to real documents. Its card reports evaluation on the SQuAD 2.0 dev set but
  does not name its training split, so that dev was excluded is not explicitly confirmed.

## From the final test (2026-11-30; docs/evaluation/results-tables.md)

- The claim verifiers do not predict answer correctness on SQuAD 2.0. HHEM-2.1-Open and
  LettuceDetect 17m reach claim-level ROC-AUC 0.8027 and 0.8143 on the RAGTruth test half, yet
  every verifier-based system has 43.5-56.9% error at every fixed-coverage point on SQuAD 2.0
  test (G0: 53.1%). Most errors are answers to unanswerable questions (839 of G0's 970 wrong
  answers), which support checking does not detect. Claim verification is not, on this evidence,
  a way to decide whether to answer.
- No deployable system meets an error target of 5%, 10% or 20% under the ADR-0004 rule: all got
  threshold inf on calibration and answered nothing on test. The application therefore does not
  offer an error guarantee; it runs at a fixed-coverage operating point and shows the error
  measured for it.
- Measured coverage and error are specific to the data they were measured on. Thresholds frozen
  at 10%, 20% and 50% calibration coverage gave different coverage on test (G1: 12.9% and 24.2%
  at the 10% and 20% points; 8 of 21 points drifted outside their interval), and G1's error was
  lower on test than on calibration (27.1% against 35.5% at the 10% point). On a client's
  documents both will differ again.
- The only strong system, G2-V4b, uses a reader trained on SQuAD 2.0 itself. It is reported as an
  in-domain upper bound and is not used by the application.
- One generator (llama3.2:3b, 4-bit), one answer-correctness dataset (SQuAD 2.0, 17 test
  articles) and one hallucination dataset (RAGTruth, 225 test responses, one per source).
  Per-task RAGTruth figures rest on 395-669 claims each.
- The test split has been read. Any further design change cannot be evaluated on it without
  reusing it; new held-out data would be needed.

## From the application (P7, 2026-12-01)

- The frozen operating points were calibrated on SQuAD 2.0, whose questions reuse the wording of
  their paragraphs. On the demo corpus (The Twelve-Factor App) retrieval finds the right page
  for each of 11 author-drafted, covered questions, but their top rerank scores are lower
  (1.389-8.741): the default 20% point goes on to generate for 1 of the 11, the 50% point for 7
  of 11, and no point for the 3 off-topic questions (docs/progress/logs/demo-corpus-scores.txt;
  questions not independently labelled, no error rate measured). On other documents the
  default point may therefore abstain far more often than the 24.2% coverage measured on SQuAD
  2.0 test suggests. The thresholds are not re-tuned (ADR-0014); an admin can choose the 50%
  point.
- Claim labels ("found in source") come from LettuceDetect 17m and describe faithfulness to the
  cited passage only; on SQuAD 2.0 such checks did not predict correctness.
- The injection screen is a pattern filter (security/injection.py); it removes matching
  sentences from passages and can miss rephrased instructions or remove an ordinary sentence
  that matches a pattern (measured in P10).

## From the security review (P10, 2026-12-01; docs/security-review.md)

- Prompt injection was tested with 20 author-drafted attacks on llama3.2:3b only: 6 succeeded
  with no defences and 0 with the GEN-2 prompt, with or without the screen
  (evals/results/security/injection.json). The screen flagged 9 of the 20; rephrased attacks
  can pass it. This is a small test, not a robustness guarantee.
- Traces keep questions and answers without an expiry date.
- The login lookup function can return any user's Argon2 password hash to the application
  database role (needed because login happens before the tenant is known).
