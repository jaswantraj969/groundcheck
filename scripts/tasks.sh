#!/usr/bin/env bash
# Task runner: the single source of truth for project commands.
# The Makefile calls this, so `make test` and `bash scripts/tasks.sh test` do the same thing,
# and Windows needs only Git Bash, not GNU make.
set -u
cd "$(dirname "$0")/.." || exit 2
# Git Bash on Windows: use an upper-case drive letter (/C/...). With /c/..., Vitest can load its
# internals twice and every suite fails with "Cannot read properties of undefined (reading
# 'config')" (seen on this machine, 2026-11-24).
case "$PWD" in /[a-z]/*) cd "/$(printf '%s' "${PWD:1:1}" | tr '[:lower:]' '[:upper:]')${PWD:2}" || exit 2 ;; esac
root=$PWD

python=backend/.venv/Scripts/python.exe
[ -x "$python" ] || python=backend/.venv/bin/python
separator=":"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) separator=";" ;; esac
export PYTHONPATH="$root$separator$root/backend/src"

compose=(docker compose -f infra/docker-compose.yml)
# Variables for the compose file (passwords, ports) come from the root .env when it exists.
if [ -f .env ]; then compose=(docker compose --env-file .env -f infra/docker-compose.yml); fi
# The database passwords come from .env when it exists (they are fixed when the database volume
# is first created, so create .env before the first db-up or stack-up).
if [ -f .env ]; then
  set -a; . ./.env; set +a
fi
export GROUNDCHECK_TEST_POSTGRES="${GROUNDCHECK_TEST_POSTGRES:-postgresql+psycopg://groundcheck:${GROUNDCHECK_DB_PASSWORD:-groundcheck}@127.0.0.1:5433}"

usage() {
  echo "usage: scripts/tasks.sh <test|test-integration|lint|format|typecheck|ci|db-up|db-down|stack-up|stack-down|seed-demo|e2e|migrate|models|data|reproduce|retrieval-eval>"
}

case "${1:-}" in
  test)
    (cd backend && ../"$python" -m pytest -q -m "not integration and not slow") || exit $?
    if [ -f frontend/package.json ]; then npm --prefix frontend test; fi
    ;;
  test-integration)
    (cd backend && ../"$python" -m pytest -q -m integration) ;;
  db-up) "${compose[@]}" up -d --wait postgres redis ;;
  # The whole application in containers (needs .env; see README Quickstart). UI on :8180 (GROUNDCHECK_WEB_PORT).
  stack-up)
    [ -f .env ] || { echo "copy .env.example to .env and set its values first"; exit 2; }
    "${compose[@]}" --profile app up -d --build --wait api web worker || exit $?
    "${compose[@]}" --profile app ps ;;
  # Demo workspace, its two users (from .env) and the Twelve-Factor pages; safe to repeat.
  seed-demo) "${compose[@]}" --profile app run --rm seed ;;
  # Playwright flow against the running stack, signed in as the demo admin from .env.
  e2e) (cd frontend && npx playwright test) ;;
  stack-down) "${compose[@]}" --profile app down ;;
  db-down) "${compose[@]}" down ;;
  migrate) (cd backend && ../"$python" -m alembic upgrade head) ;;
  models) "$python" -m groundcheck.models.registry ;;
  data) "$python" -m evals.data.download ;;
  retrieval-eval) "$python" -m evals.runners.retrieval_squad "${@:2}" ;;
  # All final tables and the application copies, from the committed result files (P9).
  reproduce) "$python" -m evals.runners.results_tables ;;
  # Every number in README, architecture and portfolio texts traced to a result file (P11).
  check-numbers) "$python" scripts/check_numbers.py ;;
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
