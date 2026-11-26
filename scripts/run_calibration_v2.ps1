# Calibration run v2 (ADR-0012): SQuAD calibration verifiers V1, V2, V3-17m, V4a, V4b on the
# rebuilt generation (GENCFG-3), then the v2 analysis and the input check. Calibration data only.
# Start from Windows Terminal with editors and browsers closed, on AC power:
#   cd C:\Users\jknm6\Desktop\GroundCheck
#   powershell -ExecutionPolicy Bypass -File scripts\run_calibration_v2.ps1
# Check first without running anything: add -DryRun.
# Time: about 75 min (verifiers about 70 min, analysis a few minutes); safe to rerun (resumes).
# Exit codes: docs/evaluation/exit-codes.md (0 finished, 3 RAM ABORT, 4 timeout, 7 failed check).
param([switch]$DryRun)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$extra = @()
if ($DryRun) { $extra = @("--dry-run") }
& ".\backend\.venv\Scripts\python.exe" "scripts\orchestrate.py" calibration-v2 @extra
exit $LASTEXITCODE
