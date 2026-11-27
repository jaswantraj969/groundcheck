# ADR-0013: Final design iteration: a larger generator and reader agreement (V5)

Status: Accepted (owner decision, 2026-11-27). Written before any computation it describes. The
test split has not been read.

## This is the last design change before the test read

After this iteration the design is frozen whatever the outcome. The next step is the final test
protocol (docs/evaluation/final-test-protocol.md) and owner gate G1. No further design changes:
no new systems, verifiers, rules, targets or generators.

## Record of the previous G3 choice

In evals/results/calibration_squad_v2.json every one of the eight ADR-0012 G3 candidates has
coverage 0 at alpha 0.05, 0.10 and 0.20. The choice rule (coverage at 0.10, then 0.20, then 0.05,
then listed order) therefore fell through to its last tie-break, and "G3v2:V4a*V3" was picked
because it is listed first, not on merit. The only system with positive coverage at any alpha was
G2-V4b (in-domain upper bound), at alpha 0.20.

## 1. Generator G-large

**Candidates, in order** (Ollama tags; licence from the official model cards; sizes from the
Ollama registry manifests, 2026-11-27):

| Order | Ollama tag | Base model | Licence | Model bytes |
|---|---|---|---|---|
| 1 | qwen2.5:7b-instruct-q4_K_M | Qwen/Qwen2.5-7B-Instruct | apache-2.0 | 4683073952 |
| 2 | qwen2.5:7b-instruct-q4_0 | Qwen/Qwen2.5-7B-Instruct | apache-2.0 | 4431391136 |
| 3 | mistral:7b-instruct-v0.3-q4_0 | mistralai/Mistral-7B-Instruct-v0.3 | apache-2.0 | 4113289152 |

meta-llama/Llama-3.1-8B-Instruct is excluded: gated on Hugging Face.

**Selection rule:** pull candidates in this order and take the first that, loaded with the
GENCFG-3 options (num_ctx 4096), shows 100% in VRAM in `ollama ps` (/api/ps size_vram = size). A
candidate that does not fit is recorded and the next is pulled. If none fits, there is no
G-large; that is reported and the iteration ends. For the chosen model: licence text from the
Ollama licence layer, model digest, peak RAM, VRAM and throughput on the first 20 calibration
questions, all recorded.

**Settings:** identical to GENCFG-3 except the model (prompt GEN-2, temperature 0, seed 42,
num_ctx 4096, num_predict 256, one fresh model load per request, 100% VRAM required, 60 s request
timeout, 2 retries). The settings record names the model and digest. All 2000 calibration
answers are regenerated with G-large in a separate stage file (`generation_glarge`). The 3B
results stay as reported.

## 2. V5, reader agreement (in-domain)

The V4b reader (deepset/roberta-base-squad2) extracts a span: the best span (as in V4b) of the
chunk with the highest V4b chunk score, decoded with the tokenizer's character offsets. A claim
**matches** when its token F1 with the span (official SQuAD normalisation and F1) is >= 0.5.
V5 claim support = 1 if the claim matches, else 0. G2-V5 drops non-matching claims and abstains
when none match: an answer is flagged (abstains) when no claim matches. **V5 is in-domain like V4b:
the reader was trained on SQuAD 2.0.**

The reader stage is question-level and independent of the generator; it runs once on the 2000
calibration questions and also records the V4b score. As a consistency check, that score must equal
the existing V4b score of each question.

## 3. Rescoring for G-large

G-large answers are scored with V2, V3-17m, V4a, V4b and V5 (V1 is not rerun: it was the weakest
faithfulness verifier on both datasets). Systems: G0, G1, G2-V2, G2-V3-17m, G2-V4a, G2-V4b,
G2-V5, and G3.

**G3 candidates for G-large:** the eight ADR-0012 candidates (V4a x V3, min(V4a,V3), V4a x V2,
min(V4a,V2), V4b x V3, min(V4b,V3), V4b x V2, min(V4b,V2)) followed by V5 x V2, V5 x V3, V5 x V4a,
V5 x V4b.

**G3 rule (unchanged) with the tie-break made explicit:** the candidate with the highest
calibration coverage at alpha 0.10; ties broken by coverage at alpha 0.20, then at 0.05, then by
the listed order. If every candidate has coverage 0 at all three alphas, the rule still returns the
first listed candidate, and this is reported as "no candidate selected on merit (all tie at
coverage 0)". **G3-deployable:** the same rule over the candidates that use neither V4b nor V5
(the four V4a candidates). If the chosen G3 uses V4b or V5 it is labelled in-domain.

alpha in {0.05, 0.10, 0.20}, delta 0.05, threshold rule (ADR-0004), absence rule and correctness
rules (ADR-0008, ADR-0012) unchanged, all applied to both generators.

## 4. Runs and report

Long runs (generation, verifiers) go through the standalone script with timeouts from measured
throughput. The report gives the frontier for the 3B generator and G-large side by side, with
exact intervals, the thresholds per alpha, the G3 and G3-deployable choices, and whether any system
reaches 0.20, 0.10 or 0.05. Then the project stops.

## Outcome (2026-11-27)

The selection rule ran on all three candidates (docs/progress/logs/glarge-selection.log,
evals/results/dev/glarge_choice.json). Loaded with the GENCFG-3 options (num_ctx 4096), none is
fully in VRAM on the RTX 3050 6 GB (Ollama reports 4.6 GiB available to a model):

| Candidate | Size with context (bytes) | In VRAM (bytes) | Fraction |
|---|---|---|---|
| qwen2.5:7b-instruct-q4_K_M | 5152041860 | 4199263764 | 0.8151 |
| qwen2.5:7b-instruct-q4_0 | 4897332263 | 4277539962 | 0.8734 |
| mistral:7b-instruct-v0.3-q4_0 | 4825190233 | 4293310545 | 0.8898 |

Under the rule, there is no G-large and the iteration ends. No G-large answers were generated, so
V5 (defined for G-large only) and the G-large rescoring were not computed. The reader stage holds
its first 50 rows (consistency with V4b 50/50); it is not used in any result. The 3B results
(evals/results/calibration_squad_v2.json) are the final calibration results. As decided, the next
step is the final test protocol and gate G1, with no further design changes.
