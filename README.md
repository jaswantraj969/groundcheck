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

## How it works

Hybrid retrieval (pgvector plus Postgres full-text search, reciprocal rank fusion, a small
cross-encoder reranker) finds the top 5 passages. If the top passage's rerank score is below the
workspace's operating-point threshold, GroundCheck abstains without generating. Otherwise a
local model (llama3.2:3b via Ollama) answers in JSON with a citation per claim; a draft that
only says the passages do not contain the answer counts as an abstention. Each delivered claim
is labelled for source support, and every question leaves a trace (steps, timings, RAM,
decision) for admins. Workspaces are isolated by Postgres row-level security. Diagrams and
details: [docs/architecture.md](docs/architecture.md); decisions: [docs/adr/](docs/adr/).

## Quickstart

Requirements: Docker Desktop, and [Ollama](https://ollama.com) on the host with the generator
pulled (`ollama pull llama3.2:3b`). On Windows use Git Bash, and keep the clone path short (see
Development).

Repository: https://github.com/jaswantraj969/groundcheck (private).

```bash
git clone https://github.com/jaswantraj969/groundcheck.git && cd groundcheck
cp .env.example .env              # then replace every value marked change-me
bash scripts/tasks.sh stack-up    # builds the images, downloads the models, migrates the database
bash scripts/tasks.sh seed-demo   # demo workspace, its admin and member from .env, the demo pages
```

Open http://127.0.0.1:8180 and sign in with the demo admin or member from `.env`. The demo
corpus is [The Twelve-Factor App](https://github.com/heroku/12factor) (MIT). Try "What is a
backing service?" (answered with a citation) and "What is the capital of Australia?"
(abstains). The demo workspace is seeded at the frozen 50% operating point, so its banner reads
"54.0% answered, 42.9% of those wrong — measured on SQuAD 2.0 test; may differ on your
documents". New workspaces start at the product default, the 20% point. The reason: on these
pages the 20% point goes on to generation for 1 of 11 author-drafted covered questions and the
50% point for 7 of 11
([docs/progress/logs/demo-corpus-scores.txt](docs/progress/logs/demo-corpus-scores.txt)).

Create `.env` before the first `stack-up` or `db-up`: the database passwords are fixed when its
volume is first created.

End-to-end test (upload, cited answer, abstention) against the running stack:

```bash
npm --prefix frontend ci
npx --prefix frontend playwright install chromium
bash scripts/tasks.sh e2e
```

Stop everything with `bash scripts/tasks.sh stack-down`.

## Security

Row-level security plus tenant checks in every query (cross-tenant leak test: 0 leaks in 304
attempts, [evals/results/security/tenant_leak.json](evals/results/security/tenant_leak.json));
Argon2 passwords, hashed session tokens, admin and member roles, rate limits on login and ask;
uploads checked by size and content; retrieved text treated as data (prompt-injection attacks
that succeeded: 6 of 20 with no defences, 0 of 20 with the GEN-2 prompt, 0 of 20 with the
prompt and the injection screen; 20 author-drafted cases,
[evals/results/security/injection.json](evals/results/security/injection.json)); non-root
containers; no secrets in the repository. Review with each item marked pass, fixed or risk
accepted: [docs/security-review.md](docs/security-review.md).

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

To regenerate every table and the application's copies from the result files:
`bash scripts/tasks.sh reproduce`.

## Limitations

The main ones, all recorded with their sources in [docs/limitations.md](docs/limitations.md):

- No error-rate guarantee: no deployable system met the 5%, 10% or 20% targets.
- One answer-correctness dataset (SQuAD 2.0, whose questions are easier to retrieve for than real
  documents), one small generator (3B, 4-bit), one hallucination dataset (RAGTruth, 225 test
  responses).
- The operating points were calibrated on SQuAD 2.0 and sit high for other documents (see the
  demo note in Quickstart).
- Claim labels describe faithfulness to the cited passage, not correctness.
- The prompt-injection test is small (20 author-drafted cases).

## Future work

- **Per-workspace recalibration from user feedback.** The operating points were frozen on SQuAD
  2.0 and sit high for other documents: on the demo pages the 20% point goes on to generation
  for 1 of 11 covered questions
  ([docs/progress/logs/demo-corpus-scores.txt](docs/progress/logs/demo-corpus-scores.txt)).
  The feedback the application already records per answer could, once enough of it is labelled,
  set a workspace's threshold on its own documents, with the measured coverage and error shown
  as they are now.
- Evaluation on documents closer to real use, with independently labelled questions.
- Answerability models that do not depend on SQuAD training data.

## Data and model licences

Checked from the official sources ([docs/datasets.md](docs/datasets.md),
[docs/models.md](docs/models.md)). No dataset files or model weights are in this repository;
scripts download pinned revisions and check their sha256.

| Item | Use | Licence |
|---|---|---|
| SQuAD 2.0 dev set | answer/abstain evaluation | CC BY-SA 4.0 |
| RAGTruth | verifier evaluation | MIT (repository); underlying sources not stated, used for evaluation only |
| The Twelve-Factor App | demo corpus | MIT |
| llama3.2:3b | generator | Llama 3.2 Community License ("Built with Llama") |
| bge-small-en-v1.5, ms-marco-MiniLM-L6-v2 | retrieval, reranking | MIT, Apache 2.0 |
| nli-deberta-v3-xsmall / -small, roberta-base-squad2 | verifiers V1, V4a, V4b | Apache 2.0, Apache 2.0, CC BY 4.0 |
| HHEM-2.1-Open, tinylettuce-ettin-17m-en | verifiers V2, V3 (claim labels in the app) | Apache 2.0, MIT |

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
bash scripts/tasks.sh db-up              # PostgreSQL with pgvector and Redis on 127.0.0.1
bash scripts/tasks.sh test-integration   # API, auth, row-level security (no models needed)
```

`make <target>` works too where make is installed; it calls the same script.

## Licence

MIT. See [LICENSE](LICENSE). Third-party notices: [NOTICE](NOTICE).

Built with Llama. Llama 3.2 is licensed under the Llama 3.2 Community License, Copyright © Meta
Platforms, Inc. All Rights Reserved.
