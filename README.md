# GroundCheck

A RAG assistant that knows when not to answer.

**Research prototype evaluated on public datasets. Not validated for production use.**

GroundCheck answers questions over a document collection with an inline citation for every
claim, and abstains (hands the question to a person) when retrieval is not confident enough.
It was designed to keep the error rate of the answers it gives below a target the client
chooses. On the public benchmarks below, no deployable configuration could promise that, so the
application runs at a fixed-coverage operating point and shows the error measured for it, not a
guaranteed one: by default "24.2% answered, 31.8% of those wrong — measured on SQuAD 2.0 test;
may differ on your documents" (ADR-0014). Each claim is labelled "found in source" or "not found
in source" by a faithfulness checker.

Source support is not the same as correctness: on SQuAD 2.0 these checks did not predict whether
an answer was right.

## Results

Pre-registered protocol: [docs/evaluation/final-test-protocol.md](docs/evaluation/final-test-protocol.md)
(frozen in commit 977bdfd before the test split was read). The test split was read once, by one
script; the integrity check passed (`evals/results/final/integrity.json`). All tables, with
intervals: [docs/evaluation/results-tables.md](docs/evaluation/results-tables.md), generated from
`evals/results/final/`.

Setup: SQuAD 2.0 dev, test split of 17 articles, 2000 questions (998 answerable, 1002
unanswerable); hybrid retrieval of the top 5 passages; llama3.2:3b (4-bit) as the generator; an
answer is wrong when it contains no gold answer or answers an unanswerable question. Error below
is selective error (wrong / answered) with an exact 95% interval; coverage is the share of
questions answered.

**1. Hallucination detectors that work on RAGTruth are near-random for answer correctness on
SQuAD 2.0.** HHEM-2.1-Open (V2) and LettuceDetect tinylettuce-ettin-17m (V3-17m) reach
claim-level ROC-AUC 0.8027 and 0.8143 on the RAGTruth test half
(`evals/results/final/test_ragtruth_verifiers.json`). Used to decide which answers to give on
SQuAD 2.0, every verifier-based system (G2-V1, G2-V2, G2-V3-17m, G2-V4a, G3) has error between
43.5% and 56.9% at every fixed-coverage point; answering everything (G0) gives 53.1%. The
detectors check whether a claim is supported by the passages, but most errors are answers to
unanswerable questions, built from passages that look relevant: 839 of G0's 970 wrong answers on
test answer an unanswerable question (`evals/results/final/test_squad_selective.json`).

| System | Coverage | Error [95% CI] | Coverage | Error [95% CI] | AURC [95% CI] |
|---|---|---|---|---|---|
| G0: answer whenever there is a claim | 91.4% | 53.1% [50.7, 55.4] | | | 0.4850 |
| G1: top rerank score | 12.9% | 27.1% [21.8, 33.0] | 24.2% | 31.8% [27.7, 36.2] | 0.3509 [0.3118, 0.3964] |
| G2-V1: NLI (deberta-v3-xsmall) | 9.6% | 48.7% [41.4, 56.0] | 17.4% | 46.8% [41.5, 52.2] | 0.4637 [0.4141, 0.5245] |
| G2-V2: HHEM-2.1-Open | 8.6% | 53.5% [45.7, 61.1] | 20.3% | 50.9% [45.9, 55.8] | 0.4638 [0.4149, 0.5241] |
| G2-V3-17m: LettuceDetect 17m | 8.7% | 56.9% [49.2, 64.4] | 19.9% | 51.6% [46.6, 56.7] | 0.4860 [0.4419, 0.5366] |
| G2-V4a: question-aware NLI | 7.3% | 43.5% [35.4, 52.0] | 16.8% | 48.2% [42.8, 53.7] | 0.4626 [0.4059, 0.5231] |
| G3: V4a x V3-17m | 7.5% | 45.7% [37.6, 54.0] | 17.3% | 49.3% [43.9, 54.7] | 0.4690 [0.4119, 0.5268] |
| G2-V4b: SQuAD 2.0 reader, **in-domain upper bound** | 15.6% | 13.8% [10.2, 18.2] | 26.4% | 13.5% [10.7, 16.7] | 0.2411 [0.2091, 0.2769] |

The two coverage columns are the frozen 10% and 20% operating points (thresholds chosen on
calibration); realised test coverage differs from the target, and is reported as measured.
AURC: area under the risk-coverage curve, lower is better.

**2. Retrieval confidence beats every verifier.** G1, which answers only when the top rerank
score is high, has the lowest error and AURC of every deployable system (table above; 42.9% at
54.0% coverage, its 50% point).

**3. Only the in-domain reader does well, and it is an upper bound.** V4b is a reader trained on
SQuAD 2.0 itself; it reaches 13.5-13.8% error at 15.6-26.4% coverage. It will not transfer to
other documents and is not used by the application.

**4. No deployable system meets an error target of 5%, 10% or 20%.** With the threshold rule of
ADR-0004 (Clopper-Pearson, Bonferroni, delta 0.05), every deployable system received threshold
"inf" (answer nothing) on calibration at every alpha, and answered nothing on test. Only the
in-domain upper bound V4b got a threshold at alpha 0.20; on test it answered 8.8% of questions
with 10.9% error [6.7, 16.4].

Unanswerable questions: answering everything (G0) answers 83.7% of the 1002 unanswerable test
questions; G1 at its 20% point answers 12.2% of them. Under the stricter token-F1 rule
(sensitivity only), every error is higher; V4b and G1 keep the two lowest AURCs (0.4143 and
0.5241) and the verifier-based systems change order among themselves (results tables,
section 5).

![Coverage-error frontier on SQuAD 2.0 test](evals/results/final/figures/test_frontier.png)

What this does not show: SQuAD questions are easier to retrieve for than real documents, the
generator is a small 3B model, and only one dataset was used for answer correctness. See
[docs/limitations.md](docs/limitations.md).

## Development

Requirements: Git, Git Bash, uv, Node 22, Docker Desktop, Ollama.

Keep the clone path short on Windows (for example `C:\src\GroundCheck`): some dependency paths
are long, and Windows limits paths to 260 characters unless long paths are enabled.

```bash
cd backend && uv sync && cd ..
npm --prefix frontend ci
bash scripts/tasks.sh lint
bash scripts/tasks.sh typecheck
bash scripts/tasks.sh test
```

`make <target>` works too where make is installed; it calls the same script.

## Licence

MIT. See [LICENSE](LICENSE).
