# ADR-0012: Answerability verifiers, a new G3, and fixed rules after the calibration diagnosis

Status: Accepted (owner decision, 2026-11-27). Written before any of the computations it
describes. The test split has not been read.

## Context

The calibration run (evals/results/calibration_squad.json) gave threshold = inf for every system
at alpha 0.05 and 0.10. The diagnosis (docs/progress/reports/phase-6-calibration-diagnosis.md)
found that 849 of G0's 1032 errors are answers to unanswerable questions, and that the
claim-level faithfulness verifiers V2 and V3 rate those answers as supported about as often as
correct ones.

## Decisions

### 1. The existing result is kept as a negative finding

Claim-level faithfulness verifiers (V1-V3) do not separate answers to unanswerable questions from
correct answers on SQuAD 2.0 calibration. All existing calibration files stay unchanged
(evals/results/calibration_squad.json and its figure, verifiers_ragtruth_cal.json, v3_choice.json,
the stage files). New outputs get new names (calibration_squad_v2.json).

### 2. Two answerability verifiers, calibration data only

**V4a, question-aware NLI** (claim level). Model `cross-encoder/nli-deberta-v3-small`, revision
fa2804872c3b4bd748f38c0185cc85775361e735, licence apache-2.0 (docs/models.md), ONNX
`onnx/model.onnx` sha256 59fd8dd78926e15907ab419303179e4196bdedd710e888773e2f0143fe430897, CPU.
For each claim: premise = the claim's evidence (its cited chunks, as for V1-V3), hypothesis =

    The answer to the question "<question>" is: <claim>

with the question and claim stripped of surrounding whitespace. Long evidence uses the same
300-word windows as V1, best window. Support = P(entailment), label index read from config.json.

**V4b, extractive QA no-answer score** (question level). **In-domain upper bound: it was trained
on SQuAD 2.0 and will not transfer to real documents.** Model `deepset/roberta-base-squad2`,
revision adc3b06f79f797d1c575d5479d6f5efe54a9e3b4, licence cc-by-4.0, weights model.safetensors
sha256 ac5db66fdcfecb400345d09787b71009d60805ef9883451071669cf951b5e2c7, CPU. Training data: the
card states "Training data: SQuAD 2.0" and reports its evaluation on the SQuAD 2.0 validation
split (the dev set). It does not name the training split; that dev was not used for training is
implied by its use as the evaluation set but is **not explicitly confirmed** by the card.
For each of the question's 5 retrieved chunks: input (question, chunk), truncation to 384 tokens;
null score = start logit + end logit at position 0; best span score = the highest start logit +
end logit over context-token spans with start <= end and length <= 30 tokens. Chunk score =
sigmoid(best span score - null score). Question score = the highest chunk score. It does not look
at the generated answer.

V4a and V4b are not run on RAGTruth: V4b needs a SQuAD-style question, and most RAGTruth tasks
(summaries, data-to-text) have none.

Throughput is measured on 50 calibration questions before the full run.

### 3. New systems and a new G3

- **G2-V4a**: as G2 (claims below t dropped; abstain if none remain), with V4a support.
- **G2-V4b**: answer-level gate. Delivers all of the draft's claims when the V4b question score is
  >= t, otherwise abstains.
- **G3 candidates** (per-claim support; V4b is the same for every claim of a question):
  1. V4a x V3, 2. min(V4a, V3), 3. V4a x V2, 4. min(V4a, V2),
  5. V4b x V3, 6. min(V4b, V3), 7. V4b x V2, 8. min(V4b, V2),
  where V3 is the size chosen earlier (V3-17m, evals/results/v3_choice.json). Claims with
  combined support below t are dropped; abstain if none remain.
- **G3 choice rule:** the candidate with the highest calibration coverage at alpha = 0.10; ties
  broken by coverage at alpha = 0.20, then at alpha = 0.05, then the listed order.
- Because candidates 5-8 use V4b, the best of candidates 1-4 is also reported, as
  **G3-deployable**. If the chosen G3 uses V4b, it is labelled an in-domain upper bound.
- The earlier systems (G0, G1, G2-V1, G2-V2, G2-V3-17m and the five earlier G3 candidates) are
  recomputed under the fixed rules of section 4 and reported alongside.

### 4. Fixed rules, applied identically to every system

**(a) An answer that only says the information is missing is an abstention.** A claim is an
*absence statement* when it matches the absence pattern and either mentions the source or has at
most 6 words:

- absence pattern (case-insensitive): `no (information|mention|details?|data|answer|evidence)`,
  `not (mentioned|provided|stated|specified|given|included|available|discussed|found|contain(ed)?)`,
  `(does|do|did)(n't| not) (say|mention|provide|specify|state|contain|include|give|answer)`,
  `(cannot|can't|unable to) (be )?(determine|determined|answer|answered|find|found|tell)`,
  `there (is|are) no (information|mention|data|evidence|answer)`, `unanswerable`;
- source pattern: `passages?`, `text`, `context`, `documents?`, `sources?`, `provided`, `given`.

If every claim of a draft is an absence statement, the draft counts as empty: every system
abstains on it. A draft with at least one other claim is unchanged. Code:
`evals/selective.py` `is_absence_statement`, with tests.

**(b) HTML escaping removed from the prompt (prompt version GEN-2).** GEN-1 escaped `&`, `<` and
`>` in passages and the question, and the model sometimes copied `&amp` into its answer. GEN-2
inserts the text as is, except that any `<passage` or `</passage` (any case) inside a passage or
the question has its `<` replaced by U+2039, so text still cannot open or close a passage element.
The number of the 2000 calibration prompts whose request bytes change is counted and recorded. A
row whose GEN-2 request is byte-identical to its GEN-1 request is kept: the reply is a
deterministic function of the request under one fresh model load per request (30/30 identical,
ADR-0010), and the row records the request sha256 as proof. Every changed row is regenerated.
All rows then carry generation settings GENCFG-3 (GENCFG-2 with prompt GEN-2), and the settings
check must report one setting for all 2000 rows.

**(c) Secondary correctness rule, sensitivity only.** Token F1 (the official SQuAD F1 between the
delivered text and each gold answer, best gold) >= 0.5 counts as correct for an answerable
question. It is reported in a sensitivity table only; containment (ADR-0008) stays primary and
decides thresholds.

### 5. Targets

alpha in {0.05, 0.10, 0.20}, delta = 0.05, threshold rule unchanged (ADR-0004). The full
coverage-error frontier with exact 95% intervals is always reported, for every system.

### 6. What is rerun

V4a and V4b on the 2000 SQuAD calibration questions, the regenerated rows of 4(b), and the
calibration analysis. Long runs use the standalone script with timeouts from measured throughput.
Afterwards the project stops for review before P7 and before the final test protocol.
