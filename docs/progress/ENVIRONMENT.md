# Environment

Raw capture: [logs/environment.txt](logs/environment.txt) (regenerate with `bash scripts/inspect_env.sh`).

| Item | Finding (2026-11-24) |
|---|---|
| OS / shell | Windows 11 Home 10.0.26300; PowerShell 5.1 and Git Bash |
| CPU / RAM | i5-13420H, 8 cores / 12 threads; 16397524 KiB (15.6 GiB) RAM, 3549640 KiB free at capture |
| GPU | NVIDIA GeForce RTX 3050 6GB Laptop GPU. The brief says "CPU only, no GPU"; see the note below |
| Power | On battery at capture (`PowerOnline False`) |
| Disk | C: 69899378688 bytes free |
| Python | System 3.13.5; project uses 3.12 through uv 0.11.29 |
| Node / npm | v22.19.0 / 10.9.3 |
| Docker | Docker 29.7.2, Compose v5.5.0. Docker Desktop was not running at the start of P0 |
| Ollama | 0.40.15; `OLLAMA_MAX_LOADED_MODELS=1` is set in the user environment |
| Git | 2.55.0; repository-local identity `jaswantraj969 <jaswantraj969@gmail.com>` |
| Missing | make, gitleaks, psql on PATH (gitleaks runs through pre-commit and CI) |

## Local models (from `/api/tags`)

| Model | Digest | Size (bytes) |
|---|---|---|
| `llama3.2:3b` | `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72` | 2019393189 |
| `qwen3:4b` | `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` | 2497293931 |
| `nomic-embed-text:latest` | `0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f` | 274302450 |

## Notes that affect the plan

- **GPU present.** The brief describes the machine as CPU only. The laptop has a 6 GB RTX 3050,
  and Ollama offloads to it by default. Verifiers and embeddings will run on CPU as specified.
  Whether the generator runs on GPU or CPU is decided by measurement in P4 and recorded in an ADR,
  because it changes the latency figures and the run time of the evaluation.
- **Free RAM is the tight resource.** Between 2.5 and 3.4 GiB was free during P0, with the
  editor open. The 2 GiB long-run minimum leaves little headroom, so long runs go through
  standalone scripts started with editors closed.
- **Slow network** (also seen in LedgerLens). Large downloads are backgrounded and resumable.
- **`make` is missing.** `bash scripts/tasks.sh <target>` is the Windows equivalent.
- **Long paths.** `core.longpaths=true` is set for this repository; keep the clone path short
  (for example `C:\src\GroundCheck`).

## Models removed (2026-11-27)

With the owner's approval, the three 7B candidates checked under ADR-0013 were deleted from
Ollama after none fitted fully in VRAM: qwen2.5:7b-instruct-q4_K_M (845dbda0ea48),
qwen2.5:7b-instruct-q4_0 (2e92ac0dd3a8), mistral:7b-instruct-v0.3-q4_0 (3944fe81ec14). Their fit
results stay in docs/progress/logs/glarge-selection.log. llama3.2:3b (a80c4f17acd5) is unchanged.
