# ADR-0010: One fresh model load per request, output cap, timeouts with retries

Status: Accepted
Date: 2026-11-26. Supersedes the reload rule of ADR-0009. No test data has been read.

## Context

Calibration generation stopped at row 413 after a 10-minute ReadTimeout: the model generated
27053 tokens without stopping (docs/progress/logs/diagnose-runaway-generation.txt). The same
request, alone on a freshly loaded model, ended after 386 tokens; run after the four preceding
requests, it ran away. Ollama's runner reuses cached prompt prefixes from earlier requests, and
that changes some replies, so a reply depended on what was asked before it and on when the model
had last been reloaded. Ollama 0.40.15 offers no way to switch that reuse off ("cache_prompt"
is rejected as an invalid option).

ADR-0009 said outputs were identical after a reload, based on 5 rows. That was true for those
rows but did not test reuse: on 30 rows, 1 reply made under reuse differs from the fresh-load
reply (docs/progress/logs/generation-determinism-check.txt).

## Decision (generation settings GENCFG-2)

1. **Isolation:** every fresh request is preceded by unloading and loading the model, and the
   load is checked to be 100% in VRAM. A reply then depends only on its own request: 30/30 were
   byte-identical across two separate fresh loads. This also removes the runner memory growth of
   ADR-0009 (runner peak 0.726 GiB on 30 rows).
2. **Output cap:** num_predict = 256. The longest of 412 earlier replies was 124 tokens; the
   schema asks for one to three short sentences. A reply cut by the cap is recorded
   (done_reason "length") and counted; it usually fails the JSON schema and becomes an empty
   answer.
3. **Timeouts and retries:** 60 s per request. On a timeout or HTTP error, Ollama is restarted,
   VRAM is checked again, and the same row is retried, at most twice. If it still fails, the row
   is written as a generation failure (no claims, reason recorded). A failure counts as an
   abstention in every system and is reported separately; it is never dropped.
4. **Identical settings for every row:** each row records its full settings (model digest,
   prompt version, options, mode, isolation, timeout, retries); resuming refuses rows that
   differ (exit 6). The 412 rows made under GENCFG-1 differ (no cap; two reload policies) and
   were archived; all 2000 calibration rows are generated under GENCFG-2. The test split will
   use the same settings.
5. **Exit codes:** every runner and the orchestrator end with a documented code and one STOPPED
   line (docs/evaluation/exit-codes.md).

## Consequences

- Generation takes about 7.5 s per question instead of about 1.2 s: about 4.2 h per split.
- Replies are reproducible request by request, independent of order and of interruptions.
