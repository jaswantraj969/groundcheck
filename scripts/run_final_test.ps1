# Final test run (owner gate G1; docs/evaluation/final-test-protocol.md). Reads the test split
# exactly once: SQuAD test retrieval (Docker), generation (GENCFG-3), verifiers V1, V2, V3-17m,
# V4a, V4b; RAGTruth test V1, V2, V3-17m; evaluation at the frozen thresholds; integrity check.
# Start from Windows Terminal with editors and browsers closed, on AC power:
#   cd C:\Users\jknm6\Desktop\GroundCheck
#   powershell -ExecutionPolicy Bypass -File scripts\run_final_test.ps1
# Check first without reading anything: -DryRun (pre-flight, timeouts, expected time).
# Rehearsal on calibration data only: -Rehearsal (plan dryrun-final-test; never touches test).
# Time: about 8.3 h expected; safe to rerun after a stop (resumes, same log).
# Exit codes: docs/evaluation/exit-codes.md (0 finished, 3 RAM ABORT, 4 timeout, 7 failed check).
param([switch]$DryRun, [switch]$Rehearsal)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$plan = "final-test"
if ($Rehearsal) { $plan = "dryrun-final-test" }
$extra = @()
if ($DryRun) { $extra = @("--dry-run") }
& ".\backend\.venv\Scripts\python.exe" "scripts\orchestrate.py" $plan @extra
exit $LASTEXITCODE
