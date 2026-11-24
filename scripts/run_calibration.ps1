# Calibration run (P5/P6): SQuAD calibration stages and RAGTruth calibration verifier runs.
# Start from Windows Terminal with editors and browsers closed, on AC power:
#   cd C:\Users\jknm6\Desktop\GroundCheck
#   powershell -ExecutionPolicy Bypass -File scripts\run_calibration.ps1
# Safe to rerun after an interruption: finished work is kept and not repeated.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:OLLAMA_MAX_LOADED_MODELS = "1"
& ".\backend\.venv\Scripts\python.exe" "scripts\orchestrate.py" calibration
exit $LASTEXITCODE
