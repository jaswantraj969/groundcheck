# ADR-0006: GPU offload for the generator, with CPU fallback

Status: Accepted (owner decision, 2026-11-24)
Date: 2026-11-24

## Context

The brief describes the machine as CPU only. The owner's laptop has an NVIDIA RTX 3050 6 GB
Laptop GPU (docs/progress/ENVIRONMENT.md). With llama3.2:3b fully on CPU, the first calibration
question took 35.1 s, and loading the model on CPU (llama-server 2507 MB) pushed free RAM to
0.328 GiB, below the 0.4 GiB abort gate (docs/progress/logs/run-generation-cpu-cal20.log).

## Decision

- "CPU only" is replaced by: **GPU offload for the generator, with CPU fallback supported.**
  The generator runs with Ollama's default GPU offload (`--mode gpu`); `--mode cpu`
  (`num_gpu = 0`) stays implemented and tested as the fallback.
- **All calibration and test generation runs in the same mode (GPU).** Every generation result
  records the Ollama GPU/CPU split (from `/api/ps`: model size and size in VRAM), the model
  digest, the prompt version and the options.
- Before each generation run, the runner loads the model, reads `/api/ps`, logs the split, and
  refuses to start unless at least half of the model is in VRAM.
- `OLLAMA_MAX_LOADED_MODELS=1` stays set. Verifiers load one at a time. A verifier that uses the
  GPU runs only after the generator is unloaded and VRAM headroom is checked. The planned
  verifiers run on CPU, so this does not arise unless that changes.
- Latency figures from generation are labelled **GPU-assisted**. They are quoted only from runs
  where every timing was on AC power.
- A 20-question CPU-mode measurement may be added later for the README only, labelled as CPU
  fallback speed. It is not used in any evaluation.

## Consequences

- Generation becomes feasible for hundreds of questions on this machine.
- Results describe this laptop with GPU offload. A CPU-only deployment would be slower; the
  README states this.
- The memory guard and power label still apply. VRAM is sampled with `nvidia-smi` and recorded.
