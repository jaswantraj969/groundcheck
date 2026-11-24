#!/usr/bin/env bash
# Calibration run (P5/P6). Same as scripts/run_calibration.ps1, for Git Bash or Linux.
set -u
cd "$(dirname "$0")/.." || exit 2
export OLLAMA_MAX_LOADED_MODELS=1
python=backend/.venv/Scripts/python.exe
[ -x "$python" ] || python=backend/.venv/bin/python
exec "$python" scripts/orchestrate.py calibration
