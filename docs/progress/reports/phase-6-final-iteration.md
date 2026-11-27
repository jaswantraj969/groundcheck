# Report: final design iteration (ADR-0013) and the final calibration results

Date: 2026-11-27. Calibration data only; the test split has not been read.

## Outcome of ADR-0013

| Item | Status | Evidence |
|---|---|---|
| ADR-0013 committed before any computation | VERIFIED | commit 070e0a8 |
| G-large candidates checked in order (100% VRAM rule) | VERIFIED: none fits | docs/progress/logs/glarge-selection.log, evals/results/dev/glarge_choice.json |
| G-large generation, V5, G-large rescoring | NOT DONE: no G-large exists under the rule | ADR-0013 "Outcome" |
| Reader stage (for V5) | 50/2000 rows, V4b consistency 50/50; not used | docs/progress/logs/run-reader-throughput-50.log |

Fit check, loaded with the GENCFG-3 options (num_ctx 4096); Ollama reports 4.6 GiB of VRAM
available to a model on the RTX 3050 6 GB:

| Candidate (licence apache-2.0) | Size with context (bytes) | In VRAM (bytes) | Fraction |
|---|---|---|---|
| qwen2.5:7b-instruct-q4_K_M | 5152041860 | 4199263764 | 0.8151 |
| qwen2.5:7b-instruct-q4_0 | 4897332263 | 4277539962 | 0.8734 |
| mistral:7b-instruct-v0.3-q4_0 | 4825190233 | 4293310545 | 0.8898 |

So there is no side-by-side G-large frontier. The 3B results below (ADR-0012 v2 analysis,
evals/results/calibration_squad_v2.json) are the final calibration results.

## Final calibration results (llama3.2:3b, n = 2000)

Selective error at fixed coverage, with exact two-sided 95% Clopper-Pearson intervals:

| System | 5% | 10% | 20% | 30% | 50% | 70% |
|---|---|---|---|---|---|---|
| G1 | 0.280 [0.195, 0.379] | 0.355 [0.289, 0.426] | 0.403 [0.354, 0.452] | 0.428 [0.388, 0.469] | 0.474 [0.443, 0.505] | 0.504 [0.477, 0.530] |
| G2-V1 | 0.470 [0.369, 0.572] | 0.475 [0.404, 0.547] | 0.525 [0.475, 0.575] | 0.538 [0.498, 0.579] | 0.563 [0.532, 0.594] | 0.552 [0.526, 0.578] |
| G2-V2 | 0.540 [0.437, 0.640] | 0.565 [0.493, 0.635] | 0.555 [0.505, 0.604] | 0.555 [0.514, 0.595] | 0.539 [0.508, 0.570] | 0.526 [0.499, 0.552] |
| G2-V3-17m | 0.620 [0.517, 0.715] | 0.630 [0.559, 0.697] | 0.588 [0.538, 0.636] | 0.572 [0.531, 0.612] | 0.560 [0.529, 0.591] | 0.555 [0.529, 0.581] |
| G2-V4a | 0.420 [0.322, 0.523] | 0.485 [0.414, 0.557] | 0.525 [0.475, 0.575] | 0.532 [0.491, 0.572] | 0.530 [0.499, 0.561] | 0.536 [0.509, 0.562] |
| G2-V4b (in-domain) | 0.090 [0.042, 0.164] | 0.125 [0.083, 0.179] | 0.180 [0.144, 0.221] | 0.203 [0.172, 0.238] | 0.296 [0.268, 0.325] | 0.422 [0.396, 0.449] |
| G3v2:V4a*V3 | 0.460 [0.360, 0.563] | 0.505 [0.434, 0.576] | 0.522 [0.472, 0.572] | 0.552 [0.511, 0.592] | 0.535 [0.504, 0.566] | 0.533 [0.506, 0.559] |
| G3v2:min(V4a,V3) | 0.450 [0.350, 0.553] | 0.505 [0.434, 0.576] | 0.525 [0.475, 0.575] | 0.532 [0.491, 0.572] | 0.530 [0.499, 0.561] | 0.536 [0.509, 0.562] |
| G3v2:V4a*V2 | 0.460 [0.360, 0.563] | 0.505 [0.434, 0.576] | 0.525 [0.475, 0.575] | 0.530 [0.489, 0.571] | 0.521 [0.490, 0.552] | 0.527 [0.501, 0.554] |
| G3v2:min(V4a,V2) | 0.460 [0.360, 0.563] | 0.510 [0.439, 0.581] | 0.522 [0.472, 0.572] | 0.528 [0.488, 0.569] | 0.530 [0.499, 0.561] | 0.536 [0.509, 0.562] |
| G3v2:V4b*V3 (in-domain) | 0.330 [0.239, 0.431] | 0.305 [0.242, 0.374] | 0.292 [0.248, 0.340] | 0.300 [0.264, 0.338] | 0.348 [0.318, 0.378] | 0.424 [0.398, 0.450] |
| G3v2:min(V4b,V3) (in-domain) | 0.370 [0.276, 0.472] | 0.300 [0.237, 0.369] | 0.315 [0.270, 0.363] | 0.313 [0.276, 0.352] | 0.350 [0.320, 0.380] | 0.423 [0.397, 0.449] |
| G3v2:V4b*V2 (in-domain) | 0.320 [0.230, 0.421] | 0.300 [0.237, 0.369] | 0.287 [0.244, 0.335] | 0.285 [0.249, 0.323] | 0.319 [0.290, 0.349] | 0.422 [0.396, 0.449] |
| G3v2:min(V4b,V2) (in-domain) | 0.340 [0.248, 0.442] | 0.300 [0.237, 0.369] | 0.312 [0.267, 0.360] | 0.298 [0.262, 0.337] | 0.322 [0.293, 0.352] | 0.423 [0.397, 0.449] |

G0 (one point): coverage 0.9245, selective error 0.5489 [0.5259, 0.5718]

| System | alpha 0.05 | alpha 0.10 | alpha 0.20 |
|---|---|---|---|
| G1 | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G2-V1 | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G2-V2 | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G2-V3-17m | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G2-V4a | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G2-V4b | inf (coverage 0) | inf (coverage 0) | t=1.0000, coverage 0.0500, error 0.0900 |
| G3v2:V4a*V3 | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G3v2:min(V4a,V3) | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G3v2:V4a*V2 | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G3v2:min(V4a,V2) | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G3v2:V4b*V3 | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G3v2:min(V4b,V3) | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G3v2:V4b*V2 | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |
| G3v2:min(V4b,V2) | inf (coverage 0) | inf (coverage 0) | inf (coverage 0) |

G3 choice: G3v2:V4a*V3 (all candidates at coverage 0 at every alpha: chosen by the listed-order tie-break, not on merit); G3-deployable: G3v2:V4a*V3.
Generation failures: 0; absence-only drafts treated as abstentions: 17.

Note on G2-V4b at alpha 0.20: its threshold is 1.0, the saturated end of its score (the reader's
span-versus-null margin is large enough that the sigmoid rounds to 1.0); the questions with that
score form the 5% level.

## Answers to the decision's questions

- **Does any system reach 0.20, 0.10 or 0.05?** Only G2-V4b, the in-domain upper bound trained on
  SQuAD 2.0, reaches alpha 0.20 (coverage 0.0500, error 0.0900). No system reaches 0.10 or 0.05.
  No deployable system reaches any target.
- **G3:** every candidate has coverage 0 at every alpha, so the rule's final tie-break (listed
  order) returns G3v2:V4a*V3; it is not selected on merit. G3-deployable is the same candidate.

## Next

As decided: no further design changes. The next step is the final test protocol
(docs/evaluation/final-test-protocol.md) and owner gate G1.
