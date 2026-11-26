# Models and libraries

Read from the official model cards, repositories and package indexes on 2026-11-24 (R2).
Pinned revisions (Hugging Face commit sha, read by `scripts/check_sources.py` on 2026-11-24, log
`docs/progress/logs/sources-check.txt`). Downloads use exactly these revisions.

| Model | Revision |
|---|---|
| vectara/hallucination_evaluation_model | de9a5e6ba9ba49531a022dba17e35ffeb2a6fad8 |
| KRLabsOrg/tinylettuce-ettin-17m-en | 358bde44e672cc11d838f1de1c1bda140109385b |
| KRLabsOrg/tinylettuce-ettin-32m-en | 6de4fce44172c405f661093726700a43055ee94e |
| KRLabsOrg/tinylettuce-ettin-68m-en | b4600806974fd5ad5808972f611e7f0a130bbde0 |
| KRLabsOrg/lettucedect-base-modernbert-en-v1 | bbd77832f52f9bd87546a3924c032467921f5c34 |
| cross-encoder/nli-deberta-v3-xsmall | a150876415327c80daeff35ca6f68f5ed8cf5c24 |
| cross-encoder/nli-deberta-v3-small | fa2804872c3b4bd748f38c0185cc85775361e735 |
| BAAI/bge-small-en-v1.5 | 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a |
| cross-encoder/ms-marco-MiniLM-L6-v2 | 233902d25c440f23af6f7d6e94d2946bac0bee0a |

## Generator

| Model | Licence | Size | Source | Notes |
|---|---|---|---|---|
| `llama3.2:3b` (Ollama) | Llama 3.2 Community License (release date 2024-09-25) | 3.21B, Q4_K_M, 2.0 GB; digest `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72` | https://ollama.com/library/llama3.2 ; licence text https://github.com/meta-llama/llama-models/blob/main/models/llama3_2/LICENSE | See obligations below |

Llama 3.2 licence obligations that apply to this project: a product that makes the model
available must "prominently display 'Built with Llama'" and include a copy of the licence and
the notice "Llama 3.2 is licensed under the Llama 3.2 Community License, Copyright © Meta
Platforms, Inc. All Rights Reserved." (sections 1.b.i and 1.b.iii); use must follow the
Acceptable Use Policy (https://www.llama.com/llama3_2/use-policy). GroundCheck does not ship the
weights (Ollama downloads them), but the README and NOTICE carry the attribution.

## Verifier candidates

| ID | Model | Licence | Parameters | Source | Notes |
|---|---|---|---|---|---|
| V1 | `cross-encoder/nli-deberta-v3-xsmall` | apache-2.0 | 70.8M (283 MB) | https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall | Trained on SNLI and MultiNLI; labels contradiction / entailment / neutral |
| V1 alt | `cross-encoder/nli-deberta-v3-small` | apache-2.0 | 141.9M (568 MB) | https://huggingface.co/cross-encoder/nli-deberta-v3-small | Used only if xsmall is clearly too weak on the calibration split |
| V2 | `vectara/hallucination_evaluation_model` (HHEM-2.1-Open) | apache-2.0 | 109.6M, F32 | https://huggingface.co/vectara/hallucination_evaluation_model | Base `google/flan-t5-base`; needs `trust_remote_code`, so the revision is pinned and the remote code is reviewed before use. Card: "less than 600MB RAM … around 1.5 second for a 2k-token input on a modern x86 CPU". Trained partly on RAGTruth train |
| V3 | LettuceDetect TinyLettuce `KRLabsOrg/tinylettuce-ettin-17m-en`, `-32m-en`, `-68m-en` | mit | 16.9M / 32.0M / 68.4M | https://huggingface.co/KRLabsOrg ; library https://github.com/KRLabsOrg/LettuceDetect (MIT, PyPI `lettucedetect` 0.2.3) | One size chosen by measurement in P5. Trained on RAGTruth (and synthetic data); cards report RAGTruth test F1 68.52 / 72.15 / 74.97 |
| V4 | `llama3.2:3b` as a judge | as above | as above | as above | Optional; only if the measured CPU cost is acceptable |

LettuceDetect base (`lettucedect-base-modernbert-en-v1`, 149.6M, MIT) is a fallback for V3 if
the TinyLettuce models fail. The v2 LettuceDetect models were not licence-checked and are not
used.

## Retrieval

| Role | Model | Licence | Size | Source |
|---|---|---|---|---|
| Embeddings | `BAAI/bge-small-en-v1.5` | mit | 33.4M, 384-dim, 512 tokens | https://huggingface.co/BAAI/bge-small-en-v1.5 |
| Reranker (optional) | `cross-encoder/ms-marco-MiniLM-L6-v2` | apache-2.0 | 22.7M (91 MB) | https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2 |

The reranker card lists `sentence-transformers/msmarco` as training data and states no
restriction; the MS MARCO data terms themselves were not checked (docs/limitations.md).

## Libraries checked

| Library | Licence | Version seen | Source | Use |
|---|---|---|---|---|
| lettucedetect | MIT | 0.2.3 (PyPI, 2026-08-13) | https://pypi.org/project/lettucedetect/ | V3 inference |
| ragas | Apache-2.0 | 0.4.4 (2026-11-14) | https://github.com/explodinggradients/ragas | Not a dependency. Cited as related work (its faithfulness metric decomposes claims and checks each) |

Python and npm dependency licences are listed by the audit in P10.

## Answerability verifiers (ADR-0012)

| ID | Model | Licence | Revision | Weights sha256 | Notes |
|---|---|---|---|---|---|
| V4a | `cross-encoder/nli-deberta-v3-small` | apache-2.0 | fa2804872c3b4bd748f38c0185cc85775361e735 | onnx/model.onnx 59fd8dd78926e15907ab419303179e4196bdedd710e888773e2f0143fe430897 | Question-aware NLI hypothesis; CPU |
| V4b | `deepset/roberta-base-squad2` | cc-by-4.0 | adc3b06f79f797d1c575d5479d6f5efe54a9e3b4 | model.safetensors ac5db66fdcfecb400345d09787b71009d60805ef9883451071669cf951b5e2c7 | **In-domain upper bound.** Card: "Training data: SQuAD 2.0", evaluation reported on the SQuAD 2.0 validation split; the training split is not named (excluding dev NOT explicitly confirmed). Attribution: deepset, CC BY 4.0 |

Read from https://huggingface.co/api/models/<id> and the model cards on 2026-11-27.
