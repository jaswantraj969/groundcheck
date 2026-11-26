# ADR-0009: Reload the generator periodically; require full GPU offload

Status: Superseded by ADR-0010 (2026-11-26). The reload rule is replaced by one fresh load per
request; the claim "outputs are identical after a reload" rested on 5 rows and did not test
prompt-cache reuse, which does change some replies (ADR-0010).
Date: 2026-11-25. Amends ADR-0006.

## Context

The first calibration run stopped after 78 of 2000 generations with
"MemoryAbort: free RAM 0.325 GiB fell below 0.400 GiB". The model was fully on the GPU. Measured
afterwards (docs/progress/logs/diagnose-runner-memory.txt): Ollama 0.40.15's llama-server grows
by about 120 MB per request and keeps it, with or without memory mapping and with or without
the JSON schema. Unloading and reloading the model (about 3.5 s) returns it to 718 MB, and
outputs after a reload were byte-identical on 5 of 5 checked questions.

## Decision

- The generation stage unloads and reloads the model after every 10 fresh calls, or earlier
  when llama-server holds more than 2.0 GiB. After every load, `/api/ps` is read again.
- GPU mode requires the whole model in VRAM (vram_fraction >= 0.999), not "at least half" as in
  ADR-0006. A partial offload stops the run before any generation.
- Each row records the runner's resident memory and the VRAM fraction; each result file
  records the number of reloads and the reload rule.

## Consequences

- About 200 reloads for 2000 questions, roughly 12 minutes of extra run time.
- The final test script uses the same rule, so calibration and test generation run the same way.
- If a later Ollama version fixes the growth, the rule still holds and costs only time.
