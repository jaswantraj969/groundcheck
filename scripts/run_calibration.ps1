# Calibration run (P5/P6): SQuAD calibration stages and RAGTruth calibration verifier runs.
# Start from Windows Terminal with editors and browsers closed, on AC power:
#   cd C:\Users\jknm6\Desktop\GroundCheck
#   powershell -ExecutionPolicy Bypass -File scripts\run_calibration.ps1
# Check first without running anything (pre-flight plus what would be skipped):
#   powershell -ExecutionPolicy Bypass -File scripts\run_calibration.ps1 -DryRun
# Safe to rerun after an interruption: finished work is kept and not repeated.
# Time: about 2 h with retrieval and generation finished (verifiers and analysis, ADR-0011).
# Exit codes: 0 finished, 2 pre-flight failed, 3 RAM ABORT (close apps, rerun), 4 timeout,
#   5 unhandled error, 6 settings mismatch, 7 failed check (docs/evaluation/exit-codes.md).
param([switch]$DryRun)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$extra = @()
if ($DryRun) { $extra = @("--dry-run") }
& ".\backend\.venv\Scripts\python.exe" "scripts\orchestrate.py" calibration @extra
exit $LASTEXITCODE
