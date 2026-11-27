# Calibration run for G-large (ADR-0013, last design iteration before the test read).
# G-large generation of the 2000 SQuAD calibration answers, the reader stage, V2/V3-17m/V4a on the
# G-large answers, and the G-large analysis (3B and G-large side by side). Calibration data only.
# Start from Windows Terminal with editors and browsers closed, on AC power:
#   cd C:\Users\jknm6\Desktop\GroundCheck
#   powershell -ExecutionPolicy Bypass -File scripts\run_calibration_glarge.ps1
# Check first without running anything: add -DryRun. Safe to rerun (resumes).
# Exit codes: docs/evaluation/exit-codes.md.
param([switch]$DryRun)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$extra = @()
if ($DryRun) { $extra = @("--dry-run") }
& ".\backend\.venv\Scripts\python.exe" "scripts\orchestrate.py" calibration-glarge @extra
exit $LASTEXITCODE
