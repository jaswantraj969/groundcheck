#!/usr/bin/env bash
# Task runner: the single source of truth for project commands.
# The Makefile calls this, so `make test` and `bash scripts/tasks.sh test` do the same thing,
# and Windows needs only Git Bash, not GNU make.
set -u
cd "$(dirname "$0")/.." || exit 2
root=$PWD

python=backend/.venv/Scripts/python.exe
[ -x "$python" ] || python=backend/.venv/bin/python
separator=":"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) separator=";" ;; esac
export PYTHONPATH="$root$separator$root/backend/src"

usage() {
  echo "usage: scripts/tasks.sh <test|lint|format|typecheck|ci>"
}

case "${1:-}" in
  test)
    (cd backend && ../"$python" -m pytest -q -m "not integration and not slow") || exit $?
    if [ -f frontend/package.json ]; then npm --prefix frontend test; fi
    ;;
  lint)
    (cd backend &&
      ../"$python" -m ruff check . ../evals ../scripts --config pyproject.toml &&
      ../"$python" -m ruff format --check . ../evals ../scripts --config pyproject.toml)
    ;;
  format)
    (cd backend &&
      ../"$python" -m ruff check --fix . ../evals ../scripts --config pyproject.toml;
      ../"$python" -m ruff format . ../evals ../scripts --config pyproject.toml)
    ;;
  typecheck) (cd backend && ../"$python" -m mypy) ;;
  ci)
    log=$(mktemp)
    bash scripts/ci_local.sh > "$log" 2>&1
    code=$?
    mkdir -p docs/progress/logs
    { cat "$log"; echo "COMMIT=$(git rev-parse HEAD 2>/dev/null || echo none)"; } > docs/progress/logs/ci-local.txt
    rm -f "$log"
    tail -20 docs/progress/logs/ci-local.txt
    exit "$code"
    ;;
  *) usage; exit 2 ;;
esac
