# Report: diagnosis of the calibration result (P6)

Date: 2026-11-27. Calibration data only; the test split has not been read. No target, verifier,
rule or threshold was changed.

## Result being diagnosed

From evals/results/calibration_squad.json (n = 2000 SQuAD 2.0 calibration questions, 1030
answerable, 970 unanswerable, 0 generation failures): every system (G1, G2-V1, G2-V2, G2-V3-17m
and the five G3 candidates) gets threshold = inf at alpha 0.05 and 0.10, with 0 of 20 coverage
levels passing. G0 answers 1865 (coverage 0.9325) and 1032 are wrong (selective error
0.5533512064343163).

## Status of the checks

| Check | Status | Evidence |
|---|---|---|
| (1a) HHEM parity with the official code, 60 pairs (30 over 512 tokens, max 2013) | VERIFIED: max abs diff 0.0 per pair and in batches of 4; 3.576e-07 ours vs official batched; 60/60 same side of 0.5 | docs/progress/logs/hhem-parity-check.txt |
| (1a) Inputs over 512 tokens | VERIFIED: neither implementation truncates (official predict tokenises with padding only); T5 uses relative position buckets, so the warning is informational | same file; groundcheck/verify/hhem.py |
| (1b) SQuAD correctness rule located and pre-registered | VERIFIED | evals/selective.py lines 31-57; docs/evaluation/protocol.md section 3; ADR-0008 |
| (1c) Every input file in the pre-registered order; no wrong RAGTruth file | VERIFIED: 10/10 files OK | docs/progress/logs/input-check-calibration.txt; stage files named in evals/results/verifiers_ragtruth_cal.json |
| (2) Score direction, end to end | VERIFIED: support means P(supported) for every verifier | traces below; docs/progress/logs/calibration-diagnosis.txt |
| (2) Threshold search on synthetic data with a known answer | VERIFIED | evals/tests/test_selective.py::test_threshold_search_end_to_end_known_answer |
| (3) G0 error breakdown | DONE | docs/progress/logs/calibration-diagnosis.txt, calibration-diagnosis-extra.txt |
| (4) Frontier at fixed coverage with exact intervals | DONE | same files; evals/results/dev/calibration_diagnosis.json |

### 1b. The correctness rule

`normalise_answer` (evals/selective.py:31) is the official SQuAD normalisation: lower case,
remove punctuation, remove the articles a/an/the, collapse spaces. `contains_gold` (line 39)
counts an answer as correct when some normalised gold answer occurs in the normalised delivered
text on word boundaries. `Record.wrong` (line 57): an answered question is wrong when it is
unanswerable, or when no gold answer is contained. It is stated in protocol.md section 3 ("Error
(ADR-0008)").

### 1c. Inputs

All five SQuAD calibration stage files (retrieval, generation, V1, V2, V3-17m) hold exactly the
2000 questions of the frozen order, sealed; all 2000 generation rows carry GENCFG-2; one verifier
name and version per file. All five RAGTruth stage files hold exactly the 225 pre-registered
responses; 141 rows of V3-17m were copied from the full-set file (same verifier and version), as
documented in ADR-0011. verifiers_ragtruth_cal.json reports 225 responses and 1502 claims for each
verifier and names only the subsample files. The 20-response feasibility files (`*_all_first20`)
and the 851-row full-set file are not inputs of any reported result.

## 2. Score direction

Label mapping: V1 uses the "entailment" index read from the model's config (index 1); V2 uses
label 1 = "consistent" (the official code's class 1); V3 is 1 minus the highest token
hallucination probability. On RAGTruth calibration every verifier's claim-level ROC-AUC is above
0.5 (V1 0.5921, V2 0.8179, V3-17m 0.8185), so all point the right way.

Ten hand-traceable RAGTruth calibration claims (support; label from the human spans):

| Label | Task | V1 | V2 | V3-17m |
|---|---|---|---|---|
| hallucinated | QA | 0.029 | 0.124 | 0.002 |
| hallucinated | QA | 0.004 | 0.556 | 0.151 |
| hallucinated | Data2txt | 0.043 | 0.497 | 0.996 |
| hallucinated | Data2txt | 0.002 | 0.061 | 0.020 |
| hallucinated | QA | 0.002 | 0.087 | 0.033 |
| clean | Summary | 0.827 | 0.951 | 0.946 |
| clean | Summary | 0.012 | 0.977 | 0.828 |
| clean | Summary | 0.037 | 0.934 | 0.965 |
| clean | QA | 0.002 | 0.968 | 0.996 |
| clean | Data2txt | 0.552 | 0.710 | 0.979 |

V2 and V3 separate these cases mostly correctly (V3 misses the third: a single hallucinated word,
"dates"). V1 gives low support to clean claims too: its scores sit near 0 (median best-claim
support on correct SQuAD answers 0.008), which explains Brier 0.7307 with a correct direction.
The traces, with the claim texts and spans, are in docs/progress/logs/calibration-diagnosis.txt.

## 3. Where G0's errors come from

| Questions | Count | Answered by G0 | Wrong | Wrong / answered |
|---|---|---|---|---|
| answerable | 1030 | 1016 | 183 | 0.1801 |
| unanswerable | 970 | 849 | 849 | 1.0000 |

849 of G0's 1032 errors are answers to unanswerable questions: the generator answered 849 of the
970 (it returned an empty answer for 121).

How often each verifier rates the best claim of those 849 answers as supported (>= 0.5),
compared with correct answers to answerable questions:

| Verifier | Unanswerable, answered: share >= 0.5 (median) | Answerable, correct: share >= 0.5 (median) |
|---|---|---|
| V1 | 0.1896 (0.008) | 0.2257 (0.008) |
| V2 | 0.8587 (0.902) | 0.946 (0.9201) |
| V3-17m | 0.8528 (0.9182) | 0.8595 (0.9141) |

The verifiers rate answers to unanswerable questions as supported almost as often as correct
answers. They check whether a claim is backed by the cited passage, and in SQuAD 2.0 the passages
of unanswerable questions contain plausible text the answer is drawn from.

Further measurements (docs/progress/logs/calibration-diagnosis-extra.txt):
- 2167 claims in G0's answers; median 6 words; 0.3719 have 3 words or fewer (bare answer
  fragments such as "petroleum", without the question). Median support for those: V2 0.8201,
  V3-17m 0.8498 (versus 0.9502 and 0.9499 for longer claims).
- 38 answers say "not in the passages" in a claim instead of returning an empty answer
  (6 answerable, 32 unanswerable); each counts as an answered, wrong question.
- 1 answer contains an HTML escape copied from the prompt ("&amp", from the escaping of passage
  text); it is an answerable answer marked wrong that would match after unescaping.

Correctness rule: a seeded sample of 20 of the 183 answerable questions marked wrong, with gold
answers and delivered text, is in docs/progress/logs/calibration-diagnosis.txt. As a diagnostic
only (not a rule change), 17 of the 183 contain at least 80% of the words of some gold answer.
In my reading of the 20 (author-judged, not independently labelled), most are wrong answers
(for example "the Rhone" for "Danube", "Saul Bellow" for "Philip Roth", "January" for "April"),
and a few are near misses that containment does not credit (for example "The Yuan inherited the
Four Great Schools of Chinese medicine from the Jin dynasty" for "inherited from the Jin
dynasty"; "France" for "French"; the "&amp" case).

## 4. Calibration frontier

Selective error at fixed coverage (threshold = score of the ceil(c x 2000)-th best question), with
exact two-sided 95% Clopper-Pearson intervals:

| System | 5% | 10% | 20% | 30% | 50% | 70% |
|---|---|---|---|---|---|---|
| G1 | 0.290 [0.204, 0.389] | 0.360 [0.294, 0.431] | 0.405 [0.357, 0.455] | 0.433 [0.393, 0.474] | 0.475 [0.444, 0.506] | 0.508 [0.481, 0.534] |
| G2-V1 | 0.465 [0.365, 0.567] | 0.470 [0.399, 0.542] | 0.522 [0.472, 0.572] | 0.537 [0.496, 0.577] | 0.564 [0.533, 0.595] | 0.554 [0.528, 0.581] |
| G2-V2 | 0.530 [0.428, 0.631] | 0.565 [0.493, 0.635] | 0.557 [0.507, 0.607] | 0.557 [0.516, 0.597] | 0.539 [0.508, 0.570] | 0.524 [0.498, 0.551] |
| G2-V3-17m | 0.640 [0.538, 0.734] | 0.630 [0.559, 0.697] | 0.593 [0.543, 0.641] | 0.573 [0.533, 0.613] | 0.565 [0.534, 0.596] | 0.557 [0.531, 0.584] |
| G3 mean(V2,V3) | 0.620 [0.517, 0.715] | 0.570 [0.498, 0.640] | 0.580 [0.530, 0.629] | 0.562 [0.521, 0.602] | 0.529 [0.498, 0.560] | 0.532 [0.506, 0.559] |
| G3 mean(V1,V2,V3) | 0.550 [0.447, 0.650] | 0.490 [0.419, 0.561] | 0.537 [0.487, 0.587] | 0.537 [0.496, 0.577] | 0.537 [0.506, 0.568] | 0.529 [0.503, 0.556] |
| G3 min(V2,V3) | 0.560 [0.457, 0.659] | 0.580 [0.508, 0.649] | 0.583 [0.532, 0.631] | 0.575 [0.534, 0.615] | 0.528 [0.497, 0.559] | 0.532 [0.506, 0.559] |
| G3 V2*sigmoid(rerank) | 0.500 [0.398, 0.602] | 0.490 [0.419, 0.561] | 0.485 [0.435, 0.535] | 0.493 [0.453, 0.534] | 0.485 [0.454, 0.516] | 0.504 [0.477, 0.530] |
| G3 V3*sigmoid(rerank) | 0.570 [0.467, 0.669] | 0.535 [0.463, 0.606] | 0.502 [0.452, 0.553] | 0.505 [0.464, 0.546] | 0.529 [0.498, 0.560] | 0.531 [0.505, 0.558] |

G0 (one point): coverage 0.9325, selective error 0.5534 [0.5305, 0.5761].

Lowest selective error at any threshold with coverage >= 5% (at least 100 answered):

| System | Lowest error [95% CI] | At coverage | Answered | Wrong |
|---|---|---|---|---|
| G1 | 0.2788 [0.1954, 0.3753] | 0.0520 | 104 | 29 |
| G2-V1 | 0.4608 [0.3616, 0.5623] | 0.0510 | 102 | 47 |
| G2-V2 | 0.5146 [0.4140, 0.6142] | 0.0515 | 103 | 53 |
| G2-V3-17m | 0.5506 [0.5275, 0.5736] | 0.9135 | 1827 | 1006 |
| G3 mean(V2,V3) | 0.5239 [0.4931, 0.5546] | 0.5220 | 1044 | 547 |
| G3 mean(V1,V2,V3) | 0.4813 [0.4078, 0.5554] | 0.0935 | 187 | 90 |
| G3 min(V2,V3) | 0.5217 [0.4915, 0.5518] | 0.5415 | 1083 | 565 |
| G3 V2*sigmoid(rerank) | 0.4653 [0.3818, 0.5502] | 0.0720 | 144 | 67 |
| G3 V3*sigmoid(rerank) | 0.4852 [0.4333, 0.5373] | 0.1855 | 371 | 180 |

No system reaches a selective error near 0.05 or 0.10 at any coverage of 5% or more; the lowest is
G1 at 0.2788. So threshold = inf is what the pre-registered rule must return here: it is not a
search failure (the synthetic test shows the search finds the known answer when one exists). The
G2 curves are flat or rise as the threshold tightens (G2-V3-17m: 0.640 at 5% coverage, 0.557 at
70%): on this data, higher verifier support does not mean a correct answer, because most errors
are faithful answers to unanswerable questions. The only signal that orders answers in the right
direction is retrieval confidence (G1).

## What this means (observations only; no change made)

- The pipeline and the statistics behave as specified; the null result comes from the data and
  the task: claim-faithfulness verifiers do not detect answers to SQuAD 2.0 unanswerable
  questions, which are 82% of G0's errors (849 of 1032).
- Contributing factors seen above: answer claims are often bare fragments that carry no question
  context; the generator sometimes states "not in the passages" as a claim; the correctness rule
  misses a small number of near misses (17 of 183 have >= 80% gold-word overlap).
- These are for the owner and supervisor to weigh. Nothing has been changed.

## Next

Stopped, as instructed, before P7. Awaiting the owner's decision.
