# ADR-0007: Sample sizes, RAGTruth subsample, V3 size rule, V4 dropped

Status: Accepted
Date: 2026-11-25. Decided from calibration-side measurements only; no test data has been read.

## Measurements behind it

- Retrieval with rerank: median 1.1461 s per question (evals/results/retrieval_squad_calibration.json).
- Generation, GPU offload: median 1.39 s per question after the first call
  (evals/results/dev/generation_gpu_calibration_20.json).
- Verification of 20 SQuAD calibration answers (21 claims), total seconds: V1 1.96, V2 10.93,
  V3-17m 8.38, V3-32m 8.81, V3-68m 9.73 (docs/progress/logs/run-verifier-feasibility-squad20.log).
- Verification on 20 RAGTruth calibration responses (170 claims, long contexts), median seconds
  per claim: V1 1.1374, V2 3.3218, V3-17m 0.1441, V3-32m 0.3675, V3-68m 0.9433
  (evals/results/dev/verifiers_ragtruth_cal_first20.json).
- Bounds (ADR-0004, delta/20): about 800 answered questions at a true error of 2% give an upper
  bound of 0.0382; 1000 at 3% give 0.0485.

## Decisions

1. **SQuAD sample size N = 2000 per split** (the first 2000 questions of each frozen order,
   ADR-0005), for calibration and for test. Estimated cost about 2.2 hours per split.
2. **RAGTruth: one response per source** (evals/splits/ragtruth/{cal,test}_one_per_source.json,
   225 responses per part, seeded). All responses of ragtruth-cal would take about 10.6 hours for
   V2 alone at 3.3218 s per claim. Verifier metrics are reported on this subsample.
3. **V3 size rule:** run TinyLettuce 17m, 32m and 68m on ragtruth-cal (subsample); choose the
   smallest size whose claim-level ROC-AUC is at least the best AUC minus 0.02
   (evals/runners/choose_v3.py). Only the chosen size is run on SQuAD and on test.
4. **V4 (LLM judge with llama3.2:3b) is dropped.** Reasons: the judge would be the generator
   model checking its own output, which is not an independent check; it would add about one
   to three seconds per claim on top of the run; and the brief requires at least three verifiers,
   which V1 to V3 provide.

## Consequences

- RAGTruth verifier metrics rest on about 1900 claims per part rather than all responses.
- The 20-item numbers above are feasibility measurements, not results.

## Addendum 2026-11-25: measured time

The first calibration run measured retrieval at 81.5 min for 1980 questions (about 2.5 s per
question, docs/progress/logs/run-calibration-20261124T192243Z.log), not the estimated 38 min:
the estimate came from the retrieval evaluation, which embedded all queries in one batch. With
the generator reloads of ADR-0009 (about 12 min), a full calibration run is about 6 h, not 5.3 h.
The test run will take about as long. N stays at 2000.
